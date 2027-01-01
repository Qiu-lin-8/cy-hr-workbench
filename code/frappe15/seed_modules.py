"""Install additive synthetic cases on the dedicated local HR site, atomically and once."""
import json
import sys
from cy_hr import engine
if engine.local is None:
    import manage
    from manage import frappe
    from cy_hr.api import scope
else:
    frappe = engine.local
    scope = frappe.transaction
from cy_hr import flow
from cy_hr.records import fetch, put, transaction, stamp

NOV, DEC='2026-11','2026-12'
SERVICE='综合服务部'
MARKET='市场部'
ORDERS='订单专员'
INFO='信息专员'

def call(action,month=DEC,actor='hr',**args):
    view=dict(role=actor,month=month,subject=args.get('supervisor','') if actor=='manager' else '')
    return flow.run(json.dumps(dict(action=action,_view=view,month=month,**args)))

def plan(dept,role,capacity,month,ref='',count=0):
    fields=dict(requestRef=ref,requested=count,due=month+'-20') if ref else {}
    call('staffing_save',month,department=dept,role=role,capacity=capacity,reference='DEMO-编制-'+month+'-'+role,**fields)

def recruit(number,name,ref,owner,month,arrive=True):
    data=dict(name=name,requestRef=ref,email='pilot.'+number.lower()+'@example.org',
              source='内部推荐（虚构）',resume='有两年业务经验，负责资料核对和异常跟进。')
    cid=call('apply',month,**data)['result']['id']
    call('screen',month,id=cid,note='按岗位核实业务经验。')
    call('interview',month,id=cid,interviewer=owner,note='已核对岗位职责和操作步骤。')
    call('offer',month,id=cid)
    if not arrive:return
    return call('onboard',month,id=cid,number=number,owner=owner,gender='Prefer not to say',
                birthday='1997-04-16',joined=month+'-02')['result']['employee']

def rating(emp,month,owner,role,number,score):
    call('position_result',month,employee=emp,rule=role+' · 演示月评 v1',score=score,
         source='DEMO-'+month+'-'+number,version=0)
    s=call('review',month,actor='manager',supervisor=owner,employee=emp,version=1,note='已核对原岗位月评表和本期工作记录。')
    r=next(r for r in s['reviews'] if r['employee']==emp and r['month']==month)
    return call('publish',month,employee=emp,version=r['version'],confirmed=True,basis=r['basis'])

def install():
    scope()
    transaction()
    if fetch('control','six_modules'):
        print('Existing sample data preserved.');return
    if frappe.db.exists('Webhook',{'enabled':1}):raise RuntimeError('No external hooks allowed')
    existing=call('read')
    if any(t['number'] in ('S031','S032','P021') for t in existing['people']):
        raise RuntimeError('Existing staff must not be changed')
    plan(SERVICE,ORDERS,2,NOV,'DEMO-ZH-11',2)
    plan(MARKET,INFO,1,NOV,'DEMO-SC-11',1)
    for n,(number,name,ref,owner,role,old,new) in enumerate([
            ('S031','许宁','DEMO-ZH-11','季岚',ORDERS,'83','91.5'),
            ('S032','卓凡','DEMO-ZH-11','季岚',ORDERS,'91','85'),
            ('P021','陆珂','DEMO-SC-11','郑青',INFO,'89.5','89.5')]):
        emp=recruit(number,name,ref,owner,NOV)
        course='订单录入与退单处理' if role==ORDERS else '渠道报表核对'
        task=call('coach_plan',NOV,employee=emp,course=course,day=NOV+'-03',reference='DEMO-岗位指引-'+number,mentor=owner)['result']
        key=dict(id=task['id'],employee=emp)
        call('coach_finish',NOV,**key,step='finish',day=NOV+'-09',note='已完成课程与上机练习。')
        if n<2:
            call('coach_finish',NOV,**key,step='feedback',day=NOV+'-10',ability='practice' if n else 'independent',
                 feedback='常规订单已掌握，退单流程仍需协助。' if n else '已能独立核验订单与退单。')
        if n==0:
            call('probation_visit',DEC,**key,day=DEC+'-04',conclusion='已回访并核对上岗情况。',nextStep='月末回看订单异常处理。')
        rating(emp,NOV,owner,role,number,old)
        rating(emp,DEC,owner,role,number,new)
    plan(SERVICE,ORDERS,3,DEC,'DEMO-ZH-12',1)
    plan(MARKET,INFO,1,DEC)
    plan('渠道销售部','渠道销售代表',1,DEC)
    recruit('S033','安琪','DEMO-ZH-12','季岚',DEC,False)
    # A separate, synthetic discrepancy linked to a verified sales employee.
    s=call('read')
    grant=next((e for e in s['incentives']['eligible'] if e['number']=='0126'),None)
    if grant and not any(r['number']=='0126' for r in s['incentives']['rows']):
        link={k:grant[k] for k in ('employee','number','basis','reviewVersion')}
        call('incentive_save',**link,revision=0,source='DEMO-J08 虚构激励表第 2 行',total='860',
             parts=[dict(label='渠道激励',amount='360'),dict(label='专项激励',amount='180'),dict(label='协作激励',amount='120')])
    boss=call('read',actor='boss')
    assert len(boss['people'])==len(existing['people'])+3
    assert any(p['requestRef']=='DEMO-ZH-12' and p['waiting']==1 and p['gap']==1 for p in boss['staffing']['plans'])
    assert boss['development']['visitPending']>=1
    put('control','six_modules',dict(at=stamp(),version='1.3'))
    print('Validated 3 new fictional staff, 1 pending arrival, 6 published scores, 1 trial review due.')

if __name__=='__main__':
    manage.connect()
    frappe.set_user('hr.demo@example.org')
    try:
        install()
        if sys.argv[1:]==['--install']:
            frappe.db.commit()
            print('Saved to local demo database.')
        else:
            frappe.db.rollback()
            print('Dry run rolled back.')
    finally:
        frappe.destroy()
