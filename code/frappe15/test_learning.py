"""v1.4 学习与员工关系离线验收。使用测试库替身和独立无网络 Chrome。"""
import unittest

import test_development as base
from test_development import NOV, DEC, PLAN, FINISH, FEEDBACK, VISIT
from playwright.sync_api import expect, sync_playwright

COURSE = dict(action='dev_plan', month=NOV, day='2026-11-19', employee='E-A', kind='course',
              course='售后核实', mentor='测试带教', reference='DEMO-P1', due='2026-11-25')
COMPLETE = dict(action='dev_complete', month=DEC, day='2026-12-04', employee='E-A',
                note='练习记录', reference='DEMO-C1')
ASSESS = dict(action='dev_assess', month=DEC, day='2026-12-05', employee='E-A',
              ability='practice', feedback='需要再练习退单', reference='DEMO-A1')
CONTRACT = dict(action='dev_contract', month=NOV, day='2026-11-16', employee='E-A',
                until='2026-12-30', reference='DEMO-H1')
RENEW = dict(action='dev_renew', month=DEC, day='2026-12-03', employee='E-A', status='tracking',
             note='征询意向', reference='DEMO-R1', version=0)
FOLLOW = dict(action='dev_followup', month=DEC, day='2026-12-21', employee='E-A', version=0,
              status='continue', conclusion='需继续跟进', nextStep='复查凭据', reference='DEMO-F1')
REGULAR = dict(action='dev_regular', month=DEC, day='2026-12-25', employee='E-A', reference='DEMO-Z1')


