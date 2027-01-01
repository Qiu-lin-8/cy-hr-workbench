"""Supplement native DocTypes in the same MariaDB transaction, without storing credentials."""
import json
from . import engine
frappe = engine.provider()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def text(data, key, label, size=80):
    val=data.get(key)
    require(isinstance(val,str) and val.strip() and len(val.strip())<=size, f'请填写{label}，限 {size} 字')
    require(not any(c in val for c in ('<','>','\0')), label+'不能包含尖括号或空字符')
    return val.strip()

def fetch(kind,key):
    if engine.local is not None:
        return engine.local.fetch(kind,key)
    row=frappe.db.sql('SELECT payload FROM cy_hr_flow WHERE category=%s AND ref=%s',(kind,key))
    return json.loads(row[0][0]) if row else None

def entries(kind):
    if engine.local is not None:
        return engine.local.entries(kind)
    return [json.loads(r[0]) for r in frappe.db.sql('SELECT payload FROM cy_hr_flow WHERE category=%s ORDER BY ref',(kind,))]

def put(kind,key,obj):
    if engine.local is not None:
        return engine.local.put(kind,key,obj)
    frappe.db.sql('INSERT INTO cy_hr_flow (category,ref,payload) VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload)',
                  (kind,key,json.dumps(obj,ensure_ascii=False,default=str)))
def transaction():
    if engine.local is not None:
        return engine.local.transaction()
    require(frappe.db.sql("SELECT ref FROM cy_hr_flow WHERE category='control' AND ref='transaction' FOR UPDATE"),'流程表尚未初始化')
def stamp():
    return str(frappe.utils.now_datetime())[:19]


def record_sheet(data,result):
    row=data['row']
    ref=result['appraisal']
    log=fetch('sheet',ref) or dict(employee=result['employee'],appraisal=ref,versions=[])
    values=dict(month=data['month'],score=result['score'],owner=result['owner'],code=row['code'],
                peopleRow=row['peopleRow'],salesRow=row['salesRows'][0],values=row['values'],
                rule='销售 70% · 回款 30% · v1')
    if row.get('referenceScore') is not None:
        values.update(referenceScore=row['referenceScore'],scoreDelta=row.get('scoreDelta'))
    last=log['versions'][-1] if log['versions'] else {}
    if result['changed'] or last.get('referenceScore')!=row.get('referenceScore') or any(last.get(k)!=v for k,v in values.items()):
        log['versions'].append(dict(values,effective='2026-11-01',at=stamp(),actor=frappe.session.user,
                  batch=frappe.generate_hash(length=12),version=len(log['versions'])+1))
        put('sheet',ref,log)
