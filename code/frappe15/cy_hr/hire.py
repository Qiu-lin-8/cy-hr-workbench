"""Role-linked recruiting and conversion. Native records keep their own document permissions."""
import re
from collections import Counter
from datetime import date
from . import engine
frappe = engine.provider()
from workbench_actions import STAFF,COMPANY
from . import staffing
from .records import entries,fetch,put,require,stamp,text

OPENING='HR-OPN-2026-0001'
ROLE='销售代表（演示）'
LEGACY='candidate.hr065@example.com'
def lock(kind,key,perm='read'):
    doc=frappe.get_doc(kind,key,for_update=True)
    doc.check_permission(perm)
    return doc

def base(app,source,resume):
    return dict(id=app.name,name=app.applicant_name,email=app.email_id,resume=resume,
                source=source,stage='applied',screen='',interview='',interviewer='',
                reason='',opening=OPENING,offer='',employee='',number='',code='',owner='',
                joined='',events=[],role=ROLE,questions=[],questionVersion=0)

def list_candidates():
    saved={r['id']:r for r in entries('hire')}
    openings=sorted({OPENING}|{r['opening'] for r in saved.values()})
    docs=frappe.get_list('Job Applicant',filters={'job_title':['in',openings]},
        fields=['name','applicant_name','email_id','cover_letter','status'],limit_page_length=0)
    result=[]
    for a in docs:
        if a.name in saved:
            result.append(saved[a.name])
        elif a.name==LEGACY:
            row=base(a,'历史样例',frappe.utils.strip_html(a.cover_letter or ''))
            offers=frappe.get_list('Job Offer',filters={'company':COMPANY,'job_applicant':a.name,
                        'status':'Accepted','docstatus':1},fields=['name'])
            if offers and a.status=='Accepted':
                row.update(offer=offers[0].name,stage='offered')
                result.append(row)
    # Retain the original applicant and its events when a request is closed or fully staffed.
    hired=Counter(staffing._norm(r.get('requestRef')) for r in result if r['stage']=='hired')
    closed={staffing._norm(p['requestRef']) for p in entries('staffing') if p['requestRef']
            and (p.get('closedAt') or hired[staffing._norm(p['requestRef'])]>=p['requested'])}
    for c in result:
        if c['stage'] in ('applied','screened','interviewed') and staffing._norm(c.get('requestRef')) in closed:
            c['requestClosed']=True
    return sorted(result,key=lambda r:r.get('updated',''),reverse=True)


def save_resume(c, attachment):
    require(isinstance(attachment,dict) and not c.get('resumeFile'),'原始简历已存在或文件无效')
    require(attachment.get('kind') in ('pdf','docx','txt') and 0<attachment.get('size',0)<=2097152,
            '简历文件格式或大小无效')
    put('resume_file',c['id'],attachment)
    c['resumeFile']={k:attachment[k] for k in ('name','kind','size','digest')}

def attach_resume(data):
    ref=text(data,'id','申请编号',140)
    c=next((x for x in list_candidates() if x['id']==ref),None)
    require(c,'未找到候选人')
    save_resume(c,data.get('_resumeFile'))
    c.pop('requestClosed',None)
    put('hire',c['id'],c)
    return {'id':ref,'resumeFile':c['resumeFile']}

def read_resume(data):
    ref=text(data,'id','申请编号',140)
    require(any(x['id']==ref and x.get('resumeFile') for x in list_candidates()),'此候选人尚无原始简历')
    attachment=fetch('resume_file',ref)
    require(attachment,'原始简历不存在，请核对本机资料')
    return attachment


def opening_for(plan):
    if not plan or plan['role']==ROLE:
        return lock('Job Opening',OPENING)
    saved=fetch('opening', plan['id'])
    if saved:
        return lock('Job Opening',saved['opening'])
    role=plan['role']
    if not frappe.db.exists('Designation',role):
        frappe.get_doc(dict(doctype='Designation',designation_name=role)).insert()
    opening=frappe.get_doc(dict(doctype='Job Opening',job_title=role+' · '+plan['requestRef'],
        company=COMPANY,designation=role,status='Open',publish=0)).insert()
    put('opening',plan['id'],dict(opening=opening.name))
    return opening

