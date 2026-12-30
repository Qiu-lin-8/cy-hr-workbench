"""仅续办 2026-11 虚构员工 0034。手工复核后保留原生草稿，不发布，不重置记录。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_sheet_release.py
"""
import json
import os
import re
from html import unescape
from time import perf_counter

import requests
from services import P

TMP = P / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
from playwright.sync_api import expect, sync_playwright

URL = 'http://127.0.0.1:18965/'
ERP = 'http://127.0.0.1:18966/api/resource/'
MONTH, NUMBER, NAME, CODE, OWNER = '2026-11', '0034', '何川', 'S-202', '杨澄'
VALUES = ['200000', '196000', '150000', '138000']
SCORE = '96.20'
NOTE = '已核对虚构月度经营表第 5 行，销售 196000 元、实际回款 138000 元，同意本月试算结果。'


def matches(row, **fields):
    for key, expected in fields.items():
        if row[key] != expected:
            raise AssertionError(f'{key} 与固定样例不符，停止续办')


def one(rows):
    if len(rows) != 1:
        raise AssertionError('固定样例必须恰好匹配一条记录')
    return rows[0]


def native():
    """独立读取原生单据。进度相同也须逐项核对金额，避免覆盖不同金额的等比例目标。"""
    with requests.Session() as api:
        api.trust_env = False
        cred = json.loads((P/'local'/'workbench.json').read_text(encoding='utf8'))
        api.headers['Authorization'] = 'token '+cred['api_key']+':'+cred['api_secret']

        def find(kind, fields, filters):
            params = dict(fields=json.dumps(fields.split()), filters=json.dumps(filters), limit_page_length=3)
            response = api.get(ERP+kind, params=params, timeout=60, allow_redirects=False)
            if response.status_code != 200:
                raise AssertionError('本机 Frappe 无法回读 '+kind)
            return response.json()['data']

        emp = one(find('Employee', 'name employee_name status', dict(company='中原演示商贸', employee_number=NUMBER)))
        matches(emp, employee_name=NAME, status='Active')
        filters = dict(employee=emp['name'], appraisal_cycle='销售月考 2026-11（演示）')
        app = one(find('Appraisal', 'name docstatus final_score appraisal_template', filters))
        matches(app, docstatus=0, appraisal_template='销售月度 70-30（演示）')
        assert float(app['final_score']) == float(SCORE)
        goals = find('Goal', 'name kra progress description', filters)
        assert len(goals) == 2
        for i, (kra, percent) in enumerate([('销售', 98), ('回款', 92)]):
            g = one([g for g in goals if g['kra'] == kra+'达成率（演示）'])
            target, actual = VALUES[2*i:2*i+2]
            source = unescape(re.sub(r'<[^>]+>', '', g['description'] or '')).strip()
            expected = (f'虚构样表「月度经营」第 5 行，业务员 {CODE}。实际 {actual} 元，'
                        f'目标 {target} 元，达成 {percent}.00%，封顶后 {percent}.0%。')
            assert float(g['progress']) == percent and source == expected, kra+' 原始金额或进度不匹配'
        return emp['name'], app['name']


def checked_row(batch, clean):
    matches(batch, month=MONTH, weight=70, origin='修正样例' if clean else '虚构样例')
    row = one([r for r in batch['rows'] if r['emp'] == NUMBER or r['code'] == CODE])
    matches(row, emp=NUMBER, name=NAME, owner=OWNER, code=CODE, peopleRow=5, salesRows=[5],
            values=VALUES if clean else VALUES[:3]+[''], score=SCORE if clean else None,
            issues=[] if clean else ['缺少实际回款'])
    assert batch['rows'][row['key']] == row and batch['batch']
    return row


def checked_review(state, ids, require_source=True):
    person = one([p for p in state['people'] if p['number'] == NUMBER or p['code'] == CODE])
    matches(person, number=NUMBER, name=NAME, employee=ids[0], owner=OWNER, code=CODE, legacy=True)
    review = person['legacyReview']
    matches(review, employee=ids[0], appraisal=ids[1], owner=OWNER, month=MONTH, score=SCORE)
    assert review['stage'] in ('draft', 'reviewed') and not review.get('releases')
    if require_source or review['source'] or review['stage'] == 'reviewed':
        assert review['source'] and review['version'] > 0 and review['basis']
        assert [review[k] for k in ('salesTarget', 'salesActual', 'payTarget', 'payActual')] == VALUES
        assert '第 5 行' in review['source'] and CODE in review['source']
    elif person.get('sheetHistory'):
        raise AssertionError('已有表格历史但当前来源不匹配，停止同步')
    return review


