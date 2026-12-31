"""Real local Frappe, single rollback-only transaction. No server restart or external providers."""
import json
from unittest.mock import patch
from test_modules_browser import connect, flow, frappe, rollback

NOV, DEC = '2026-11', '2026-12'
A, B = 'HR14-PLAN-A', 'HR14-PLAN-B'
JOB = dict(department='跨月联测服务部', role='订单专员（跨月联测）')


def call(action='read', m=NOV, who='hr', **fields):
    view = dict(role=who, month=m, subject='周岑' if who=='manager' else '')
    if action.startswith('staffing_'):
        fields['month'] = m
    return flow.run(json.dumps(dict(action=action, _view=view, **fields)))


def denied(action, message, **fields):
    frappe.db.savepoint('refused')
    try:
        call(action, **fields)
    except frappe.ValidationError as error:
        assert message in str(error), (action, message, str(error))
    else:
        raise AssertionError('Unexpectedly allowed '+action)
    finally:
        frappe.db.rollback(save_point='refused')


def job(state):
    rows = [p for p in state['staffing']['plans'] if p['department']==JOB['department']]
    assert len(rows)==1 and rows[0]['role']==JOB['role']
    return rows[0]


def request(state, ref):
    rows = [p for p in state['staffing']['requests'] if p['requestRef']==ref]
    assert len(rows)==1
    return rows[0]


def applicant(n, ref):
    result = call('apply', requestRef=ref, name='联测人选'+str(n), email=f'staff14-{n}@example.org',
                  source='虚构推荐', resume='订单登记，退货跟进')['result']
    assert result['role']==JOB['role'] and result['planMonth']==NOV
    call('screen', id=result['id'], note='初筛通过')
    call('interview', id=result['id'], interviewer='演示主管', note='已核对订单处理能力')
    return result['id']


def arrival(cid, n, m, day):
    return dict(m=m, id=cid, number='STA14-'+str(n), owner='周岑', gender='Female',
                birthday='1998-02-11', joined=m+'-'+day)