def create(data):
    ref=text(data,'requestRef','招聘申请编号',60) if data.get('requestRef') else ''
    plan=staffing.for_request(ref)
    if plan:
        require(not plan.get('closedAt'),'该申请已关闭剩余名额，请核对原单')
        month=data.get('_view',{}).get('month',plan['month'])
        require(month>=plan['month'],'请切换到原申请月份或后续月份')
        taken={c['id'] for c in list_candidates() if c['stage'] in ('hired','offered')
               and staffing._norm(c.get('requestRef'))==staffing._norm(ref)}
        require(len(taken)<plan['requested'],'该申请已有足额录用人选，不再登记候选人')
    if data.get('planId'):
        require(plan and plan['id']==data['planId'],'原招聘申请已发生变化，请刷新')
    role=plan['role'] if plan else ROLE
    require(not data.get('role') or data['role']==role,'岗位与原招聘申请不一致')
    require(not data.get('department') or (plan and data['department']==plan['department']),
            '部门与原招聘申请不一致')
    opening=opening_for(plan)
    require(opening.status=='Open' and opening.company==COMPANY and not opening.publish and opening.designation==role,'演示岗位已关闭或已变更')
    name=text(data,'name','姓名',30)
    email=text(data,'email','演示邮箱',95).lower()
    require(re.fullmatch(r'[a-z0-9][a-z0-9._+-]{0,60}@example\.(com|org)',email),'仅使用 example.org 或 example.com 的虚构邮箱')
    require(not frappe.db.exists('Job Applicant',{'email_id':email}),'此邮箱已有申请，打开原候选人即可继续')
    resume=text(data,'resume','简历摘要',1500)
    # Only HR can read candidate records. Keep imported text separate from the reviewed summary.
    original=text(data,'resumeOriginal','简历文本',6000) if data.get('resumeOriginal') else ''
    source=text(data,'source','来源',35) if data.get('source') else '内部推荐'
    a=frappe.get_doc(dict(doctype='Job Applicant',job_title=opening.name,email_id=email,applicant_name=name,
               designation=role,status='Open',country='China',currency='CNY',cover_letter=resume)).insert()
    result=base(a,source,resume)
    if original:
        result['resumeOriginal']=original
    if data.get('_resumeFile'):
        save_resume(result,data['_resumeFile'])
    for key,label,size in [('requestRef','招聘申请编号',60),('aiNote','原工具分析摘要',600)]:
        if data.get(key):result[key]=text(data,key,label,size)
    result.update(opening=opening.name,role=role)
    if plan:
        result.update(department=plan['department'],requestRef=plan['requestRef'],planMonth=plan['month'],planId=plan['id'])
    return result

def onboard(d,c,a):
    if engine.local is None:
        from hrms.hr.doctype.job_offer.job_offer import make_employee
    else:
        make_employee = engine.local.make_employee
    offer=lock('Job Offer',c['offer'])
    require(offer.job_applicant==a.name and offer.designation==c['role'] and offer.docstatus==1 and offer.status=='Accepted' and
            a.status=='Accepted' and offer.company==COMPANY,'需先确认该候选人已接受录用')
    number=text(d,'number','工号',15).upper()
    code=text(d,'code','业务员编号',24).upper() if c['role']==ROLE or d.get('code') else ''
    owner=text(d,'owner','考核人',32)
    require(re.fullmatch('[A-Z0-9][A-Z0-9-]{2,14}',number),'工号请使用 3 至 15 位字母、数字或短横线')
    require(not code or re.fullmatch('[A-Z0-9][A-Z0-9-]{2,23}',code),'业务员编号请使用 3 至 24 位字母、数字或短横线')
    require(number not in STAFF and not frappe.db.exists('Employee',{'employee_number':number}),'工号已存在，请核对员工档案')
    require(not code or code not in {r[1] for r in STAFF.values()} and not any(r['code']==code for r in entries('hire')),'此业务员编号已绑定其他员工')
    require(not frappe.db.exists('Employee',{'job_applicant':a.name}) and
            not frappe.db.exists('Employee',{'personal_email':a.email_id}),'已有关联员工，不可重复入职')
    try:
        dob=date.fromisoformat(str(d.get('birthday')))
        day=date.fromisoformat(str(d.get('joined')))
    except ValueError:
        raise ValueError('请填写有效的出生和入职日期') from None
    require(date(1900,1,1)<dob<day,'出生日期应早于入职日期')
    gender=d.get('gender')
    require(gender in ('Female','Male','Prefer not to say','Other'),'请选择性别或不透露')
    emp=make_employee(offer.name)
    emp.update(dict(first_name=a.applicant_name,personal_email=a.email_id,job_applicant=a.name,
              employee_number=number,gender=gender,date_of_birth=dob,date_of_joining=day,
              scheduled_confirmation_date=None,company=COMPANY,designation=c['role'],status='Active',
              naming_series='HR-EMP-'))
    emp.insert()
    require(emp.job_applicant==a.name and emp.employee_number==number and emp.employee_name==c['name'],'员工信息校验未通过')
    c.update(employee=emp.name,number=number,code=code,owner=owner,joined=str(day),stage='hired')

def save_questions(c, data):
    """Only HR-selected prompts are persisted. A lexical match is never a verified decision."""
    revision = c.get('questionVersion', 0)
    require(type(data.get('questionVersion')) is int and data['questionVersion'] == revision,
            '问题清单已更新，请刷新后重新核对')
    items = data.get('questions')
    require(isinstance(items, list) and len(items) <= 6, '每人最多保留 6 个面试问题')
    prompts, seen = [], set()
    for item in items:
        require(isinstance(item, dict), '请检查问题清单')
        prompt = text(item, 'question', '面试问题', 180)
        require(prompt not in seen, '面试问题重复，请合并后保存')
        seen.add(prompt)
        judgment = text(item, 'judgment', '原工具分析', 600) if item.get('judgment') else ''
        evidence = text(item, 'evidence', '简历引文', 300) if item.get('evidence') else ''
        require(not judgment or judgment in c.get('aiNote', ''), '原工具分析内容无法核对，请刷新')
        require(not evidence or evidence in c['resume'], '简历引文无法核对，请按原文摘录')
        prompts.append(dict(question=prompt, judgment=judgment, evidence=evidence, answer=''))
    if prompts == c.get('questions', []):
        return False
    c.update(questions=prompts, questionVersion=revision + 1)
    return True


