"""本地 Chrome 人事全流程试用。只录入指定的唐宁，重复执行不会重新登记或修改已复核分数。"""
import os
from services import P

OUT = P / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(OUT)
from playwright.sync_api import sync_playwright, expect

BASE = 'http://127.0.0.1:18965/'
EMAIL = 'tang.demo@example.org'
NAME = '唐宁'
NUMBER, CODE, OWNER = '0108', 'S-408', '周岑'
MONTH, JOINED = '2026-12', '2026-12-01'
RESUME = '三年渠道销售经验，独立负责门店陈列、客户回访及月末回款核对。'
SCREEN = '渠道销售经历与岗位匹配，建议进一步核实门店开发和回款情况。'
INTERVIEW = '能清楚说明门店新增订单和回款记录的核对方法，建议录用。'
NOTE = '已与销售月报、财务回款记录核对，两项实绩准确。'
SOURCE = '12 月销售及回款月报 · 第 8 行'
SCORE = '94.50'  # 96% × 70 + 91% × 30


def ready(page):
    page.wait_for_selector('#flowSearch, #retry')
    assert not page.locator('#retry').count(), '本机人事服务未就绪'
    page.wait_for_selector('#archive')


def view(page, key):
    page.click('#' + key)
    ready(page)
    assert page.url.endswith('#' + key)


def pick(page, term):
    page.fill('#flowSearch', term)
    rows = page.locator('#peopleList .personLine')
    expect(rows).to_have_count(1)
    rows.first.click()
    expect(page.locator('#archive')).to_contain_text(NAME)
    if term == EMAIL:
        expect(page.locator('#archive')).to_contain_text(EMAIL)
    else:
        expect(page.locator('#archive')).to_contain_text(NUMBER)
        expect(page.locator('#archive')).to_contain_text(CODE)


def shot(page, filename):
    page.wait_for_selector('#toast', state='hidden', timeout=12000)
    page.evaluate('document.activeElement.blur(); window.scrollTo(0,0)')
    if 'reviews' in filename:
        min_gap = page.locator('#peopleList .personLine').evaluate_all("""rows => Math.min(...rows.map(r => {
          const range = document.createRange();
          range.selectNodeContents(r.querySelector('strong'));
          return r.querySelector('.badge').getBoundingClientRect().left - range.getBoundingClientRect().right;
        }))""")
        assert min_gap >= 1, f'{filename} 分数与状态标签重叠，间隔 {min_gap} px'
    page.screenshot(path=OUT / ('flow-ui-' + filename + '.png'), full_page=True)
    width = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    if width > 0:
        raise AssertionError(f'{filename} 页面横向溢出 {width} px')


def submit(page, button, action, **values):
    if action != 'apply':
        text = page.inner_text('#archive')
        assert NAME in text and (EMAIL in text or (NUMBER in text and CODE in text)), '当前档案不符，停止提交'
    page.click(button)
    page.wait_for_selector('#flowForm')
    for name, value in values.items():
        field = page.locator('#flowForm [name="' + name + '"]')
        expect(field).to_have_count(1)
        if field.evaluate('el => el.tagName') == 'SELECT':
            field.select_option(value=value)
        else:
            field.fill(value)
    valid = page.locator('#flowForm').evaluate('el=>el.checkValidity()')
    assert valid, '表单校验失败 ' + action
    with page.expect_response(lambda r: r.url == BASE + 'flow' and r.request.method == 'POST', timeout=95000) as waiting:
        page.locator('#flowForm [type=submit]').click()
    response = waiting.value
    assert response.status == 200, (action, response.status, response.json().get('message', '')[:120])
    result = response.json()['result']
    assert response.request.post_data_json['action'] == action
    page.wait_for_selector('#dialog', state='hidden')
    ready(page)
    print('PASS', action, result['stage'], flush=True)
    return result