def capture(page, path, click):
    with page.expect_response(URL+path) as pending:
        click()
    response = pending.value
    result = response.json()
    if response.status != 200:
        raise AssertionError(path+' '+result.get('message', '请求失败'))
    return result


def switch(page, role, subject=''):
    state = capture(page, 'flow', lambda: page.select_option('#viewRole', role))
    expect(page.locator('#viewRole')).to_be_enabled()
    if subject:
        page.fill('#subject', subject)
        state = capture(page, 'flow', lambda: page.press('#subject', 'Enter'))
        expect(page.locator('#viewRole')).to_be_enabled()
        expect(page.locator('#subject')).to_have_value(subject)
    expect(page.locator('#deskMonth')).to_have_value(MONTH)
    return state


def locate_issue(page):
    start = perf_counter()
    original = capture(page, 'demo', lambda: page.goto(URL+'#home'))
    checked_row(original, False)
    page.click('#issues')
    card = page.locator('#evBatch article').filter(has_text=CODE)
    for text in (NUMBER, NAME, '实际回款原值「空白」', '月度经营 第 5 行', '人员映射 第 5 行'):
        expect(card).to_contain_text(text)
    with page.expect_download() as pending:
        page.click('#evDownload')
    report = pending.value.path().read_text(encoding='utf-8-sig')
    elapsed = perf_counter() - start
    assert '缺少实际回款' in report and '月度经营 第 5 行' in report
    assert not any(v in report for v in (NUMBER, NAME, CODE, OWNER, *VALUES))
    print(f'自动化测试耗时 {elapsed:.2f} 秒（打开月报至下载核查清单，不代表人工用时或节省时间）', flush=True)
    card.locator('[data-ev-key]').click()
    expect(page.locator('#rows .chosen')).to_contain_text(NUMBER)
    expect(page.locator('#detail')).to_contain_text('缺少实际回款')
    expect(page.locator('#confirm,#sendDraft')).to_have_count(0)
    page.click('#fix')
    fixed = capture(page, 'fixed', lambda: page.click('#fixed'))
    row = checked_row(fixed, True)
    assert row['reviewed'] is False and not row.get('receipt')
    return fixed, row['key']


def stage_count(page, stage):
    return int(page.locator(f'.stageChoices [data-desk="{stage}"] b').inner_text())


def stage_row(page, stage):
    page.click(f'.stageChoices [data-desk="{stage}"]')
    row = page.locator('[data-task]').filter(has_text=NUMBER)
    expect(row).to_have_count(1)
    expect(row).to_contain_text(NAME)
    expect(row).to_contain_text(OWNER)
    return row


