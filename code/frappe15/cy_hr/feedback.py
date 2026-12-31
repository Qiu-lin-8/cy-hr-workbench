"""Employee receipt and questions are tied to one exact publication."""
from .records import entries, fetch, put, text, require, stamp
from .release import MONTHS, subset, verify_native

def record(current,person,month):
    if month==MONTHS[0] and person['legacy']:
        return person.get('legacyReview')
    return next((r for r in current['reviews'] if r['employee']==person['employee'] and r['month']==month),None)

def attach(current):
    people={p['employee']:p for p in current['people']}
    items=[]
    for row in entries('feedback'):
        p=people.get(row['employee'])
        if not p: continue
        r=record(current,p,row['month'])
        valid=bool(r and r['stage']=='published' and r['basis']==row['basis'])
        if valid and row['status']=='open':
            r['disputed']=True
        items.append(dict(row,valid=valid,number=p['number'],name=p['name']))
    return items

def visible(items,view):
    rows=[r for r in items if r['month']==view['month']]
    if view['role']=='hr':
        return sorted(rows,key=lambda x:x['at'],reverse=True)
    if view['role']=='employee':
        return [subset(r,'status version month at answer answeredAt question') for r in rows
                if r['number']==view['subject'] and r['valid']]
    return []

def act(data,current,view):
    employee=view['role']=='employee'
    action=data['action']
    month=view['month']
    require(month==data.get('month') and ((employee and action in ('result_ack','result_question')) or
            (action=='result_answer' and view['role']=='hr')),'当前角色无权处理此回执')
    p=next((p for p in current['people'] if p['employee']==data.get('employee')),None)
    require(p and (not employee or view['subject']==p['number']),'只能处理本人已发布的结果')
    r=record(current,p,month)
    require(r and r['stage']=='published' and type(data.get('version')) is int and data['version']==r['version'],
            '本版已失效，请重新查看本人发布结果')
    verify_native(r)
    key=r['basis']
    row=fetch('feedback',key)
    if not row:
        row=dict(employee=p['employee'],month=month,version=r['version'],basis=key,at=stamp(),status='new')
    if action=='result_answer':
        require(row['status']=='open','反馈已更新，请刷新')
        row.update(status='answered',answer=text(data,'answer','回复内容',400),answeredAt=stamp())
    elif action=='result_ack':
        require(row['status'] in ('new','answered'),'当前已签收或仍在核实')
        row.update(status='ack',receivedAt=stamp())
    else:
        require(row['status']=='new','本版已反馈，请查看办理记录')
        row.update(status='open',question=text(data,'question','待核实问题',400))
    put('feedback',key,row)
    return None