def recruit(page):
    view(page, 'hiring')
    page.fill('#flowSearch', EMAIL)
    if not page.locator('#peopleList .personLine').count():
        view(page, 'employees')
        for unique in [NUMBER, CODE]:
            page.fill('#flowSearch', unique)
            expect(page.locator('#peopleList .personLine')).to_have_count(0)
        view(page, 'hiring')
        row = submit(page, '#addCandidate', 'apply', name=NAME, email=EMAIL,
                     source='内部推荐', resume=RESUME)
        assert row['email'] == EMAIL and row['stage'] == 'applied'
    pick(page, EMAIL)
    for before, action, after, values in [
        ('待初筛', 'screen', 'screened', dict(note=SCREEN)),
        ('待面试', 'interview', 'interviewed', dict(note=INTERVIEW, interviewer=OWNER)),
        ('待录用确认', 'offer', 'offered', {}),
        ('待入职', 'onboard', 'hired', dict(number=NUMBER, code=CODE, owner=OWNER, joined=JOINED,
                                            birthday='1997-08-17', gender='Female')),
    ]:
        if page.inner_text('#archive .candidate .badge') != before:
            continue
        row = submit(page, '#advance', action, **values)
        assert row['stage'] == after and row['email'] == EMAIL
        if not page.locator('#archive .candidate').count():
            view(page, 'hiring')
        pick(page, EMAIL)
    expect(page.locator('#archive .candidate .badge')).to_have_text('已入职')
    for value in [NUMBER, JOINED, RESUME, SCREEN, INTERVIEW]:
        expect(page.locator('#archive')).to_contain_text(value)
    page.fill('#flowSearch', '')
    shot(page, 'desktop-hiring')
    page.click('#advance')
    expect(page.locator('#openReview')).to_be_visible()
    for value in [NAME, NUMBER, CODE, JOINED, OWNER]:
        expect(page.locator('#archive')).to_contain_text(value)
    shot(page, 'desktop-employee')
    page.click('#openReview')
    expect(page.locator('#reviews')).to_have_class('current')
    pick(page, NUMBER)


def grade(page):
    assert page.input_value('#whichMonth') == MONTH
    for before, action, after, values in [
        ('待定目标', 'plan', 'planned', dict(salesTarget='100000', payTarget='80000')),
        ('待录实绩', 'score', 'scored', dict(salesActual='96000', payActual='72800', source=SOURCE)),
        ('待复核', 'review', 'reviewed', dict(note=NOTE)),
    ]:
        if page.inner_text('#archive .badge') != before:
            continue
        if action == 'review':
            expect(page.locator('#archive .score strong')).to_have_text(SCORE)
            expect(page.locator('#archive')).to_contain_text(SOURCE)
        result = submit(page, '#doScore', action, **values)
        assert result['stage'] == after and result['month'] == MONTH
        if action in ('score', 'review'):
            assert result['score'] == SCORE
        pick(page, NUMBER)
    verify_grade(page)
    page.fill('#flowSearch', '')
    shot(page, 'desktop-reviews')
    page.click('#toProfile')
    expect(page.locator('#origin')).to_be_visible()
    page.click('#origin')
    expect(page.locator('#archive')).to_contain_text(EMAIL)


def verify_grade(page):
    assert page.input_value('#whichMonth') == MONTH
    expect(page.locator('#archive .badge')).to_have_text('已复核')
    expect(page.locator('#archive .score strong')).to_have_text(SCORE)
    for value in [NAME, NUMBER, CODE, SOURCE, NOTE]:
        expect(page.locator('#archive')).to_contain_text(value)


def read_back(page, size):
    for key in ['hiring', 'employees', 'reviews']:
        view(page, key)
        pick(page, EMAIL if key == 'hiring' else NUMBER)
        if key == 'hiring':
            expect(page.locator('#archive')).to_contain_text('已入职')
        else:
            verify_grade(page)
        page.fill('#flowSearch', '')
        if size == 'mobile':
            shot(page, size + '-' + key)
    page.click('#reload')
    ready(page)
    pick(page, NUMBER)
    verify_grade(page)
    print('PASS', size, '刷新后招聘记录、工号及月考复核结果一致', flush=True)


def main():
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
        page = browser.new_page(viewport={'width': 1440, 'height': 980}, locale='zh-CN')
        page.set_default_timeout(25000)
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(BASE) else route.abort())
        page.on('requestfailed', lambda r: print('REQUEST FAILED', r.url.split('?')[0], r.failure, flush=True))
        page.on('pageerror', lambda e: errors.append(str(e)[:140]))
        page.on('console', lambda m: errors.append(m.text[:140]) if m.type == 'error' else None)
        try:
            page.goto(BASE + '#hiring')
            ready(page)
            recruit(page)
            grade(page)
            page.reload()
            ready(page)
            read_back(page, 'desktop')
            page.set_viewport_size({'width': 390, 'height': 844})
            page.reload()
            ready(page)
            read_back(page, 'mobile')
            assert not errors, errors
            print('PASS Chrome 唐宁 0108 已入职，12 月已复核', SCORE, flush=True)
        except Exception:
            page.screenshot(path=OUT / 'flow-ui-failed.png', full_page=True)
            print('页面错误', errors, flush=True)
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    main()
