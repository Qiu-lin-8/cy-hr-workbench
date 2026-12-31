"""营销原表只读核对验收。无网络、无真实数据、无站点写入。"""
from io import BytesIO
import json
import os
import re
from pathlib import Path
import unittest
from zipfile import ZipFile

import bonus_sheet as sheet
from core import LIMIT, load_workbook, saved
from openpyxl.comments import Comment

CODE = Path(__file__).resolve().parent
os.environ['TEMP'] = os.environ['TMP'] = str(CODE.parent / 'work' / 'frappe15' / 'tmp')
from playwright.sync_api import expect, sync_playwright


class Sheet(unittest.TestCase):
    def setUp(self):
        self.raw = sheet.example()
        self.book = load_workbook(BytesIO(self.raw))
        self.addCleanup(self.book.close)
        self.ws = self.book.active

    def run_check(self):
        return sheet.inspect(saved(self.book))

    def test_source_rows(self):
        snapshot = sheet.inspect(self.raw)
        self.assertEqual(snapshot, json.loads(json.dumps(snapshot)))
        self.assertEqual((snapshot['total'], snapshot['pending'], snapshot['differences'],
                          snapshot['above100'], snapshot['comments']), (4, 2, 1, 1, 1))
        row, normal, blank, no_wages = snapshot['rows']
        self.assertEqual(row['row'], 3)
        self.assertEqual(row['wages'][0]['score'], '130')
        self.assertEqual(row['wages'][0]['calculated'], '650.00')
        self.assertEqual(row['salary']['calculated'], '2910.00')
        self.assertEqual(row['salary']['delta'], '0.00')
        self.assertEqual(row['incentive']['delta'], '50.00')
        self.assertEqual(row['comments'][0]['cell'], 'T3')
        self.assertEqual(row['comments'][0]['label'], '新增激励')
        self.assertIn('返单补贴', row['comments'][0]['note'])
        self.assertFalse(normal['issues'])
        self.assertEqual(len(normal['wages']), 1)
        self.assertIsNone(blank['wages'][0]['calculated'])
        self.assertIsNone(blank['incentive']['delta'])
        self.assertIsNone(blank['incentive']['calculated'])
        self.assertEqual(no_wages['wages'], [])
        self.assertEqual(no_wages['salary']['delta'], '0.00')
        self.assertNotIn('employee', str(snapshot))

    def test_partial_and_rounded(self):
        self.ws['J4'] = 90
        self.ws['R4'] = 2350
        self.ws['T4'] = None
        self.ws['U4'] = -12.345
        self.ws['H6'] = None
        self.ws['AE6'] = None
        self.ws['B7'] = '合计'
        self.ws['AE7'] = 800
        snapshot = self.run_check()
        self.assertEqual(snapshot['skipped'], [7])
        row = snapshot['rows'][1]
        self.assertEqual(row['wages'][0]['delta'], '30.00')
        self.assertEqual(row['salary']['delta'], '50.00')
        self.assertTrue(row['incentive']['partial'])
        self.assertEqual(row['incentive']['calculated'], '37.66')
        self.assertEqual(row['incentive']['delta'], '12.34')
        self.assertIn('T4', str(row['issues']))
        self.assertEqual(snapshot['rows'][3]['salary']['calculated'], '1800.00')
        self.assertEqual(snapshot['rows'][3]['salary']['delta'], '0.00')
        self.assertTrue(snapshot['rows'][3]['salary']['partial'])
        self.assertIn('H6', str(snapshot['rows'][3]['issues']))
        self.assertIsNone(snapshot['rows'][3]['incentive']['delta'])
        self.assertIn('AE6', str(snapshot['rows'][3]['issues']))

    def test_partial_without_values(self):
        for col in 'EFGHIJKLMNOPQ':
            self.ws[f'{col}4'] = None
        self.ws['R4'] = 0
        salary = self.run_check()['rows'][1]['salary']
        self.assertTrue(salary['partial'])
        self.assertIsNone(salary['calculated'])
        self.assertIsNone(salary['delta'])

    def test_formula_cache_and_comments(self):
        self.ws['T2'].comment = Comment('备注'*100, '不应显示的作者')
        self.ws['AE4'] = '=SUM(S4:Y4)'
        self.ws['K4'] = '无'
        self.ws['S6'] = '#DIV/0!'
        self.ws['C4'] = '不应输出的其他字段'
        self.ws['Z4'] = '不应输出的其他字段'
        self.ws['A4'] = '不应输出的其他字段'
        raw = saved(self.book)
        snapshot = sheet.inspect(raw)
        self.assertNotIn('不应', str(snapshot))
        self.assertNotIn('=SUM', str(snapshot))
        self.assertLessEqual(len(snapshot['headerComments'][0]['note']), 80)
        self.assertIn('缺少缓存', str(snapshot['rows'][1]['issues']))
        self.assertIsNone(snapshot['rows'][1]['incentive']['delta'])
        self.assertIn('非普通数值', str(snapshot['rows'][3]['issues']))
        self.assertEqual(snapshot['rows'][1]['salary']['delta'], '300.00')
        self.assertTrue(snapshot['rows'][1]['salary']['partial'])
        output = BytesIO()
        with ZipFile(BytesIO(raw)) as source, ZipFile(output, 'w') as dest:
            for path in source.namelist():
                value = source.read(path)
                if path == 'xl/worksheets/sheet1.xml':
                    value = re.sub(br'SUM\(S4:Y4\)</f><v(?:\s*/>|></v>)', b'SUM(S4:Y4)</f><v>66</v>', value)
                dest.writestr(path, value)
        row = sheet.inspect(output.getvalue())['rows'][1]
        self.assertEqual(row['incentive']['delta'], '16.00')
        self.assertIn('仅显示缓存值', str(row['issues']))

    def test_rejected_sources(self):
        for invalid in [b'', b'not-xlsx', b'0'*(LIMIT+1)]:
            with self.assertRaises(ValueError):
                sheet.inspect(invalid)
        self.ws['B3'].hyperlink = 'https://example.org/blocked'
        with self.assertRaisesRegex(ValueError, '外链'):
            self.run_check()
        self.ws['B3'].hyperlink = None
        self.ws['A1'] = '无效列'
        with self.assertRaisesRegex(ValueError, '表头'):
            self.run_check()
        self.ws['A1'] = '序号'
        self.ws.delete_rows(3, 4)
        with self.assertRaisesRegex(ValueError, '没有可核实'):
            self.run_check()

    def test_browser(self):
        errors, calls = [], []
        self.ws['B3'] = '<img src=x onerror=alert(1)>'
        self.ws['H6'] = None
        self.ws['T3'].comment = Comment('原表批注 <img src=x> '+('备注'*80), '虚构')
        sample = saved(self.book)

        def route(request):
            req = request.request
            if req.url == 'http://bonus.invalid/':
                return request.fulfill(content_type='text/html', body=(
                    '<meta charset="utf-8"><main></main><dialog id="dialog"><button id="close">关闭</button>'
                    '<div id="body"></div></dialog>'))
            try:
                self.assertEqual(req.headers['x-view'], 'local-hr')
                self.assertEqual(req.headers['x-hr-demo'], '1')
                if req.url == 'http://bonus.invalid/bonus-template' and req.method == 'GET':
                    return request.fulfill(content_type='application/octet-stream', body=sample)
                if req.url == 'http://bonus.invalid/bonus-check' and req.method == 'POST':
                    self.assertEqual(req.post_data_buffer, sample)
                    calls.append('checked')
                    return request.fulfill(json=sheet.inspect(req.post_data_buffer))
                raise AssertionError('禁止访问其他接口')
            except Exception as err:
                errors.append(str(err))
                return request.abort()

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, downloads_path=Path(os.environ['TEMP']),
                                         args=['--disable-background-networking'])
            try:
                page = browser.new_page(viewport={'width':390,'height':850}, reduced_motion='reduce',
                                        service_workers='block', accept_downloads=True)
                page.route('**/*', route)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.goto('http://bonus.invalid/')
                for name in ('style','flow','bonus_sheet'):
                    page.add_style_tag(path=CODE/(name+'.css'))
                page.add_script_tag(content="""
                    const $=id=>document.getElementById(id), roleView={role:'hr'};
                    const esc=t=>String(t??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
                    const btn=(id,label,css='')=>'<button id="'+id+'" class="'+css+'">'+label+'</button>';
                    const demoFetch=(url,opt)=>fetch(url,{...opt,headers:{...opt.headers,'X-View':'local-hr'}});
                    function dialog(t,h){$('body').innerHTML=h;$('dialog').showModal()}
                    $('close').onclick=()=>$('dialog').close();
                """)
                page.add_script_tag(path=CODE/'bonus_sheet.js')
                page.evaluate("document.querySelector('main').innerHTML=bonusImportButton();bindBonusImport()")
                page.click('#bonusImport')
                with page.expect_download() as download:
                    page.click('#bonusTemplate')
                self.assertEqual(download.value.path().read_bytes(), sample)
                with page.expect_file_chooser() as choose:
                    page.click('#bonusPick')
                choose.value.set_files(dict(name='虚构.xlsx',mimeType='application/octet-stream',buffer=sample))
                expect(page.locator('.bsRow')).to_have_count(4)
                row = page.locator('[data-bonus-row="3"]')
                for text in ('原表批注','130','650.00','+50.00','AE3'):
                    expect(row).to_contain_text(text)
                expect(page.locator('#bonusPanel img')).to_have_count(0)
                page.click('#bonusFilter')
                expect(page.locator('.bsRow:visible')).to_have_count(3)
                expect(page.locator('[data-bonus-row="6"]')).to_contain_text('已列项与合计相符')
                page.click('#bonusDiff')
                expect(page.locator('.bsRow:visible')).to_have_count(1)
                expect(page.locator('[data-bonus-row="3"]')).to_be_visible()
                page.click('#bonusDiff')
                expect(page.locator('.bsRow:visible')).to_have_count(4)
                for width in (320,390,1440):
                    page.set_viewport_size({'width':width, 'height':850})
                    self.assertTrue(page.locator('#dialog').evaluate('e=>e.scrollWidth<=e.clientWidth'))
                page.click('#close')
                expect(page.locator('#bonusResults')).to_have_count(0)
                self.assertEqual(page.evaluate("roleView.role='boss';bonusImportButton()"), '')
                self.assertEqual(calls, ['checked'])
                self.assertFalse(errors, errors)
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
