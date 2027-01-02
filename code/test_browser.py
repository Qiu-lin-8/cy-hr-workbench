"""Browser regression for the legacy worksheet. --read-only skips all batch changes."""
from core import ROOT, load_workbook, example
import os
import sys

TMP = ROOT / 'work' / 'frappe15' / 'tmp'
TMP.mkdir(parents=True, exist_ok=True)
os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get('HR_LAYOUT_TEST_URL','http://127.0.0.1:18974')+'/'
READ_ONLY = '--read-only' in sys.argv


def exercise_batch(page):
    page.click('#confirm')
    page.wait_for_selector('#detail .info.done')
    page.click('#rules')
    page.locator('#range').press('ArrowRight')
    page.click('#apply')
    page.wait_for_selector('#confirm')
    assert '91.81' in page.inner_text('#detail')
    page.click('#tabs [data-filter="flag"]')
    assert page.locator('tr[data-key]').count() == 3 and page.locator('#confirm').count() == 0
    page.click('#fix')
    page.set_input_files('#file', {'name':'corrected.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':example(True)})
    page.click('#replaceConfirm')
    page.wait_for_selector('#confirm')
    assert page.locator('tr[data-key]').count() == 6
    assert page.inner_text('.tile[data-filter="flag"] b') == '0'
    page.fill('#search', '林悦')
    assert page.locator('tr[data-key]').count() == 2
    page.click('tr[data-key="2"]')
    assert '88.00' in page.inner_text('#detail')
    page.click('#confirm')
    page.wait_for_selector('#detail .info.done')
    with page.expect_download() as capture:
        page.click('#save')
    file = TMP / 'export_test.xlsx'
    capture.value.save_as(file)
    wb = load_workbook(file)
    try:
        assert wb.active['F4'].value == '已复核' and wb.active['G4'].value == 88
        assert wb.active['F2'].value == '待复核'
    finally:
        wb.close()
    page.click('#load')
    page.click('#reset')
    page.wait_for_selector('tr[data-key="6"]')
    assert page.inner_text('.tile[data-filter="done"] b') == '0'


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True, args=['--disable-background-networking'])
    page = browser.new_page(viewport={'width': 1400, 'height': 960}, accept_downloads=True)
    page.set_default_timeout(15000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda msg: errors.append(msg.text) if msg.type == 'error' else None)

    def guard(route):
        req = route.request
        if req.url.startswith(BASE) and (req.method == 'GET' or req.url in (BASE + 'demo', BASE + 'view', BASE + 'planner')
                or (req.url == BASE + 'flow' and req.post_data_json == {'action': 'read'})
                or (not READ_ONLY and req.url[len(BASE):] in ('review', 'weight', 'export', 'import-preview', 'import'))):
            return route.continue_()
        errors.append('Forbidden test request: ' + req.url)
        return route.abort()

    page.route('**/*', guard)
    page.goto(BASE + '#home')
    expect(page).to_have_title('HR工作台 · 融合版')
    expect(page.locator('header .brand')).to_contain_text('HR工作台')
    page.wait_for_selector('#monthly #confirm')
    expect(page.locator('#home')).to_have_class('current')
    page.screenshot(path=TMP / 'desktop.png', full_page=True)
    assert page.locator('tr[data-key]').count() == 7
    assert '91.70' in page.inner_text('#detail')
    if READ_ONLY:
        page.fill('#search', '林悦')
        expect(page.locator('tr[data-key]')).to_have_count(2)
        page.click('tr[data-key="2"]')
        expect(page.locator('#detail')).to_contain_text('88.00')
        page.click('#tabs [data-filter="flag"]')
        expect(page.locator('tr[data-key]')).to_have_count(3)
        expect(page.locator('#confirm')).to_have_count(0)
    else:
        exercise_batch(page)
    page.click('#sources')
    assert '未接入' in page.inner_text('#body')
    page.click('#close')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.reload()
    page.wait_for_selector('#monthly #confirm')
    page.screenshot(path=TMP / 'mobile.png', full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
    page.click('tr[data-key="3"]')
    assert '缺少实际回款' in page.inner_text('#detail')
    assert not errors, errors
    print('PASS worksheet - desktop, exception filters, namesakes, source status, mobile',
          '(read only)' if READ_ONLY else '+ rule reset, upload, review, export')
    browser.close()
