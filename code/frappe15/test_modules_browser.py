"""Chrome → temporary loopback server → one rollback-only local Frappe connection."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import threading
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


MONTH = '2026-12'
REF = 'TRIAL-13-BROWSER'
ROLE = '订单专员（联测）'
DEPT = '综合服务部（联测）'
ALLOWED = {'read', 'staffing_save', 'staffing_track', 'apply', 'screen', 'interview', 'offer',
           'onboard', 'coach_plan', 'coach_finish', 'probation_visit', 'position_result',
           'review', 'publish', 'incentive_save', 'incentive_confirm'}


def snapshot():
    return (
        frappe.db.sql('SELECT name, employee_number, modified, status FROM tabEmployee ORDER BY name'),
        frappe.db.sql('SELECT name FROM `tabJob Applicant` ORDER BY name'),
        frappe.db.sql('SELECT name FROM `tabJob Offer` ORDER BY name'),
        frappe.db.sql('SELECT name FROM `tabJob Opening` ORDER BY name'),
        frappe.db.sql('SELECT name FROM tabDesignation ORDER BY name'),
        frappe.db.sql('SELECT name, modified FROM tabAppraisal ORDER BY name'),
        frappe.db.sql('SELECT category, ref FROM cy_hr_flow ORDER BY category, ref'),
    )


def connect():
    manage.connect()
    frappe.set_user('hr.demo@example.org')
    scope()
    if frappe.db.sql('SELECT @@autocommit')[0][0] or not frappe.conf.disable_async:
        raise RuntimeError('This test requires the isolated local site with autocommit and jobs disabled.')
    return snapshot()


def dispatch(method, payload):
    if method != 'flow' or payload.get('action') not in ALLOWED:
        raise ValueError('Unexpected test route')
    try:
        with patch.object(frappe.local.db, 'commit', side_effect=RuntimeError('Commit forbidden in test')):
            value = flow.run(json.dumps(payload))
            return json.loads(json.dumps(value, default=str))
    except frappe.ValidationError as error:
        raise ValueError(str(error)) from error
    except Exception as error:
        print('FAIL', payload.get('action'), type(error).__name__, str(error)[:220], flush=True)
        raise ValueError('Test action failed: ' + payload.get('action', '')) from error


def rollback():
    try:
        frappe.db.rollback()
        return snapshot()
    finally:
        frappe.destroy()


def verify(url, webkit=False, layout='fusion'):
    with sync_playwright() as pw:
        browser = pw.webkit.launch(headless=True) if webkit else pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width':1440,'height':980}, locale='zh-CN', service_workers='block')
        page.set_default_timeout(25000)
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)[:180]))

        def guard(route):
            req = route.request
            if req.method == 'GET' and req.url.startswith(url+'/'):
                return route.continue_()
            if req.method == 'POST' and req.url in [url+p for p in ('/view','/demo','/resume','/flow','/planner')]:
                return route.continue_()
            errors.append('Blocked a request outside the test routes')
            route.abort()

        def submit(action, selector='#flowForm button[type=submit]'):
            with page.expect_response(lambda r: r.url == url+'/flow' and
                                      r.request.post_data_json.get('action') == action) as received:
                page.click(selector)
            response = received.value
            assert response.ok, (action, response.status, response.json().get('message'))
            expect(page.locator('#dialog')).not_to_be_visible()
            return response.json()

        def switch(role):
            if page.locator('#businessCard[open]').count():
                page.click('#toOverview')
            page.select_option('#viewRole', role)
            expect(page.locator('#viewRole')).to_be_enabled(timeout=25000)
            expect(page.locator('#viewRole')).to_have_value(role)
            expect(page.locator('#deskMonth')).to_have_value(MONTH)

        def module(name):
            if page.locator('#businessCard[open]').count():
                page.click('#toOverview')
            page.locator(f'[data-module="{name}"]').click()

        def plan(snapshot):
            matching = [p for p in snapshot['staffing']['plans'] if p['requestRef'] == REF]
            assert len(matching) == 1
            return matching[0]

        def form_values():
            page.click('#fillDemo')
            return page.locator('#flowForm').evaluate('form=>Object.fromEntries(new FormData(form))')

        def fit():
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), '页面出现横向溢出'

        page.route('**/*', guard)
        page.goto(url+'/?layout='+layout+'#desk')
        expect(page.locator('#deskMonth')).to_have_value(MONTH, timeout=25000)
        expect(page.locator('#viewRole')).to_have_value('hr')
        module('staffing')
        page.click('[data-plan-action="add"]')
        for key, value in dict(department=DEPT, role=ROLE, capacity='1', requestRef=REF, requested='1',
                               due=MONTH+'-02', reference='虚构核编表 RP-13').items():
            page.fill(f'#staffingForm [name="{key}"]', value)
        before = submit('staffing_save', '#spSave')
        assert plan(before)['gap'] == 1 and plan(before)['actual'] == 0
        card = page.locator('.spCard').filter(has_text=REF)
        expect(card).to_contain_text('缺 1 人')
        switch('boss')
        module('staffing')
        card.locator('[data-plan-action="track"]').click()
        tracked = submit('staffing_track', '#spSave')
        assert plan(tracked)['trackedAt'] and 'candidates' not in plan(tracked)
        expect(card).to_contain_text('待 HR 接收')
        switch('hr')
        module('staffing')
        card.locator('[data-plan-action="accept"]').click()
        accepted = submit('staffing_save', '#spSave')
        assert plan(accepted)['acceptedAt']
        expect(card).to_contain_text('HR 跟进中')
        card.locator('[data-plan-action="recruit"]').click()
        form_values()
        expect(page.locator('#flowForm [name=requestRef]')).to_have_value(REF)
        applicant = submit('apply')['result']
        assert (applicant['requestRef'], applicant['role']) == (REF, ROLE)
        for action, stage in [('screen','screened'), ('interview','interviewed'), ('offer','offered')]:
            expect(page.locator('#archive')).to_contain_text(REF)
            page.click('#advance')
            if action != 'offer':
                form_values()
            response = submit(action)
            assert response['result']['id'] == applicant['id'] and response['result']['stage'] == stage
        assert plan(response)['waiting'] == 1 and plan(response)['gap'] == 1
        page.click('#advance')
        number = form_values()['number']
        onboarded = submit('onboard')
        emp = onboarded['result']['employee']
        people = [p for p in onboarded['people'] if p['number'] == number]
        assert len(people) == 1 and people[0]['employee'] == emp and not people[0]['code']
        assert people[0]['positions'][0]['department'] == DEPT and people[0]['role'] == ROLE
        assert len(onboarded['people']) == len(before['people'])+1
        assert plan(onboarded)['gap'] == 0 and plan(onboarded)['complete']
        expect(page.locator('#archive')).to_contain_text(ROLE)
        expect(page.locator('#archive')).to_contain_text(DEPT)
        switch('boss')
        module('staffing')
        expect(card).to_contain_text('已配齐')
        expect(card.locator('.spHistory')).to_contain_text('到岗回执')
        expect(card.locator('.spHistory')).to_contain_text(number)
        expect(card.locator('[data-applicant]')).to_have_count(0)
        fit()
        print('PASS HR planning, management follow-up, hiring, native position and receipt', flush=True)

        page.set_viewport_size({'width':390, 'height':900})
        fit()
        switch('hr')
        module('training')
        row = page.locator(f'[data-dev-number="{number}"]')
        expect(row).to_have_attribute('data-dev-id', emp)
        expect(row).to_contain_text(ROLE)
        samples = {}
        for step, action, stage in [('plan','coach_plan','planned'), ('finish','coach_finish','finished'),
                                    ('feedback','coach_finish','feedback'), ('visit','probation_visit','visited')]:
            if step == 'visit':
                module('relations')
                expect(row).to_contain_text('需继续练习')
            row.locator(f'[data-dev-action="{step}"]').click()
            expect(page.locator('#devIntro')).to_contain_text(number)
            samples[step] = form_values()
            fit()
            saved = submit(action)
            assert saved['result']['employee'] == emp and saved['result']['stage'] == stage
        expect(row).to_contain_text('已回访')
        row.locator('[data-dev-action="profile"]').click()
        archive = page.locator('#archive')
        expect(archive).to_contain_text(number)
        history = archive.locator('.devHistory')
        history.locator('summary').click()
        for step, key in [('plan','course'), ('plan','reference'), ('finish','note'), ('feedback','feedback'),
                          ('visit','conclusion'), ('visit','nextStep')]:
            expect(history).to_contain_text(samples[step][key])
        employee = next(p for p in saved['people'] if p['employee'] == emp)
        assert len([t for t in employee['training'] if t['course'] == samples['plan']['course']]) == 1
        fit()
        assert not errors, errors
        print('PASS mobile staff training, independent feedback, probation visit and archive', flush=True)

        def review(state):
            records = [x for x in state['reviews'] if x['employee']==emp and x['month']==MONTH]
            assert len(records) == 1 and records[0]['kind'] == 'external'
            return records[0]

        def incentive(state):
            rows = [x for x in state['incentives']['rows'] if x['employee']==emp and x['month']==MONTH]
            assert len(rows) == 1 and rows[0]['number'] == number
            assert rows[0]['basis'] == reviewed['basis'] and rows[0]['reviewVersion'] == reviewed['version']
            return rows[0]

        page.click('#archive #openReview')
        page.click('#recordResult')
        score = form_values()
        scored = review(submit('position_result'))
        assert scored['stage'] == 'scored' and scored['score'] == score['score']
        assert not scored['rates'] and not scored['goals'] and not scored['appraisal']
        expect(archive.locator('.score strong').first).to_have_text(score['score'])
        page.click('#doScore')
        form_values()
        reviewed = review(submit('review'))
        assert reviewed['stage'] == 'reviewed' and reviewed['version'] > scored['version']
        page.click('#publishReview')
        expect(page.locator('#body')).to_contain_text(number)
        published = review(submit('publish', '#releaseNow'))
        assert published['stage'] == 'published' and published['basis'] == reviewed['basis']
        print('PASS non-sales original score, review and publication', flush=True)

        page.click('#toIncentive')
        expect(page.locator('#incentiveEmployee')).to_be_disabled()
        expect(page.locator('#incentiveEmployee')).to_have_value(emp)
        expect(page.locator('#incentiveBasis')).to_contain_text(score['score'])
        page.click('#incentiveDemo')
        expect(page.locator('#incentiveParts .incPart')).to_have_count(3)
        expect(page.locator('#incentiveBalance')).to_contain_text('200.00')
        fit()
        first = incentive(submit('incentive_save', '#incentiveSave'))
        assert first['stage'] == 'unexplained' and first['remaining'] == '200.00'
        assert (first['subtotal'],first['total']) == ('660.00','860.00')
        record = page.locator('.incRecord').filter(has_text=number)
        expect(record.locator('[data-inc-check]')).to_have_count(0)
        record.locator('[data-inc-edit]').click()
        expect(page.locator('#incentiveEmployee')).to_have_value(emp)
        voucher = 'J-09-BROWSER-13'
        for key, value in [('adjustment','200'), ('voucher',voucher), ('reason','虚构专项凭证与合计差额一致')]:
            page.fill(f'#incentiveProof [name="{key}"]', value)
        corrected = incentive(submit('incentive_save', '#incentiveSave'))
        assert corrected['stage'] == 'awaiting' and corrected['remaining'] == '0.00'
        assert corrected['voucher'] == voucher and corrected['history'][0]['remaining'] == '200.00'
        record.locator('[data-inc-check]').click()
        expect(page.locator('#incentiveForm')).to_contain_text(voucher)
        page.fill('#incentiveForm [name=reviewer]', '联测人事')
        confirmed = incentive(submit('incentive_confirm', '#incentiveConfirm'))
        assert confirmed['stage'] == 'confirmed' and confirmed['reviewer'] == '联测人事'
        expect(record.locator('.incStatus')).to_have_text('已确认')
        fit()
        print('PASS locked employee, 660/860 comparison, voucher, prior record and HR confirmation', flush=True)

        switch('employee')
        page.fill('#subject', number)
        with page.expect_response(lambda r: r.url==url+'/flow' and r.request.post_data_json.get('action')=='read') as personal:
            page.click('#subjectForm button')
        me = personal.value.json()
        assert len(me['people']) == 1 and me['people'][0]['employee'] == emp
        assert 'incentives' not in me and not me['reviews']
        result = next(r for r in me['people'][0]['results'] if r['month'] == MONTH)
        version = result['versions'][-1]
        assert result['published'] and version['score'] == score['score'] and version['rule'] == score['rule']
        assert not version.get('rates') and not any(k.startswith(('sales','pay')) for k in version)
        self_view = page.locator('.selfGrid')
        expect(self_view).to_contain_text(number)
        expect(self_view.locator('.score strong')).to_have_text(score['score'])
        for private in ('销售计分进度','回款计分进度',voucher,score['source']):
            expect(self_view).not_to_contain_text(private)
        fit()
        switch('boss')
        module('incentives')
        counts = page.evaluate('flowState.incentives')
        assert set(counts) == {'month','pending','confirmed','unexplained','stale','awaiting'}
        assert counts['confirmed'] == before['incentives']['confirmed']+1
        expect(page.locator('.incPanel .incRecord')).to_have_count(0)
        expect(page.locator('.incPanel')).to_contain_text('仅查看处理进度')
        for private in (voucher,first['source'],'660.00','860.00','200.00','联测人事'):
            expect(page.locator('.incPanel')).not_to_contain_text(private)
        assert page.evaluate('v=>!JSON.stringify(flowState).includes(v)',voucher)
        fit()
        assert not errors, errors
        print('PASS employee receives only own published result, management receives counts without amounts', flush=True)
        browser.close()


if __name__ == '__main__':
    import server
    import manage
    from manage import frappe
    from cy_hr import flow
    from cy_hr.api import scope
    with ThreadPoolExecutor(max_workers=1) as pool:
        baseline = pool.submit(connect).result()
        try:
            with server.WorkbenchServer(('127.0.0.1', 0), server.App) as http:
                host = '127.0.0.1:'+str(http.server_port)
                def local_call(method, payload):
                    return pool.submit(dispatch, method, payload).result()
                with patch.object(server, 'HOST', host), patch.object(server.frappe_client, 'call', local_call):
                    thread = threading.Thread(target=http.serve_forever, daemon=True)
                    thread.start()
                    try:
                        verify('http://'+host)
                    finally:
                        http.shutdown()
                        thread.join()
        finally:
            restored = pool.submit(rollback).result()
            assert restored == baseline, 'Rollback mismatch in employees, recruitment or extension records'
            print('PASS rollback verified original employee roster, hiring records and extension keys', flush=True)
