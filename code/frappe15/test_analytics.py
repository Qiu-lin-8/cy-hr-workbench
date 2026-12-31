"""Read-only P0-3 regression: synthetic cases plus optional live role-scoped drill-down.

Run from project root using work/frappe15/env/Scripts/python.exe -B
code/frappe15/test_analytics.py [--live]. No business writes or file uploads.
"""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
import os
import sys

CODE = Path(__file__).resolve().parents[1]
TMP = CODE.parent / 'work' / 'frappe15' / 'tmp'
os.environ['TEMP'] = os.environ['TMP'] = str(TMP)
from playwright.sync_api import expect, sync_playwright

BASE = 'http://127.0.0.1:18965/'

# Exercise the actual browser module against deterministic in-memory rows. All
# dependencies in this page are local. Deliberately include equal names and zero.
FIXTURE = """
const $=id=>document.getElementById(id);
const live=$('live'), roleView={role:'hr'}, esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const btn=(id,t,cls='')=>'<button class="'+cls+'" id="'+id+'">'+t+'</button>';
const bind=(id,fn)=>{if($(id))$(id).onclick=fn};
const money=n=>String(n);
const pair=(a,b)=>'<div class="row"><span class="dim">'+a+'</span><b>'+esc(b)+'</b></div>';
function dialog(t,html){$('body').innerHTML=html;$('dialog').showModal()}
const departmentAt=(p,m)=>p.department;
const ownerAt=(p,m)=>p.owner;
const reviewAt=(p,m)=>p.reviews[m]||null;
let changes=0;
function changeMonth(m){changes++;boardFilter.month=m;paintBoard()}
function openHR(page,key){
  const p=flowState.people.find(p=>p.employee===key);
  live.innerHTML='<section id="archive">'+personInsights(p,boardFilter.month)+'</section>';
}
const nov='2026-11',dec='2026-12';
const rec={stage:'scored',score:97,rates:['100','90'],salesTarget:'100',salesActual:'150',
  payTarget:'100',payActual:'90',owner:'甲',source:'测试月报第 8 行',version:4,rule:'演示方案 v1',
  updated:'2026-11-30',history:[{stage:'reviewed',version:3,score:94,note:'原复核意见',source:'旧单据'}]};
const person=(number,department,owner,reviews,extra={})=>({
  name:'同名',employee:'HR-'+number,number,owner,department,reviews,joined:'2026-10-01',...extra
});
const flowState={people:[
  person('001','营业一部','甲',{[nov]:rec}),
  person('002','营业一部','甲',{[nov]:{...rec,stage:'published',reviewer:'测试主管',reviewedAt:'2026-11-28',
    publishedAt:'2026-11-29',effective:'2026-11-01',releases:[{month:nov,score:0,at:'2026-11-29',version:4,by:'发布人'}],score:0,salesActual:0,payActual:0,rates:['0','0']}}),
  person('003','营业二部','乙',{[nov]:{stage:'draft',score:100,rates:[100,100],appraisal:'old'}},
    {sheetHistory:[{appraisal:'old',versions:[{month:nov,batch:'outdated',salesRow:45,peopleRow:67,score:91,version:2,values:[100,90,100,93]}]}]}),
  person('004','营业二部','乙',{[nov]:{...rec,salesTarget:0}}),
  person('005','','乙',{[nov]:{stage:'planned',salesTarget:200,payTarget:100}}),
  person('006','营业一部','甲',{[nov]:rec,[dec]:{...rec,stage:'reviewed'}},{visibleMonths:[dec]}),
]};
"""


def assert_fit(page, label):
    excess = page.evaluate("""() => [...document.querySelectorAll(
      'html,header nav,.boardGrid,.statBox,#rankChart,.rankLine,.band,.metricCard,.personalViz,.pvItem,dialog[open],#metricEvidence'
      )].filter(x=>x.clientWidth && x.scrollWidth>x.clientWidth+1).map(x=>[x.id||x.className,x.scrollWidth-x.clientWidth])""")
    assert not excess, (label, excess)


