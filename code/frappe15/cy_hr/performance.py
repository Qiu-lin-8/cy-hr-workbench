"""Native goals and draft appraisals with versioned, human-reviewed monthly figures."""
import re, calendar
from decimal import Decimal, ROUND_HALF_UP
import frappe
from workbench_actions import COMPANY,TEMPLATE,WEIGHTS
from .hire import lock
from .records import fetch,put,require,stamp,text

def amount(value,positive=False):
    require(isinstance(value,str) and re.fullmatch(r'\d{1,11}(?:\.\d{1,2})?',value.strip(),flags=re.ASCII),
            '金额请填写非负数字，最多两位小数，不能留空')
    v=Decimal(value)
    require(not positive or v>0,'考核目标必须大于 0')
    return format(v,'f')

def plan(d,p,key,month):
    sales=amount(d.get('salesTarget'),True)
    pay=amount(d.get('payTarget'),True)
    title=f"销售月考 {month} · {p['number']}（入职演示）"
    begin=month+'-01'
    end=month+'-'+str(calendar.monthrange(2026,int(month[-2:]))[1])
    require(not frappe.db.exists('Appraisal Cycle',{'cycle_name':title}),'该期考核已存在，请先核对档案')
    cycle=frappe.get_doc(dict(doctype='Appraisal Cycle',cycle_name=title,company=COMPANY,
        start_date=begin,end_date=end,status='In Progress',
        appraisees=[dict(employee=p['employee'],employee_name=p['name'],designation=p['role'],appraisal_template=TEMPLATE)],
        kra_evaluation_method='Automated Based on Goal Progress',calculate_final_score_based_on_formula=1,
        final_score_formula='goal_score_percentage',description='工作台销售月考演示。销售 70%，回款 30%，草稿交人工复核。')).insert()
    goals=[]
    for kra,target in zip(WEIGHTS,[sales,pay]):
        goal=frappe.get_doc(dict(doctype='Goal',employee=p['employee'],appraisal_cycle=cycle.name,
            goal_name=f"{p['number']} · {kra} · {month}",company=COMPANY,kra=kra,progress=0,
            start_date=max(p['joined'],begin),end_date=end,description=f'目标 {target} 元，尚未录入实绩。')).insert()
        goals.append(goal.name)
    return dict(employee=p['employee'],month=month,owner=p['owner'],cycle=cycle.name,appraisal='',goals=goals,
        salesTarget=sales,payTarget=pay,salesActual='',payActual='',source='',score=None,stage='planned',
        version=1,note='',updated=stamp(),history=[],actor=frappe.session.user)

