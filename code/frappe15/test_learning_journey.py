"""v1.4 真实 Frappe + 临时本机 HTTP + 无头 Chrome。只用固定的虚构员工，所有写入回滚。"""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from test_modules_browser import server, frappe, connect, dispatch, rollback, ALLOWED


NOV, DEC = '2026-11', '2026-12'
ACTIONS = {'read', 'dev_plan', 'dev_complete', 'dev_assess', 'dev_followup',
           'dev_regular', 'dev_contract', 'dev_renew'}
TAG = 'TRIAL-14-LEARN'
COURSE = '联测异常订单处理'
TRAINEE, CONTRACT = 'S031', 'P021'


def original_data():
    return frappe.db.sql('SELECT category, ref, payload FROM cy_hr_flow ORDER BY category, ref')


def restore():
    try:
        frappe.db.rollback()
        data = original_data()
    finally:
        baseline = rollback()
    return baseline, data


def verify(url):
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width':1440, 'height':960}, service_workers='block',
                                reduced_motion='reduce', locale='zh-CN')
        page.set_default_timeout(20000)
        page.on('pageerror', lambda e: errors.append(str(e)[:150]))
        page.on('requestfailed', lambda req: errors.append(req.url) if req.resource_type in
                ('stylesheet','script','document') else None)
        page.on('response', lambda res: errors.append(res.url) if res.status >= 400 else None)

        def guard(route):
            req = route.request
            if req.method == 'GET' and req.url.startswith(url+'/'):
                return route.continue_()
            if req.method == 'POST' and req.url in {url+'/view',url+'/demo',url+'/resume',url+'/flow'}:
                if req.url != url+'/flow' or req.post_data_json.get('action') in ACTIONS:
                    return route.continue_()
            errors.append('拦截意外的网络请求')
            route.abort()

        def receive(action, fn):
            with page.expect_response(lambda res: res.url == url+'/flow' and
                                      res.request.post_data_json.get('action') == action) as pending:
                fn()
            res = pending.value
            assert res.ok, (action, res.status, res.json().get('message'))
            return res.json()

        def desk():
            expect(page.locator('#viewRole')).to_be_enabled(timeout=20000)
            expect(page.locator('#deskMonth')).to_be_visible(timeout=20000)

        def switch(role):
            result = receive('read', lambda:page.select_option('#viewRole', role))
            desk()
            return result

        def month(m):
            result = receive('read', lambda:page.select_option('#deskMonth', m))
            desk()
            return result

        def module(key):
            page.locator(f'[data-module="{key}"]').click()
            expect(page.locator('#devPanel')).to_be_visible()

        def person(state, number):
            found = [p for p in state['people'] if p['number']==number]
            assert len(found)==1
            return found[0]

        def archive(number):
            page.click('#employees')
            page.fill('#flowSearch', number)
            row = page.locator('#peopleList .personLine')
            expect(row).to_have_count(1)
            row.click()
            expect(page.locator('#archive')).to_contain_text(number)

        def fit():
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), '页面横向溢出'
            if page.locator('#dialog').is_visible():
                assert page.locator('#dialog').evaluate('d=>d.scrollWidth<=d.clientWidth'), '弹窗横向溢出'

        def submit(action, number, **fields):
            form = page.locator('#flowForm')
            expect(form).to_be_visible()
            for key,value in fields.items():
                control = form.locator(f'[name={key}]')
                if control.evaluate("e=>e.tagName==='SELECT'"):
                    control.select_option(value)
                else:
                    control.fill(value)
            fit()
            assert form.evaluate('f=>f.checkValidity()'), action+' 表单未通过校验'
            response = receive(action, lambda:form.locator('[type=submit]').click())
            assert response['result']['employee'] == staff[number]
            expect(page.locator('#dialog')).not_to_be_visible()
            fit()
            return response

        try:
            page.route('**/*', guard)
            initial = receive('read', lambda:page.goto(url+'/#desk'))
            desk()
            expect(page.locator('#deskMonth')).to_have_value(DEC)
            expect(page.locator('#viewRole')).to_have_value('hr')
            staff = {n:person(initial,n)['employee'] for n in (TRAINEE,CONTRACT)}
            assert person(initial,TRAINEE)['name']=='许宁' and person(initial,CONTRACT)['name']=='陆珂'
            base = initial['development']
            coach = next(x for x in base['items'] if x['employee']==staff[TRAINEE])
            assert coach['stage']=='visited' and not coach['history'] and not coach['regular']
            assert not any(r['employee']==staff[CONTRACT] for r in base['contracts'])
            assert TAG not in str(initial)
            nov = month(NOV)['development']
            archive(TRAINEE)
            page.click('[data-learn-archive="training"]')
            expect(page.locator('#flowForm [name=employee]')).to_have_value(staff[TRAINEE])
            course = submit('dev_plan', TRAINEE, day=NOV+'-20', kind='course', course=COURSE,
                            mentor='联测带教人', due=DEC+'-10',reference=TAG+'-01')
            course_id = course['result']['id']
            assert course['development']['coursePending']==nov['coursePending']+1

            archive(CONTRACT)
            page.click('[data-learn-archive="relations"]')
            expect(page.locator('#flowForm [name=employee]')).to_have_value(staff[CONTRACT])
            saved = submit('dev_contract', CONTRACT, day=NOV+'-25', until=DEC+'-29', reference=TAG+'-02')
            contract_id = saved['result']['id']
            assert saved['development']['contractPending']==nov['contractPending']+1
            card = page.locator(f'[data-learn-number="{CONTRACT}"]')
            expect(card).to_contain_text('30 天内到期')
            print('PASS 11 月通过员工档案分别安排课程和合同，月末提前 30 天提醒',flush=True)

            page.set_viewport_size({'width':390,'height':900})
            december = month(DEC)['development']
            assert december['contractPending']==base['contractPending']+1
            module('training')
            def step(kind, identifier):
                page.click(f'[data-learn="{kind}"][data-record="{identifier}"]')

            step('complete',course_id)
            done = submit('dev_complete', TRAINEE, day=DEC+'-05', reference=TAG+'-03', note=TAG+'-培训完成')
            assert len([r for r in person(done,TRAINEE)['training'] if r['course']==COURSE]) == 1
            step('assess',course_id)
            submit('dev_assess', TRAINEE, day=DEC+'-06', reference=TAG+'-04',
                   ability='practice',feedback=TAG+'-需练习特殊订单')
            step('retry',course_id)
            expect(page.locator('#flowForm .devFacts')).to_contain_text(TAG+'-需练习特殊订单')
            second = submit('dev_plan', TRAINEE, day=DEC+'-08', due=DEC+'-22', reference=TAG+'-05')
            assert second['result']['previous']==course_id
            retry = second['result']['id']
            step('complete',retry)
            submit('dev_complete',TRAINEE, day=DEC+'-13', reference=TAG+'-06', note=TAG+'-复训完成')
            step('assess',retry)
            passed = submit('dev_assess',TRAINEE, day=DEC+'-15', reference=TAG+'-07',
                            ability='independent', feedback=TAG+'-复训通过')
            assert passed['development']['coursePending']==base['coursePending']
            assert len([r for r in person(passed,TRAINEE)['training'] if r['course'].startswith(COURSE)])==2
            print('PASS 跨月完成、反馈、关联复训与验收，档案独立保留两条培训记录',flush=True)

            module('relations')
            expect(card).to_contain_text('到期未更新')
            step('renew',contract_id)
            submit('dev_renew',CONTRACT, day=DEC+'-01', status='tracking',reference=TAG+'-08',note=TAG+'-意向')
            step('renew',contract_id)
            extended = submit('dev_renew',CONTRACT, day=DEC+'-20', status='renewed',until='2027-12-29',
                              reference=TAG+'-09', note=TAG+'-续签原单')
            assert extended['development']['contractPending']==base['contractPending']
            expect(card).to_contain_text('续签已登记')
            expect(card).to_contain_text('2027-12-29')
            step('followup',coach['id'])
            submit('dev_followup',TRAINEE,day=DEC+'-16', reference=TAG+'-10', conclusion=TAG+'-继续复查',
                   status='continue', nextStep=TAG+'-下周复核')
            step('followup',coach['id'])
            closed = submit('dev_followup',TRAINEE,day=DEC+'-21',reference=TAG+'-11',conclusion=TAG+'-复查完成',
                            status='closed',nextStep=TAG+'-复查办结')
            assert closed['development']['followPending']==base['followPending']-1
            step('regular',coach['id'])
            regular = submit('dev_regular', TRAINEE, day=DEC+'-23',reference=TAG+'-12')
            assert regular['development']['regularCount']==base['regularCount']+1
            print('PASS 续签跟进与期限更新、复查两次及转正原单登记',flush=True)

            older = month(NOV)['development']
            assert next(r for r in older['courses'] if r['id']==course_id)['stage']=='planned'
            assert not any(r['id']==retry for r in older['courses'])
            original = next(r for r in older['contracts'] if r['id']==contract_id)
            assert not original['history'] and original['expires']==DEC+'-29'
            assert not next(r for r in older['items'] if r['employee']==staff[TRAINEE]).get('visit')
            month(DEC)
            archive(TRAINEE)
            expect(page.locator('.learnHistory')).to_contain_text(TAG+'-复训通过')
            expect(page.locator('.devHistory')).to_contain_text(TAG+'-12')
            archive(CONTRACT)
            expect(page.locator('.learnHistory')).to_contain_text(TAG+'-续签原单')
            fit()
            boss = switch('boss')
            assert TAG not in json.dumps(boss, ensure_ascii=False)
            assert 'contracts' not in boss['development'] and 'courses' not in boss['development']
            assert boss['development']['regularCount']==regular['development']['regularCount']
            for m in ('training','relations'):
                module(m)
                expect(page.locator('#devPanel')).not_to_contain_text('许宁')
                expect(page.locator('#moduleDetail [data-learn]')).to_have_count(0)
                fit()
            switch('manager')
            page.fill('#subject', '季岚')
            team = receive('read', lambda:page.click('#subjectForm button'))
            desk()
            assert 'development' not in team and TAG not in json.dumps(team,ensure_ascii=False)
            assert any(p['employee']==staff[TRAINEE] for p in team['people'])
            assert not any(p['employee']==staff[CONTRACT] for p in team['people'])
            switch('employee')
            page.fill('#subject', TRAINEE)
            own = receive('read', lambda:page.click('#subjectForm button'))
            assert len(own['people'])==1 and own['people'][0]['employee']==staff[TRAINEE]
            assert 'development' not in own and TAG not in json.dumps(own,ensure_ascii=False)
            assert len([r for r in own['people'][0]['training'] if r['course'].startswith(COURSE)])==2
            expect(page.locator('.selfGrid')).to_contain_text(COURSE)
            fit()
            assert not errors, errors
            print('PASS 11 月快照、HR 档案、管理层汇总、主管隔离、员工自查与移动端宽度',flush=True)
        finally:
            browser.close()


def main():
    if not __debug__:
        raise RuntimeError('需要启用断言验证回滚')
    ALLOWED.update(ACTIONS)
    with ThreadPoolExecutor(max_workers=1) as pool:
        before = pool.submit(connect).result()
        baseline = pool.submit(original_data).result()
        try:
            with server.WorkbenchServer(('127.0.0.1',0),server.App) as http:
                host = '127.0.0.1:'+str(http.server_port)
                def local_call(method,payload):
                    if method!='flow' or payload.get('action') not in ACTIONS:
                        raise ValueError('只能访问隔离验收的培训与合同接口')
                    return pool.submit(dispatch,method,payload).result()
                with patch.object(server,'HOST',host),patch.object(server.frappe_client,'call',local_call):
                    thread=threading.Thread(target=http.serve_forever,daemon=True)
                    thread.start()
                    try:
                        verify('http://'+host)
                    finally:
                        http.shutdown()
                        thread.join()
        finally:
            after, persisted = pool.submit(restore).result()
            assert before==after and persisted==baseline, '回滚后记录不一致'
            print('PASS 回滚后复查，员工、考评、招聘与全部扩展记录内容均与基线相同',flush=True)


if __name__=='__main__':
    main()
