"""岗位变更与成长时间线离线验收。仅使用内存中的两个同名人，不连接站点。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_growth.py
"""
from copy import deepcopy
from importlib.util import spec_from_file_location, module_from_spec
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CODE = Path(__file__).resolve().parents[1]
TEMP = CODE.parent / 'work' / 'frappe15' / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(TEMP)
from playwright.sync_api import sync_playwright, expect

PERSON = dict(employee='DEMO-EMP-A', number='0012', code='S-103', name='林悦', joined='2026-11-08',
              role='销售代表', department='', owner='周岑', candidate='C-A', legacy=False)
OTHER = dict(PERSON, employee='DEMO-EMP-B', number='0021', code='S-201', candidate='C-B')
ACTION = dict(action='position', employee=PERSON['employee'], month='2026-12', department='销售二部',
              role='大客户销售', reference='演示岗位核验单 012')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def isolated_career(store):
    """执行实际 career.py，仅替换 Frappe 登录、文档锁和数据库读写。"""
    def lock(kind, employee, perm):
        assert kind == 'Employee' and perm == 'write'
        p = next(x for x in (PERSON, OTHER) if x['employee'] == employee)
        return SimpleNamespace(status='Active', employee_number=p['number'], date_of_joining=p['joined'])

    def text(data, key, _, size):
        value = data.get(key, '').strip()
        require(value and len(value) <= size, key)
        return value

    mocks = {
        'frappe': SimpleNamespace(session=SimpleNamespace(user='test-hr')),
        'memory_hr.calendar_scope': SimpleNamespace(MONTHS=('2026-11','2026-12','2027-01','2027-02')),
        'memory_hr.hire': SimpleNamespace(lock=lock),
        'memory_hr.records': SimpleNamespace(
            require=require, text=text, stamp=lambda: '2026-12-31 12:00:00',
            entries=lambda kind: [deepcopy(row) for (category, _), row in store.items() if category == kind],
            fetch=lambda kind, key: deepcopy(store.get((kind, key))),
            put=lambda kind, key, row: store.__setitem__((kind, key), deepcopy(row))),
    }
    spec = spec_from_file_location('memory_hr.career', CODE / 'frappe15' / 'cy_hr' / 'career.py')
    module = module_from_spec(spec)
    with patch.dict(sys.modules, mocks):
        spec.loader.exec_module(module)
    return module


