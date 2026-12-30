"""只读 Chrome 回归。只允许读档、初始化自己的样例、预览官方模板和取消自己的预览。"""
import os
from services import P

TMP = P / 'tmp'
os.environ['TMP'] = os.environ['TEMP'] = str(TMP)
from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:18965/'
SCORES = {'0012': ('89.25', '93.00', '92.10'), '0021': ('91.00', '87.50', '90.00')}
PERIODS = ('2026-H1', '2026-H2', '2026')


def snap(page, name):
    page.evaluate('document.activeElement.blur()')
    page.evaluate('document.fonts.ready')
    page.evaluate('Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))')
    page.screenshot(path=TMP / ('tools-' + str(page.viewport_size['width']) + '-' + name + '.png'),
                    full_page=not page.locator('#dialog').is_visible(), animations='disabled')
    excess = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    assert excess <= 0, (name, '页面横向溢出', excess)
    for selector in ('#dialog', '#periodPreview', '#efficiency', '#evBatch', '#archive', '.annualGrid'):
        el = page.locator(selector).first
        if el.is_visible():
            bad = el.evaluate('el=>el.scrollWidth - el.clientWidth')
            assert bad <= 1, (name, selector, '内容横向溢出', bad)


def archive(page, access):
    page.click('#boardPeriod')
    with page.expect_download() as download:
        page.locator('#dialog a[href="/periods.xlsx"]').click()
    path = download.value.path()
    assert path and download.value.suggested_filename.endswith('.xlsx')
    access['template'] = path.read_bytes()
    assert access['template'].startswith(b'PK')
    with page.expect_file_chooser() as chooser:
        page.click('#periodPick')
    with page.expect_response(BASE + 'period-preview') as preview:
        chooser.value.set_files({'name': '虚构样表.xlsx',
                                'mimeType': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                'buffer': access['template']})
    assert preview.value.status == 200, ('模板预览失败', preview.value.status)
    batch = preview.value.json()
    access['batch'] = batch['batch']
    assert access['batch'] and (batch['added'], batch['skipped']) == (0, 6)
    expect(page.locator('#periodPreview h3')).to_have_text('新增 0 条 · 跳过 6 条')
    expect(page.locator('#periodPreview .history')).to_have_count(6)
    values = {(row['number'], row['period']): row['score'] for row in batch['rows']}
    assert values == {(num, month): score for num, scores in SCORES.items()
                      for month, score in zip(PERIODS, scores)}
    assert all(row['name'] == '林悦' for row in batch['rows'])
    for num, scores in SCORES.items():
        for month, score in zip(PERIODS, scores):
            line = page.locator('#periodPreview .history').filter(has_text='DEMO-' + month + '-' + num)
            expect(line).to_have_count(1)
            expect(line).to_contain_text(score)
    expect(page.locator('#periodConfirm')).to_have_text('全部已入档，关闭')
    snap(page, 'preview')
    with page.expect_response(BASE + 'period-cancel') as cancelled:
        page.click('#close')
    assert cancelled.value.status == 200 and cancelled.value.json()['cancelled'] is True
    access.clear()
    expect(page.locator('#dialog')).to_be_hidden()
    print('PASS 同名工号对应 6 条原分，新增 0 条，跳过 6 条，预览已取消', flush=True)


def efficiency(page):
    page.click('#efficiencyOpen')
    page.click('#eff-clear')
    expect(page.locator('#eff-hours')).to_have_text('—')
    page.fill('#eff-manual', '45')
    page.fill('#eff-desk', '15')
    page.fill('#eff-batches', '0')
    expect(page.locator('#eff-warning')).to_contain_text('正整数')
    expect(page.locator('#eff-hours')).to_have_text('—')
    page.fill('#eff-batches', '5')
    expect(page.locator('#eff-hours')).to_have_text('2.5')
    expect(page.locator('#eff-summary')).to_have_text('每批节省 30 分钟 × 5 批')
    snap(page, 'efficiency')
    page.fill('#eff-desk', '57')
    expect(page.locator('#eff-hours')).to_have_text('-1')
    expect(page.locator('#eff-summary')).to_contain_text('多用 12 分钟')
    page.fill('#eff-desk', '15')
    page.click('#efficiency summary')
    page.fill('#eff-misseddesk', '1')
    expect(page.locator('#eff-quality')).to_contain_text('需先核对质量')
    page.fill('#eff-misseddesk', '0')
    expect(page.locator('#eff-quality')).to_have_text('')
    page.click('#close')
    page.click('#efficiencyOpen')
    expect(page.locator('#eff-hours')).to_have_text('2.5')
    page.click('#eff-clear')
    page.click('#close')
    print('PASS 用时计算、负节省、无效批次、质量提示、标签页记忆', flush=True)


