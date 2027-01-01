"""Reviewed results are independent records. Never derive them from monthly drafts."""
import re
from datetime import date
from .calendar_scope import MONTHS
from . import engine
frappe = engine.provider()
from .records import entries, require, stamp, text, put

ENDS = {'2026-H1': '2026-06-30', '2026-H2': '2026-12-31', '2026': '2026-12-31'}

def periods(data, people, confirm):
    rows = data.get('rows')
    require(isinstance(rows, list) and 0 < len(rows) <= 1000, '请上传有效的已审核考评')
    batch = text(data,'batch','导入批号',48)
    previous = {(x['employee'],x['period']): x for x in entries('period')}
    changes, seen = [], set()
    for item in rows:
        require(isinstance(item,dict) and type(item.get('row')) is int, '缺少来源行')
        pos = item['row']
        label = f'第 {pos} 行'
        matched = [p for p in people if p['number']==item.get('number')]
        require(len(matched)==1 and matched[0]['name']==item.get('name'),label+'工号与姓名未匹配唯一员工')
        p = matched[0]
        period = text(item,'period','考核期间',7)
        require(period in ENDS and p['joined']<=ENDS[period],label+'考核期间无效或早于入职')
        key = (p['employee'],period)
        require(key not in seen,label+'工号及考核期间重复')
        seen.add(key)
        score = text(item,'score','成绩',6)
        require(re.fullmatch(r'(?:\d{1,2}\.\d{2}|100\.00)',score),label+'分数须为百分制')
        rule = text(item,'rule','规则版本',40)
        reference = text(item,'reference','依据编号',40)
        require(rule.startswith('演示') and reference.startswith('DEMO-'),label+'仅支持虚构方案和依据编号')
        record = dict(name=p['name'],number=p['number'],employee=key[0],period=period,score=score,
                      reviewer=text(item,'reviewer','审核人',30),rule=rule,reference=reference)
        if key in previous:
            require(all(previous[key].get(k)==v for k,v in record.items()),label+'该员工本期已有不同的已审结果，禁止覆盖')
        else:
            changes.append(dict(record,row=pos,batch=batch,at=stamp(),actor=frappe.session.user))
    if confirm:
        for result in changes:
            put('period',result['employee']+'|'+result['period'],result)
    return dict(added=len(changes), skipped=len(rows)-len(changes))

def training(data, person):
    require(person,'找不到在职员工，请刷新')
    try:
        day=date.fromisoformat(text(data,'day','培训日期',10)).isoformat()
    except ValueError:
        raise ValueError('请填写有效培训日期') from None
    require(max(person['joined'],'2026-01-01')<=day and day[:7]<=MONTHS[-1],
            f'培训日期须在入职后或当日，限 2026-01 至 {MONTHS[-1]}')
    course=text(data,'course','培训课程',60)
    note=text(data,'note','培训记录',300)
    for old in person['training']:
        if old['course']==course and old['day']==day:
            require(old['note']==note,'已登记这一天的相同课程，请核实原记录')
            return old
    rec=dict(employee=person['employee'],course=course,day=day,note=note,at=stamp(),actor=frappe.session.user)
    put('training',person['employee']+'|'+frappe.generate_hash(length=16),rec)
    return rec