def score(r,d,p,cycle):
    sales=amount(d.get('salesActual'))
    pay=amount(d.get('payActual'))
    source=text(d,'source','数据来源',160)
    pct=[]
    for name,kra,val,target in zip(r['goals'],WEIGHTS,[sales,pay],[r['salesTarget'],r['payTarget']]):
        goal=lock('Goal',name,'write')
        require(goal.kra==kra and goal.employee==p['employee'] and goal.appraisal_cycle==r['cycle']
                and goal.status not in ('Archived','Closed') and goal.docstatus==0,'考评目标已更改或关闭')
        raw=Decimal(val)*100/Decimal(target)
        progress=min(raw,Decimal(100)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
        pct.append(progress)
        goal.progress=float(progress)
        goal.description=f'{source}，编号 {p["code"]}。实际 {val} 元，目标 {target} 元，进度 {progress}%。'
        goal.save()
    if not r['appraisal']:
        doc=frappe.get_doc(dict(doctype='Appraisal',company=COMPANY,appraisal_cycle=cycle.name,
            employee=p['employee'],appraisal_template=TEMPLATE,rate_goals_manually=0,
            start_date=cycle.start_date,end_date=cycle.end_date))
        doc.set_kras_and_rating_criteria()
        doc.insert()
        r['appraisal']=doc.name
    doc=lock('Appraisal',r['appraisal'],'write')
    require(doc.employee==p['employee'] and doc.appraisal_cycle==r['cycle'] and doc.docstatus==0 and
            len(doc.appraisal_kra)==2 and {x.kra:x.per_weightage for x in doc.appraisal_kra}==WEIGHTS,
            '仅允许在原销售考评草稿上试算')
    expected=sum(x*w for x,w in zip(pct,WEIGHTS.values()))/100
    actual=Decimal(str(doc.final_score))
    require(abs(expected-actual)<=Decimal('0.0011'),'目标和考评回读分数不一致，本次更正已撤销')
    r.update(salesActual=sales,payActual=pay,source=source,score=format(actual.quantize(Decimal('0.01'),rounding=ROUND_HALF_UP),'f'),
             stage='scored',note='',reviewer='',reviewedAt='',rates=[str(x) for x in pct],nativeScore=str(actual))

def owner_at(person,month):
    return next((x['owner'] for x in person['assignments'] if x['month']==month),person['owner'])

def assign(data,p):
    month=data.get('month')
    require(month=='2026-12' and p['joined'][:7]<month,'演示支持对上月在职员工调整 12 月考核人')
    key=p['employee']+'|'+month
    require(not fetch('review',key),'请在制定当月目标之前确定考核人')
    new=text(data,'owner','新考核人',32)
    old=owner_at(p,month)
    require(data.get('previous')==old,'该员工考核人已经变更，请刷新后重试')
    require(new!=old,'新考核人没有变化')
    reason=text(data,'reason','变更原因',160)
    original=fetch('assignment',key)
    history=original['history'] if original else []
    history.append(dict(previous=old,owner=new,reason=reason,at=stamp(),actor=frappe.session.user))
    result=dict(employee=p['employee'],month=month,effective=month+'-01',owner=new,history=history)
    put('assignment',key,result)
    return result

def act(d,p):
    month=d.get('month')
    require(month in ('2026-11','2026-12') and month>=p['joined'][:7],'请选择入职当月或之后的演示月份')
    emp=lock('Employee',p['employee'])
    require(emp.employee_number==p['number'] and emp.status=='Active' and emp.company==COMPANY,'员工身份已变化')
    key=emp.name+'|'+month
    r=fetch('review',key)
    if d['action']=='plan':
        require(r is None,'本月已有考评计划，不可重复创建')
        require(d.get('owner',p['owner'])==p['owner'],'考核人发生变化，请刷新重新核对')
        r=plan(d,p,key,month)
        r.update(effective='2026-11-01',rule='销售 70% · 回款 30% · v1',code=p['code'],batch=frappe.generate_hash(length=12))
    else:
        require(r,'请先为该员工设置当月目标')
        require(r['owner']==p['owner'],'考核关系与原计划不一致，请先核实')
        require(type(d.get('version'))==int and d['version']==r['version'],'这条考评已更新，请刷新后重新核对')
        cycle=lock('Appraisal Cycle',r['cycle'])
        require(cycle.status=='In Progress' and cycle.company==COMPANY and cycle.final_score_formula=='goal_score_percentage'
                and cycle.calculate_final_score_based_on_formula and len(cycle.appraisees)==1
                and cycle.appraisees[0].employee==emp.name,'考核周期、人员或方案已变更')
        r['history'].append({k:r.get(k) for k in ('version','updated','score','stage','actor','salesActual','payActual','source','note','reviewer','reviewedAt','rule','effective','rates')})
        if d['action']=='score':
            score(r,d,p,cycle)
        elif d['action']=='review':
            require(r['stage']=='scored' and r['score'] is not None,'请先录入或更正实绩，再复核')
            doc=lock('Appraisal',r['appraisal'],'write')
            require(doc.employee==emp.name and doc.appraisal_cycle==cycle.name and doc.docstatus==0 and
                    Decimal(str(doc.final_score))==Decimal(r['nativeScore']),'原生草稿已发生变化，需重新核对实绩')
            for name,rate in zip(r['goals'],r['rates']):
                goal=lock('Goal',name)
                require(Decimal(str(goal.progress))==Decimal(rate) and goal.employee==emp.name,'目标已变更，请重新试算')
            r.update(stage='reviewed',reviewer=d['_reviewer'],reviewedAt=stamp(),note=text(d,'note','复核意见',500))
        r.update(version=r['version']+1,updated=stamp(),actor=frappe.session.user)
    put('review',key,r)
    return r
