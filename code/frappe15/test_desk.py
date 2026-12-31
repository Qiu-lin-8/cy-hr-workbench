"""Read-only Chrome acceptance. Each browser view receives an independently scoped projection."""
import os
from services import P
from playwright.sync_api import expect,sync_playwright

os.environ['TEMP']=os.environ['TMP']=str(P/'tmp')
URL='http://127.0.0.1:18965/'
def check(browser,width):
    page=browser.new_page(viewport=dict(width=width,height=960),locale='zh-CN',
                         reduced_motion='reduce' if width<=390 else 'no-preference')
    page.set_default_timeout(12000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def shot(name):
        page.evaluate("Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))")
        page.screenshot(path=P/'tmp'/f'roles-{width}-{name}.png',full_page=True,animations='disabled')
        space=page.evaluate("document.documentElement.scrollWidth - innerWidth")
        assert space<=1,(name,width,space)
        assert not errors,errors
    def switch(role,title):
        page.select_option('#viewRole',role)
        expect(page.locator('.deskHead h1')).to_have_text(title)
        expect(page.locator('#deskMonth')).to_have_value('2026-12')
        expect(page.locator('#viewRole')).to_be_enabled()
    try:
        page.goto(URL)
        expect(page.locator('#queueTitle')).to_be_visible()
        shot('hr')
        page.click('[data-desk="issues"]')
        page.locator('[data-task]').filter(has_text='0034').click()
        expect(page.locator('#detail')).to_contain_text('缺少')
        expect(page.locator('#detail')).to_contain_text('第 5 行')
        page.click('#desk')
        expect(page.locator('#queueTitle')).to_contain_text('月报待核查')
        switch('boss','人力总览')
        shot('boss')
        page.locator('.stageChoices [data-desk="published"]').click()
        page.locator('[data-task]').filter(has_text='0126').click()
        expect(page.locator('#archive')).to_contain_text('98.50')
        expect(page.locator('#correct,#doScore,#publishReview,#home')).not_to_be_visible()
        page.click('#backBoard')
        expect(page.locator('#queueTitle')).to_contain_text('已发布')
        switch('manager','团队待办')
        expect(page.locator('.taskRows')).not_to_contain_text('0012')
        shot('manager')
        page.fill('#subject','杨澄')
        page.press('#subject','Enter')
        page.locator('[data-task]').filter(has_text='0012').click()
        expect(page.locator('#doScore')).to_be_visible()
        expect(page.locator('#correct')).to_have_count(0)
        expect(page.locator('#whichMonth option')).to_have_text(['2027-02','2027-01','2026-12'])
        shot('manager-detail')
        page.click('#backBoard')
        switch('employee','我的档案')
        expect(page.locator('#live')).to_contain_text('98.50')
        expect(page.locator('#monthly')).not_to_contain_text('林悦')
        page.locator('.pubLog summary').click()
        expect(page.locator('#live')).to_contain_text('97.00')
        shot('employee')
        page.fill('#subject','0012')
        page.press('#subject','Enter')
        expect(page.locator('#live')).to_contain_text('未发布')
        expect(page.locator('#live')).not_to_contain_text('93.00')
        expect(page.locator('#live')).not_to_contain_text('91.70')
        assert not page.locator('nav button:visible:not(#desk)').count()
        page.goto(URL+'#reviews')
        expect(page.locator('.deskHead h1')).to_have_text('我的档案')
        switch('hr','人事工作台')
        page.click('#employees')
        page.fill('#flowSearch','0126')
        expect(page.locator('#archive')).to_contain_text('渠道销售部')
        page.locator('[data-career-person] summary').first.click()
        shot('timeline')
        page.click('#origin')
        expect(page.locator('#archive')).to_contain_text('未独立带队')
        shot('interview')
        print('PASS',width,'HR、管理层、主管、员工、换人、来源、发布历史、档案及面试',flush=True)
    except Exception:
        print('ERRORS',errors,flush=True)
        page.screenshot(path=P/'tmp'/f'roles-{width}-error.png',full_page=True)
        raise
    finally: page.close()

if __name__=='__main__':
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        for width in (1440,390,320,920):
            check(b,width)
        b.close()
