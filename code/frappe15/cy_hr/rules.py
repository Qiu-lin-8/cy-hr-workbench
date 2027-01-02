"""Effective-dated non-sales templates. The selected plan is copied into each monthly result."""
from uuid import uuid4
from .calendar_scope import MONTHS
from .hire import ROLE
from .records import entries, put, require, stamp, text


def catalog():
    return sorted(entries('role_rule'), key=lambda x: (x['month'], x['version']), reverse=True)


def current(items, month):
    return next((r for r in items if r['month'] <= month), None)


def save(data, view):
    from .performance import weighted
    require(view['role']=='hr', '仅 HR 可保存岗位方案')
    role=text(data,'role','岗位名称',48)
    require(role!=ROLE,'销售代表请使用销售目标与实绩流程')
    month=data.get('month')
    require(month in MONTHS,'请选择有效的方案生效月份')
    title=text(data,'title','方案名称',32)
    reference=text(data,'reference','方案依据',100)
    rows=data.get('criteria')
    require(isinstance(rows,list) and all(isinstance(item,dict) for item in rows),'请核实指标与权重')
    normalized=weighted(dict(criteria=[dict(row,score='0') for row in rows]))['criteria']
    criteria=[dict(label=x['label'],weight=x['weight']) for x in normalized]
    prior=[r for r in catalog() if r['role']==role]
    require(type(data.get('version')) is int and data['version']==len(prior),'方案版本已更新，请刷新后重试')
    base=current(prior, month)
    require(not base or (title,reference,criteria)!=(base['title'],base['reference'],base['criteria']),
            '与当前适用方案一致，无需重复保存')
    item=dict(id=uuid4().hex, role=role, title=title, reference=reference, month=month,
              criteria=criteria, version=len(prior)+1, at=stamp())
    put('role_rule',item['id'],item)
    return item


def apply(data, role, month):
    plan=current([r for r in catalog() if r['role']==role], month)
    require(plan and data.get('ruleId')==plan['id'],'该月适用方案已变化或岗位不符，请刷新后重新试算')
    require(plan['criteria']==[dict(label=x['label'],weight=x['weight']) for x in data['criteria']],
            '分项与生效方案不符，请刷新后重新试算')
    return dict(data,rule=f"方案库 · {role} · {plan['title']} · v{plan['version']}",
                ruleMonth=plan['month'])
