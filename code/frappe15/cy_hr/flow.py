"""A bounded offline pilot. All writes commit with the Frappe POST transaction."""
import frappe
from workbench_actions import COMPANY, STAFF
from .api import scope,snapshot
from .records import entries,require,transaction
from . import hire,performance,archive,career,release,access,roster

def state():
    candidates=hire.list_candidates()
    hires={c['employee']:c for c in candidates if c['stage']=='hired'}
    current=snapshot()
    people=[]
    for row in current['people']:
        num=row.employee_number
        c=hires.get(row.name)
        if not c and num not in STAFF:continue
        if c and c['number']!=num:continue
        code,owner=(c['code'],c['owner']) if c else STAFF[num][1:]
        people.append(dict(employee=row.name,name=row.employee_name,number=num,role=row.designation,department=row.department or '',
             joined=str(row.date_of_joining),code=code,owner=owner,candidate=c['id'] if c else '',
             legacy=not c,legacyScores=row.scores,legacyGoals=row.goals))
    for group,category in (('periods','period'),('training','training'),('sheetHistory','sheet'),('assignments','assignment')):
        saved=entries(category)
        for p in people:
            p[group]=[x for x in saved if x['employee']==p['employee']]
    allowed={p['employee'] for p in people}
    reviews=[r for r in entries('review') if r['employee'] in allowed]
    career.enrich(people)
    release.enrich(people,reviews)
    versions=roster.enrich(people)
    return dict(candidates=candidates,people=people,reviews=reviews,rosterVersions=versions,rosterMonths=sorted(versions))

def present(view,result=None):
    current=access.present(state(),view,result)
    if view['role']=='hr':
        current['rosterHistory']=roster.history()
    return current

@frappe.whitelist(methods=['POST'])
def run(payload):
    scope()
    data=frappe.parse_json(payload)
    try:
        require(isinstance(data,dict) and isinstance(data.get('action'),str),'请选择办理步骤')
        action=data['action']
        view=data.get('_view')
        access.validate(view,action)
        if action=='read':
            return present(view)
        if action=='detail':
            current=state()
            person=access.member(current,view,data)
            return access.present(current,view,only=person['employee'])
        transaction()
        frappe.flags.mute_emails=True
        if action in ('roster_preview','roster_confirm'):
            return roster.handle(action,data,state()['people'])
        if action in ('period_preview','period_confirm'):
            result=archive.periods(data,state()['people'],action=='period_confirm')
            if action=='period_preview':return result
        elif action in ('apply','screen','interview','questions','offer','reject','onboard'):
            require(not frappe.db.exists('Webhook',{'enabled':1}),'启用了外发接口，演示办理已停止')
            result=hire.act(data)
        else:
            current=state()
            person=access.member(current,view,data)
            if action=='position':
                result=career.change(data,person)
            elif action=='training':
                result=archive.training(data,person)
            elif action=='assign':
                result=performance.assign(data,person)
            elif action in ('publish','summary') or (action=='review' and person['legacy'] and data.get('month')=='2026-11'):
                result=release.decide(data,person,current['reviews'],view)
            elif action in ('plan','score','review'):
                require(not person['legacy'] or data.get('month')=='2026-12','原有员工 11 月请使用表格复核')
                person['owner']=performance.owner_at(person,data.get('month'))
                data['_reviewer']=view['subject'] if view['role']=='manager' else 'HR（演示）'
                result=performance.act(data,person)
            else:
                raise ValueError('无法识别这项操作')
        return present(view,result)
    except ValueError as e:
        frappe.throw(str(e))
