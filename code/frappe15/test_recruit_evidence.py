"""Use one synthetic application, preserving the interview for a walkthrough."""
from services import P
import os
os.environ['TEMP']=os.environ['TMP']=str(P/'tmp')
from playwright.sync_api import sync_playwright, expect

BASE='http://127.0.0.1:18965/'
EMAIL='sales.check@example.org'
QUOTE='曾协助销售团队核对经销商回款'
SOURCE='演示招聘申请-12-01'

def main():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=browser.new_page(viewport={'width':1366,'height':940},locale='zh-CN')
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        def guard(route):
            req=route.request
            if req.url.startswith(BASE) and (req.method=='GET' or req.url in (BASE+'demo',BASE+'view')):
                return route.continue_()
            if req.url==BASE+'flow':
                payload=req.post_data_json
                if payload['action']=='read' or (payload['action'] in ('apply','screen') and
                    payload.get('email',payload.get('id'))==EMAIL):
                    return route.continue_()
            errors.append('unexpected request')
            return route.abort()
        page.route('**/*',guard)
        page.goto(BASE+'#hiring')
        expect(page).to_have_title('HR工作台')
        page.fill('#flowSearch',EMAIL)
        def send(values):
            for k,v in values.items():
                page.fill('#flowForm [name="'+k+'"]',v)
            with page.expect_response(BASE+'flow') as response:
                page.click('#flowForm [type="submit"]')
            return response.value
        if page.locator('.personLine').count()==0:
            page.click('#addCandidate')
            res=send(dict(name='方晴',source='校园招聘',email=EMAIL,requestRef=SOURCE,
                          resume=QUOTE+'，参与整理对账单，负责客户回访。',
                          aiNote='演示分析建议核实候选人是否独立负责过回款。'))
            assert res.ok
            expect(page.locator('#dialog')).not_to_be_visible()
        page.fill('#flowSearch',EMAIL)
        expect(page.locator('.personLine')).to_have_count(1)
        expect(page.locator('#archive')).to_contain_text(SOURCE)
        if page.inner_text('#archive .badge')=='待初筛':
            page.click('#advance')
            res=send(dict(note='须进一步核实',evidence='独立完成回款'))
            assert res.status==400
            expect(page.locator('#formError')).to_contain_text('简历')
            assert send(dict(note='原文仅说明曾协助核对。面试请核实其实际职责。',evidence=QUOTE)).ok
            expect(page.locator('#dialog')).not_to_be_visible()
        page.reload()
        page.fill('#flowSearch',EMAIL)
        expect(page.locator('#archive')).to_contain_text('初筛引用的简历原文')
        expect(page.locator('#archive')).to_contain_text(QUOTE)
        page.evaluate('Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))')
        page.screenshot(path=P/'tmp'/'recruit-evidence.png',full_page=True)
        page.click('#sameRequest')
        expect(page.locator('#flowSearch')).to_have_value(SOURCE)
        expected=page.evaluate("ref=>flowState.candidates.filter(c=>c.requestRef===ref).length",SOURCE)
        expect(page.locator('#peopleList .personLine')).to_have_count(expected)
        page.click('#reuseRequest')
        expect(page.locator('[name=requestRef]')).to_have_value(SOURCE)
        for field in ('name','email','source','resume','aiNote'):
            expect(page.locator(f'#flowForm [name="{field}"]')).to_have_value('')
        page.click('#cancelEdit')
        assert not errors, errors
        browser.close()
        print('PASS 申请编号、原分析、初筛证据及人工意见按同一候选人回读')

if __name__=='__main__':
    main()
