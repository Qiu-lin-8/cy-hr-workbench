"""A bounded offline pilot. All writes commit with the Frappe POST transaction."""
from . import engine
frappe = engine.provider()
from workbench_actions import COMPANY, STAFF
if engine.local is None:
    from .api import scope,snapshot
else:
    snapshot=engine.local.snapshot
from .calendar_scope import MONTHS
from .records import entries,require,transaction
from . import hire,performance,archive,career,release,access,roster,staffing,development,incentives,moves,feedback,followup,audit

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
    moves.enrich(people)
    release.enrich(people,reviews)
    versions=roster.enrich(people)
    current=dict(candidates=candidates,people=people,reviews=reviews,rosterVersions=versions,rosterMonths=sorted(versions))
    current['_feedback']=feedback.attach(current)
    return current

def modules_for(raw,view):
    return dict(audit=audit.project(view),staffing=staffing.project(raw,view),development=development.project(raw,view),
                incentives=incentives.project(raw,view),pay=incentives.project_pay(raw,view),moves=moves.project(raw,view))

def present(view,result=None,changed=False):
    raw=state()
    modules={}
    if view['role'] in ('hr','boss'):
        # Compute the safe aggregates before access.present removes HR-only source fields.
        modules=modules_for(raw,view)
        from . import ledger
        modules['ledger']=ledger.project(raw,view)
        modules['handoff']=ledger.receipt(view['month'])
        if view['role']=='boss':
            from . import executive
            modules['executive']=executive.project(raw,view)
        source=followup.topics(raw,modules,view['month'],raw['_feedback'])
        if changed:
            followup.reopen(source,view['month'])
        modules['work']=followup.project(source,view['month'])
        if view['role']=='hr':
            modules['recruitmentCases']=[]
        modules['recruitment']=staffing.recruitment(raw,view['month'],modules.get('recruitmentCases'))
    messages=feedback.visible(raw.pop('_feedback'),view)
    if messages: modules['feedback']=messages
    current=access.present(raw,view,result)
    current.update(modules)
    if view['role']=='hr':
        current['rosterHistory']=roster.history()
        from . import rules
        current['roleRules']=rules.catalog()
    return current

def dispatch(data):
    try:
        require(isinstance(data,dict) and isinstance(data.get('action'),str),'请选择办理步骤')
        action=data['action']
        view=data.get('_view')
        access.validate(view,action)
        if action=='read':
            return present(view)
        if action=='resume_original':
            return hire.read_resume(data)
        if action=='detail':
            current=state()
            person=access.member(current,view,data)
            return access.present(current,view,only=person['employee'])
        transaction()
        if engine.local is None:
            frappe.flags.mute_emails=True
        if action in ('roster_preview','roster_confirm'):
            return roster.handle(action,data,state()['people'])
        if action in ('ledger_preview','ledger_inbox_preview'):
            from . import ledger
            return ledger.inspect(state(),data,view)
        if action in ('ledger_send','ledger_return'):
            from . import ledger
            result=ledger.transfer(data,view)
        elif action=='ledger_commit':
            from . import ledger
            result=ledger.commit(state(),data,view)
        elif action=='rule_save':
            from . import rules
            result=rules.save(data,view)
        elif action.startswith('staffing_'):
            result=staffing.act(data,state(),view)
        elif action.startswith('dev_') or action in ('coach_plan','coach_finish','probation_visit'):
            result=development.act(data,state(),view)
        elif action.startswith('pay_') or action in ('incentive_save','incentive_confirm'):
            result=incentives.act(data,state(),view)
        elif action in ('audit_import','audit_answer'):
            result=audit.act(data,view)
        elif action=='org_fill':
            result=moves.fill_department(data,state(),view)
        elif action in ('move_open','move_confirm','move_cancel'):
            result=moves.act(data,state(),view)
        elif action in ('result_ack','result_question','result_answer'):
            result=feedback.act(data,state(),view)
            if action=='result_question':
                raw=state()
                boss=dict(role='boss',month=view['month'])
                source=followup.topics(raw,modules_for(raw,boss),view['month'],raw['_feedback'])
                followup.reopen(source,view['month'])
        elif action in ('work_assign','work_claim','work_report','work_close'):
            raw=state()
            source=followup.topics(raw,modules_for(raw,view),view['month'],raw['_feedback'])
            result=followup.act(data,source,view)
        elif action in ('period_preview','period_confirm'):
            result=archive.periods(data,state()['people'],action=='period_confirm')
            if action=='period_preview':return result
        elif action=='resume_attach':
            result=hire.attach_resume(data)
        elif action in ('apply','screen','interview','questions','offer','reject','onboard'):
            require(not frappe.db.exists('Webhook',{'enabled':1}),'启用了外发接口，演示办理已停止')
            plan=None
            if action in ('offer','onboard'):
                current=state()
                c=next((row for row in current['candidates'] if row['id']==data.get('id')),None)
                require(c,'未找到该候选人，请刷新')
                plan=staffing.check_slot(c,current,action,data.get('joined'),view['month'])
            result=hire.act(data)
            if action=='onboard' and plan:
                # Keep the native employee and effective position in the same transaction.
                career.change(dict(employee=result['employee'],month=plan['month'],department=plan['department'],
                    role=plan['role'],reference='招聘申请 '+plan['requestRef']), result)
        else:
            current=state()
            person=access.member(current,view,data)
            month=data.get('month',view['month'])
            if action=='training': month=str(data.get('day') or '')[:7]
            require(not person.get('exitMonth') or month<person['exitMonth'],'员工当月已经离岗')
            if action=='position':
                result=career.change(data,person)
            elif action=='training':
                result=archive.training(data,person)
            elif action=='assign':
                result=performance.assign(data,person)
            elif action in ('publish','summary') or (action=='review' and person['legacy'] and data.get('month')=='2026-11'):
                result=release.decide(data,person,current['reviews'],view)
            elif action in ('plan','score','review','position_result','weighted_result'):
                require(not person['legacy'] or data.get('month') in MONTHS[1:],'原有员工 11 月请使用表格复核')
                person['owner']=performance.owner_at(person,data.get('month'))
                if any(r.get('transferred') and r['month']<=month for r in person['positions']):
                    person['role']=max((r for r in person['positions'] if r['month']<=month),key=lambda r:r['month'])['role']
                data['_reviewer']=view['subject'] if view['role']=='manager' else 'HR（演示）'
                result=performance.act(data,person)
            else:
                raise ValueError('无法识别这项操作')
        return present(view,result,changed=True)
    except ValueError as e:
        if engine.local is not None:
            raise
        frappe.throw(str(e))


if engine.local is None:
    @frappe.whitelist(methods=['POST'])
    def run(payload):
        scope()
        return dispatch(frappe.parse_json(payload))
else:
    def run(payload):
        import json
        return dispatch(json.loads(payload))
