"""Exercise the year boundary in an isolated rollback-only Frappe transaction."""
from test_modules_browser import connect, rollback, frappe
from test_learning_journey import original_data
from test_followup import call, blocked

DEC, JAN, FEB='2026-12','2027-01','2027-02'

def verify():
    data=call()
    ids={p['number']:p['employee'] for p in data['people']}
    emp=ids['0012']
    blocked('read',month='2027-03')
    call('work_assign','boss',topic='bonus',due='2026-12-28')
    call('work_claim',topic='bonus',handler='验收经办人')
    january=call(month=JAN)
    previous=january['work']['previous']
    due=next(x for x in previous if x['month']==DEC and x['topic']=='bonus')
    assert due['stage']=='active' and due['due']=='2026-12-28'
    assert set(due)=={'month','topic','label','due','stage'}
    assert not january['work']['items']
    assert not call(month='2026-11')['work']['previous']
    assert not call('read','manager','杨澄',JAN).get('work')
    assert not call('read','employee','0012',JAN).get('work')
    blocked('work_close','boss',month=JAN,topic='bonus')
    print('PASS prior work remains actionable in its own month, no duplication or role leakage')
    assert emp in {p['employee'] for p in call('read','manager','杨澄',JAN)['people']}
    assert emp not in {p['employee'] for p in call('read','manager','周岑',JAN)['people']}
    call('assign',month=JAN,employee=emp,owner='跨年主管',previous='杨澄',reason='演示原申请编号')
    assert emp in {p['employee'] for p in call('read','manager','跨年主管',FEB)['people']}
    assert emp in {p['employee'] for p in call('read','manager','杨澄',DEC)['people']}
    blocked('plan','manager','杨澄',FEB,employee=emp,salesTarget='100',payTarget='100')
    r=call('plan','manager','跨年主管',FEB,employee=emp,salesTarget='100',payTarget='100')
    def review(s):
        return next(x for x in s['reviews'] if x['month']==FEB and x['employee']==emp)
    feb=review(call(month=FEB))
    assert str(frappe.db.get_value('Appraisal Cycle',feb['cycle'],'end_date'))=='2027-02-28'
    assert feb['owner']=='跨年主管'
    result=review(call('score',month=FEB,employee=emp,salesActual='90',payActual='80',source='演示二月核对单',version=feb['version']))
    assert float(result['score'])==87
    call('review','manager','跨年主管',FEB,employee=emp,note='已核实',version=result['version'],basis=result['basis'])
    result=review(call(month=FEB))
    call('publish',month=FEB,employee=emp,version=result['version'],basis=result['basis'],confirmed=True)
    me=call('read','employee','0012',FEB)
    assert any(x['month']==FEB and x['published'] for x in me['people'][0]['results'])
    assert not any(x['month']==JAN and x['employee']==emp for x in call(month=JAN)['reviews'])
    print('PASS historical ownership, native February goals, score 87, review, publish, no synthetic January result')
    call('training',month=FEB,employee=emp,day='2027-02-28',course='跨年验收课',note='已完成')
    blocked('training',month=FEB,employee=emp,day='2027-02-29',course='跨年验收课',note='错误日期')
    assert any(row['day']=='2027-02-28' for p in call(month=FEB)['people'] if p['employee']==emp for row in p['training'])
    print('PASS training at February end, invalid date blocked')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    baseline=connect()
    saved=original_data()
    try:
        verify()
    finally:
        frappe.db.rollback()
        data=original_data()
        assert rollback()==baseline and data==saved
        print('PASS rollback and content verification')
