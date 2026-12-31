"""只读检查词元人力看板。用 /flow 的独立快照验算人数、均分和个人成绩。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_dashboard.py
"""
from decimal import Decimal, ROUND_HALF_UP
import os

import requests
from services import P

OUT = P / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(OUT)
from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:18965/'
NOV, DEC = '2026-11', '2026-12'
OWNER = '周岑'


def snapshot():
    with requests.Session() as session:
        session.trust_env = False
        session.headers['X-HR-Demo']='1'
        session.headers['X-View']=session.post(BASE+'view', json=dict(role='hr',month=NOV), timeout=8).json()['token']
        res = session.post(BASE + 'flow', json={'action': 'read'},
                           allow_redirects=False, timeout=60)
        assert res.status_code == 200, ('读取本地人事快照失败', res.status_code)
        return res.json()


def round2(score):
    return Decimal(str(score)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def expected(data, month, owner, scope='all'):
    roster = {}
    for e in data['people']:
        if scope!='all' and e.get('eligibleMonths',{}).get(month) is not (scope=='auto'):
            continue
        assigned = next((a['owner'] for a in e.get('assignments', []) if a['month']==month), e['owner'])
        if (not owner or assigned == owner) and e['joined'][:7] <= month:
            roster[e['employee']] = e
    scores = {}

    def collect(employee, raw):
        if raw in ('', None):
            return
        person = roster[employee]
        key = person['number']
        assert key and key not in scores, ('同一工号出现多个分数', key, month)
        scores[key] = dict(person, score=round2(raw))

    if month == NOV:
        for employee, person in roster.items():
            if person['legacy']:
                for doc in person['legacyScores']:
                    if doc['docstatus'] != 2:
                        assert doc['employee'] == employee
                        collect(employee, doc['final_score'])
    for review in data['reviews']:
        employee = review['employee']
        if employee in roster and review['month'] == month:
            collect(employee, review.get('score'))
    mean = round2(sum(row['score'] for row in scores.values()) / len(scores)) if scores else None
    return scores, mean, {p['number'] for p in roster.values()}


def board(page, data, month, owner='', *, choose=True):
    if choose:
        if page.locator('#boardMonth').input_value()!=month:
            page.select_option('#boardMonth', month)
        page.select_option('#boardOwner', owner)
    expect(page.locator('#boardMonth')).to_have_value(month)
    expect(page.locator('#boardOwner')).to_have_value(owner)
    if month in data.get('rosterMonths',[]):
        if choose and not owner:
            expect(page.locator('[data-roster="auto"]')).to_have_attribute('aria-pressed','true')
        if not choose:
            expect(page.locator('[data-roster="all"]')).to_have_attribute('aria-pressed','true')
        for scope in ('auto','outside','all'):
            sample, average, ids = expected(data,month,owner,scope)
            button=page.locator(f'[data-roster="{scope}"]')
            expect(button.locator('b')).to_have_text(str(len(ids)))
            if choose:
                button.click()
                expect(button).to_have_attribute('aria-pressed','true')
                expect(page.locator('#boardCount')).to_have_text(str(len(sample)))
                expect(page.locator('#boardMissing')).to_have_text(str(len(ids)-len(sample)))
                expect(page.locator('#boardMean')).to_have_text(str(average) if average is not None else '—')
                visible=page.locator('.rankLine').evaluate_all('els=>els.map(e=>e.dataset.number)')
                assert sorted(visible)==sorted(ids), (month,owner,scope)
    else:
        expect(page.locator('#boardRoster')).to_have_count(0)
    scores, mean, eligible = expected(data, month, owner)
    expect(page.locator('#boardMissing')).to_have_text(str(len(eligible)-len(scores)))
    expect(page.locator('#boardCount')).to_have_text(str(len(scores)))
    expect(page.locator('#boardMean')).to_have_text(str(mean) if mean is not None else '—')
    shown = page.locator('#rankChart [data-number]').evaluate_all(
        'nodes=>nodes.map(n=>n.dataset.number)')
    assert len(shown) == len(set(shown)), ('排名出现重复人员', shown)
    assert set(shown) == eligible, ('排名名单不符', month, owner, shown, sorted(eligible))
    assert set(shown[:len(scores)]) == set(scores), '未出分人员必须排在末尾'
    order = [scores[n]['score'] for n in shown if n in scores]
    for number in shown:
        row = page.locator('#rankChart [data-number="' + number + '"]')
        score = str(scores[number]['score']) if number in scores else '—'
        expect(row.locator('strong')).to_have_text(score)
        if number not in scores:
            expect(row.locator('i')).to_have_text('—')
    assert order == sorted(order, reverse=True), ('排名与原始分数不符', month, owner, order)
    print('PASS', month, owner or '全部', '有分人数', len(scores), '均分', mean, flush=True)
    return scores


def capture(page, label):
    page.evaluate('document.activeElement.blur(); window.scrollTo(0, 0)')
    page.evaluate('document.fonts.ready')
    page.evaluate('Promise.all(document.getAnimations().map(a => a.finished.catch(()=>{})))')
    bars = page.locator('#rankChart .rankLine:not(.missing)').evaluate_all("""rows=>rows.map(r=>{
        const rects = r.querySelectorAll('svg rect');
        const ratio = rects[1].getBoundingClientRect().width / rects[0].getBoundingClientRect().width;
        return [ratio * 100, parseFloat(r.querySelector('strong').textContent)];
    })""")
    assert all(abs(width - min(score, 100)) <= .08 for width, score in bars), ('图表柱宽与分数不符', bars)
    page.screenshot(path=OUT / ('dashboard-' + label + '.png'), full_page=True, animations='disabled')
    excess = page.evaluate('document.documentElement.scrollWidth - innerWidth')
    assert excess <= 0, (label, '页面横向溢出', excess)
    for locator in ('#rankChart', '#archive .personalViz'):
        if page.locator(locator).count():
            overflow = page.locator(locator).first.evaluate('el=>el.scrollWidth - el.clientWidth')
            assert overflow <= 1, (label, locator, '图表横向溢出', overflow)


def personal(page, data, row, month, owner, label=None):
    page.locator('#rankChart [data-number="' + row['number'] + '"]').click()
    expect(page.locator('#archive .personalViz').first).to_be_visible(timeout=45000)
    archive = page.locator('#archive')
    for value in [row['name'], row['number'], row['code']]:
        expect(archive).to_contain_text(value)
    expect(archive.locator('.score strong').first).to_have_text(str(row['score']))
    expect(page.locator('#backBoard')).to_be_visible()
    if label:
        capture(page, label)
    page.click('#backBoard')
    page.wait_for_selector('#boardMonth')
    board(page, data, month, owner, choose=False)
    print('PASS 个人档案与返回筛选', row['number'], str(row['score']), flush=True)


def check_view(page, data, width, height):
    page.set_viewport_size({'width': width, 'height': height})
    page.goto(BASE + '#dashboard')
    page.wait_for_selector('#boardMonth, #retry')
    expect(page.locator('#dashboard')).to_be_visible()
    expect(page.locator('#boardMonth')).to_be_visible()
    scores = board(page, data, NOV)
    capture(page, f'{width}-11')
    assert scores['0012']['name'] == scores['0021']['name'] == '林悦'
    assert scores['0012']['employee'] != scores['0021']['employee']
    personal(page, data, scores['0021'], NOV, '')
    subset = board(page, data, NOV, OWNER)
    assert '0012' in subset and '0021' not in subset
    capture(page, f'{width}-11-owner')
    personal(page, data, subset['0012'], NOV, OWNER, f'{width}-profile')
    page.select_option('#boardOwner', '')
    december = board(page, data, DEC)
    capture(page, f'{width}-12')
    if december:
        number = max(december, key=lambda n: december[n]['score'])
        personal(page, data, december[number], DEC, '', f'{width}-profile-12')
    page.click('#employees')
    page.wait_for_selector('#hireLink')
    page.click('#dashboard')
    page.wait_for_selector('#boardMonth')
    board(page, data, NOV)


def main():
    data = snapshot()
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True,
                                     args=['--disable-background-networking'])
        page = browser.new_page(locale='zh-CN', service_workers='block')
        page.set_default_timeout(45000)
        page.on('pageerror', lambda e: errors.append(str(e)[:250]))
        page.on('console', lambda m: errors.append(m.text[:250]) if m.type == 'error' else None)

        def guard(route):
            req = route.request
            if (req.method == 'GET' and req.url.startswith(BASE)) or (
                req.method == 'POST' and (req.url in (BASE + 'demo', BASE + 'view') or (
                    req.url == BASE + 'flow' and req.post_data_json == {'action': 'read'}))):
                return route.continue_()
            errors.append('拦截了非只读请求 ' + req.url.split('?')[0])
            route.abort()

        page.route('**/*', guard)
        try:
            for size in [(1440, 980), (390, 844)]:
                check_view(page, data, *size)
            assert not errors, errors
            print('PASS 本地看板、同名员工、月份与考核人筛选、个人可视化和返回，1440/390px 只读验收', flush=True)
        except Exception:
            page.screenshot(path=OUT / 'dashboard-failed.png', full_page=True)
            if errors:
                print('页面错误', errors, flush=True)
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    main()
