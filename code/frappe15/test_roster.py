"""离线应考名单验收。Excel 解析、实际名单处理和浏览器弹窗均使用内存数据。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_roster.py
"""
from copy import deepcopy
from io import BytesIO
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

CODE = Path(__file__).resolve().parents[1]
TMP = CODE.parent / 'work' / 'frappe15' / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
sys.path.insert(0, str(CODE))
import roster as sheets
from core import load_workbook, saved
from playwright.sync_api import expect, sync_playwright

NOV, DEC = '2026-11', '2026-12'


def people():
    return [dict(number=n, employee='DEMO-'+n, name=name, joined=joined, owner=owner,
                 assignments=[dict(month=DEC, owner='杨澄')] if n == '0012' else [])
            for n, name, owner, joined in [
                ('0012', '林悦', '周岑', '2025-01-01'), ('0021', '林悦', '杨澄', '2025-01-01'),
                ('0034', '何川', '杨澄', '2025-01-01'), ('0040', '赵晴', '韩一', '2025-01-01'),
                ('0088', '王天', '周岑', '2026-12-30')]]


class WorkbookTests(unittest.TestCase):
    def test_template(self):
        for month, owner in [(NOV, '周岑'), (DEC, '杨澄')]:
            data = sheets.parse(sheets.template(month))
            self.assertEqual(data['month'], month)
            self.assertEqual(data['rows'][0], dict(row=2, number='0012', name='林悦', owner=owner))
            self.assertEqual(data['rows'][1], dict(row=3, number='0021', name='林悦', owner='杨澄'))
            self.assertEqual(data, json.loads(json.dumps(data)))

    def test_invalid_workbooks(self):
        for cell, value in [('A1', '月份1'), ('A2', 202612), ('A2', '2026-13'), ('A2', '2026-1'),
                            ('A2', NOV), ('B2', 12), ('B2', ''), ('B2', '01'), ('B2', '0021'),
                            ('B2', 'a001'), ('C2', '=B2'), ('C2', ''), ('D2', ''), ('E2', '多余列'),
                            ('empty', None), ('other_sheet', None)]:
            with self.subTest(cell=cell, value=value):
                book = load_workbook(BytesIO(sheets.template()))
                if cell == 'empty':
                    book.active.delete_rows(2, 3)
                elif cell == 'other_sheet':
                    book.create_sheet('额外工作表')
                else:
                    book.active[cell] = value
                with self.assertRaises(ValueError):
                    sheets.parse(saved(book))
                book.close()
        for raw in (b'', b'bad', b'0'*(2*1024**2+1)):
            with self.assertRaises(ValueError):
                sheets.parse(raw)