def verify():
    before = {m:call(m=m) for m in (NOV, DEC)}
    nov = dict(**JOB, capacity=4, due=NOV+'-27', reference='编制联测表 11')
    call('staffing_save', **nov, requestRef=A, requested=3)
    second = call('staffing_save', **nov, requestRef=B, requested=1)
    assert len(job(second)['requests'])==2 and job(second)['capacity']==4 and job(second)['actual']==0
    assert second['staffing']['gap']==(before[NOV]['staffing']['gap'] or 0)+4
    assert job(second)['available']==0
    denied('staffing_save','可补编制', **nov, requestRef='HR14-EXTRA', requested=1)
    denied('staffing_save','原申请', **dict(nov, department='其他部门'), requestRef=A, requested=3)
    denied('staffing_save','原申请', **dict(nov, role='其他岗位'), requestRef=A.lower(), requested=3)
    denied('apply','申请已发生变化',requestRef=A,planId=request(second,B)['id'])
    denied('apply','岗位与原招聘申请不一致',requestRef=A,role='销售代表（演示）')
    denied('apply','部门与原招聘申请不一致',requestRef=A,department='其他部门')
    denied('staffing_close','无权', who='boss', requestRef=A, seats=3, reason='越权核对')
    denied('staffing_track','无权', who='hr', requestRef=A)
    denied('staffing_follow','无权', who='manager', requestRef=A)
    call('staffing_track', who='boss', requestRef=A)
    call('staffing_save', accept=True, requestRef=A)
    call('staffing_follow', requestRef=A, when=NOV+'-16T10:00', owner='演示人事', note='安排复试')
    print('PASS two requests, one monthly budget, delegated follow-up and role checks', flush=True)

    one, two, three, other = [applicant(n, ref) for n, ref in enumerate((A,A,A,B),1)]
    call('offer',id=one)
    first = arrival(one,1,NOV,'18')
    call('onboard',**first)
    call('offer',id=two)
    close = dict(requestRef=A, reason='已核实需求减少一人，凭据 HR14-CLOSE', seats=1)
    denied('staffing_close','变化', **dict(close,seats=2))
    closed = call('staffing_close',**close)
    assert (job(closed)['gap'], job(closed)['available'])==(3,1)
    assert request(closed,A)['closedSeats']==1 and request(closed,A)['waiting']==1
    assert request(closed,A)['active']==0
    archived = [c['id'] for c in closed['candidates'] if c.get('requestClosed') and c['requestRef']==A]
    assert archived==[three]
    denied('staffing_close','关闭',**close)
    denied('offer','关闭',id=three)
    denied('apply','关闭',requestRef=A, name='超员', email='staff14-extra@example.org',resume='在办岗位')
    assert request(call(m=DEC),A)['carried']
    second_join = arrival(two,2,DEC,'04')
    denied('onboard','编制',**second_join)
    denied('offer','编制',m=DEC,id=other)
    print('PASS arrival, closed unused seats, preserved offer and missing next-month budget', flush=True)

    dec = dict(**JOB, capacity=3, reference='编制联测表 12')
    carried = call('staffing_save',DEC,**dec)
    assert (job(carried)['actual'],job(carried)['gap'],job(carried)['reserved'])==(1,2,2)
    denied('staffing_save','可补编制',m=DEC, **dec, requestRef='HR14-DUP', requested=1, due=DEC+'-08')
    call('staffing_follow',DEC,requestRef=A, when=DEC+'-03T09:30', owner='演示人事',note='确认次日报到')
    call('offer',DEC,id=other)
    call('onboard',**second_join)
    duplicate = call('onboard',**second_join)
    assert job(duplicate)['actual']==2 and job(duplicate)['gap']==1
    denied('onboard','入职日期',**dict(second_join,joined=DEC+'-05'))
    third_join = arrival(other,3,DEC,'12')
    current = call('onboard',**third_join)
    assert (job(current)['actual'], job(current)['gap'], job(current)['reserved'])==(3,0,0)
    assert len(current['people'])==len(before[DEC]['people'])+3
    for fields in (first,second_join,third_join):
        p, = [p for p in current['people'] if p['number']==fields['number']]
        assert p['joined']==fields['joined'] and p['role']==JOB['role']
        assert len(p['positions'])==1 and p['positions'][0]['month']==fields['m']
    boss = call(m=DEC,who='boss')
    assert request(boss,A)['settled'] and not request(boss,A)['complete'] and request(boss,B)['complete']
    assert [r['joined'] for r in request(boss,A)['receipts']]==[NOV+'-18',DEC+'-04']
    assert [r['joined'] for r in request(boss,B)['receipts']]==[DEC+'-12']
    assert 'candidates' not in request(boss,A) and not boss['candidates']
    assert 'staffing' not in call(m=DEC,who='manager')
    history = call(m=NOV,who='boss')
    assert (job(history)['actual'],job(history)['gap'],job(history)['waiting'])==(1,3,1)
    assert request(history,A)['closedReason']==close['reason']
    assert len(request(history,A)['followups'])==1 and len(request(boss,A)['followups'])==2
    assert request(history,B)['active']==1 and not request(history,B)['receipts']
    assert [r['joined'] for r in request(history,A)['receipts']]==[NOV+'-18']
    print('PASS month-specific appointments, separated arrival dates, no duplicate seats or historical backfill', flush=True)

    jan, feb, ref = '2027-01', '2027-02', 'HR15-CARRY'
    # Use a new December request rather than reserving a past seat already filled in December.
    cross_job = dict(department=JOB['department']+'乙', role=JOB['role'])
    call('staffing_save', DEC, **cross_job, capacity=1, reference='DEMO-12', requestRef=ref,
         requested=1, due=DEC+'-30')
    who = call('apply', DEC, requestRef=ref, name='跨年联测', email='carry15@example.org',
               resume='订单专员',source='内部推荐')['result']['id']
    call('screen', DEC, id=who, note='资料已核')
    call('interview', jan, id=who, interviewer='演示人事',note='面试已核')
    call('staffing_save', jan, **cross_job,capacity=1,reference='DEMO-01')
    call('offer', jan, id=who)
    before_arrival = call(m=jan,who='boss')
    assert request(before_arrival, ref)['waiting']==1
    feb_join = arrival(who,5,feb,'28')
    denied('onboard','编制',**feb_join)
    call('staffing_save', feb, **cross_job,capacity=1,reference='DEMO-02')
    denied('onboard','到岗日',**dict(feb_join,joined=feb+'-29'))
    saved = call('onboard',**feb_join)
    staff = next(p for p in saved['people'] if p['number']==feb_join['number'])
    assert staff['joined']==feb+'-28' and staff['positions'][0]['month']==feb
    assert request(saved,ref)['arrived']==1 and request(saved,ref)['month']==DEC
    assert call(m=jan,who='boss')['recruitment']==before_arrival['recruitment']
    assert request(call(m=DEC),ref)['candidates'][0]['stage']=='screened'
    print('PASS cross-year hire, February limit, January pipeline and December candidate snapshot', flush=True)


if __name__ == '__main__':
    baseline = connect()
    try:
        with patch.object(frappe.local.db,'commit',side_effect=RuntimeError('Commit forbidden in test')):
            verify()
    finally:
        restored = rollback()
        assert restored==baseline, 'Rollback did not restore initial personnel and extension records'
        print('PASS rollback: original employee list and native applicant, offer, opening and extension keys',flush=True)
