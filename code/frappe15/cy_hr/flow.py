"""A bounded offline pilot. All writes commit with the Frappe POST transaction."""
import frappe
from workbench_actions import COMPANY, STAFF
from .api import scope,snapshot
from .records import entries,require,transaction
from . import hire,performance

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
        people.append(dict(employee=row.name,name=row.employee_name,number=num,role=row.designation,
             joined=str(row.date_of_joining),code=code,owner=owner,candidate=c['id'] if c else '',
             legacy=not c,legacyScores=row.scores,legacyGoals=row.goals))
    allowed={p['employee'] for p in people if not p['legacy']}
    reviews=[r for r in entries('review') if r['employee'] in allowed]
    return dict(candidates=candidates,people=people,reviews=reviews)

@frappe.whitelist(methods=['POST'])
def run(payload):
    scope()
    data=frappe.parse_json(payload)
    try:
        require(isinstance(data,dict) and isinstance(data.get('action'),str),'请选择办理步骤')
        action=data['action']
        if action=='read':return dict(state(),result=None)
        transaction()
        frappe.flags.mute_emails=True
        if action in ('apply','screen','interview','offer','reject','onboard'):
            require(not frappe.db.exists('Webhook',{'enabled':1}),'启用了外发接口，演示办理已停止')
            result=hire.act(data)
        elif action in ('plan','score','review'):
            person=next((p for p in state()['people'] if p['employee']==data.get('employee') and not p['legacy']),None)
            require(person,'请先为新员工办理入职，原有六人请用表格复核')
            result=performance.act(data,person)
        else:raise ValueError('无法识别这项操作')
        return dict(state(),result=result)
    except ValueError as e:
        frappe.throw(str(e))
