"""Use the rollback-only site and local Chrome to verify cross-year navigation and selected carry."""
from playwright.sync_api import sync_playwright, expect
from services import P
import test_learning_journey as site

DEC,JAN,FEB='2026-12','2027-01','2027-02'

def verify(url):
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        p=browser.new_page(viewport=dict(width=1440,height=980),service_workers='block',locale='zh-CN',reduced_motion='reduce')
        p.set_default_timeout(25000)
        expect.set_options(timeout=18000)
        p.on('pageerror',lambda exc:errors.append(str(exc)))
        p.on('request',lambda r:errors.append('External request') if not r.url.startswith((url,'blob:')) else None)
        el=p.locator
        click=p.click
        def submit(action):
            with p.expect_response(lambda r: r.url==url+'/flow' and r.request.post_data_json['action']==action) as reply:
                click('#opSave')
            assert reply.value.ok,reply.value.json().get('message')
            expect(el('#dialog')).not_to_be_visible()
            return reply.value.json()
        def select(selector,val):
            p.select_option(selector,val)
            expect(el('#viewRole')).to_be_enabled()
            expect(el(selector)).to_have_value(val)
        def shot(name):
            assert not errors,errors
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.screenshot(path=P/'tmp'/('rollover-'+name+'.png'),animations='disabled')
        try:
            p.goto(url+'/#desk')
            expect(el('#deskMonth')).to_have_value(DEC,timeout=60000)
            expect(el('#deskMonth option')).to_have_text(['2026 年 11 月','2026 年 12 月','2027 年 1 月','2027 年 2 月'])
            select('#viewRole','boss')
            click('#assignWork')
            p.select_option('#opForm [name=topic]','bonus')
            submit('work_assign')
            select('#deskMonth',FEB)
            click('#assignWork')
            expect(el('[name=due]')).to_have_value('2027-02-28')
            expect(el('[name=due]')).to_have_attribute('max','2027-02-28')
            click('#close')
            click('.opEarlier summary')
            expect(el('.opEarlier')).to_contain_text('核清激励')
            el('.opEarlier').scroll_into_view_if_needed()
            shot('previous')
            click('#monthlyBrief')
            with p.expect_download() as file:
                click('#briefExport')
            md=file.value.path().read_text(encoding='utf-8')
            assert '往月未验收交办' in md and '2026-12 · 核清激励' in md
            click('#close')
            click('[data-prior-topic=bonus]')
            expect(el('#deskMonth')).to_have_value(DEC)
            expect(el('[data-topic=bonus]')).to_be_focused()
            print('PASS February deadline, previous assignment and December origin',flush=True)
            select('#viewRole','hr')
            select('#deskMonth',JAN)
            click('[data-module=staffing]')
            click('[data-plan-action=carry]')
            slots=el('[name=slot]')
            expect(slots).to_have_count(3)
            slots.first.check()
            slots.last.check()
            p.fill('[name=reference]','DEMO-JAN-VERIFY')
            p.check('[name=confirmed]')
            p.set_viewport_size(dict(width=390,height=900))
            expect(el('#carryTotal')).to_contain_text('已选 2 个岗位')
            shot('budget')
            current=submit('staffing_carry')['staffing']
            assert len(current['plans'])==2 and len(current['priorBudgets'])==1
            assert len(current['requests'])==1 and current['requests'][0]['carried']
            p.reload()
            expect(el('#deskMonth')).to_have_value(JAN)
            click('[data-module=staffing]')
            expect(el('.spCard')).to_have_count(2)
            select('#deskMonth',DEC)
            expect(el('.spCard')).to_have_count(3)
            print('PASS two selected positions, one carried application, preserved December plan, mobile reload',flush=True)
            select('#deskMonth',FEB)
            click('#employees')
            p.fill('#flowSearch','0012')
            expect(el('#whichMonth')).to_have_value(FEB)
            expect(el('#archive')).to_contain_text('杨澄')
            expect(el('#assignOwner')).to_contain_text(FEB)
            click('#addTraining')
            expect(el('[name=day]')).to_have_attribute('max','2027-02-28')
            click('#close')
            select('#whichMonth',JAN)
            expect(el('#archive')).to_contain_text('杨澄')
            expect(el('[data-career-action=review][data-ref="2027-02"]')).to_have_count(0)
            assert not errors,errors
            print('PASS archive and effective owner, dates and history',flush=True)
            select('#viewRole','boss')
            click('#dashboard')
            expect(el('[data-board-period]')).to_have_count(4)
            expect(el('[data-board-period="2026-12"]')).to_contain_text('6 / 12')
            expect(el('[data-board-period="2027-01"]')).to_contain_text('0 / 12')
            expect(el('[data-board-period="2027-01"]')).to_contain_text('尚无考评')
            click('[data-board-period="2026-12"]')
            expect(el('#boardMonth')).to_have_value(DEC)
            expect(el('#boardCount')).to_have_text('7')
            expect(el('[data-board-period="2026-12"]')).to_have_attribute('aria-current','true')
            expect(el('#boardReviewed')).to_have_text('2')
            expect(el('.statBox[data-scope=reviewed]')).to_contain_text('复核待发布')
            expect(el('#board-published')).to_have_text('4')
            click('.statBox[data-scope=reviewed]')
            expect(el('.rankLine')).to_have_count(2)
            click('.statBox[data-scope=reviewed]')
            expect(el('.rankLine')).to_have_count(12)
            el('#reviewPeriods').evaluate("e=>e.scrollIntoView({block:'center'})")
            shot('month-mobile')
            p.set_viewport_size(dict(width=1440,height=960))
            p.evaluate('scrollTo(0,0)')
            shot('month-board')
            select('#viewRole','manager')
            click('#dashboard')
            expect(el('#boardMonth')).to_be_visible()
            expect(el('[data-board-period]')).to_have_count(0)
            select('#viewRole','hr')
            click('#desk')
            select('#deskMonth',JAN)
            click('#manageRoster')
            with p.expect_download() as book:
                click('#rosterTemplate')
            p.set_input_files('#rosterFile',dict(name='roster.xlsx',mimeType='application/octet-stream',buffer=book.value.path().read_bytes()))
            expect(el('#rosterConfirm')).to_contain_text('确认应考 3 人')
            click('#rosterConfirm')
            expect(el('#dialog')).not_to_be_visible()
            click('#dashboard')
            expect(el('[data-board-period="2027-01"]')).to_contain_text('0 / 3')
            expect(el('[data-board-period="2027-02"]')).to_contain_text('0 / 12')
            click('#employees')
            p.fill('#flowSearch','0012')
            expect(el('#whichMonth')).to_have_value(JAN)
            expect(el('#assignOwner')).to_be_visible(timeout=3500)
            click('#assignOwner')
            expect(el('#flowForm')).to_contain_text('请重新核对 2027-01 应考名单')
            p.fill('#flowForm [name=owner]','跨年主管')
            p.fill('#flowForm [name=reason]','联测换岗原单')
            click('#flowForm button[type=submit]')
            expect(el('#dialog')).not_to_be_visible()
            expect(el('#archive')).to_contain_text('跨年主管')
            click('#desk')
            click('#manageRoster')
            expect(el('#rosterCurrent')).to_contain_text('1 人的档案或考核关系有变')
            expect(el('#rosterCurrent')).to_contain_text('原表考核人 杨澄')
            expect(el('#rosterCurrent')).to_contain_text('当月生效 跨年主管，需核对')
            print('PASS monthly roster coverage, reassignment reminder, preserved roster and mismatch',flush=True)
            p.wait_for_load_state('networkidle')
            assert not errors,errors
            print('PASS monthly coverage, draft exclusion, missing months, manager scope and mobile drill-down')
        except Exception:
            p.screenshot(path=P/'tmp'/'rollover-error.png')
            print('Errors',errors,el('#dialog[open]').inner_text()[:200] if el('#dialog[open]').count() else '',flush=True)
            raise
        finally:
            browser.close()

if __name__=='__main__':
    site.ACTIONS={'read','staffing_carry','work_assign','roster_preview','roster_confirm','assign'}
    site.verify=verify
    site.main()
