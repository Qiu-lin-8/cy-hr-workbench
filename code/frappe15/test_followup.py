"""Role handoffs and monthly consistency in a rollback-only local Frappe transaction."""
import json
import manage
from manage import frappe
from cy_hr import flow

M = '2026-12'
PREV = '2026-11'

def call(action='read', actor='hr', subject='', month=M, **kw):
    return flow.run(json.dumps(dict(action=action, month=month,
        _view=dict(role=actor, subject=subject, month=month), **kw)))

def blocked(*args, **kw):
    try:
        call(*args, **kw)
    except frappe.ValidationError as e:
        assert str(e)
    else: raise AssertionError('unexpected success '+args[0])

def check():
    baseline = call()
    people = {p['number']:p for p in baseline['people']}
    p = people['0015']
    emp = p['employee']
    move = dict(employee=emp, reference='DEMO-A15', kind='transfer',
                department='样例内勤部', role='内勤核对员', owner='测试主管')
    blocked('move_open','boss',**move)
    blocked('move_open',**dict(move,employee=people['0126']['employee']))
    ticket = call('move_open',**move)['result']
    blocked('move_open',**move)
    blocked('move_confirm',id=ticket['id'])
    assert call('move_confirm',id=ticket['id'],proof='已完成交接',confirmed=True)['moves']['completed']==1
    blocked('move_confirm',id=ticket['id'],proof='重复提交',confirmed=True)
    assert emp not in [x['employee'] for x in call('read','manager',p['owner'])['people']]
    assert emp in [x['employee'] for x in call('read','manager',p['owner'],PREV)['people']]
    assert emp in [x['employee'] for x in call('read','manager','测试主管')['people']]
    blocked('plan',employee=emp,salesTarget='100',payTarget='100')
    weighted=dict(employee=emp,version=0,source='A15 岗位表',rule='内勤 v1',criteria=[
        dict(label='核对',weight='75',score='80'),dict(label='及时',weight='25',score='100')])
    blocked('weighted_result',**dict(weighted,criteria=weighted['criteria'][:1]))
    r=call('weighted_result',**weighted)['result']
    assert r['score']=='85.00'
    blocked('weighted_result',**weighted)
    print('PASS transfer across months, owner, weighted scores and stale writes')
    exit_req=dict(employee=people['0052']['employee'],kind='exit',reference='DEMO-L52')
    ticket=call('move_open',**exit_req)['result']
    call('move_cancel',id=ticket['id'],proof='退回补齐')
    ticket=call('move_open',**exit_req)['result']
    state=call('move_confirm',id=ticket['id'],proof='交接核实',confirmed=True)
    assert state['staffing']['actual']==baseline['staffing']['actual']-1
    assert call(month=PREV)['staffing']['actual']==call('read','boss',month=PREV)['staffing']['actual']
    blocked('plan',employee=exit_req['employee'],salesTarget='100',payTarget='100')
    assert '交接核实' not in str(call('read','boss'))
    print('PASS exit handover, history and headcount')
    employee=people['0040']['employee']
    contract=call('dev_contract',month=PREV,employee=employee,day=PREV+'-29',
                  until=M+'-15',reference='CONTRACT-TEST')['result']
    movement=call('move_open',employee=employee,kind='exit',reference='EXIT-TEST')['result']
    call('dev_renew',employee=employee,id=contract['id'],version=0,day=M+'-02',
         reference='CONTACT-TEST',note='仍在核对',status='tracking')
    blocked('move_confirm',id=movement['id'],proof='存在跟进',confirmed=True)
    call('move_cancel',id=movement['id'],proof='核对合同跟进日期')
    assert any(r['id']==contract['id'] and r['pending'] for r in call()['development']['contracts'])
    print('PASS active contract history cannot be hidden by a backdated exit')
    def reject_exit(number,expected):
        empid=people[number]['employee']
        entry=call('move_open',employee=empid,kind='exit',reference='EXIT-'+number)['result']
        try:
            call('move_confirm',id=entry['id'],proof='办理日期冲突',confirmed=True)
        except frappe.ValidationError as e:
            assert expected in str(e), str(e)
        else:
            raise AssertionError('unexpected exit '+number)
        call('move_cancel',id=entry['id'],proof='复查生效月份')
    trainee=people['0021']['employee']
    coach=call('coach_plan',month=PREV,employee=trainee,course='核查口径',day=PREV+'-21',
               mentor='演示主管',reference='MENTOR-A')['result']
    call('coach_finish',month=PREV,employee=trainee,step='finish',id=coach['id'],day=PREV+'-22',note='练习完毕')
    call('coach_finish',month=PREV,employee=trainee,step='feedback',id=coach['id'],day=PREV+'-23',
         ability='independent',feedback='已核实')
    call('probation_visit',month=PREV,employee=trainee,id=coach['id'],day=PREV+'-24',conclusion='回访',nextStep='复查')
    call('dev_followup',employee=trainee,id=coach['id'],version=0,day=M+'-03',status='continue',reference='FOLLOW-A',
         conclusion='原件待齐',nextStep='再复查')
    reject_exit('0021','回访复查')
    course=call('dev_plan',month=PREV,employee=trainee,day=PREV+'-25',due=PREV+'-28',kind='course',
                course='单据归档',mentor='演示主管',reference='PLAN-B')['result']
    call('dev_complete',month=PREV,employee=trainee,day=PREV+'-28',id=course['id'],note='已归档',reference='DONE-B')
    call('dev_assess',employee=trainee,day=M+'-05',id=course['id'],ability='independent',feedback='独立归档',reference='OK-B')
    reject_exit('0021','培训')
    billed=people['0034']['employee']
    call('pay_case',employee=billed,number='0034',revision=0,kind='社保办理',status='跟进中',
         reference='CASE-A',handler='经办甲',note='核实中')
    reject_exit('0034','福利或调薪')
    print('PASS cross-month follow-up and benefit records preserved')
    person=people['0126']
    rev=next(r for r in baseline['reviews'] if r['employee']==person['employee'] and r['month']==M)
    ref=dict(employee=person['employee'],version=rev['version'])
    blocked('result_question','employee','0015',**ref,question='越权')
    blocked('result_question','hr',**ref,question='越权')
    mine=call('result_question','employee','0126',**ref,question='回款按哪天计算')
    assert mine['feedback'][0]['status']=='open'
    assert '回款按哪天计算' not in str(call('read','boss'))
    assert call()['incentives']['stale']>baseline['incentives']['stale']
    blocked('result_ack','employee','0126',**ref)
    blocked('result_answer','boss',**ref,answer='答复')
    s=call('result_answer',**ref,answer='已核对原表截止日')
    assert s['incentives']['stale']==baseline['incentives']['stale']
    assert call('result_ack','employee','0126',**ref)['feedback'][0]['status']=='ack'
    print('PASS private result question, pause, response, acknowledgment')
    blocked('work_assign','hr',topic='bonus',due=M+'-25')
    s=call('work_assign','boss',topic='bonus',due=M+'-25')
    assert s['work']['items'][0]['initial']>=1
    blocked('work_assign','boss',topic='bonus',due=M+'-26')
    blocked('work_claim','boss',topic='bonus',handler='人事')
    s=call('work_claim',topic='bonus',handler='经办甲')
    blocked('work_report',topic='bonus',note='尚有差额')
    assert not call('read','employee','0126').get('work')
    assert not call('read','manager',p['owner']).get('work')
    print('PASS source-backed assignments, scope and unresolved item guard')
    batch=[dict(employee=people[n]['employee'],number=n,name=people[n]['name']) for n in ('0021','0034')]
    args=dict(department='示例渠道组',reference='COMM-TEST',members=batch)
    blocked('org_fill','boss',**args)
    blocked('org_fill',**dict(args,members=[batch[0],dict(batch[1],name='不匹配姓名')]))
    assert not any(r['positions'] for r in call()['people'] if r['number'] in ('0021','0034'))
    s=call('org_fill',**args)
    assert s['result']['count']==2
    blocked('org_fill',**args)
    assert len([r for r in s['people'] if any(q['department']=='示例渠道组' for q in r['positions'])])==2
    print('PASS batch department validation and atomic rejection')

if __name__=='__main__':
    manage.connect()
    frappe.set_user('hr.demo@example.org')
    try:
        check()
    finally:
        frappe.db.rollback()
        frappe.destroy()
        print('ROLLBACK')
