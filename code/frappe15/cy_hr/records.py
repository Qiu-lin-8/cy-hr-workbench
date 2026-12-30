"""Supplement native DocTypes in the same MariaDB transaction, without storing credentials."""
import json
import frappe

def require(condition, message):
    if not condition:
        raise ValueError(message)

def text(data, key, label, size=80):
    val=data.get(key)
    require(isinstance(val,str) and val.strip() and len(val.strip())<=size, f'请填写{label}，限 {size} 字')
    require(not any(c in val for c in ('<','>','\0')), label+'不能包含尖括号或空字符')
    return val.strip()

def fetch(kind,key):
    row=frappe.db.sql('SELECT payload FROM cy_hr_flow WHERE category=%s AND ref=%s',(kind,key))
    return json.loads(row[0][0]) if row else None

def entries(kind):
    return [json.loads(r[0]) for r in frappe.db.sql('SELECT payload FROM cy_hr_flow WHERE category=%s ORDER BY ref',(kind,))]

def put(kind,key,obj):
    frappe.db.sql('INSERT INTO cy_hr_flow (category,ref,payload) VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload)',
                  (kind,key,json.dumps(obj,ensure_ascii=False,default=str)))
def transaction():
    require(frappe.db.sql("SELECT ref FROM cy_hr_flow WHERE category='control' AND ref='transaction' FOR UPDATE"),'流程表尚未初始化')
def stamp():
    return str(frappe.utils.now_datetime())[:19]