def offline(browser, width):
    errors = []
    page = browser.new_page(viewport={'width': width, 'height': 850}, locale='zh-CN', reduced_motion='reduce')
    page.set_default_timeout(4000)
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.route('**/*', lambda route: route.abort())
    page.set_content('<main class="wrap"><div id="live"></div></main><dialog id="dialog"><div id="body"></div></dialog>')
    for filename in ('style.css', 'flow.css', 'archive.css', 'analytics.css'):
        page.add_style_tag(path=CODE / filename)
    page.add_script_tag(content=FIXTURE)
    page.add_script_tag(path=CODE / 'analytics.js')
    assert page.evaluate("""() => {
        const prev={...rec,stage:'published'}, now={...prev,score:92};
        const reason=x=>comparisonLimit(prev,{...now,...x});
        const p=flowState.people[0], original=p.reviews;
        p.reviews={[nov]:prev,[dec]:{...now,rule:'方案 v2'}};
        const changed=monthlyTrend(p,dec);
        p.reviews={[nov]:prev,[dec]:now};
        const valid=monthlyTrend(p,dec);
        const jan='2027-01', feb='2027-02';
        p.reviews[jan]={...prev,score:96};
        p.reviews[feb]={...prev,score:0};
        const cross=monthlyTrend(p,jan), zero=monthlyTrend(p,feb);
        delete p.reviews[jan];
        const gap=monthlyTrend(p,feb), missing=monthlyTrend(p,jan);
        p.reviews=original;
        return cross.includes('上升 4.00') && !cross.includes(feb) && zero.includes('下降 96.00') &&
          gap.includes('无上月结果') && !gap.includes('下降') && missing.includes('本月暂无有效得分') &&
          reason({salesTarget:0}) && !reason({}) && reason({disputed:true})==='反馈待核实' &&
          reason({stage:'scored'})==='两月复核未齐' && reason({score:115}) &&
          reason({criteria:[{label:'目标',weight:100}]})==='方案或指标版本不同' &&
          changed.includes('方案或指标版本不同') && !changed.includes('下降') && valid.includes('下降 5.00');
    }""")
    page.evaluate('paintBoard()')
    expect(page.locator('#boardCount')).to_have_text('3')
    expect(page.locator('#boardMissing')).to_have_text('2')
    expect(page.locator('#boardMean')).to_have_text('65.67')
    expect(page.locator('#board-published')).to_have_text('1')
    expect(page.locator('#boardReviewed')).to_have_text('0')
    expect(page.locator('.rankLine[data-number="006"]')).to_have_count(0)
    expect(page.locator('.rankLine[data-number="002"] strong')).to_have_text('0.00')
    expect(page.locator('.rankLine[data-number="004"] strong')).to_have_text('—')
    assert_fit(page, width)
    page.click('[data-band="pending"]')
    assert set(page.locator('.rankLine').evaluate_all('els=>els.map(x=>x.dataset.number)')) == {'004', '005'}
    page.click('#clearBand')
    page.select_option('#boardDepartment', '营业一部')
    expect(page.locator('#boardMean')).to_have_text('48.50')
    expect(page.locator('.rankLine')).to_have_count(2)
    page.locator('[data-band="high"]').press('Enter')
    expect(page.locator('.rankLine')).to_have_count(1)
    page.locator('.rankLine[data-number="001"]').press('Enter')
    expect(page.locator('.trendRows button')).to_have_count(1)
    expect(page.locator('.trendRow')).to_have_count(1)
    expect(page.locator('.trendRow')).to_contain_text('2026-11')
    expect(page.locator('.metricCard[data-metric="sales"]')).to_contain_text('150.00%')
    expect(page.locator('.metricCard[data-metric="sales"]')).to_contain_text('100.00%')
    expect(page.locator('.metricCard[data-metric="sales"] .over')).to_have_count(1)
    page.locator('.metricCard[data-metric="sales"]').press('Enter')
    for t in ('第 4 版', '原复核意见', '测试月报第 8 行', '本版须重新复核', '演示方案 v1'):
        expect(page.locator('#metricEvidence')).to_contain_text(t)
    assert_fit(page, 'detail')
    page.keyboard.press('Escape')
    page.evaluate('paintBoard()')
    expect(page.locator('#boardDepartment')).to_have_value('营业一部')
    expect(page.locator('[data-band="high"]')).to_have_attribute('aria-pressed','true')
    page.select_option('#boardDepartment', '营业二部')
    page.click('.rankLine[data-number="003"]')
    expect(page.locator('.metricCards')).to_contain_text('仅有封顶')
    expect(page.locator('.metricCard .targetVisual')).to_have_count(0)
    page.click('.metricAudit')
    expect(page.locator('.metricFacts')).to_contain_text('未附原始记录')
    expect(page.locator('.metricFacts')).not_to_contain_text('outdated')
    expect(page.locator('.metricFacts')).not_to_contain_text('第 45 行')
    expect(page.locator('.metricVersion').last).to_contain_text('第 45 行')
    page.keyboard.press('Escape')
    page.evaluate("metricDetail(flowState.people[1],nov,'score')")
    for item in ('测试主管', '2026-11-28', '2026-11-29', '2026-11-01', '历史发布记录', '发布人'):
        expect(page.locator('#metricEvidence')).to_contain_text(item)
    page.keyboard.press('Escape')
    page.evaluate("""() => {
        roleView.role='manager';
        flowState.people[0].visibleMonths=[nov];
        flowState.people[1].visibleMonths=[nov];
        boardFilter.department='';
        paintBoard();
    }""")
    expect(page.locator('#boardCount')).to_have_text('2')
    expect(page.locator('#boardMean')).to_have_text('48.50')
    expect(page.locator('#boardMissing')).to_have_text('0')
    expect(page.locator('#board-published')).to_have_text('1')
    page.evaluate("metricDetail(flowState.people[5],nov,'score')")
    expect(page.locator('#dialog')).not_to_be_visible()
    assert not page.evaluate("personInsights(flowState.people[5],nov)")
    expect(page.locator('#boardPeriod')).to_have_count(0)
    page.select_option('#boardDepartment', '')
    page.select_option('#boardMonth', '2026-12')
    assert page.evaluate('changes') == 1
    expect(page.locator('#boardReviewed')).to_have_text('1')
    expect(page.locator('#boardCount')).to_have_text('1')
    expect(page.locator('#boardMean')).to_have_text('97.00')
    expect(page.locator('#boardMissing')).to_have_text('0')
    expect(page.locator('#board-published')).to_have_text('0')
    page.click('.rankLine[data-number="006"]')
    expect(page.locator('.trendRows')).not_to_contain_text('2026-11')
    page.evaluate("roleView.role='employee';paintBoard()")
    expect(page.locator('.rankLine')).to_have_count(0)
    assert page.evaluate("boardRows('2026-11').length") == 0
    assert not errors, errors
    page.close()
    print('PASS analytics fixtures', width, flush=True)