class InMemory(unittest.TestCase):
    def setUp(self):
        self.staff, self.store = people(), {}
        mock = SimpleNamespace(session=SimpleNamespace(user='demo-hr'))
        with patch.dict(sys.modules, frappe=mock,
                        workbench_actions=SimpleNamespace(COMPANY='', TEMPLATE='', STAFF={}, WEIGHTS={})):
            from cy_hr import roster
        self.db = roster

        def put(kind, key, record):
            self.assertEqual(kind, 'roster')
            self.assertNotIn(key, self.store, '不得改写既有版本')
            self.store[key] = deepcopy(record)

        def entries(kind):
            self.assertEqual(kind, 'roster')
            return deepcopy(list(reversed(self.store.values())))

        replace = patch.multiple(roster, put=put, entries=entries, stamp=lambda: '2026-12-31', frappe=mock)
        replace.start()
        self.addCleanup(replace.stop)
        self.sheet = sheets.parse(sheets.template(NOV))

    def handle(self, sheet, expected=None):
        data = dict(sheet, _view=dict(role='hr', month=sheet['month']))
        if expected is not None:
            data['expectedVersion'] = expected
        action = 'roster_preview' if expected is None else 'roster_confirm'
        return self.db.handle(action, data, self.staff)

    def test_validation(self):
        for change in [dict(number='9999'), dict(name='错名'), dict(owner='韩一'), dict(row=0),
                       dict(number='0088', name='王天', owner='周岑'), dict(number='0021', owner='杨澄')]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                invalid = deepcopy(self.sheet)
                invalid['rows'][0].update(change)
                self.handle(invalid)
        for view in [dict(role='manager', month=NOV), dict(role='hr', month=DEC)]:
            with self.assertRaises(ValueError):
                self.db.handle('roster_preview', dict(self.sheet, _view=view), self.staff)
        with self.assertRaises(ValueError):
            self.handle(dict(self.sheet, rows=[]))
        self.handle(self.sheet)
        self.staff[0]['owner'] = '韩一'
        with self.assertRaises(ValueError):
            self.handle(self.sheet, 0)
        self.assertFalse(self.store)

    def test_versions_and_transfer(self):
        self.assertEqual(self.db.enrich(self.staff), {})
        self.assertTrue(all(p['eligibleMonths'] == {} for p in self.staff))
        preview = self.handle(self.sheet)
        self.assertEqual((preview['version'], preview['added'], preview['removed']), (0, 3, 0))
        self.assertEqual([r['number'] for r in preview['outside']], ['0040'])
        self.assertFalse(self.store)
        self.assertEqual(self.handle(self.sheet, 0)['version'], 1)
        first = deepcopy(self.store)
        reordered = dict(self.sheet, rows=list(reversed(self.sheet['rows'])))
        self.assertFalse(self.handle(reordered, 1)['changed'])
        self.assertEqual(first, self.store)
        smaller = dict(self.sheet, rows=self.sheet['rows'][1:])
        self.assertEqual(self.handle(smaller)['removed'], 1)
        self.assertEqual(self.handle(smaller, 1)['version'], 2)
        with self.assertRaises(ValueError):
            self.handle(self.sheet, 1)
        dec = sheets.parse(sheets.template(DEC))
        dec['rows'].append(dict(row=5, number='0088', name='王天', owner='周岑'))
        self.assertEqual(self.handle(dec, 0)['version'], 1)
        self.assertEqual(self.db.enrich(self.staff), {NOV: 2, DEC: 1})
        self.assertEqual(self.staff[0]['eligibleMonths'], {NOV: False, DEC: True})
        self.assertEqual(self.staff[1]['eligibleMonths'], {NOV: True, DEC: True})
        self.assertEqual(self.staff[3]['eligibleMonths'], {NOV: False, DEC: False})
        self.assertEqual(len(self.store), 3)
        for k, v in first.items():
            self.assertEqual(self.store[k], v)

    def test_history_and_reassignment(self):
        self.assertEqual(self.db.history(), {})
        self.handle(self.sheet, 0)
        self.staff[0]['assignments'].append(dict(month=NOV, owner='韩一'))
        with self.assertRaises(ValueError):
            self.handle(self.sheet)
        corrected = deepcopy(self.sheet)
        corrected['rows'][0]['owner'] = '韩一'
        self.handle(corrected, 1)
        december = sheets.parse(sheets.template(DEC))
        self.handle(december, 0)
        versions = self.db.history()
        self.assertEqual(versions[NOV], [
            dict(version=2, at='2026-12-31', rows=corrected['rows']),
            dict(version=1, at='2026-12-31', rows=self.sheet['rows'])])
        self.assertEqual(versions[DEC], [dict(version=1, at='2026-12-31', rows=december['rows'])])

    def test_browser(self):
        errors, calls, tickets = [], [], {}
        template = sheets.template(NOV)

        def state():
            return dict(rosterVersions=self.db.enrich(self.staff), people=self.staff,
                        rosterHistory=self.db.history())

        def handle(route):
            req = route.request
            path = req.url.removeprefix('http://roster.invalid/')
            try:
                if path == '':
                    return route.fulfill(content_type='text/html', body=(
                        '<meta charset="utf-8"><button id="open">名单</button>'
                        '<dialog id="dialog"><button id="close">关闭</button><div id="body"></div></dialog>'))
                calls.append(path)
                if path == 'refresh':
                    return route.fulfill(json=state())
                self.assertEqual(req.headers['x-view'], 'fake-hr')
                self.assertEqual(req.headers['x-hr-demo'], '1')
                if path == 'roster-template' and req.method == 'GET':
                    return route.fulfill(body=template, content_type='application/octet-stream')
                if path == 'roster-preview' and req.method == 'POST':
                    data = sheets.parse(req.post_data_buffer)
                    result = self.handle(data)
                    tickets['test'] = (data, result['version'])
                    return route.fulfill(json=dict(result, ticket='test'))
                if path == 'roster-confirm' and req.method == 'POST':
                    self.assertEqual(req.post_data_json, {'ticket': 'test'})
                    return route.fulfill(json=self.handle(*tickets.pop('test')))
                raise AssertionError('异常请求 '+path)
            except Exception as exc:
                errors.append(str(exc))
                return route.fulfill(status=400, json={'message': '拒绝意外操作'})

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, downloads_path=TMP,
                                         args=['--disable-background-networking'])
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844}, service_workers='block',
                                        reduced_motion='reduce', accept_downloads=True)
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.set_default_timeout(30000)
                page.route('**/*', handle)
                page.goto('http://roster.invalid/')
                for name in ('style', 'flow', 'roster'):
                    page.add_style_tag(path=CODE/(name+'.css'))
                page.evaluate('state=>window.seed=state', state())
                page.add_script_tag(content="""
                    const $=id=>document.getElementById(id), esc=String;
                    let roleView={role:'hr',month:'2026-11'}, flowState=seed, sending=false;
                    const ownerAt=(p,m)=>p.assignments.find(a=>a.month===m)?.owner||p.owner;
                    const btn=(id,label,cls)=>'<button id="'+id+'" class="'+(cls||'')+'">'+label+'</button>';
                    function dialog(t,h){$('body').innerHTML=h; $('dialog').showModal()}
                    $('close').onclick=()=>$('dialog').close();
                    const demoFetch=(path,opt)=>fetch(path,{...opt,headers:{...opt.headers,'X-View':'fake-hr'}});
                    async function openHR(dest){
                      if(dest!=='desk')throw Error('未刷新工作台');
                      flowState=await (await fetch('/refresh')).json();
                    }
                    function toast(message){$('open').textContent=message}
                """)
                page.add_script_tag(path=CODE/'roster.js')
                page.evaluate("()=>$('open').onclick=openRoster")
                page.evaluate("flowState.people.push({joined:'2026-10-01',exitMonth:'2026-11',number:'EX1'})")
                page.click('#open')
                expect(page.locator('#rosterCurrent')).to_contain_text('未导入')
                expect(page.locator('#rosterCurrent')).to_contain_text('当前按 4 名在职员工',timeout=1500)
                with page.expect_download() as download:
                    page.click('#rosterTemplate')
                self.assertEqual(download.value.path().read_bytes(), template)
                file = dict(name='应考名单.xlsx', mimeType='application/octet-stream', buffer=template)

                def upload():
                    with page.expect_file_chooser() as choose:
                        page.click('#rosterPick')
                    choose.value.set_files(file)
                    expect(page.locator('#rosterPreview')).to_contain_text('名单内 · 3 人')
                    expect(page.locator('#rosterPreview')).to_contain_text('名单外 · 1 人')
                    self.assertTrue(page.locator('#dialog').evaluate('e=>e.scrollWidth<=e.clientWidth'))

                upload()
                page.click('#rosterCancel')
                self.assertNotIn('roster-confirm', calls)
                self.assertFalse(self.store)
                page.click('#open')
                upload()
                page.click('#rosterConfirm')
                expect(page.locator('#open')).to_contain_text('第 1 版')
                page.set_viewport_size({'width': 1440, 'height': 960})
                page.click('#open')
                expect(page.locator('#rosterCurrent')).to_contain_text('当前生效 · 第 1 版')
                expect(page.locator('#rosterCurrent')).to_contain_text('名单外 · 1 人')
                upload()
                expect(page.locator('#rosterPreview')).to_contain_text('无需重复导入')
                expect(page.locator('#rosterConfirm')).to_have_count(0)
                page.click('#rosterCancel')
                self.assertEqual(calls.count('roster-confirm'), 1)
                self.assertEqual(len(self.store), 1)
                # 模拟当月主管变更，当前版本须展示原表，不得从档案反填。
                self.staff[0]['assignments'].append(dict(month=NOV, owner='韩一'))
                page.evaluate('s=>flowState=s', state())
                page.set_viewport_size({'width':390,'height':844})
                page.click('#open')
                expect(page.locator('#rosterCurrent p.rsConflict')).to_contain_text('1 人')
                current = page.locator('#rosterCurrent>.rsGroup').first
                current.locator('summary').click()
                changed = current.locator('li').filter(has_text='0012')
                for clue in ('第 2 行', '原表考核人 周岑', '当月生效 韩一，需核对'):
                    expect(changed).to_contain_text(clue)
                expect(current.locator('li').filter(has_text='0021')).not_to_contain_text('需核对')
                page.click('#close')
                updated = deepcopy(self.sheet)
                updated['rows'][0]['owner'] = '韩一'
                self.handle(updated, 1)
                page.evaluate('s=>flowState=s', state())
                page.click('#open')
                expect(page.locator('#rosterCurrent')).to_contain_text('当前生效 · 第 2 版')
                expect(page.locator('.rsConflict')).to_have_count(0)
                page.click('#rosterHistory>summary')
                page.click('#rosterHistory .rsGroup summary')
                old = page.locator('#rosterHistory')
                expect(old).to_contain_text('第 1 版 · 2026-12-31 确认')
                expect(old.locator('li').filter(has_text='0012')).to_contain_text('原表考核人 周岑')
                expect(old).not_to_contain_text('韩一')
                self.assertTrue(page.locator('#dialog').evaluate('e=>e.scrollWidth<=e.clientWidth'))
                page.click('#close')
                page.evaluate("roleView.role='manager'")
                page.click('#open')
                expect(page.locator('#dialog')).to_be_hidden()
                self.assertEqual(calls.count('roster-confirm'), 1)
                self.assertEqual(len(self.store), 2)
                self.assertFalse(errors, errors)
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