class Positions(unittest.TestCase):
    def setUp(self):
        self.storage = {}
        self.career = isolated_career(self.storage)

    def test_effective_and_idempotent(self):
        later = self.career.change(ACTION, PERSON)
        self.assertEqual(later['effective'], '2026-12-01')
        self.assertEqual(self.career.change(ACTION, PERSON), later)
        earlier = self.career.change(dict(ACTION, month='2026-11', department='商超部'), PERSON)
        self.assertEqual(earlier['effective'], PERSON['joined'])
        people = self.career.enrich([dict(PERSON), dict(OTHER)])
        self.assertEqual(people[0]['positions'], [earlier, later])
        self.assertEqual(people[1]['positions'], [])
        self.assertEqual(people[0]['department'], '')
        self.assertEqual(people[0]['role'], PERSON['role'])
        self.assertEqual(people[0]['owner'], PERSON['owner'])
        with self.assertRaises(ValueError):
            self.career.change(dict(ACTION, department='无依据的覆盖'), PERSON)
        self.assertEqual(self.career.enrich(people)[0]['positions'], [earlier, later])
        self.assertEqual(len(self.storage), 2)

    def test_block_invalid(self):
        for change in [dict(role=''), dict(department=' '), dict(reference=''), dict(month='2026-10'),
                       dict(month='2027-03'), dict(employee=OTHER['employee'])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.career.change(dict(ACTION, **change), PERSON)
        with self.assertRaises(ValueError):
            self.career.change(ACTION, None)
        self.assertFalse(self.storage)


class ProfileUI(unittest.TestCase):
    def test_local_html(self):
        # 所有测试数据来自内存，真实网络出口一律拦截。
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
            page = browser.new_page(viewport={'width':390, 'height':844}, locale='zh-CN',
                                    service_workers='block', reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', lambda route: (errors.append('unexpected HTTP'), route.abort()))
            page.set_default_timeout(4000)
            page.set_content('<main id="live"><section id="archive"></section></main>'
                             '<dialog id="dialog"><button id="close">关闭</button><div id="body"></div></dialog>')
            for css in ('style', 'flow', 'archive', 'growth'):
                page.add_style_tag(path=CODE / (css + '.css'))
            p = dict(PERSON, training=[dict(day='2026-12-02',course='演示课程',note='内部培训记录')],
                     assignments=[dict(month='2026-12', effective='2026-12-01', owner='杨澄',
                                       history=[dict(previous='周岑',owner='杨澄',at='2026-12-01',reason='内部调动原因')])],
                     periods=[dict(period='2026-H1',score='89.25',reviewer='周岑',reference='演示编号',rule='v1',row=2)],
                     positions=[])
            page.evaluate('x=>window.seed=x', [p,OTHER])
            page.add_script_tag(content=r"""
              const $=id=>document.getElementById(id), esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('"','&quot;');
              const btn=(id,label)=>'<button id="'+id+'">'+label+'</button>',pair=(label,s)=>label+' '+esc(s);
              const textBox=(title,value)=>esc(title)+esc(value), kv=rows=>rows.map(([k,v])=>pair(k,v)).join(' ');
              let sending=false, roleView={role:'hr'}, flowState={people:seed,reviews:[],candidates:[
                {id:'C-A', source:'内部推荐', requestRef:'REQ-A', employee:'DEMO-EMP-A', interview:'内部面试意见',
                 events:[{action:'apply', at:'2026-11-01'}, {action:'interview', at:'2026-11-03'}]},
                {id:'C-B', source:'其他来源', requestRef:'REQ-B', employee:'DEMO-EMP-B'}]};
              function reviewAt(p,m){
                if (p.legacy && m==='2026-11') return p.legacyReview;
                return p.employee==='DEMO-EMP-A'&&m==='2026-11'?{stage:'reviewed',score:'91.70',note:'内部考评意见'}:null;
              }
              function dialog(t,h){$('body').innerHTML=h; $('dialog').showModal()}
              function bind(){} function toast(){}
              async function openHR(...args){window.jump=args}
              async function changeMonth(...args){window.jump=args}
              async function flowApi(data){
                window.sent=data;
                const row=flowState.people.find(p=>p.employee===data.employee);
                row.positions.push({...data,effective:data.month+'-01'});
                return flowState;
              }
            """)
            for script in ('analytics', 'archive', 'growth'):
                page.add_script_tag(path=CODE / (script + '.js'))
            page.evaluate("""() => {
              window.showPerson=(role, i=0, month='2026-12')=>{
                roleView.role=role;
                const p=flowState.people[i];
                $('archive').innerHTML=growthPanel(p,month)+archivePanels(p,true)
              };
              showPerson('hr')
            }""")
            self.assertEqual(page.evaluate("departmentAt(seed[0],'2026-11')"), '')
            self.assertEqual(page.evaluate("positionAt(seed[0],'2026-10')"), '')
            page.locator('.career summary').press('Enter')
            expect(page.locator('.career')).to_contain_text('REQ-A')
            self.assertNotIn('REQ-B',page.inner_text('.career'))
            self.assertNotIn('内部面试意见',page.inner_text('.career'))
            page.locator('[data-career-action=hire]').first.click()
            self.assertEqual(page.evaluate('window.jump'), ['hiring','C-A',True])
            page.locator('[data-career-action=review][data-ref="2026-11"]').click()
            self.assertEqual(page.evaluate('window.jump'), ['2026-11','reviews','DEMO-EMP-A'])
            page.click('[data-career-action=change]')
            page.fill('#flowForm [name=department]', ACTION['department'])
            page.fill('#flowForm [name=role]', ACTION['role'])
            page.fill('#flowForm [name=reference]', ACTION['reference'])
            page.click('#flowForm [type=submit]')
            expect(page.locator('#dialog')).to_be_hidden()
            self.assertEqual(page.evaluate('window.sent'), ACTION)
            self.assertEqual(page.evaluate("departmentAt(seed[0],'2026-11')"), '')
            self.assertEqual(page.evaluate("positionAt(seed[0],'2026-11')"), '销售代表')
            self.assertEqual(page.evaluate("departmentAt(seed[0],'2026-12')"), '销售二部')
            self.assertEqual(page.evaluate("positionAt(seed[0],'2026-12')"), '大客户销售')
            self.assertEqual(page.evaluate("departmentAt(seed[1],'2026-12')"), '')
            self.assertEqual(page.evaluate('window.jump'), ['2026-12','employees','DEMO-EMP-A'])
            for role in ('employee','manager','boss'):
                page.evaluate('r=>showPerson(r)',role)
                page.click('.career summary')
                self.assertEqual(page.locator('#addTraining,#importPeriod,#assignOwner,[data-career-action=change]').count(),0)
                self.assertEqual(page.locator('[data-career-action=hire]').count(),0)
                self.assertNotIn('内部', page.text_content('#archive'))
                self.assertNotIn(ACTION['reference'], page.text_content('#archive'))
                if role == 'employee':
                    self.assertNotIn('89.25',page.text_content('#archive'))
                    self.assertNotIn('91.70',page.text_content('#archive'))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth'))
            page.evaluate("showPerson('hr',1)")
            page.click('.career summary')
            expect(page.locator('.career')).to_contain_text('暂无记录')
            # 同名员工调岗后，接任考核人不可见其调岗前的月考。
            nov = page.locator('[data-career-action=review][data-ref="2026-11"]')
            page.evaluate("""() => {
              Object.assign(seed[1], {legacy:true, visibleMonths:['2026-11'],
                legacyScores:[{final_score:'90.00'}], legacyReview:{stage:'reviewed',source:'模拟核实依据'}});
              showPerson('manager', 1, '2026-11')
            }""")
            expect(nov).to_have_count(1)
            expect(nov).to_contain_text('已复核')
            page.evaluate("seed[1].legacyReview.stage='published'; showPerson('manager', 1, '2026-11')")
            expect(nov).to_contain_text('已发布')
            page.evaluate("seed[1].visibleMonths=['2026-12']; showPerson('manager', 1)")
            expect(nov).to_have_count(0)
            page.evaluate("""() => {
              Object.assign(seed[1], {visibleMonths:['2027-01','2027-02'],
                positions:[{month:'2027-01', carried:true, department:'接手部门', role:'原岗位'}]});
              showPerson('manager', 1, '2027-02')
            }""")
            expect(page.locator('.career')).to_contain_text('接手部门')
            expect(page.locator('[data-career-action=position]')).to_have_count(0)
            page.evaluate("showPerson('hr',0,'2027-01')")
            expect(page.locator('[data-career-action=review][data-ref="2027-01"]')).to_have_count(1)
            expect(page.locator('[data-career-action=review][data-ref="2027-02"]')).to_have_count(0)
            self.assertFalse(errors,errors)
            browser.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