def live_scopes(browser):
    """Compare each manager's read-only response with the HR month mapping."""
    api=browser.new_context(service_workers='block')
    def snapshot(role, month, person=''):
        headers={'X-HR-Demo':'1'}
        view=api.request.post(BASE+'view',headers=headers,
            data={'role':role,'month':month,'subject':person},max_redirects=0)
        assert view.ok, ('view',view.status)
        headers['X-View']=view.json()['token']
        response=api.request.post(BASE+'flow', headers=headers,data={'action':'read'},max_redirects=0)
        assert response.ok, ('flow',response.status)
        return response.json()
    try:
        months=['2026-11','2026-12','2027-01','2027-02']
        hr=snapshot('hr',months[0])
        membership={p['employee']:p.get('eligibleMonths',{}) for p in hr['people']}
        def assigned(p, m):
            if p['joined'][:7]>m or (p.get('exitMonth') and p['exitMonth']<=m):
                return ''
            changes=[a for a in p.get('assignments',[]) if a['month']<=m]
            return max(changes,key=lambda a:a['month'])['owner'] if changes else p['owner']
        owners=sorted({assigned(p,m) for p in hr['people'] for m in months}-{''})
        assert owners, '缺少可验证的演示考核人'
        for month in months:
            for name in owners:
                snapshot_for_manager=snapshot('manager',month,name)
                expected={p['employee']:[m for m in months if assigned(p,m)==name]
                          for p in hr['people'] if assigned(p,month)==name}
                visible={p['employee']:p['visibleMonths'] for p in snapshot_for_manager['people']}
                assert visible==expected, ('分管范围或历史可见月不符',month,len(visible),len(expected))
                assert not snapshot_for_manager['candidates']
                assert set(snapshot_for_manager.get('rosterMonths',[]))=={
                    m for emp in expected for m in expected[emp] if m in membership[emp]}
                for p in snapshot_for_manager['people']:
                    assert p.get('eligibleMonths',{})=={m:v for m,v in membership[p['employee']].items()
                                                        if m in p['visibleMonths']}
                    if months[0] not in p['visibleMonths']:
                        assert not any(p.get(key) for key in ('legacyScores','legacyReview','legacyGoals','sheetHistory'))
                    for key in ('assignments','positions'):
                        assert all(a['month'] in p['visibleMonths'] for a in p[key])
                    assert all(t['day'][:7] in p['visibleMonths'] for t in p['training'])
                    assert all(period['reviewer']==name for period in p['periods'])
                    assert all(not entry.get('history') for entry in p['assignments'])
                for r in snapshot_for_manager['reviews']:
                    assert r['month'] in expected[r['employee']]
                print('PASS manager history',month,len(visible),'visible',flush=True)
    finally:
        api.close()


