"""离线岗位带教与回访验收。真实模块与 Chrome 页面，数据库及原生会话均使用内存替身。"""
from copy import deepcopy
from itertools import count
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CODE = Path(__file__).resolve().parents[1]
TMP = CODE.parent / 'work' / 'frappe15' / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
from playwright.sync_api import expect, sync_playwright

NOV, DEC = '2026-11', '2026-12'
CALENDAR = """
    const analyticsMonths=['2026-11','2026-12','2027-01','2027-02'];
    const monthEnd=m=>new Date(Date.UTC(+m.slice(0,4),+m.slice(5),0)).toISOString().slice(0,10);
"""
PERSON = dict(employee='E-A', number='S03', name='许宁', joined='2026-11-15', role='订单专员',
              department='综合服务部', training=[], positions=[dict(month=DEC, department='客服部', role='客服专员')])
SECOND = dict(PERSON, employee='E-B', number='S04', joined='2026-12-20', training=[], positions=[])
PLAN = dict(action='coach_plan', employee='E-A', month=NOV, day='2026-11-18', mentor='程安',
            course='订单录入', reference='内部资料第三节')
FINISH = dict(action='coach_finish', step='finish', employee='E-A', month=NOV,
              day='2026-11-20', note='内部完成记录')
FEEDBACK = dict(action='coach_finish', step='feedback', employee='E-A', month=DEC,
                day='2026-12-08', ability='practice', feedback='内部退单反馈')
VISIT = dict(action='probation_visit', employee='E-A', month=DEC,
             day='2026-12-12', conclusion='内部试用回访结论', nextStep='内部复查事项')


