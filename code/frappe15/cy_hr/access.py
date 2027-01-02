"""Server-side scope for the four deliberately switchable local demo perspectives."""
from .records import require
from .performance import owner_at
from .release import MONTHS, subset


def validate(view,action):
    require(isinstance(view,dict) and view.get('month') in MONTHS,'请重新选择演示月份')
    role=view.get('role')
    require(role in ('hr','manager','boss','employee'),'请选择演示视角')
    if role in ('manager','employee'):
        require(isinstance(view.get('subject'),str) and 0<len(view['subject'])<=32,'请指定演示人员')
    if action in ('result_question','result_ack'):
        require(role=='employee','当前演示视角无权办理此操作')
    elif role!='hr':
        require(action in ('read','detail') or (role=='boss' and action in ('staffing_track','work_assign','work_close','ledger_send')) or (role=='manager' and action in ('plan','review','summary')),
                '当前演示视角无权办理此操作')


def can_see(p,view,m):
    if view['role'] in ('manager','employee') and p.get('exitMonth') and m>=p['exitMonth']:
        return False
    if view['role']=='manager':
        return m>=p['joined'][:7] and owner_at(p,m)==view['subject']
    if view['role']=='employee':
        return p['number']==view['subject']
    return True


def member(state,view,data):
    m=data.get('month',view['month'])
    require(m in MONTHS and (view['role']=='hr' or m==view['month']),'请先切换至对应考核月')
    person=next((p for p in state['people'] if p['employee']==data.get('employee')),None)
    require(person is not None and can_see(person,view,m),'该员工不在当前可见范围')
    return person


def personal(p,reviews):
    # Build from a field allowlist. A hidden element or a filtered client list would still leak.
    card=subset(p,'employee number name joined role department')
    card['positions']=[subset(pos,'month effective department role') for pos in p.get('positions',[])]
    card['training']=[subset(t,'day course') for t in p['training']]
    card['results']=[]
    for m in MONTHS:
        if p['joined'][:7]>m or (p.get('exitMonth') and m>=p['exitMonth']):
            continue
        r=p['legacyReview'] if p['legacy'] and m==MONTHS[0] else next((x for x in reviews if x['month']==m),None)
        versions=[subset(x,'month score version rule effective at salesTarget salesActual payTarget payActual rates')
                  for x in (r or {}).get('releases',[])]
        card['results'].append(dict(month=m,published=(r or {}).get('stage')=='published',versions=versions))
    return card


def scoped_positions(positions,months):
    """Keep the effective role at handoff, never the hidden original event or its proof."""
    fields='role department transferred'
    visible=[]
    previous=None
    for m in months:
        current=max((p for p in positions if p['month']<=m),key=lambda p:p['month'],default=None)
        if current is None or current is previous:
            continue
        if current['month']==m:
            visible.append(subset(current,'month effective '+fields))
        else:
            visible.append(dict(subset(current,fields),month=m,effective=m+'-01',carried=True))
        previous=current
    return visible


def present(state,view,result=None,only=None):
    role,m=view['role'],view['month']
    if role=='hr' and not only:
        return dict(state,result=result)
    people=[]
    reviews=[]
    for p in state['people']:
        if (only and p['employee']!=only) or not can_see(p,view,m):
            continue
        mine=[r for r in state['reviews'] if r['employee']==p['employee']]
        if role=='employee':
            people.append(personal(p,mine))
            continue
        months=[t for t in MONTHS if t>=p['joined'][:7] and (not p.get('exitMonth') or t<p['exitMonth']) and can_see(p,view,t)]
        p['visibleMonths']=months
        p['eligibleMonths']={k:v for k,v in p.get('eligibleMonths',{}).items() if k in months}
        if role!='hr':
            p['candidate']=''
            p['positions']=scoped_positions(p['positions'],months)
            p['training']=[subset(t,'course day') for t in p['training'] if role=='boss' or t['day'][:7] in months]
            p['assignments']=[dict(subset(a,'month effective owner'),history=[]) for a in p['assignments'] if a['month'] in months]
            if role=='manager':
                p['owner']=view['subject']
                p['periods']=[r for r in p['periods'] if r['reviewer']==view['subject']]
                if MONTHS[0] not in months:
                    p.update(legacyReview=None,legacyScores=[],legacyGoals=[],sheetHistory=[])
        people.append(p)
        reviews.extend(r for r in mine if r['month'] in months)
    if role=='employee':
        require(len(people)<=1,'工号不唯一，无法显示个人资料')
    if role=='manager' and result:
        result=subset(result,'employee month stage version')
    output=dict(candidates=[],people=people,reviews=reviews,result=result)
    if role!='employee':
        output['rosterMonths']=sorted({k for p in people for k in p['eligibleMonths']})
    return output