def check_roster(page, data, month, people):
    """Verify every denominator before switching to the original full-roster checks."""
    expect(page.locator('#boardMonth')).to_have_value(month)
    loaded=month in data.get('rosterMonths',[])
    if loaded:
        expect(page.locator('[data-roster="auto"]')).to_have_attribute('aria-pressed','true')
    else:
        expect(page.locator('#boardRoster')).to_have_count(0)
    scores={r['employee']:r.get('score') for r in data['reviews'] if r['month']==month}
    if month=='2026-11':
        scores.update({k:p['legacyReview']['score'] for k,p in people.items() if p['legacy'] and p['legacyReview']})
    scopes=[('auto',True),('outside',False)] if loaded else []
    for scope,target in [*scopes,('all',None)]:
        ids={k for k,p in people.items() if target is None or p['eligibleMonths'].get(month) is target}
        if loaded:
            button=page.locator(f'[data-roster="{scope}"]')
            expect(button.locator('b')).to_have_text(str(len(ids)))
            if scope!='auto':
                button.click()
        values=[Decimal(str(scores[k])) for k in ids if scores.get(k) not in ('',None)]
        mean=str((sum(values)/len(values)).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) if values else '—'
        expect(page.locator('#boardCount')).to_have_text(str(len(values)))
        expect(page.locator('#boardMean')).to_have_text(mean)
        expect(page.locator('#boardMissing')).to_have_text(str(len(ids)-len(values)))
        assert sorted(page.locator('.rankLine').evaluate_all('els=>els.map(e=>e.dataset.employee)'))==sorted(ids)
    return len(values)


def manager_board(page):
    """Compare rendered totals with the fresh response for each selected month."""
    page.select_option('#viewRole', 'manager')
    page.wait_for_selector('#subjectForm')
    for month in ('2026-11', '2026-12', '2027-01', '2027-02'):
        with page.expect_response(lambda r: r.url==BASE+'flow' and r.request.post_data_json.get('action')=='read') as call:
            if month=='2026-11':
                page.click('#dashboard')
            else:
                page.select_option('#boardMonth', month)
        data=call.value.json()
        people={p['employee']:p for p in data['people'] if month in p['visibleMonths']}
        scored=check_roster(page,data,month,people)
        expect(page.locator('#boardPeriod')).to_have_count(0)
        ranked=page.locator('.rankLine').evaluate_all('els=>els.map(e=>e.dataset.employee)')
        for i,employee in enumerate(ranked):
            page.locator('.rankLine').nth(i).click()
            expect(page.locator('.analyticsPerson')).to_have_attribute('data-person-id',employee)
            expected=[m for m in people[employee]['visibleMonths'] if m<=month]
            expect(page.locator('.trendRows .trendRow > span:first-child')).to_have_text(expected)
            page.click('#backBoard')
            expect(page.locator('#boardMonth')).to_have_value(month)
        print('PASS manager dashboard',month,scored,'scored of',len(people),flush=True)


def live(browser, width):
    blocked, errors = [], []
    page = browser.new_page(viewport={'width': width, 'height': 850}, locale='zh-CN', service_workers='block')
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(30000)

    def guard(route):
        req = route.request
        if req.method == 'GET' and req.url.startswith(BASE):
            return route.continue_()
        if req.method == 'POST':
            if req.url in (BASE+'view', BASE+'demo'):
                return route.continue_()
            if req.url == BASE+'flow' and req.post_data_json.get('action') in ('read', 'detail'):
                return route.continue_()
        blocked.append(req.url.split('?')[0])
        route.abort()

    page.route('**/*', guard)
    with page.expect_response(lambda r: r.url==BASE+'flow' and r.request.post_data_json.get('action')=='read') as call:
        page.goto(BASE+'#dashboard')
    page.wait_for_selector('#boardDepartment')
    data=call.value.json()
    check_roster(page,data,'2026-11',{p['employee']:p for p in data['people'] if p['joined'][:7]<='2026-11'})
    assert_fit(page, 'actual dashboard')
    page.select_option('#boardMetric', 'sales')
    assert_fit(page, 'sort')
    page.click('[data-band="high"]')
    shown = page.locator('[data-band="high"] b').inner_text().split()[0]
    expect(page.locator('#rankChart [data-number]')).to_have_count(int(shown))
    page.click('#clearBand')
    line = page.locator('.rankLine:not(.missing)').first
    key = line.get_attribute('data-number')
    line.press('Enter')
    expect(page.locator('#archive')).to_contain_text(key)
    page.locator('#archive .metricCard[data-metric="sales"]').press('Enter')
    expect(page.locator('#metricEvidence')).to_contain_text(key)
    assert_fit(page, 'actual proof')
    page.keyboard.press('Escape')
    page.click('#backBoard')
    expect(page.locator('#boardMetric')).to_have_value('sales')
    if width==1440:
        manager_board(page)
    assert not (blocked or errors), (blocked, errors)
    page.close()
    print('PASS analytics read-only local UI', width, flush=True)


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='chrome', headless=True, args=['--disable-background-networking'])
        for width in [320, 390, 810, 1440]:
            offline(browser, width)
        if '--live' in sys.argv:
            live_scopes(browser)
            for width in [390, 1440]:
                live(browser, width)
        browser.close()