def run(page, allow):
    fixed, key = locate_issue(page)
    ids = native()
    initial = capture(page, 'flow', lambda: page.click('#desk'))
    before = checked_review(initial, ids, require_source=False)
    already = before['stage'] == 'reviewed'
    if already:
        print('检测到已复核记录，只核对现状，不重复同步或复核。', flush=True)
    else:
        page.click('#home')
        page.locator('#rows tr').filter(has_text=NUMBER).click()
        expect(page.locator('#detail .score strong')).to_have_text(SCORE)
        allow['review'] = (key, fixed['batch'])
        checked = capture(page, 'review', lambda: page.click('#confirm'))
        matches(checked, batch=fixed['batch'])
        assert checked_row(checked, True)['reviewed'] is True
        page.click('#sendDraft')
        for text in (NAME, NUMBER, MONTH, '98%', '92%', SCORE):
            expect(page.locator('#dialog .evidence')).to_contain_text(text)
        allow['sync'] = (key, fixed['batch'])
        synced = capture(page, 'sync', lambda: page.click('#acceptSync'))
        matches(synced, batch=fixed['batch'])
        matches(checked_row(synced, True)['receipt'], employee=ids[0], appraisal=ids[1],
                score=SCORE, owner=OWNER, changed=False)
        expect(page.locator('#detail')).to_contain_text('已核对后台草稿')
        assert native() == ids
        print('PASS 原行缺回款，修正后单行复核并同步。同一原生草稿、金额和 96.20 分回读一致。', flush=True)

    stage = 'reviewed' if already else 'draft'
    boss = switch(page, 'boss')
    matches(checked_review(boss, ids), stage=stage)
    drafts, reviews = stage_count(page, 'draft'), stage_count(page, 'reviewed')
    stage_row(page, stage)
    manager = switch(page, 'manager', OWNER)
    review = checked_review(manager, ids)
    matches(review, stage=stage)
    stage_row(page, stage).click()
    expect(page.locator('#whichMonth')).to_have_value(MONTH)
    expect(page.locator('#archive .score.big strong')).to_have_text(SCORE)
    expect(page.locator('#archive')).to_contain_text(review['source'])
    if not already:
        page.click('#doScore')
        page.fill('#flowForm [name=note]', NOTE)
        submit = page.locator('#flowForm [type=submit]')
        expect(submit).to_have_text('确认复核')
        allow['flow'] = (dict(action='review', employee=ids[0], month=MONTH, owner=OWNER, note=NOTE,
                              version=review['version'], basis=review['basis']), '')
        result = capture(page, 'flow', submit.click)
        expect(page.locator('#dialog')).to_be_hidden()
        matches(checked_review(result, ids), stage='reviewed', reviewer=OWNER, note=NOTE)
        expect(page.locator('#archive')).to_contain_text(NOTE)
    expect(page.locator('#doScore,#publishReview')).to_have_count(0)
    after = switch(page, 'boss')
    matches(checked_review(after, ids), stage='reviewed', reviewer=OWNER)
    assert stage_count(page, 'draft') == drafts - int(not already)
    assert stage_count(page, 'reviewed') == reviews + int(not already)
    stage_row(page, 'reviewed')
    print(f'PASS 管理层原有草稿 {drafts} → {stage_count(page, "draft")}，已复核 {reviews} → {stage_count(page, "reviewed")}', flush=True)

    employee = switch(page, 'employee', NUMBER)
    assert not employee['reviews'] and not employee['candidates']
    person = one(employee['people'])
    matches(person, number=NUMBER, name=NAME, employee=ids[0])
    item = one([v for v in person['results'] if v['month'] == MONTH])
    assert item == dict(month=MONTH, published=False, versions=[])
    assert not any(v in json.dumps(employee, ensure_ascii=False) for v in (SCORE, NOTE, 'legacyReview'))
    expect(page.locator('.selfGrid')).to_contain_text('未发布')
    expect(page.locator('.selfGrid .score')).to_have_count(0)
    expect(page.locator('body')).not_to_contain_text(SCORE)
    assert native() == ids
    print('PASS 员工本人接口与页面均不含未发布成绩，原生考评仍为草稿。', flush=True)


def main():
    if not __debug__:
        raise RuntimeError('请启用断言运行验收')
    errors, allow = [], {}

    def guard(route):
        req = route.request
        path = req.url.removeprefix(URL)
        if req.url.startswith(URL):
            if req.method == 'GET':
                return route.continue_()
            if req.method == 'POST':
                if path in ('view', 'demo', 'fixed') or (path == 'flow' and req.post_data_json == {'action':'read'}):
                    return route.continue_()
                if path in allow and allow[path] == (req.post_data_json, req.headers.get('x-batch', '')):
                    del allow[path]
                    return route.continue_()
        errors.append('拦截意外请求 '+path.split('?')[0])
        return route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, downloads_path=TMP,
                                     args=['--disable-background-networking'])
        try:
            page = browser.new_page(locale='zh-CN', service_workers='block', accept_downloads=True,
                                    viewport={'width': 1440, 'height': 960}, reduced_motion='reduce')
            page.set_default_timeout(30000)
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.route('**/*', guard)
            run(page, allow)
            assert not errors and not allow, (errors, list(allow))
        finally:
            if errors:
                print(errors)
            browser.close()


if __name__ == '__main__':
    main()
