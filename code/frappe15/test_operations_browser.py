"""Chrome and real Frappe, rollback including the full JSON content. Dedicated v1.3 sample only."""
from playwright.sync_api import sync_playwright, expect
import test_learning_journey as site
from services import P

def verify(url):
    errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='chrome',headless=True,args=['--disable-background-networking'])
        p=browser.new_page(viewport=dict(width=1440,height=985),service_workers='block',locale='zh-CN')
        p.set_default_timeout(25000)
        expect.set_options(timeout=20000)
        p.on('pageerror',lambda ex: errors.append(str(ex)))
        p.on('request',lambda r:errors.append('external') if not r.url.startswith((url,'blob:')) else None)
        el=p.locator
        click=p.click
        def shot(name):
            assert p.evaluate('document.documentElement.scrollWidth<=innerWidth')
            p.screenshot(path=P/'tmp'/('ops-'+name+'.png'),full_page=True,animations='disabled')
        def save(action,button='#opSave'):
            with p.expect_response(lambda r:r.url==url+'/flow' and r.request.post_data_json.get('action')==action) as sent:
                click(button)
            r=sent.value
            assert r.ok,(action,r.json().get('message'))
            expect(el('#dialog')).not_to_be_visible()
            assert not errors,errors
            return r.json()
        def role(value):
            p.select_option('#viewRole',value)
            expect(el('#viewRole')).to_be_enabled()
            expect(el('#viewRole')).to_have_value(value)
        def fill(**kwargs):
            for k,v in kwargs.items():
                p.fill('#dialog [name="'+k+'"]',v)
        def module(m):
            click('[data-module="'+m+'"]')
            expect(el('#moduleDetail')).to_be_visible()
        try:
            p.goto(url+'/#desk')
            expect(el('.hubTile')).to_have_count(6)
            ids=p.evaluate("Object.fromEntries(flowState.people.map(x=>[x.number,x.employee]))")
            click('[data-hub-list=unknown]')
            click('#fillDepartment')
            fill(department='演示事业组',reference='DEMO-SCOPE')
            el('[name=member]').nth(0).check()
            el('[name=member]').nth(2).check()
            p.check('[name=checked]')
            response=save('org_fill')
            assert response['result']['count']==2
            expect(el('[data-hub-list=unknown] b')).to_have_text('6')
            role('boss')
            click('#assignWork')
            p.select_option('#opForm select','bonus')
            save('work_assign')
            shot('assigned')
            role('hr')
            click('[data-work=bonus]')
            fill(handler='HR联测')
            save('work_claim')
            click('[data-walk=bonus]')
            click('[data-inc-edit]')
            fill(adjustment='200',voucher='PAY-14-VOUCHER',reason='核实原表另附激励')
            save('incentive_save','#incentiveSave')
            click('[data-inc-check]')
            fill(reviewer='示例复核人')
            save('incentive_confirm','#incentiveConfirm')
            click('[data-pay-open]')
            fill(source='DEMO-RAW-14',basic='4000',other='100',benefit='80',insurance='20',fund='10',
                 tax='10',deduction='0',employer='200',actual='5000')
            p.check('[name=exclusive]')
            data=save('pay_save','#paySave')
            assert data['pay']['awaiting']==1, data['pay']['rows'][0]['difference']
            click('[data-pay-check]')
            fill(reviewer='工资核对')
            data=save('pay_confirm','#payConfirm')
            assert data['pay']['confirmed']==1
            click('#payCaseNew')
            p.select_option('#payForm [name=employee]',ids['0126'])
            fill(reference='BENEFIT-14',handler='经办人',note='虚构原单')
            assert save('pay_case','#payCaseSave')['pay']['openCases']==1
            click('[data-pay-case]')
            p.select_option('#payForm [name=status]',label='已办结')
            fill(note='凭据已核实')
            assert save('pay_case','#payCaseSave')['pay']['closedCases']==1
            with p.expect_download() as down: click('#payCsv')
            assert '工号 0126' in down.value.path().read_text(encoding='utf-8-sig')
            print('PASS pay reconciliation with actual 5000, bonus link, benefit closure, HR CSV',flush=True)
            p.set_viewport_size(dict(width=390,height=900))
            role('employee')
            click('#askReview')
            fill(question='本月回款截止日有疑问')
            save('result_question')
            expect(el('.resultReceipt')).to_contain_text('核实中')
            role('boss')
            module('incentives')
            assert p.evaluate('flowState.pay.stale===1 && flowState.incentives.stale===1')
            assert all(x not in p.evaluate('JSON.stringify(flowState)') for x in ('DEMO-RAW-14','PAY-14-VOUCHER','本月回款截止日有疑问'))
            role('hr')
            module('performance')
            click('[data-answer]')
            fill(answer='已核实原凭据，截止本月末')
            assert save('result_answer')['pay']['confirmed']==1
            role('employee')
            click('#ackReview')
            save('result_ack')
            expect(el('.resultReceipt')).to_contain_text('已签收')
            role('hr')
            click('[data-work=bonus]')
            fill(note='已按原表完成核对')
            save('work_report')
            role('boss')
            click('[data-work=bonus]')
            assert save('work_close')['work']['items'][0]['stage']=='closed'
            print('PASS private appeal, temporary hold, answer, receipt, boss acceptance',flush=True)
            role('hr')
            module('relations')
            click('#openMovement')
            p.select_option('#opForm [name=employee]',ids['0015'])
            fill(department='综合服务部',role='原单核对员',owner='示例主管',reference='MOVE-14')
            save('move_open')
            click('[data-move=confirm]')
            fill(proof='MOVE-PROOF')
            p.check('#opForm [type=checkbox]')
            data=save('move_confirm')
            assert data['moves']['completed']==1
            click('#reviews')
            p.fill('#flowSearch','0015')
            click('#criteriaForm')
            click('#exampleCriterion')
            expect(el('#criteriaSum')).to_contain_text('85.00')
            shot('criteria')
            assert save('weighted_result')['result']['score']=='85.00'
            expect(el('.opWeight')).to_contain_text('核对准确率')
            assert not errors, errors
            print('PASS mobile movement, transfer, trial calculation and persistence',flush=True)
        except Exception:
            print('Errors',errors,el('#dialog[open]').inner_text()[:200] if el('#dialog[open]').count() else '',flush=True)
            p.screenshot(path=P/'tmp'/'ops-error.png')
            raise
        finally:
            browser.close()

if __name__=='__main__':
    site.ACTIONS={'read','org_fill','work_assign','work_claim','work_report','work_close','move_open','move_confirm','weighted_result',
                  'incentive_save','incentive_confirm','pay_save','pay_confirm','pay_case','result_question','result_answer','result_ack'}
    site.verify=verify
    site.main()