class Learning(unittest.TestCase):
    setUp = base.Development.setUp
    project = base.Development.project
    state = base.Development.state
    act = base.Development.act
    reject = base.Development.reject

    def coach(self):
        coach = self.act(PLAN)['id']
        for data in [FINISH, FEEDBACK, VISIT]:
            self.act(dict(data, id=coach))
        return coach

    def test_courses(self):
        self.reject(dict(COURSE, due='2026-11-17'))
        self.reject(dict(COURSE, reference=''))
        row = self.act(COURSE)
        self.assertEqual(row, self.act(COURSE))
        self.reject(dict(COURSE, reference='覆盖'))
        self.assertEqual(self.project(NOV)['trainingPending'], 1)
        self.assertEqual(self.project(NOV)['courseCounts'], {'overdue':1})
        self.reject(dict(ASSESS, id=row['id']))
        self.reject(dict(COMPLETE, id=row['id'], employee='E-B', day='2026-12-21'))
        finished = self.act(dict(COMPLETE, id=row['id']))
        self.assertEqual(finished, self.act(dict(COMPLETE, id=row['id'])))
        self.reject(dict(COMPLETE, id=row['id'], note='更换'))
        self.assertEqual(self.project()['courseCounts'], {'completed':1})
        self.assertEqual(len(self.entries('training')), 1)
        self.reject(dict(ASSESS, id=row['id'], day='2026-12-01'))
        self.act(dict(ASSESS, id=row['id']))
        self.assertEqual(self.project()['courseCounts'], {'retry':1})
        self.assertEqual(self.project(NOV)['courseCounts'], {'overdue':1})
        self.assertNotIn('assessment', self.project(NOV)['courses'][0])
        again = dict(COURSE, kind='retrain', previous=row['id'], month=DEC, day='2026-12-06', due='2027-01-02')
        self.reject(dict(again, previous='missing'))
        self.reject(dict(again, employee='E-B', day='2026-12-22'))
        repeat = self.act(again)
        self.assertEqual(repeat['role'], '客服专员')
        self.assertEqual(self.project()['coursePending'], 1)
        self.reject(dict(again, day='2026-12-07'))
        self.act(dict(COMPLETE, id=repeat['id'], day='2026-12-10'))
        self.act(dict(ASSESS, id=repeat['id'], day='2026-12-10', ability='independent'))
        self.assertEqual(self.project()['coursePending'], 0)
        self.assertEqual(self.project()['courseCounts'], {'passed':1, 'reassigned':1})
        self.assertEqual(len(self.entries('training')), 2)
        self.assertNotIn('DEMO-', str(self.project(role='boss')))
        self.assertNotIn('courses', self.project(role='boss'))

    def test_new_year_course_and_contract_history(self):
        jan, feb = '2027-01','2027-02'
        plan = self.act(dict(COURSE, due='2027-01-27'))
        contract = self.act(dict(CONTRACT,until='2027-02-28'))
        self.assertEqual(self.project(DEC)['contractPending'],0)
        self.assertEqual(self.project(jan)['contractPending'],1)
        self.assertEqual(self.project(jan)['courseCounts'], {'overdue':1})
        self.reject(dict(COMPLETE, id=plan['id'], month=feb, day='2027-02-29'))
        self.act(dict(COMPLETE, id=plan['id'], month=feb, day='2027-02-28'))
        self.act(dict(ASSESS, id=plan['id'], month=feb, day='2027-02-28', ability='independent'))
        self.act(dict(RENEW,id=contract['id'],month=feb,day='2027-02-28',status='renewed',until='2028-02-29'))
        self.assertEqual(self.project(feb)['courseCounts'], {'passed':1})
        self.assertEqual(self.project(feb)['contractPending'],0)
        self.assertEqual(self.project(jan)['contractPending'],1)
        self.assertEqual(self.project(jan)['contracts'][0]['expires'],'2027-02-28')
        self.assertEqual(self.project(jan)['courseCounts'], {'overdue':1})
        self.assertEqual(self.entries('training')[0]['day'],'2027-02-28')

    def test_followup(self):
        self.reject(FOLLOW)
        self.reject(REGULAR)
        key = self.coach()
        self.assertEqual(self.project()['followPending'], 1)
        self.reject(dict(FOLLOW, id=key, day='2026-12-11'))
        first = self.act(dict(FOLLOW, id=key))
        self.assertEqual(first, self.act(dict(FOLLOW, id=key)))
        self.reject(dict(FOLLOW, id=key, status='closed'))
        self.act(dict(FOLLOW, id=key, status='closed', version=1, day='2026-12-22', reference='DEMO-F2'))
        self.reject(dict(FOLLOW, id=key, version=2, day='2026-12-23'))
        self.act(dict(REGULAR, id=key))
        self.reject(dict(REGULAR, id=key, reference='覆盖'))
        self.assertEqual(self.project()['followPending'], 0)
        self.assertEqual(self.project()['regularCount'], 1)
        self.assertEqual(self.project()['items'][0]['regular']['reference'], 'DEMO-Z1')
        self.assertEqual(len(self.project()['items'][0]['history']), 2)
        self.assertNotIn('DEMO-', str(self.project(NOV)))
        self.assertNotIn('DEMO-', str(self.project(role='boss')))

    def test_contract(self):
        self.reject(dict(CONTRACT, until='2026-11-01'))
        self.reject(dict(CONTRACT, until='2027-02-29'))
        row = self.act(CONTRACT)
        self.assertEqual(self.act(CONTRACT), row)
        self.reject(dict(CONTRACT, reference='冲突合同'))
        self.assertEqual(self.project(NOV)['contractCounts'], {'due':1})
        self.assertEqual(self.project()['contractCounts'], {'expired':1})
        self.assertEqual(self.project()['relationPending'], 1)
        key = row['id']
        self.reject(dict(RENEW, id='wrong'))
        self.reject(dict(RENEW, id=key, version=True))
        self.reject(dict(RENEW, id=key, employee='E-B', day='2026-12-25'))
        update = self.act(dict(RENEW, id=key))
        self.assertEqual(update, self.act(dict(RENEW, id=key)))
        self.reject(dict(RENEW, id=key, note='过时请求'))
        confirmed = dict(RENEW, id=key, version=1, day='2026-12-27', reference='DEMO-H2',
                         status='renewed', until='2027-12-31', note='原合同续签回执')
        self.reject(dict(confirmed, until='2026-12-27'))
        self.reject(dict(confirmed, reference=CONTRACT['reference']))
        self.act(confirmed)
        self.assertEqual(self.project()['contractPending'], 0)
        self.assertEqual(self.project()['contracts'][0]['expires'], '2027-12-31')
        self.assertEqual(self.project(NOV)['contracts'][0]['expires'], '2026-12-30')
        self.assertEqual(self.project(NOV)['contracts'][0]['history'], [])
        self.assertNotIn('contracts', self.project(role='boss'))
        self.assertNotIn('DEMO-', str(self.project(role='boss')))
        self.act(dict(RENEW, id=key, version=2, status='closed', day='2026-12-29'))
        self.reject(dict(RENEW, id=key, version=3, day='2026-12-31'))
        self.assertEqual(self.project()['contractCounts'], {'closed':1})

    def test_exited_and_denied(self):
        for role in ('manager', 'boss', 'employee'):
            self.reject(COURSE, role=role)
            self.reject(CONTRACT, role=role)
        self.people[0]['exitMonth'] = DEC
        row = self.act(CONTRACT)
        self.act(COURSE)
        self.act(PLAN)
        self.reject(dict(RENEW, id=row['id']))
        self.reject(dict(COURSE, month=DEC, day='2026-12-02'))
        self.assertEqual(self.project()['items'], [])
        self.assertEqual(self.project()['contracts'], [])
        self.assertEqual(self.project()['courses'], [])
        self.assertEqual(self.project()['relationPending'], 0)
        self.assertEqual(len(self.project(NOV)['contracts']), 1)

    def test_learning_ui(self):
        self.coach()
        errors = []

        def snapshot():
            return dict(self.state(), development=self.project())

        def save(data):
            self.act(data)
            return snapshot()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
            try:
                page = browser.new_page(viewport={'width':320,'height':825}, locale='zh-CN', reduced_motion='reduce')
                page.route('**/*', lambda r:(errors.append('禁止访问网络'), r.abort()))
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.expose_function('saveOffline', save)
                page.set_default_timeout(8000)
                page.set_content('<main id="live"></main><dialog id="dialog"><button id="close">关闭</button>'
                                 '<div id="body"></div></dialog><section id="archive"></section>')
                for name in ('style','flow','development'):
                    page.add_style_tag(path=base.CODE/(name+'.css'))
                page.evaluate('x=>window.seed=x', snapshot())
                page.add_script_tag(content=base.CALENDAR+"""
                    let flowState=seed,roleView={role:'hr',month:'2026-12'},deskModule='training';
                    const $=id=>document.getElementById(id),esc=String;
                    const positionAt=p=>p.role,departmentAt=p=>p.department;
                    const btn=(id,t,css='')=>'<button type="button" id="'+id+'" class="'+css+'">'+t+'</button>';
                    function dialog(t,h){$('body').innerHTML=h;$('dialog').showModal()}
                    function draw(){
                      $('live').innerHTML=developmentPanel(deskModule);bindDevelopment(deskModule);
                      $('archive').innerHTML=developmentHistory(flowState.people[0])
                    }
                    async function openHR(dest){if(dest==='desk')draw()}
                    async function saveModule(payload){flowState=await saveOffline(payload);$('dialog').close();draw()}
                """)
                page.add_script_tag(path=base.CODE/'development.js')
                page.evaluate('draw()')

                def submit(kind, **overrides):
                    if kind:
                        page.click('[data-learn="'+kind+'"]')
                    expect(page.locator('#flowForm')).to_be_visible()
                    page.click('#fillDemo')
                    for name, value in overrides.items():
                        el = page.locator(f'#flowForm [name="{name}"]')
                        if el.evaluate("e=>e.tagName==='SELECT'"):
                            el.select_option(value)
                        else:
                            el.fill(value)
                    self.assertTrue(page.locator('#dialog').evaluate('d=>d.scrollWidth<=d.clientWidth'))
                    page.click('#flowForm [type=submit]')
                    expect(page.locator('#dialog')).to_be_hidden()
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))

                page.click('[data-learn-archive=training]')
                expect(page.locator('#flowForm [name=employee]')).to_have_value('E-A')
                submit(None)
                submit('complete')
                submit('assess')
                expect(page.locator('#devWork')).to_contain_text('需复训')
                submit('retry')
                submit('complete')
                submit('assess', ability='independent', feedback='已完成独立复核')
                expect(page.locator('#archive')).to_contain_text('已完成独立复核')
                page.click('#learnPending')
                expect(page.locator('#devWork article:visible')).to_have_count(0)
                page.click('[data-learn-archive=relations]')
                submit(None, until='2027-01-20')
                submit('renew')
                submit('renew', status='renewed', until='2028-01-20', reference='新原单 2028')
                submit('followup')
                submit('regular')
                self.assertEqual(self.project()['relationPending'], 0)
                expect(page.locator('#archive')).to_contain_text('新原单 2028')
                page.set_viewport_size({'width':390,'height':825})
                expect(page.locator('#devWork')).to_contain_text('续签已登记')
                page.evaluate("roleView.role='boss';draw()")
                expect(page.locator('[data-learn]')).to_have_count(0)
                for hidden in ('许宁','程安','售后核实','已完成独立复核','新原单 2028'):
                    expect(page.locator('body')).not_to_contain_text(hidden)
                self.assertFalse(errors, errors)
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
