"""Marketing rows remain anonymous, immutable across revisions and scoped to HR."""
import json
from io import BytesIO
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright, expect
import test_learning_journey as site
from services import P
import bonus_sheet

def verify(url):
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        p=browser.new_page(viewport=dict(width=390,height=920),service_workers='block',locale='zh-CN')
        p.set_default_timeout(22000)
        expect.set_options(timeout=20000)
        errors=[]
        p.on('pageerror',lambda ex: errors.append(str(ex)))
        el=p.locator
        click=p.click
        def submit(ref,raw,replace=False,reject=False):
            click('#bonusImport')
            p.set_input_files('#bonusFile',dict(name='demo.xlsx',mimeType='application/octet-stream',buffer=raw))
            click('#auditRegister summary')
            p.fill('#auditRegister [name=ref]',ref)
            p.check('#auditRegister [name=confirmed]')
            if replace:p.check('#auditReplace input')
            with p.expect_response(lambda r:r.url==url+'/bonus-register') as saved:
                click('#saveAudit')
            assert saved.value.ok != reject, saved.value.json().get('message')
            if reject:
                expect(el('#auditRegister [role=alert]')).to_contain_text('已登记')
                click('#close')
                return
            expect(el('#dialog')).not_to_be_visible()
            return saved.value.json()['audit']
        try:
            p.goto(url+'/#desk')
            click('[data-module=incentives]')
            raw=bonus_sheet.example()
            data=submit('DEMO-AUDIT',raw)
            assert data['pending'] and data['differences']==1
            assert set(data['batchesDetail'][0]['rows'][0])=={'row','diff','above','note','missing','other','formula'}
            def role(value):
                p.select_option('#viewRole',value)
                expect(el('#viewRole')).to_be_enabled()
                expect(el('#viewRole')).to_have_value(value)
            def work():
                click('[data-work=marketing]')
            def save():
                click('#opSave')
                expect(el('#dialog')).not_to_be_visible()
            role('boss')
            click('#assignWork')
            p.select_option('#opForm select','marketing')
            save()
            role('hr')
            work()
            p.fill('[name=handler]','经办甲')
            save()
            click('[data-walk=marketing]')
            click('.auditBatch summary')
            click('[data-audit-ref]')
            p.fill('[name=proof]','AUDIT-PROOF-TEST')
            p.fill('[name=handler]','经办甲')
            click('#opSave')
            expect(el('#dialog')).not_to_be_visible()
            assert p.evaluate('flowState.audit.confirmed')==1
            submit('ANOTHER',raw,reject=True)
            assert p.evaluate('flowState.audit.pending')==1
            click('.auditBatch summary')
            click('[data-audit-ref]')
            p.fill('[name=proof]','AUDIT-EVIDENCE-TWO')
            p.fill('[name=handler]','经办甲')
            save()
            click('#toOverview')
            work()
            p.fill('[name=note]','本批两行均已核实')
            save()
            expect(el('.opTask')).to_contain_text('待验收')
            click('[data-module=incentives]')
            book=load_workbook(BytesIO(raw))
            book[bonus_sheet.SHEET]['AE3']=12345
            buf=BytesIO()
            book.save(buf)
            revised=submit('DEMO-AUDIT',buf.getvalue(),True)
            assert revised['confirmed']==0 and 'AUDIT-PROOF-TEST' in json.dumps(revised['batchesDetail'][0]['history'])
            assert '12345.00' not in json.dumps(revised)
            click('.auditBatch summary')
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            el('#marketingAudit').screenshot(path=P/'tmp'/'ops-audit.png',animations='disabled')
            p.select_option('#viewRole','boss')
            expect(el('#viewRole')).to_be_enabled()
            expect(el('.opTask')).to_contain_text('跟进中')
            expect(el('.opTask')).to_contain_text('本批两行均已核实')
            expect(el('[data-work=marketing]')).to_have_count(0)
            click('[data-module=incentives]')
            expect(el('#marketingAudit')).to_contain_text('行待核')
            assert p.evaluate('!JSON.stringify(flowState).includes("AUDIT-PROOF-TEST")&&!flowState.audit.batchesDetail')
            expect(el('#bonusImport,[data-audit-ref]')).to_have_count(0)
            assert not errors,errors
            print('PASS anonymous ledger, duplicate blocked, evidence, re-import, supervisor privacy')
        except Exception:
            print('Errors',errors,el('#dialog[open]').inner_text()[:360] if el('#dialog[open]').count() else '')
            p.screenshot(path=P/'tmp'/'audit-error.png')
            raise
        finally:
            browser.close()

if __name__=='__main__':
    site.ACTIONS={'read','audit_import','audit_answer','work_assign','work_claim','work_report'}
    site.verify=verify
    site.main()
