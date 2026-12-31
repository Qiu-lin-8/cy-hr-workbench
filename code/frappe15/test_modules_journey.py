"""Non-sales monthly journey on the real local site. Never commit test data."""
import json
import manage
from manage import frappe
from cy_hr import flow

M='2026-12'
REF='PROOF13-XY'
NUM='X3065'

def call(action='read',roleView='hr',subject='',**args):
    return flow.run(json.dumps(dict(_view=dict(month=M,role=roleView,subject=subject),action=action,**args)))

def denied(action,expected,**args):
    try:
        call(action,**args)
    except frappe.ValidationError as exc:
        assert expected in str(exc),str(exc)
    else:
        raise AssertionError('unexpected permission '+action)

def review(s,emp):
    return next(x for x in s['reviews'] if x['employee']==emp and x['month']==M)

def verify():
    plan=dict(month=M,department='综合服务部演练',role='订单专员演练',capacity=1,requestRef=REF,requested=1,due=M+'-02',reference='DEMO-CASE-13')
    base=call()
    assert not any(x['number']==NUM for x in base['people'])
    s=call('staffing_save',**plan)
    assert s['staffing']['gap']==(base['staffing']['gap'] or 0)+1
    denied('staffing_track','无权',month=M,requestRef=REF)
    call('staffing_track','boss',month=M,requestRef=REF)
    call('staffing_save',month=M,requestRef=REF,accept=True)
    def candidate(name,email):
        c=call('apply',name=name,source='演练',email=email+'@example.org',requestRef=REF,resume='处理日常退货工作')['result']
        assert c['role']==plan['role']
        call('screen',id=c['id'],note='经验匹配')
        call('interview',id=c['id'],interviewer='季主管',note='通过')
        return c['id']
    a=candidate('苗禾','proof-13-alpha')
    b=candidate('林新','proof-13-beta')
    s=call('offer',id=a)
    denied('offer','足额',id=b)
    assert s['staffing']['gap']==(base['staffing']['gap'] or 0)+1
    fields=dict(id=a,number=NUM,owner='季主管',gender='Female',birthday='1998-05-08',joined=M+'-02')
    s=call('onboard',**fields)
    p=next(p for p in s['people'] if p['number']==NUM)
    emp=p['employee']
    assert p['role']==plan['role'] and p['positions'][0]['department']==plan['department'] and not p['code']
    assert len(call('onboard',**fields)['people'])==len(base['people'])+1
    boss=call(roleView='boss')
    assert boss['staffing']['gap']==(base['staffing']['gap'] or 0)
    assert next(x for x in boss['staffing']['plans'] if x['requestRef']==REF)['complete']
    print('PASS native application, actual seat, owner handoff and receipt',flush=True)
    d=dict(employee=emp,month=M)
    coach=call('coach_plan',**d,day=M+'-03',course='订单处理',mentor='季主管',reference='制度F-01')['result']
    key=dict(**d,id=coach['id'])
    denied('probation_visit','带教反馈',**key,day=M+'-07',conclusion='跟进',nextStep='回看')
    call('coach_finish',**key,day=M+'-04',step='finish',note='已完成练习')
    call('coach_finish',**key,day=M+'-05',step='feedback',feedback='退单仍需协助',ability='practice')
    call('probation_visit',**key,day=M+'-06',conclusion='继续带教',nextStep='复查退单')
    denied('plan','销售权重',**d,salesTarget='1',payTarget='1')
    result=dict(**d,score='87.25',source='DEMO-M-13',rule='订单专员岗位考评 v1')
    r=review(call('position_result',**result,version=0),emp)
    call('review','manager','季主管',**d,version=r['version'],note='已核实')
    r=review(call(),emp)
    call('publish',**d,version=r['version'],confirmed=True,basis=r['basis'])
    me=call(roleView='employee',subject=NUM)
    assert me['people'][0]['training'][0]['course']=='订单处理' and me['people'][0]['results'][0]['published']
    assert not {'incentives','staffing','development','recruitment'}.intersection(me)
    print('PASS training, interview, monthly review, scope and release',flush=True)
    extra=dict(**d,number=NUM,basis=r['basis'],reviewVersion=r['version'])
    sheet=dict(**extra,parts=[dict(label='订单激励',amount='100')],source='Z-88',total='300')
    call('incentive_save',**sheet,revision=0)
    denied('incentive_confirm','未解释',**extra,revision=1,reviewer='季主管')
    call('incentive_save',**sheet,revision=1,adjustment='200',voucher='J-09',reason='示例专项')
    call('incentive_confirm',**extra,revision=2,reviewer='季主管')
    boss=call(roleView='boss')
    assert boss['incentives']['confirmed']==base['incentives']['confirmed']+1 and 'J-09' not in str(boss)
    changed=call('position_result',**dict(result,score='89'),version=r['version'])
    assert changed['incentives']['stale']==base['incentives']['stale']+1
    assert not call(roleView='employee',subject=NUM)['people'][0]['results'][0]['published']
    print('PASS reconciliation, evidence, recheck after amendment',flush=True)

if __name__=='__main__':
    manage.connect()
    frappe.set_user('hr.demo@example.org')
    try:
        verify()
    finally:
        frappe.db.rollback()
        assert not frappe.db.exists('Job Applicant',{'email_id':'proof-13-alpha@example.org'})
        frappe.destroy()
        print('PASS rollback',flush=True)
