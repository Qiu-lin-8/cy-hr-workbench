"""Isolated staffing tests. No Frappe connection, local HTTP server or business writes."""
import os
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

with patch.dict(sys.modules, frappe=ModuleType('frappe')):
    from cy_hr import staffing

CODE = Path(__file__).resolve().parents[1]
TMP = CODE.parent / 'work' / 'frappe15' / 'tmp'
HR = dict(role='hr', month='2026-12')
BOSS = dict(role='boss', month='2026-12')
PLAN = dict(action='staffing_save', month='2026-12', department='综合服务部', role='订单专员',
            capacity=2, reference='核编表 RP-08', requestRef='OA-126', requested=1, due='2026-12-08')
TRACK = dict(action='staffing_track', month=HR['month'], requestRef=PLAN['requestRef'])
ACCEPT = dict(TRACK, action='staffing_save', accept=True)


def candidate(index, stage='interviewed'):
    return dict(id='C'+str(index), name='测试人选'+str(index), role=PLAN['role'], stage=stage,
                requestRef='oa-126', resume='不可传给管理层', email='candidate@example.org')


class StaffingTest(unittest.TestCase):
    def setUp(self):
        self.db = {}
        self.state = dict(people=[dict(employee='A', joined='2026-11-01', role='旧岗位', department='旧部门',
                                  positions=[dict(month='2026-11', role=PLAN['role'], department=PLAN['department'])]),
                                  dict(employee='B', joined='2026-11-15', role=PLAN['role'], department=PLAN['department'],
                                  positions=[dict(month='2026-12', role='前台', department='行政')])],
                          candidates=[candidate(1), candidate(2), candidate(3, 'rejected')])

        def store(kind, key, row):
            self.assertEqual(kind, 'staffing')
            self.db[key] = deepcopy(row)

        patcher = patch.multiple(staffing, entries=lambda kind: deepcopy(list(self.db.values())), put=store,
                                 stamp=lambda: '2026-12-01 10:20:30')
        patcher.start()
        self.addCleanup(patcher.stop)

    def act(self, payload=PLAN, view=HR):
        return staffing.act(payload, self.state, view)

    def project(self, view=HR):
        return staffing.project(self.state, view)

    def arrive(self, index):
        c = self.state['candidates'][index]
        c.update(stage='hired', joined=PLAN['due'], employee='E'+c['id'])
        self.state['people'].append(dict(employee=c['employee'], name=c['name'], number='S0'+str(index+1),
            joined=c['joined'], candidate=c['id'], role=c['role'], department=PLAN['department']))

    def test_carry_selected_only(self):
        self.act()
        self.act(dict(PLAN,role='示例岗',capacity=3,requestRef='',requested=0,due=''))
        jan=dict(HR,month='2027-01')
        data=self.project(jan)
        rows=data['priorBudgets']
        self.assertEqual(len(rows),2)
        self.assertNotIn('priorBudgets',self.project(dict(jan,role='boss')))
        payload=dict(action='staffing_carry',month=jan['month'],reference='已核准一月',confirmed=True,rows=rows)
        for changed in (dict(confirmed=False),dict(rows=[rows[0]]*2),
                        dict(rows=[rows[0],dict(rows[1],capacity=55)]),dict(rows=[])):
            with self.assertRaises(ValueError):
                self.act(dict(payload,**changed),jan)
            self.assertFalse(self.project(jan)['plans'])
        with self.assertRaises(ValueError):
            self.act(payload,dict(jan,role='boss'))
        self.assertEqual(self.act(dict(payload,rows=rows[:1]),jan)['count'],1)
        with self.assertRaises(ValueError):
            self.act(payload,jan)
        result=self.project(jan)
        self.assertEqual(len(result['plans']),1)
        self.assertEqual(len(result['priorBudgets']),1)
        self.assertEqual(len(result['requests']),1)
        self.assertEqual(result['plans'][0]['reference'],'已核准一月')
        self.assertEqual(len(self.project()['plans']),2)
        self.assertEqual(len(self.db),3)

    def test_month_roles_and_uniqueness(self):
        self.assertIsNone(self.project()['gap'])
        self.assertEqual(self.project()['actual'], 2)
        for role in ('manager', 'employee'):
            self.assertEqual(self.project(dict(HR, role=role)), {})
            with self.assertRaises(ValueError):
                self.act(PLAN, dict(HR, role=role))
        for payload, view in [(PLAN, BOSS), (TRACK, HR), (ACCEPT, HR),
                              (dict(PLAN, requested=True), HR), (dict(PLAN, requested=2), HR),
                              (dict(PLAN, due='2026-12-32'), HR), (dict(PLAN, month='2026-11'), HR)]:
            with self.assertRaises(ValueError):
                self.act(payload, view)
        bare = self.act(dict(PLAN, requestRef='', due='', requested=0))
        self.assertEqual(self.act()['id'], bare['id'])
        self.assertEqual(self.act()['id'], staffing.for_request('ＯＡ-126')['id'])
        self.assertEqual(len(self.db), 1)
        self.assertEqual(self.project()['gap'], 1)
        self.assertEqual(self.project()['unplanned'][0]['role'], '前台')
        for change in (dict(role='新岗位'), dict(department='其他部门'), dict(capacity=4),
                       dict(requestRef='OA-889'), dict(requested=2)):
            with self.assertRaises(ValueError):
                self.act(dict(PLAN, **change))
        november = dict(HR, month='2026-11')
        self.assertIsNone(self.project(november)['gap'])
        with self.assertRaises(ValueError):
            self.act(dict(PLAN, month=november['month'], due='2026-11-20'), november)
        self.assertEqual(self.project(november)['unplanned'][0]['actual'], 2)

    def test_chain(self):
        self.act()
        self.act(TRACK, BOSS)
        self.act(TRACK, BOSS)
        self.assertEqual(self.project()['accepting'], 1)
        self.act(ACCEPT)
        self.assertEqual(self.project()['accepting'], 0)
        one, two = self.state['candidates'][:2]
        self.assertEqual(staffing.check_slot(one, self.state, 'offer')['role'], PLAN['role'])
        one['stage'] = 'offered'
        with self.assertRaises(ValueError):
            staffing.check_slot(two, self.state, 'offer')
        with self.assertRaises(ValueError):
            staffing.check_slot(one, self.state, 'onboard', '2026-11-10')
        before = self.project(BOSS)
        self.assertEqual((before['gap'], before['tracking'], before['plans'][0]['waiting']), (1, 1, 1))
        self.assertEqual(before['plans'][0]['active'], 1)
        self.assertNotIn('candidates', before['plans'][0])
        self.assertNotIn('不可传给管理层', str(before))
        self.assertEqual(len(self.project()['plans'][0]['candidates']), 2)
        staffing.check_slot(one, self.state, 'onboard', PLAN['due'])
        self.arrive(0)
        after = self.project(BOSS)
        self.assertEqual((after['gap'], after['tracking'], after['actual']), (0, 0, 3))
        self.assertTrue(after['plans'][0]['complete'])
        self.assertEqual(after['plans'][0]['receipts'][0]['number'], 'S01')
        with self.assertRaises(ValueError):
            staffing.check_slot(two, self.state, 'offer')
        self.assertEqual(self.project(dict(BOSS, month='2026-11'))['actual'], 2)

    def test_existing_candidates_and_transfer(self):
        c = self.state['candidates'][0]
        c['role'] = '销售代表（演示）'
        with self.assertRaises(ValueError):
            self.act()
        c['role'] = PLAN['role']
        c['department'] = '其他部门'
        with self.assertRaises(ValueError):
            self.act()
        c.pop('department')
        self.act()
        c['stage'] = 'offered'
        self.state['people'][1]['positions'] = []
        with self.assertRaises(ValueError):
            staffing.check_slot(c, self.state, 'onboard', PLAN['due'])
        plan = self.project()['plans'][0]
        self.assertEqual((plan['gap'], plan['arrived'], plan['complete']), (0, 0, False))
        self.assertIsNone(staffing.check_slot(dict(c, requestRef='unlinked'), self.state, 'offer'))

    def test_partial_receipts(self):
        self.act(dict(PLAN, capacity=4, requested=2))
        self.act(TRACK, BOSS)
        self.arrive(0)
        self.assertEqual(self.project()['tracking'], 1)
        self.arrive(1)
        result = self.project()
        self.assertEqual((result['tracking'], result['gap'], result['plans'][0]['arrived']), (0, 1, 2))
        with self.assertRaises(ValueError):
            staffing.check_slot(candidate(4), self.state, 'offer')

    def test_parallel_requests_and_partial_close(self):
        original = dict(PLAN, capacity=4, requested=2)
        first = self.act(original)
        second = self.act(dict(original, requestRef='OA-127', requested=1))
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(self.act(original)['id'], first['id'])
        state = self.project()
        self.assertEqual((len(state['plans']),len(state['requests']),state['gap']), (1,2,3))
        job = state['plans'][0]
        self.assertEqual((job['capacity'],job['actual'],job['reserved'],job['available']), (4,1,3,0))
        with self.assertRaises(ValueError):
            self.act(dict(original, requestRef='OA-128', requested=1))
        self.act(TRACK, BOSS)
        self.act(ACCEPT)
        one, two = self.state['candidates'][:2]
        one['stage'] = 'offered'
        close = dict(TRACK, action='staffing_close', seats=1, reason='岗位需求更正单 DEMO-13')
        with self.assertRaises(ValueError):
            self.act(dict(close,seats=2))
        with self.assertRaises(ValueError):
            self.act(close,BOSS)
        self.act(close)
        self.assertEqual(self.project()['tracking'], 1)
        with self.assertRaises(ValueError):
            staffing.check_slot(two, self.state, 'offer')
        self.act(dict(original, requestRef='OA-128', requested=1))
        staffing.check_slot(one, self.state, 'onboard', PLAN['due'])
        self.arrive(0)
        state = self.project(BOSS)
        self.assertEqual((state['tracking'], state['gap'], len(state['plans'])), (0,2,1))
        request = next(r for r in state['requests'] if r['requestRef']=='OA-126')
        self.assertTrue(request['settled'])
        self.assertFalse(request['complete'])
        self.assertEqual((request['arrived'], request['closedSeats']), (1,1))
        self.assertEqual(request['closedReason'], close['reason'])

    def test_carry_and_arrive(self):
        november = dict(HR, month='2026-11')
        origin = dict(PLAN, month=november['month'], capacity=3, due='2026-11-30')
        self.act(origin,november)
        self.act(dict(TRACK,month=november['month']),dict(november,role='boss'))
        candidate = self.state['candidates'][0]
        candidate.update(stage='offered',planMonth=november['month'])
        self.assertIsNone(self.project()['gap'])
        self.assertTrue(self.project()['requests'][0]['carried'])
        self.assertEqual(self.project()['tracking'], 1)
        with self.assertRaises(ValueError):
            staffing.check_slot(candidate,self.state,'onboard',PLAN['due'])
        self.act(ACCEPT)
        follow = dict(TRACK, action='staffing_follow', when='2026-12-03T13:30', owner='程安',note='核对报到时间')
        self.act(follow)
        self.act(follow)
        self.assertEqual(len(self.project()['requests'][0]['followups']), 1)
        with self.assertRaises(ValueError):
            self.act(dict(follow,when='2026-11-31T25:00'))
        self.act(dict(PLAN, requestRef='', requested=0, due=''))
        self.assertEqual(self.project()['plans'][0]['available'], 0)
        with self.assertRaises(ValueError):
            self.act(dict(PLAN,requestRef='OA-DUP'))
        plan = staffing.check_slot(candidate,self.state,'onboard',PLAN['due'],HR['month'])
        self.assertEqual(plan['month'],HR['month'])
        self.assertEqual(staffing.for_request(PLAN['requestRef'])['month'],november['month'])
        self.arrive(0)
        candidate['events'] = [dict(month=HR['month'],action='onboard',previous='offered')]
        dec = self.project()
        self.assertEqual((dec['gap'],dec['tracking'],dec['requests'][0]['arrived']), (0,0,1))
        nov = self.project(november)
        request = nov['requests'][0]
        self.assertEqual((nov['gap'],nov['tracking'],request['waiting'],request['arrived']), (1,1,1,0))
        self.assertFalse(request['acceptedAt'] or request['followups'] or request['receipts'])
        self.assertEqual(staffing.check_slot(candidate,self.state,'onboard',PLAN['due'])['month'],HR['month'])

    def test_closed_origin_is_historical_and_departure_frees_only_current_month(self):
        nov = dict(HR, month='2026-11')
        self.act(dict(PLAN,month='2026-11',capacity=3,due='2026-11-30'),nov)
        self.state['people'][0]['exitMonth'] = '2026-12'
        self.act(dict(TRACK,action='staffing_close',seats=1,reason='需求已撤回，编号 RP-07'))
        self.assertEqual((self.project()['actual'],self.project(nov)['actual']), (1,2))
        self.assertEqual(self.project()['requests'][0]['closedSeats'],1)
        self.assertFalse(self.project(nov)['requests'][0]['closedAt'])
        with self.assertRaises(ValueError):
            staffing.check_slot(self.state['candidates'][0],self.state,'offer',month=nov['month'])

    def test_year_end_request_and_monthly_pipeline(self):
        jan, feb = [dict(HR, month=m) for m in ('2027-01','2027-02')]
        self.act()
        self.act(TRACK, BOSS)
        self.act(dict(ACCEPT, month=jan['month']), jan)
        self.assertFalse(self.project()['requests'][0]['acceptedAt'])
        for period in (jan, feb):
            self.act(dict(PLAN, month=period['month'], requested=0, due='', requestRef=''), period)
            req = self.project(period)['requests'][0]
            self.assertTrue(req['carried'])
            self.assertEqual(req['month'], HR['month'])
            self.assertEqual(self.project(period)['plans'][0]['available'], 0)
        one, two = self.state['candidates'][:2]
        one.update(stage='offered', events=[dict(month=jan['month'], action='offer', previous='interviewed')])
        two.update(events=[dict(month=jan['month'], action='apply', previous='')])
        self.assertEqual(staffing.check_slot(one,self.state,'onboard','2027-02-28')['month'], feb['month'])
        with self.assertRaises(ValueError):
            staffing.check_slot(one,self.state,'onboard','2027-02-29')
        self.arrive(0)
        one['joined'] = self.state['people'][-1]['joined'] = '2027-02-28'
        one['events'].append(dict(month=feb['month'], action='onboard', previous='offered'))
        two['requestClosed'] = True
        self.assertEqual(staffing.recruitment(self.state, HR['month'])['interviewed'],1)
        now = staffing.recruitment(self.state, jan['month'])
        self.assertEqual((now['interviewed'], now['offered']), (1,1))
        self.assertEqual(sum(staffing.recruitment(self.state, feb['month']).values()),0)
        self.assertEqual(self.project(jan)['requests'][0]['waiting'],1)
        self.assertFalse(self.project(jan)['requests'][0]['receipts'])
        self.assertEqual(self.project(feb)['requests'][0]['receipts'][0]['joined'],'2027-02-28')
        self.assertEqual(self.project(feb)['gap'],0)

    def test_month_end_close_only_affects_that_month_onward(self):
        self.act()
        feb = dict(HR, month='2027-02')
        with self.assertRaises(ValueError):
            self.act(dict(PLAN,month=feb['month'],due='2027-02-29',requestRef='NEW'),feb)
        self.act(dict(TRACK, month=feb['month'], action='staffing_close', seats=1, reason='原单取消'),feb)
        self.assertEqual(staffing.recruitment(self.state,'2027-01')['interviewed'],2)
        self.assertEqual(staffing.recruitment(self.state,'2027-02')['interviewed'],0)
        self.assertNotIn('原单取消',str(self.project(dict(HR, month='2027-01'))))

    def test_panel(self):
        os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
        from playwright.sync_api import expect, sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
            page = browser.new_page(locale='zh-CN', reduced_motion='reduce')
            page.route('**/*', lambda route: route.abort())
            page.set_default_timeout(4000)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.set_content('<main class="wrap" id="live"></main><dialog id="dialog"><div id="body"></div></dialog>')
            for name in ('style', 'flow', 'desk', 'staffing'):
                page.add_style_tag(path=CODE/(name+'.css'))
            page.add_script_tag(content="""
              const $=id=>document.getElementById(id),esc=t=>String(t??'').replaceAll('&','&amp;')
                .replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
              const flowState={},roleView={month:'2026-12'};
              const monthEnd=m=>new Date(Date.UTC(+m.slice(0,4),+m.slice(5),0)).toISOString().slice(0,10);
              function dialog(title,html){$('body').innerHTML=html;$('dialog').showModal()}
              function draw([role,value]){
                roleView.role=role;flowState.staffing=value;$('live').innerHTML=staffingPanel();bindStaffing();
              }
              let target='';
              function startRecruitment(ref){target=ref}
              function openHR(id,key){target=key}
              async function saveModule(payload){
                const value=await localSave(payload,roleView.role);
                $('dialog').close();draw([roleView.role,value]);
              }
            """)
            page.add_script_tag(path=CODE/'staffing.js')

            def save(payload, role):
                view = dict(HR, role=role)
                self.act(payload, view)
                return self.project(view)

            page.expose_function('localSave', save)
            def draw(view):
                page.evaluate('draw', [view['role'], self.project(view)])
            def fits():
                for width in (320, 390, 880, 1440):
                    page.set_viewport_size(dict(width=width, height=850))
                    excess = page.evaluate("""()=>[...document.querySelectorAll(
                      'html,#staffingPanel,.spCard,.spOverview,.spRequest,.spTotals,dialog[open],#staffingForm'
                    )].filter(x=>x.clientWidth&&x.scrollWidth>x.clientWidth+1).map(x=>x.id||x.className)""")
                    self.assertFalse(excess, (width, excess))

            draw(HR)
            fits()
            page.click('[data-plan-action=add]')
            for key in ('department','role','capacity','reference'):
                page.fill(f'[name={key}]', str(PLAN[key]))
            fits()
            page.click('#spSave')
            page.click('[data-plan-action=link]')
            expect(page.locator('[name=requested]')).to_have_value('')
            for key in ('requestRef','requested','due'):
                page.fill(f'[name={key}]', str(PLAN[key]))
            page.click('#spSave')
            page.wait_for_selector('[data-plan-action=recruit]')
            page.click('[data-plan-action=recruit]')
            self.assertEqual(page.evaluate('target'), PLAN['requestRef'])
            page.locator('[data-applicant]').first.click()
            self.assertEqual(page.evaluate('target'), 'C1')
            draw(BOSS)
            expect(page.locator('[data-applicant]')).to_have_count(0)
            page.click('[data-plan-action=track]')
            page.click('#spSave')
            expect(page.locator('.spHistory')).to_contain_text('管理层交办')
            draw(HR)
            page.click('[data-plan-action=accept]')
            page.click('#spSave')
            expect(page.locator('.spHistory')).to_contain_text('HR 接收')
            fits()
            self.arrive(0)
            draw(BOSS)
            expect(page.locator('.spHistory')).to_contain_text('到岗回执')
            expect(page.locator('.spCard')).to_contain_text('已配齐')
            fits()
            draw(HR)
            page.click('[data-plan-action=add]')
            for key, value in dict(department='服务二部',role='操作员',capacity=2,reference='DEMO-001',
                                   requestRef='OA-888',requested=1,due='2026-12-10').items():
                page.fill(f'[name={key}]',str(value))
            page.click('#spSave')
            page.click('[data-plan-action=link]')
            expect(page.locator('[name=requestRef]')).to_have_value('')
            for key,value in dict(requestRef='OA-889',requested=1,due='2026-12-12').items():
                page.fill(f'[name={key}]',str(value))
            page.click('#spSave')
            card = page.locator('.spCard').filter(has_text='服务二部')
            expect(card.locator('.spRequest')).to_have_count(2)
            second = card.locator('[data-request="OA-889"]')
            second.locator('[data-plan-action=follow]').click()
            page.fill('[name=when]','2026-12-09T10:30')
            page.fill('[name=owner]','陈主管')
            page.fill('[name=note]','安排岗位面试')
            page.click('#spSave')
            expect(second).to_contain_text('安排岗位面试')
            second.locator('[data-plan-action=close]').click()
            page.fill('[name=reason]','收到缩编单 DEMO-889')
            page.click('#spSave')
            expect(second).to_contain_text('余量已关闭')
            expect(second.locator('[data-plan-action=recruit]')).to_have_count(0)
            expect(card.locator('[data-request="OA-888"] [data-plan-action=recruit]')).to_have_count(1)
            fits()
            draw(BOSS)
            expect(second).to_contain_text('收到缩编单 DEMO-889')
            expect(second).to_contain_text('安排岗位面试')
            fits()
            page.evaluate("roleView.month='2027-02'")
            draw(dict(HR,month='2027-02'))
            page.click('[data-plan-action=add]')
            expect(page.locator('[name=due]')).to_have_attribute('max','2027-02-28')
            page.click('#spCancel')
            page.locator('[data-plan-action=follow]').first.click()
            expect(page.locator('[name=when]')).to_have_attribute('max','2027-02-28T23:59')
            self.assertFalse(errors, errors)
            browser.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