def profiles(page):
    page.click('#employees')
    page.wait_for_selector('#flowSearch')
    for num, scores in SCORES.items():
        page.fill('#flowSearch', num)
        row = page.locator('#peopleList .personLine')
        expect(row).to_have_count(1)
        row.click()
        expect(page.locator('#archive')).to_contain_text('林悦')
        expect(page.locator('#archive')).to_contain_text(num)
        for month, score in zip(PERIODS, scores):
            label = {'2026-H1': '上半年', '2026-H2': '下半年', '2026': '全年'}[month]
            cell = page.locator('.annualCell').filter(has_text=label)
            expect(cell.locator('b')).to_have_text(score)
        page.click('.archiveBlock summary')
        for month in PERIODS:
            expect(page.locator('.archiveBlock .history').filter(has_text='DEMO-' + month + '-' + num)).to_be_visible()
        if num == '0012':
            snap(page, 'periods')
    page.fill('#flowSearch', '0108')
    expect(page.locator('#peopleList .personLine')).to_have_count(1)
    page.click('#peopleList .personLine')
    card = page.locator('#archive')
    for value in ['唐宁', '0108', '2026-12-02', '新员工入职培训（演示）', '已完成人事制度与系统操作培训。']:
        expect(card).to_contain_text(value)
    expect(card.locator('.archiveBlock .quote').filter(has_text='新员工入职培训（演示）')).to_have_count(1)
    snap(page, 'training')
    print('PASS 0012 和 0021 三期历史分数与来源、0108 培训记录', flush=True)


def issues(page):
    page.click('#home')
    page.wait_for_selector('#rows tr[data-key]')
    page.click('#issues')
    expect(page.locator('#evBatch .evCards article')).to_have_count(3)
    expect(page.locator('#evBatch')).to_contain_text('3 条待查记录 · 3 项异常')
    first = page.locator('.evCards article').filter(has_text='S-202')
    expect(first).to_contain_text('实际回款原值「空白」')
    snap(page, 'issues')
    with page.expect_download() as download:
        page.click('#evDownload')
    assert download.value.suggested_filename.endswith('.txt')
    content = download.value.path().read_text(encoding='utf-8-sig')
    for key in ('E001', 'E002', '人员映射 第 5 行', '月度经营 第 5 行', '缺少实际回款',
                '缺经营记录', '编号未匹配人员'):
        assert key in content, ('清单缺少核查线索', key)
    for key in ('何川', '乔淮', '林悦', '周岑', '韩一', '杨澄', '0034', '0052',
                'S-202', 'S-306', 'S-360', '196000', '150000'):
        assert key not in content, '清单含原始标识或金额'
    first.locator('[data-ev-key]').click()
    expect(page.locator('#dialog')).to_be_hidden()
    expect(page.locator('#rows tr.chosen')).to_contain_text('0034')
    for value in ('S-202', '何川', '缺少实际回款'):
        expect(page.locator('#detail')).to_contain_text(value)
    snap(page, 'located')
    print('PASS 待核对项及依据、脱敏清单原值排除、定位至工号 0034', flush=True)


def main():
    errors, access, actions = [], {}, []

    def guard(route):
        req = route.request
        path = req.url.removeprefix(BASE)
        if req.url.startswith(BASE):
            if req.method == 'GET':
                return route.continue_()
            if req.method == 'POST':
                if ((path in ('demo','view') and not req.headers.get('x-batch'))
                    or (path == 'flow' and req.post_data_json == {'action': 'read'})
                    or (path == 'period-preview' and access.get('template')
                        and req.post_data_buffer == access['template'])
                    or (path == 'period-cancel' and access.get('batch')
                        and req.headers.get('x-batch') == access['batch'])):
                    actions.append(path)
                    return route.continue_()
        errors.append('拒绝非只读请求 ' + req.url.split('?')[0])
        return route.abort()

    with sync_playwright() as pw:
        b = pw.chromium.launch(channel='chrome', headless=True, downloads_path=TMP,
                               args=['--disable-background-networking'])
        page = b.new_page(locale='zh-CN', service_workers='block', accept_downloads=True)
        page.set_default_timeout(45000)
        page.on('pageerror', lambda e: errors.append(str(e)[:150]))
        page.on('console', lambda m: errors.append(m.text[:150]) if m.type == 'error' else None)
        page.route('**/*', guard)
        try:
            for width, height in [(1440, 980), (390, 844)]:
                page.set_viewport_size({'width': width, 'height': height})
                if page.url.startswith(BASE):
                    page.goto('about:blank')
                page.goto(BASE + '#dashboard')
                page.wait_for_selector('#boardPeriod')
                archive(page, access)
                efficiency(page)
                profiles(page)
                issues(page)
                print('PASS 工具入口及横向边界', width, flush=True)
            assert actions.count('period-preview') == actions.count('period-cancel') == 2
            assert not errors, errors
            print('PASS 未请求入档确认、业绩同步或其他写库接口', flush=True)
        except Exception:
            page.screenshot(path=TMP / 'tools-failed.png', full_page=True)
            if errors:
                print('页面错误', errors, flush=True)
            raise
        finally:
            b.close()


if __name__ == '__main__':
    main()