def record_answers(c, data):
    questions = c.get('questions', [])
    if not questions and not data.get('answers'):
        return
    require(type(data.get('questionVersion')) is int and data['questionVersion'] == c.get('questionVersion', 0),
            '问题清单已更新，请刷新后补充面试答复')
    answers = data.get('answers')
    require(isinstance(answers, list) and len(answers) == len(questions), '请按问题逐条填写面试答复')
    values = []
    for q, item in zip(questions, answers):
        require(isinstance(item, dict) and item.get('question') == q['question'], '面试问题已变化，请刷新')
        values.append(text(item, 'answer', '面试答复或待确认原因', 400))
    for q, answer in zip(questions, values):
        q['answer'] = answer


def act(data):
    action=data['action']
    if action=='apply':
        c=create(data)
    else:
        ref=text(data,'id','申请编号',140)
        c=next((x for x in list_candidates() if x['id']==ref),None)
        require(c,'未找到可办理的候选人')
        require(not c.pop('requestClosed',False) or action=='reject','原申请已关闭或已到齐，不能继续选拔')
        plan=staffing.for_request(c.get('requestRef'))
        require(not c.get('planId') or plan and plan['id']==c['planId'],'原招聘申请已变更，请核对')
        if plan and action not in ('onboard','reject'):
            require(not plan.get('closedAt'),'该申请已关闭，不可继续选拔或录用')
            require(staffing._matches(c,plan),'候选人与原申请岗位不符，请核对')
        if action=='onboard' and c['stage']=='hired':
            require(c['number']==data.get('number') and c['code']==str(data.get('code','')).strip().upper()
                    and c['joined']==data.get('joined'),'已入职，无法创建第二份档案或更改入职日期')
            return c
        month=staffing.arrival_month(data.get('joined')) if action=='onboard' else data.get('_view',{}).get('month')
        require(month in staffing.MONTHS and (not plan or month>=plan['month'])
                and all(e.get('month','')<=month for e in c['events']),
                '请按原申请及上次办理月份顺序操作')
        a=lock('Job Applicant',ref,'write')
        require(a.job_title==c['opening'] and a.designation==c['role'] and a.applicant_name==c['name'] and c['email']==a.email_id,'申请已发生变化，请重新核对')
        phase=c['stage']
        if action=='questions':
            require(phase in ('applied','screened') and a.status in ('Open','Replied'), '仅可在面试前调整问题清单')
            if not save_questions(c, data):
                return c
        elif action=='reject':
            require(phase in ('applied','screened','interviewed'),'当前状态无法终止招聘')
            c.update(stage='rejected',reason=text(data,'note','终止原因',600))
            a.status='Rejected'
            a.save()
        elif action=='onboard':
            require(phase=='offered','录用尚未确认，不能办理入职')
            onboard(data,c,a)
        else:
            require(a.status in ('Open','Replied') and {'screen':'applied','interview':'screened','offer':'interviewed'}.get(action)==phase,'办理阶段已变化，请先刷新记录')
            if action=='screen':
                if c.get('aiNote'):
                    c['evidence']=text(data,'evidence','已核对的简历原文',300)
                    require(c['evidence'] in c['resume'],'请从原简历摘要直接摘录证据，核实后再通过')
                c.update(stage='screened',screen=text(data,'note','初筛意见',600))
            elif action=='interview':
                record_answers(c, data)
                c.update(stage='interviewed',interviewer=text(data,'interviewer','面试人',40),interview=text(data,'note','面试意见',800))
            elif action=='offer':
                offer=frappe.get_doc(dict(doctype='Job Offer',job_applicant=a.name,applicant_name=a.applicant_name,
                    applicant_email=a.email_id,company=COMPANY,designation=c['role'],offer_date=frappe.utils.today(),
                    status='Awaiting Response',terms='仅限本机招聘演示，不对外发送。')).insert()
                offer.status='Accepted'
                offer.submit()
                a.reload()
                require(offer.docstatus==1 and a.status=='Accepted','未能联动申请人状态，请核实录用记录')
                c.update(stage='offered',offer=offer.name)
    c['updated']=stamp()
    month=data.get('_view',{}).get('month')
    if action=='onboard':
        month=c['joined'][:7]
    c['events'].append(dict(action=action,at=c['updated'],actor=frappe.session.user,
                            month=month or '',previous='' if action=='apply' else phase))
    put('hire',c['id'],c)
    return c
