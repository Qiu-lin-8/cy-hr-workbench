"""Read-only local validation across roles, screens and HR-only workbook routes."""
from playwright.sync_api import expect, sync_playwright
from services import P
import requests

ROOT='http://127.0.0.1:18965'
def check_access():
    session=requests.Session()
    session.trust_env=False
    session.headers['X-HR-Demo']='1'
    for role in ('employee','manager','boss','hr'):
        v=session.post(ROOT+'/view',json=dict(role=role,subject='S031',month='2026-12'),timeout=15)
        session.headers['X-View']=v.json()['token']
        t=session.get(ROOT+'/bonus-template',timeout=15)
        c=session.post(ROOT+'/bonus-check',data=t.content,timeout=15)
        if role=='hr':
            assert t.ok and c.ok and c.json()['total']==4 and c.json()['differences']==1
            assert session.post(ROOT+'/flow',json={'action':'audit_import'},timeout=15).status_code==400
            v=session.post(ROOT+'/view',json=dict(role='hr',month='2026-11'),timeout=15)
            session.headers['X-View']=v.json()['token']
            stale=session.post(ROOT+'/bonus-register',json={'ticket':c.json()['ticket']},timeout=15)
            assert stale.status_code==400 and '已过期' in stale.json()['message']
            bad=session.post(ROOT+'/bonus-check',data=b'bad',timeout=15)
            assert bad.status_code==400
        else:
            assert t.status_code==c.status_code==403
    print('PASS HR-only original sheet, invalid upload',flush=True)

def check(browser,w):
    p=browser.new_page(viewport={'width':w,'height':960},locale='zh-CN',reduced_motion='reduce' if w<540 else 'no-preference')
    p.set_default_timeout(13000)
    errors=[]
    p.on('pageerror',lambda e:errors.append(str(e)))
    p.on('request',lambda req:errors.append('external resource') if not req.url.startswith((ROOT,'blob:')) else None)
    clk=p.click
    el=p.locator
    def fit(label,shot=False):
        p.evaluate('Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))')
        assert not errors, errors
        if shot:
            p.mouse.move(0,0)
            p.screenshot(path=P/'tmp'/('hub-'+str(w)+'-'+label+'.png'),full_page=True,animations='disabled')
        excess=p.evaluate("""()=>['html','header .top','.hubRail','#dialog[open]','#moduleDetail','.brand','.hubList','.incPanel','.hubOverview'].map(s=>[s,document.querySelector(s)]).filter(([s,x])=>x&&x.scrollWidth>x.clientWidth+2).map(([s,x])=>[s,x.scrollWidth-x.clientWidth])""")
        assert not excess,(w,label,excess)
    def switch(role):
        p.select_option('#viewRole',role)
        expect(el('#viewRole')).to_be_enabled()
        expect(el('#viewRole')).to_have_value(role)
    def nav(key):
        clk('[data-module="'+key+'"]')
        expect(el('#moduleDetail')).to_be_visible()
        fit(key,w in [1440,390])
    try:
        p.goto(ROOT+'/#desk')
        expect(el('.hubTile')).to_have_count(6)
        assert p.title()=='HR工作台'
        expect(el('.regionText')).to_contain_text('河南省代理')
        if (P.parents[1]/'assets'/'SUPOR-logo-orange.png').is_file():
            assert el('.regionLogo img').evaluate('async x=>{await x.decode();return x.naturalWidth>50}')
        else:
            expect(el('.regionLogo b')).to_be_visible()
        fit('hr',True)
        for key in ['staffing','hiring','training','relations','performance','incentives']:nav(key)
        clk('#bonusImport')
        with p.expect_download() as ev:clk('#bonusTemplate')
        p.set_input_files('#bonusFile',dict(name='demo.xlsx',mimeType='application/octet-stream',buffer=ev.value.path().read_bytes()))
        expect(el('[data-bonus-row]')).to_have_count(4)
        clk('#bonusDiff')
        expect(el('[data-bonus-row]:visible')).to_have_count(1)
        expect(el('#bonusResults')).to_contain_text('130')
        fit('sheet',w in [1440,390])
        clk('#close')
        switch('boss')
        expect(el('#live h1')).to_have_text('人力总览')
        fit('boss',True)
        clk('#monthlyBrief')
        expect(el('[data-brief]')).to_have_count(6)
        fit('brief',w in (1440,390))
        with p.expect_download() as report: clk('#briefExport')
        md=report.value.path().read_text(encoding='utf-8')
        assert '六模块进展' in md and '同一方案' in md and '激励' in md
        short=p.evaluate("flowState.staffing.plans.filter(x=>x.gap>0).map(x=>[x.department,x.role,x.gap])")
        for dept,role,qty in short:
            assert dept+' · '+role+' 缺 '+str(qty)+' 人' in md
        assert '计划内待到岗' in md and '人待复查' in md
        assert not any(x in md for x in ('860.00','S031','许宁','DEMO-J08','安琪','DEMO-ZH'))
        if w==1440:(P/'tmp'/'management-brief.md').write_text(md,encoding='utf-8')
        clk('#close')
        expect(el('#bonusImport')).to_have_count(0)
        targets=p.evaluate("compareScores(boardRows(roleView.month,'auto'))")
        assert sum(len(v) for v in targets.values())==p.evaluate("boardRows(roleView.month,'auto').length")
        for k,v in targets.items():
            if not v:continue
            clk('[data-hub-list="'+k+'"]')
            expect(el('[data-hub-emp]')).to_have_count(len(v))
            fit('movement')
            clk('#close')
        if el('.unitCard').count():
            el('.unitCard').first.click()
            fit('unit',w==390)
            clk('#unitPlan')
            expect(el('#staffingPanel')).to_be_visible()
        nav('incentives')
        expect(el('#incentiveNew,#bonusImport')).to_have_count(0)
        clk('#brandHome')
        expect(el('#live h1')).to_have_text('人力总览')
        expect(el('#moduleDetail')).to_have_count(0)
        expect(el('#viewRole')).to_have_value('boss')
        clk('#dashboard')
        expect(el('#boardBasis')).to_be_visible()
        assert el('.rankLine i').evaluate_all("els=>els.every(e=>e.textContent==='—')")
        el('#boardBasis').select_option(index=1)
        expect(el('.rankLine')).not_to_have_count(0)
        assert p.evaluate("new Set([...document.querySelectorAll('.rankLine')].map(b=>evaluationBasis(reviewAt(flowState.people.find(x=>x.employee===b.dataset.employee),roleView.month)))).size===1")
        assert el('.rankLine i').evaluate_all("els=>els.some(e=>e.textContent==='1')")
        fit('scheme',w in (1440,390))
        switch('employee')
        expect(el('#monthlyBrief,#assignWork,#payCsv,#openMovement')).to_have_count(0)
        expect(el('.hubRail')).to_have_count(0)
        expect(el('#live h1')).to_have_text('我的档案')
        print('PASS',w, {k:len(v) for k,v in targets.items()},flush=True)
    except Exception:
        p.screenshot(path=P/'tmp'/f'hub-{w}-error.png',full_page=True)
        print('Browser errors', errors, flush=True)
        raise
    finally:p.close()

if __name__=='__main__':
    check_access()
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        for w in (1440,390,320,920,1101):
            check(b,w)
        b.close()
