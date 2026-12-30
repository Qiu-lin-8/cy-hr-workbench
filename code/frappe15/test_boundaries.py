"""Check source-cell mismatches, offline fallback and closed access with no persistent writes."""
from io import BytesIO
from pathlib import Path
import os,sys
from services import P
os.environ['TEMP']=os.environ['TMP']=str(P/'tmp')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import core
from playwright.sync_api import sync_playwright,expect

URL='http://127.0.0.1:18965/'
if __name__=='__main__':
    b=core.load_workbook(BytesIO(core.example(True)))
    b['月度经营']['B1']='销售主管'
    try:
        core.parse(core.saved(b))
        raise AssertionError('主管汇总缺少明细，应拒绝')
    except ValueError as e:
        assert '主管汇总' in str(e)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=browser.new_page(viewport={'width':390,'height':850},locale='zh-CN',reduced_motion='reduce')
        page.set_default_timeout(12000)
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.route(URL+'flow',lambda route:route.fulfill(status=503,json={'message':'演练断连'}))
        page.goto(URL)
        expect(page.locator('#retry')).to_be_visible()
        expect(page.locator('#live')).to_contain_text('表格复核仍可独立使用')
        page.click('#home')
        page.click('#load')
        with page.expect_download() as dl:
            page.click('a[href="/compare.xlsx"]')
        raw=dl.value.path().read_bytes()
        assert core.calculate(core.parse(raw),70)['rows'][0]['scoreDelta']=='1.50'
        page.click('#compare')
        expect(page.locator('#detail')).to_contain_text('原表得分 · G2')
        expect(page.locator('#detail')).to_contain_text('+1.50')
        expect(page.locator('#confirm')).to_have_count(0)
        page.click('#issues')
        expect(page.locator('#evBatch')).to_contain_text('月度经营 G2')
        expect(page.locator('#evBatch')).to_contain_text('+1.50')
        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
        page.screenshot(path=P/'tmp'/'source-comparison.png',full_page=True,animations='disabled')
        page.click('#close')
        with page.expect_download() as report:
            page.click('#save')
        out=core.load_workbook(report.value.path()) if report.value.path().suffix=='.xlsx' else core.load_workbook(BytesIO(report.value.path().read_bytes()))
        assert out.active['R2'].value==1.5 and out.active['F2'].value=='待核查'
        page.unroute(URL+'flow')
        page.click('#desk')
        expect(page.locator('#queueTitle')).to_be_visible()
        page.select_option('#viewRole','employee')
        expect(page.locator('.selfGrid')).to_be_visible()
        page.reload()
        expect(page.locator('.selfGrid')).to_be_visible()
        expect(page.locator('#viewRole')).to_have_value('employee')
        expect(page.locator('#home')).not_to_be_visible()
        page.select_option('#viewRole','hr')
        expect(page.locator('#queueTitle')).to_be_visible()
        # Simulate a failed publish before it reaches the backend. Never send any writes.
        blocked=[]
        def unavailable(route):
            payload=route.request.post_data_json
            if payload['action']=='read':
                return route.continue_()
            blocked.append(payload['action'])
            return route.fulfill(status=503,json={'message':'服务不可用，未保存'})
        page.route(URL+'flow',unavailable)
        page.select_option('#deskMonth','2026-12')
        page.locator('.stageChoices [data-desk="reviewed"]').click()
        page.locator('[data-task]').filter(has_text='0108').click()
        expect(page.locator('#archive')).to_contain_text('唐宁')
        page.click('#publishReview')
        page.click('#releaseNow')
        expect(page.locator('#decisionError')).to_contain_text('未保存')
        page.click('#close')
        expect(page.locator('#archive .badge')).to_have_text('已复核')
        assert blocked==['publish'],blocked
        page.click('#hiring')
        page.fill('#flowSearch','方晴')
        expect(page.locator('#archive')).to_contain_text('方晴')
        page.locator('#archive [data-assist=questions]').click()
        page.locator('#flowForm .asPrompt').first.fill('请说明本人实际负责的工作。')
        page.locator('#flowForm [type=submit]').click()
        expect(page.locator('#formError')).to_contain_text('未保存')
        assert blocked==['publish','questions'],blocked
        assert not errors,errors
        print('PASS 主管汇总拦截、模拟后台断连、分差原值/清单/导出、恢复读取及员工刷新不越权')
        browser.close()