class Development(unittest.TestCase):
    def setUp(self):
        self.db, self.people = {}, deepcopy([PERSON, SECOND])
        serial = count()
        fake = SimpleNamespace(session=SimpleNamespace(user='staff-demo'),
                               generate_hash=lambda length: str(next(serial)))
        with patch.dict(sys.modules, frappe=fake,
                        workbench_actions=SimpleNamespace(STAFF={}, COMPANY='', TEMPLATE='', WEIGHTS={})):
            from cy_hr import development, archive
        self.dev = development
        def put(kind, key, value):
            self.db[kind, key] = deepcopy(value)
        def entries(kind):
            return [deepcopy(row) for (k, _), row in self.db.items() if kind == k]
        self.entries = entries
        for module in (development, archive):
            change = patch.multiple(module, put=put, entries=entries, frappe=fake, stamp=lambda: '2026-12-31')
            change.start()
            self.addCleanup(change.stop)
        read = patch.object(development, 'fetch', lambda k, key: deepcopy(self.db.get((k, key))))
        read.start()
        self.addCleanup(read.stop)

    def state(self):
        people = deepcopy(self.people)
        for p in people:
            p['training'] += [t for t in self.entries('training') if t['employee'] == p['employee']]
        return dict(people=people)

    def act(self, data, role='hr', month=None):
        return self.dev.act(data, self.state(), dict(role=role, month=month or data['month']))

    def project(self, month=DEC, role='hr'):
        return self.dev.project(self.state(), dict(month=month, role=role))

    def reject(self, data, **opts):
        previous = deepcopy(self.db)
        with self.assertRaises(ValueError):
            self.act(data, **opts)
        self.assertEqual(self.db, previous)

    def test_cross_month(self):
        self.assertEqual(self.project(NOV)['trainingPending'], 1)
        self.assertEqual(self.project(DEC)['trainingPending'], 2)
        item = self.act(PLAN)
        self.assertEqual(item['role'], '订单专员')
        self.assertFalse(self.entries('training'))
        for data, stage in [(PLAN, 'planned'), (FINISH, 'finished'), (FEEDBACK, 'feedback'), (VISIT, 'visited')]:
            payload = dict(data, id=item['id'])
            row = self.act(payload)
            self.assertEqual(row['stage'], stage)
            self.assertEqual(self.act(payload), row)
            self.assertEqual(self.project()['visitPending'], int(stage == 'feedback'))
            self.assertEqual(self.project()['trainingPending'], 2 if stage in ('planned','finished') else 1)
        self.assertEqual(len(self.entries('training')), 1)
        self.assertEqual(self.state()['people'][1]['training'], [])
        self.assertEqual(self.project()['items'][0]['assessment']['feedback'], FEEDBACK['feedback'])
        self.assertEqual(self.project()['items'][0]['visit']['nextStep'], VISIT['nextStep'])
        older = self.project(NOV)['items'][0]
        self.assertEqual(older['stage'], 'finished')
        self.assertFalse('assessment' in older or 'visit' in older)
        manager = self.project(role='boss')
        self.assertNotIn('内部', str(manager))
        self.assertEqual(manager['items'][0], dict(employee='E-A', stage='visited'))
        for role in ('employee', 'manager'):
            self.assertEqual(self.project(role=role), {})

    def test_validation_and_existing_archive(self):
        for role in ('employee', 'manager', 'boss'):
            self.reject(PLAN, role=role)
        self.reject(PLAN, month=DEC)
        for invalid in [dict(day='2026-11-31'), dict(day='2026-11-14'), dict(month='2026-10'),
                        dict(employee='E-B'), dict(employee='missing'), dict(course=''),
                        dict(mentor=''), dict(reference='<demo>')]:
            self.reject(dict(PLAN, **invalid))
        self.reject(FINISH)
        case = self.act(PLAN)['id']
        self.reject(dict(PLAN, course='替换课程'))
        self.reject(dict(VISIT, id=case))
        self.reject(dict(FEEDBACK, id=case))
        self.reject(dict(FINISH, id='wrong'))
        self.reject(dict(FINISH, id=case, day='2026-11-17'))
        self.people[0]['training'] = [dict(course=PLAN['course'], day=FINISH['day'], note=FINISH['note'], at='旧记录')]
        self.reject(dict(FINISH, id=case, note='改写内容'))
        self.assertEqual(self.act(dict(FINISH, id=case))['completion']['archiveAt'], '旧记录')
        self.assertFalse(self.entries('training'))
        self.reject(dict(FEEDBACK, id=case, ability='other'))
        self.act(dict(FEEDBACK, id=case))
        self.reject(dict(FEEDBACK, id=case, ability='independent'))
        self.reject(dict(VISIT, id=case, day='2026-12-01'))
        self.reject(dict(VISIT, id=case, nextStep=''))
        self.act(dict(VISIT, id=case))
        self.reject(dict(VISIT, id=case, conclusion='替换结论'))

    def test_browser(self):
        calls, errors = [], []
        def snapshot():
            return dict(self.state(), development=self.project())
        def save(data):
            self.act(data)
            calls.append(data['action'])
            return snapshot()

        with sync_playwright() as pw:
            b = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
            try:
                page = b.new_page(viewport={'width':390, 'height':844}, locale='zh-CN', reduced_motion='reduce')
                page.route('**/*', lambda r: (errors.append('禁止网络访问'), r.abort()))
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.expose_function('saveOffline', save)
                page.set_default_timeout(12000)
                page.set_content('<main id="live"></main><dialog id="dialog"><button id="close">关闭</button>'
                                 '<div id="body"></div></dialog><section id="archive"></section>')
                for name in ('style', 'flow', 'development'):
                    page.add_style_tag(path=CODE/(name+'.css'))
                page.evaluate('x=>window.seed=x', snapshot())
                page.add_script_tag(content=CALENDAR+"""
                  let flowState=seed, roleView={role:'hr',month:'2026-12'}, mode='training';
                  const $=id=>document.getElementById(id),esc=String;
                  function positionAt(p,m){return p.positions[0]?.role||p.role}
                  function departmentAt(p,m){return p.positions[0]?.department||p.department}
                  const btn=(id,t,cls='')=>'<button type="button" id="'+id+'" class="'+cls+'">'+t+'</button>';
                  function dialog(t,h){$('body').innerHTML=h;$('dialog').showModal()}
                  function draw(){ $('live').innerHTML=developmentPanel(mode); bindDevelopment(mode) }
                  async function saveModule(payload){
                    flowState=await saveOffline(payload);$('dialog').close();draw();
                    $('archive').innerHTML=developmentHistory(flowState.people[0])
                  }
                """)
                page.add_script_tag(path=CODE/'development.js')
                page.evaluate('draw()')
                expect(page.locator('[data-dev-number="S04"]')).to_have_count(1)
                for step in ('plan','finish','feedback','visit'):
                    if step == 'visit':
                        page.evaluate("mode='relations';draw()")
                    page.click(f'[data-dev-number="S03"] [data-dev-action="{step}"]')
                    if step == 'visit':
                        for note in ('订单操作手册','退单流程仍需协助','需继续练习'):
                            expect(page.locator('#flowForm')).to_contain_text(note)
                    page.click('#fillDemo')
                    self.assertTrue(page.locator('#dialog').evaluate('d=>d.scrollWidth<=d.clientWidth'))
                    page.click('#flowForm [type=submit]')
                    expect(page.locator('#dialog')).to_be_hidden()
                expect(page.locator('#archive')).to_contain_text('程安在下周五')
                page.click('[data-dev-filter=done]')
                expect(page.locator('[data-dev-number="S03"]')).to_be_visible()
                page.set_viewport_size({'width':320,'height':800})
                page.click('#devPanel summary')
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
                page.evaluate("roleView.role='boss';draw()")
                expect(page.locator('[data-dev-action=visit]')).to_have_count(0)
                expect(page.locator('#devPanel')).not_to_contain_text('程安在下周五')
                self.assertEqual(page.evaluate('developmentHistory(flowState.people[0])'), '')
                self.assertEqual(calls, ['coach_plan','coach_finish','coach_finish','probation_visit'])
                self.assertFalse(errors, errors)
            finally:
                b.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
