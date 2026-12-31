"""Owner drill-down and denominator regression. All records live in the test page only."""
from test_analytics import CODE, FIXTURE, assert_fit, expect, sync_playwright


def check_layout(page, label):
    assert_fit(page, label)
    overflow=page.evaluate("""() => [...document.querySelectorAll(
        '.rosterBar,.ownerProgress,.analyticsStages,.ownerRow,.ownerName,.ownerCell,.ownerCell b'
    )].filter(x=>x.clientWidth && x.scrollWidth>x.clientWidth+1).map(x=>x.className)""")
    assert not overflow, (label,overflow)


def verify(browser, width):
    page=browser.new_page(viewport={'width':width,'height':860},locale='zh-CN',reduced_motion='reduce')
    page.set_default_timeout(4000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.route('**/*',lambda route: route.abort())
    page.set_content('<main class="wrap"><div id="live"></div></main>')
    for name in ('style','flow','archive','analytics','desk'):
        page.add_style_tag(path=CODE/(name+'.css'))
    page.add_script_tag(content=FIXTURE)
    page.add_script_tag(path=CODE/'analytics.js')
    page.evaluate("""() => {
        roleView.role='boss';
        flowState.people.push(person('007','营业一部','甲',{}),
            person('008','营业一部','分管人 "南区" & <无脚本>',{[nov]:rec}),
            person('009','营业一部','',{}));
        paintBoard();
    }""")
    expect(page.locator('#boardRoster')).to_have_count(0)
    expect(page.locator('.ownerCell.peak')).to_have_count(0)
    expect(page.locator('.ownerRow')).to_have_count(4)
    expect(page.locator('.boardTools')).to_contain_text('未导入应考名单')
    assert not page.evaluate('hasRoster(nov)')
    assert page.evaluate("boardRows(nov,'auto').length===boardRows(nov).length")
    check_layout(page,(width,'no roster'))
    page.evaluate("""() => {
        flowState.rosterMonths=[nov];
        for(const p of flowState.people){
            if(p.number!=='005')p.eligibleMonths={[nov]:p.number!=='002'};
        }
        paintBoard();
    }""")
    assert page.evaluate("hasRoster(nov)&&!hasRoster(dec)")
    assert page.evaluate("boardRows(nov,'auto').length") == 6
    expect(page.locator('#boardRoster')).to_contain_text('1 人名单状态待核实')
    expect(page.locator('[data-roster="auto"] b')).to_have_text('6')
    expect(page.locator('[data-roster="outside"] b')).to_have_text('1')
    expect(page.locator('[data-roster="all"] b')).to_have_text('8')
    expect(page.locator('#boardCount')).to_have_text('3')
    expect(page.locator('#boardMean')).to_have_text('98.00')
    expect(page.locator('#boardMissing')).to_have_text('3')
    expect(page.locator('.ownerRow[data-owner="甲"] .peak')).to_have_count(2)
    expect(page.locator('.ownerRow[data-owner="甲"] [data-step="published"]')).to_have_count(0)
    expect(page.locator('.ownerName').nth(2)).to_contain_text('分管人 "南区" & <无脚本>')
    check_layout(page,(width,'eligible'))
    page.select_option('#boardDepartment','营业一部')
    page.select_option('#boardMetric','pay')
    page.locator('.ownerRow[data-owner="甲"] [data-step="scored"]').press('Enter')
    expect(page.locator('#boardOwner')).to_have_value('甲')
    expect(page.locator('#boardDepartment')).to_have_value('营业一部')
    expect(page.locator('#rankChart')).to_be_focused()
    expect(page.locator('.rankLine')).to_have_count(1)
    expect(page.locator('.rankLine')).to_have_attribute('data-number','001')
    page.click('.rankLine')
    expect(page.locator('.personalViz')).to_contain_text('营业一部 · 甲 · 应考名单')
    expect(page.locator('.personalViz')).to_contain_text('得分 1 人')
    page.evaluate('paintBoard()')
    expect(page.locator('#boardMonth')).to_have_value('2026-11')
    expect(page.locator('#boardDepartment')).to_have_value('营业一部')
    expect(page.locator('#boardOwner')).to_have_value('甲')
    expect(page.locator('#boardMetric')).to_have_value('pay')
    expect(page.locator('.ownerRow [data-step="scored"]')).to_have_attribute('aria-pressed','true')
    expect(page.locator('.rankLine')).to_have_attribute('data-number','001')
    page.click('[data-roster="outside"]')
    expect(page.locator('.rankLine')).to_have_attribute('data-number','002')
    expect(page.locator('#boardCount')).to_have_text('1')
    expect(page.locator('#boardMean')).to_have_text('0.00')
    expect(page.locator('.ownerCell.peak')).to_have_count(0)
    page.click('[data-roster="all"]')
    expect(page.locator('#boardCount')).to_have_text('2')
    expect(page.locator('#boardMean')).to_have_text('48.50')
    expect(page.locator('#boardMissing')).to_have_text('1')
    page.click('#allOwners')
    expect(page.locator('#boardOwner')).to_have_value('')
    expect(page.locator('#boardDepartment')).to_have_value('营业一部')
    page.click('.ownerRow[data-owner=""] .ownerName')
    expect(page.locator('.rankLine')).to_have_attribute('data-number','009')
    page.click('#allOwners')
    page.select_option('#boardMonth','2026-12')
    assert page.evaluate("boardFilter.roster==='auto'")
    expect(page.locator('#boardRoster')).to_have_count(0)
    page.evaluate("""() => {
        roleView.role='manager';
        flowState.people[5].eligibleMonths[dec]=false;
        paintBoard();
    }""")
    assert page.evaluate('hasRoster(dec)')
    expect(page.locator('#boardMissing')).to_have_text('0')
    expect(page.locator('#boardMean')).to_have_text('—')
    expect(page.locator('.rankLine')).to_have_count(0)
    page.click('[data-roster="outside"]')
    expect(page.locator('.rankLine')).to_have_attribute('data-number','006')
    check_layout(page,(width,'manager'))
    assert not errors, errors
    page.close()
    print('PASS owner drill-down, filters, eligibility and peer scope',width,flush=True)


if __name__=='__main__':
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        for width in (320,390,810,1440):
            verify(browser,width)
        browser.close()
