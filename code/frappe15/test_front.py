"""Live HR browser regression. Only --sync-draft opts into updating the 0012 draft."""
import os
import sys

from services import P

os.environ['TEMP'] = os.environ['TMP'] = str(P / 'tmp')
from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:18965/'
SYNC = '--sync-draft' in sys.argv and '--read-only' not in sys.argv


def check_receipt(page):
    page.click('#confirm')
    page.click('#sendDraft')
    expect(page.locator('#body')).to_contain_text('0012')
    page.click('#acceptSync')
    page.wait_for_selector('#readSaved')
    assert '91.70' in page.inner_text('#detail .info')
    page.wait_for_selector('#toast', state='hidden')
    page.screenshot(path=P / 'tmp' / 'receipt.png', full_page=True)
    page.click('#readSaved')
    expect(page.locator('#archive')).to_contain_text('HR-EMP-00001', timeout=45000)
    expect(page.locator('#archive .score strong')).to_have_text('91.70')


def check_staff(page):
    page.wait_for_selector('#peopleList .personLine')
    page.locator('#liveFilters [data-stage="legacy"]').click()
    employees = page.locator('#peopleList .personLine')
    expect(employees).to_have_count(6)
    page.fill('#flowSearch', '林悦')
    expect(employees).to_have_count(2)
    for number, code, draft_score in [('0012', 'S-103', '91.70'), ('0021', 'S-201', '88.00')]:
        person = employees.filter(has=page.get_by_text(number, exact=True))
        expect(person).to_have_count(1)
        person.click()
        expect(page.locator('#archive')).to_contain_text(code)
        if number == '0012':
            expect(page.locator('#archive')).to_contain_text('HR-EMP-00001')
        # Read-only runs must not assume a previously edited draft still holds the sample score.
        score = person.locator('strong').inner_text()
        assert score != '—'
        expect(page.locator('#archive .score strong')).to_have_text(score)
        if SYNC:
            assert score == draft_score
    page.fill('#flowSearch', '')
    page.screenshot(path=P / 'tmp' / 'roster.png', full_page=True)
    page.click('#goReview')
    page.wait_for_selector('#monthly #detail')
    expect(page.locator('#detail')).to_contain_text('0021')
    expect(page.locator('#detail .score strong')).to_have_text('88.00')
    expect(page.locator('#rows tr[data-key]')).to_have_count(1)


def check_candidates(page):
    page.click('#hiring')
    page.wait_for_selector('#archive .candidate')
    page.fill('#flowSearch', 'candidate.hr065@example.com')
    expect(page.locator('#peopleList .personLine')).to_have_count(1)
    card = page.locator('#archive .candidate')
    expect(card).to_contain_text('许沐')
    expect(card).to_contain_text('HR-OFF-')
    if card.locator('.badge').inner_text() == '已入职':
        expect(card.locator('#advance')).to_have_text('查看员工档案')
    else:
        expect(card).to_contain_text('已接受录用')
        expect(card.locator('#advance')).to_have_text('办理入职')
    page.fill('#flowSearch', '')
    page.screenshot(path=P / 'tmp' / 'hiring.png', full_page=True)


def check_reviews(page):
    page.click('#reviews')
    page.wait_for_selector('#liveFilters [data-stage="draft"]')
    page.click('#liveFilters [data-stage="draft"]')
    expected = page.evaluate("flowState.people.filter(p=>p.legacyReview?.stage==='draft').length")
    expect(page.locator('#peopleList .personLine')).to_have_count(expected)
    expect(page.locator('#archive #goReview')).to_be_visible()
    page.click('#employees')
    page.wait_for_selector('#liveFilters [data-stage="join"]')
    page.click('#liveFilters [data-stage="join"]')
    new_staff = page.locator('#peopleList .personLine')
    count = int(page.inner_text('[data-stage="join"] b'))
    expect(new_staff).to_have_count(count)
    if count:
        new_staff.first.click()
        number = new_staff.first.locator('.staff small').inner_text()
        expect(page.locator('#archive')).to_contain_text(number)
        page.click('#openReview')
        expect(page.locator('#peopleList .personLine.selected .staff small')).to_have_text(number)
        expect(page.locator('#archive #whichMonth')).to_be_visible()
        expect(page.locator('#archive #goReview')).to_have_count(0)
    print('PASS legacy staff 6, new staff', count)


with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
    page = b.new_page(viewport={'width': 1400, 'height': 975}, locale='zh-CN')
    page.set_default_timeout(45000)
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)

    def guard(route):
        req = route.request
        if req.url.startswith(BASE) and (req.method == 'GET' or req.url in (BASE + 'demo', BASE + 'view')
                or (req.url == BASE + 'flow' and req.post_data_json == {'action': 'read'})
                or (SYNC and req.url[len(BASE):] in ('review', 'sync'))):
            return route.continue_()
        errors.append('Forbidden test request: ' + req.url)
        return route.abort()

    page.route('**/*', guard)
    page.goto(BASE + '#home')
    page.wait_for_selector('#monthly #confirm')
    expect(page.locator('#detail')).to_contain_text('0012')
    page.screenshot(path=P / 'tmp' / 'home.png', full_page=True)
    if SYNC:
        check_receipt(page)
    else:
        page.click('#employees')
    check_staff(page)
    check_candidates(page)
    check_reviews(page)
    page.set_viewport_size({'width': 390, 'height': 845})
    for selector, ready in [('#hiring', '#archive .candidate'), ('#employees', '#hireLink'),
                            ('#reviews', '#sheetLink'), ('#home', '#monthly #detail')]:
        page.click(selector)
        page.wait_for_selector(ready)
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'), selector
    page.screenshot(path=P / 'tmp' / 'phone.png', full_page=True)
    assert not errors, errors
    b.close()
    print('PASS live HR, namesake separation, recruitment, reviews, mobile',
          '+ approval and draft sync' if SYNC else '(read only)')
