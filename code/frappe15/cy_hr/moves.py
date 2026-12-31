"""Human-verified original orders. Keep native Employee active for scoped historical reads."""
from uuid import uuid4
from .records import entries, fetch, put, require, text, stamp
from . import performance, career
from .hire import ROLE, lock
from .release import MONTHS

def enrich(people):
    departures = {row['employee']:row['month'] for row in entries('move')
                  if row['kind']=='exit' and row['stage']=='done'}
    for p in people:
        if p['employee'] in departures:
            p['exitMonth']=departures[p['employee']]

def project(current,view):
    month=view['month']
    all_rows=entries('move')
    rows=[r for r in all_rows if r['month']==month]
    summary=dict(pending=sum(r['stage']=='open' for r in rows),completed=sum(r['stage']=='done' for r in rows))
    if view['role']=='hr':
        summary['rows']=sorted(rows,key=lambda r:r['at'],reverse=True)
        pending={r['employee'] for r in all_rows if r['stage']=='open'}
        summary['available']=[p['employee'] for p in current['people']
              if not refusal(current,p,month) and p['employee'] not in pending]
    return summary

def refusal(current,p,month):
    if month<=p['joined'][:7] or month==MONTHS[0] or p.get('exitMonth'):
        return '仅支持上月已在岗且尚未离岗的员工'
    if any(x['month']>=month for x in p['positions']) or any(x['month']>month for x in p['assignments']):
        return '当月或以后已有岗位或考核关系变更，请核对生效月'
    if any(m>=month and flag for m,flag in p['eligibleMonths'].items()) or any(
            r['month']>=month and r['employee']==p['employee'] for r in current['reviews']):
        return '当月或以后已进入应考名单或已有考评，请先核对考核归属'

def fill_department(data,current,view):
    """One verified department, no reassignment of a known employee or existing role."""
    month=view['month']
    require(view['role']=='hr' and data.get('month')==month,'请切换到 HR 对应月份办理')
    department=text(data,'department','核实后的部门',48)
    reference=text(data,'reference','核实凭据',100)
    members=data.get('members')
    require(isinstance(members,list) and 0<len(members)<=100,'请勾选 1 至 100 名部门待核实的员工')
    people={p['employee']:p for p in current['people']}
    blocked={r['employee'] for r in entries('move') if r['stage']=='open' and r['month']==month}
    chosen={}
    for item in members:
        require(isinstance(item,dict),'员工资料不完整')
        emp=text(item,'employee','员工',100)
        p=people.get(emp)
        require(p and emp not in chosen and p['number']==item.get('number') and p['name']==item.get('name'),
                '工号与姓名不符或人员重复，请重新选择')
        require(p['joined'][:7]<=month and (not p.get('exitMonth') or p['exitMonth']>month)
                and not p['department'] and not any(r['month']<=month for r in p['positions'])
                and emp not in blocked and p['role'],'岗位已变动或尚待交接，请重新核对')
        chosen[emp]=p
    for emp,p in chosen.items():
        career.change(dict(employee=emp,month=month,department=department,role=p['role'],reference=reference),p)
    return dict(count=len(chosen))

def act(data,current,view):
    month=view['month']
    require(view['role']=='hr' and month==data.get('month'),'请在 HR 对应月份办理')
    opening=data['action']=='move_open'
    if opening:
        emp=text(data,'employee','员工',100)
        require(not any(r['employee']==emp and r['stage']=='open' for r in entries('move')),
                '该员工已有异动待交接，请先核对原单')
    else:
        row=fetch('move',text(data,'id','异动记录',40))
        require(row and row['month']==month and row['stage']=='open','异动进度已变化，请刷新')
        emp=row['employee']
    p=next((p for p in current['people'] if p['employee']==emp),None)
    require(p,'员工档案已变化')
    now=stamp()
    if data['action']=='move_cancel':
        row.update(proof=text(data,'proof','撤回说明',160),stage='cancelled',finishedAt=now)
    else:
        reason=refusal(current,p,month)
        require(not reason,reason)
        owner=performance.owner_at(p,month)
        old=max((r for r in p['positions'] if r['month']<month),key=lambda r:r['month'],default=p)
        if opening:
            kind=data.get('kind')
            require(kind in ('exit','transfer'),'请核实异动类型')
            row=dict(id=uuid4().hex,month=month,kind=kind,employee=emp,number=p['number'],name=p['name'],
                     fromRole=old['role'],fromDepartment=old['department'],previous=owner,
                     reference=text(data,'reference','原单号',100),stage='open',at=now)
            if kind=='transfer':
                row.update(department=text(data,'department','新部门',48),role=text(data,'role','新岗位',48),
                           owner=text(data,'owner','考核人',32))
                require((row['department'],row['role'],row['owner'])!=(old['department'],old['role'],owner),'新旧岗位与考核人均未变化')
                require(row['role']!=ROLE or p['code'],'销售演示岗需先核实业务员编号')
        else:
            require(data['action']=='move_confirm' and data.get('confirmed') is True,'请核实原审批及交接凭据')
            proof=text(data,'proof','交接凭据',160)
            native=lock('Employee',emp,'write')
            require(native.status=='Active' and native.employee_number==row['number'] and owner==row['previous']
                    and old['department']==row['fromDepartment'] and old['role']==row['fromRole'],
                    '人员、岗位或考核关系变化，请撤回后重新登记')
            if row['kind']=='exit':
                require(not any(r['day'][:7]>=month for r in p['training']),'本月存在培训记录，请核实离岗月份')
                for category,label in (('paycheck','工资'),('paycase','福利或调薪'),('coach','带教'),
                                       ('course','培训'),('followup','回访复查或转正'),('contract','合同跟进')):
                    for source in entries(category):
                        if source['employee']!=emp:
                            continue
                        # An earlier plan may have been completed, reviewed or renewed this month.
                        events=[source,*source.get('history',[])]
                        events.extend(source[k] for k in ('completion','assessment','visit','regular') if source.get(k))
                        require(not any((e.get('month') or e.get('day','')[:7])>=month for e in events),
                                f'本月已有{label}记录，请核实首个不在岗月份')
            else:
                pos=career.change(dict(employee=emp,month=month,department=row['department'],role=row['role'],
                                   reference=row['reference']),p)
                pos['transferred']=True
                put('position',emp+'|'+month,pos)
                if owner!=row['owner']:
                    performance.assign(dict(month=month,previous=owner,owner=row['owner'],reason=row['reference']),p)
            row.update(stage='done',finishedAt=now,proof=proof)
    put('move',row['id'],row)
    return dict(id=row['id'],stage=row['stage'])
