"""Live, isolated HR batch. Only reads the Frappe demo database."""
import os

from services import P
import requests
from playwright.sync_api import expect, sync_playwright

BASE='http://127.0.0.1:18965'
os.environ['TEMP']=os.environ['TMP']=str(P/'tmp')


def api():
    with requests.Session() as s:
        s.trust_env=False
        s.headers['X-HR-Demo']='1'
        def post(path,body=None,status=200,raw=False):
            r=s.post(BASE+'/'+path,timeout=35,**({'data':body} if raw else {'json':body}))
            assert r.status_code==status,(path,r.status_code,r.text[:130])
            return r.json()
        def view(role):
            s.headers['X-View']=post('view',dict(role=role,month='2026-11',subject='0012'))['token']
        view('hr')
        x=post('demo')
        s.headers['X-Batch']=x['batch']
        for keys in ([1,3],[1,1],[True,1],[2,1000],[],[2,None]):
            post('review-many',dict(keys=keys,version=0),400)
            assert post('resume')==x
        scope=post('review-check')
        assert scope['version']==0, 'Use the initial demo without an active November roster'
        post('review-many',dict(keys=[0,2],version=1),400)
        changed=post('review-many',dict(keys=[0,2],version=0))
        assert [r['emp'] for r in changed['rows'] if r['reviewed']]==['0012','0021']
        post('review-many',dict(keys=[1,2],version=0),400)
        assert post('resume')==changed
        good=s.get(BASE+'/fixed.xlsx').content
        assert 'batch' not in post('import-preview',good,raw=True)
        post('import-preview',b'broken',400,True)
        assert post('resume')==changed
        sheet=s.get(BASE+'/roster-template').content
        preview=post('roster-preview',sheet,raw=True)
        assert len(preview['rows'])==3 and preview['month']=='2026-11'
        post('roster-confirm',dict(ticket='bogus'),400)
        post('flow',dict(action='roster_confirm',rows=preview['rows'],month='2026-11'),400)
        view('employee')
        assert s.get(BASE+'/roster-template').status_code==403
        for path in ['roster-preview','roster-confirm','import-preview','review-check','review-many','resume']:
            post(path,{},403)
        assert 'rosterHistory' not in post('flow',dict(action='read'))
        view('hr')
        post('roster-confirm',dict(ticket=preview['ticket']),400)
        assert post('resume')==changed
        post('weight',75)
        post('review-many',dict(keys=[1],version=0),400)
    print('PASS atomic selection, preview rollback, role scope, roster tickets and stale batch',flush=True)


def browser():
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        page=b.new_page(viewport=dict(width=1440,height=1000),locale='zh-CN')
        page.set_default_timeout(24000)
        alerts=[]
        page.on('pageerror',lambda e:alerts.append(str(e)))
        page.goto(BASE+'/#home')
        page.click('#batchReview')
        expect(page.locator('#bulkRows input')).to_have_count(4)
        expect(page.locator('#bulkOK')).to_be_disabled()
        page.check('#bulkAll')
        page.click('#bulkBack')
        expect(page.locator('.tile.done b, .tile[data-filter=done] b')).to_have_text('0')
        page.fill('#search','林悦')
        page.click('#batchReview')
        expect(page.locator('#bulkRows input')).to_have_count(2)
        page.check('#bulkAll')
        for width in [1440,320,390]:
            page.set_viewport_size(dict(width=width,height=900))
            assert page.eval_on_selector('#dialog','e=>e.scrollWidth<=e.clientWidth')
            page.screenshot(path=P/'tmp'/f'bulk-{width}.png',animations='disabled')
        page.click('#bulkOK')
        done=page.locator('.tile[data-filter=done] b')
        expect(done).to_have_text('2')
        assert page.evaluate("JSON.stringify(sessionStorage).includes('林悦')") is False
        page.reload()
        expect(done).to_have_text('2')
        expect(page.locator('.tile[data-filter=flag] b')).to_have_text('3')
        page.select_option('#viewRole','employee')
        expect(page.locator('.deskHead h1')).to_have_text('我的档案')
        page.reload()
        expect(page.locator('.deskHead h1')).to_have_text('我的档案')
        expect(page.locator('#monthly')).not_to_contain_text('林悦')
        page.select_option('#viewRole','hr')
        page.click('#home')
        expect(done).to_have_text('2')
        with page.expect_download() as capture:
            page.click('#save')
        assert capture.value.suggested_filename.endswith('.xlsx')
        good=page.request.get(BASE+'/fixed.xlsx').body()
        def pick():
            page.click('#load')
            page.set_input_files('#file',dict(name='fixed.xlsx',mimeType='application/octet-stream',buffer=good))
            expect(page.locator('#replaceConfirm')).to_be_visible()
        pick()
        for width in (390,1440):
            page.set_viewport_size(dict(width=width,height=940))
            assert page.eval_on_selector('#dialog','el=>el.scrollWidth<=el.clientWidth')
            page.screenshot(path=P/'tmp'/f'replace-{width}.png',animations='disabled')
        page.click('#replaceCancel')
        expect(done).to_have_text('2')
        pick()
        page.click('#replaceConfirm')
        expect(done).to_have_text('0')
        expect(page.locator('#batch')).to_contain_text('本地导入')
        page.click('#confirm')
        expect(done).to_have_text('1')
        page.reload()
        expect(done).to_have_text('1')
        expect(page.locator('#batch')).to_contain_text('本地导入')
        page.evaluate("""()=>{const w=JSON.parse(sessionStorage.getItem('hr.work'));
          w.activeBatch='X'.repeat(32);sessionStorage.setItem('hr.work',JSON.stringify(w))}""")
        page.reload()
        expect(page.locator('#batchNotice')).to_contain_text('已失效')
        expect(page.locator('#batch')).to_contain_text('虚构样例')
        # Navigation while the initial workbook is loading must not be undone by a late response.
        late=b.new_page()
        held=[]
        late.route(BASE+'/demo',lambda route:held.append(route))
        with late.expect_request(BASE+'/demo'):
            late.goto(BASE+'/#home')
        late.click('#desk')
        late.wait_for_selector('#queueTitle')
        held[0].continue_()
        expect(late.locator('#viewRole')).to_be_enabled()
        assert late.evaluate("!switching && !busy && !!data")
        assert late.url.endswith('#desk'),late.url
        assert not alerts,alerts
        b.close()
    print('PASS 1440/320/390 selection, reload, role change, actual file replacement and expired batch')


if __name__=='__main__':
    api()
    browser()
