"""Assignments against current facts. No private documents or amounts copied to management."""
from datetime import date
from .records import entries, fetch, put, text, require, stamp

def topics(raw,modules,month,feedback):
    d,i,s,w=map(modules.get,('development','incentives','staffing','pay'))
    people=[p for p in raw['people'] if p['joined'][:7]<=month and (not p.get('exitMonth') or p['exitMonth']>month)]
    owner_count=sum(not any(r['month']<=month and r['department'] for r in p['positions']) and not p['department']
                    for p in people)
    issues=sum(r['month']==month and r['valid'] and r['status']=='open' for r in feedback)
    month_rows={r['employee']:r for r in raw['reviews'] if r['month']==month}
    cohort=[p for p in people if p['eligibleMonths'].get(month,True)]
    stages=[(month_rows.get(p['employee']) or (p.get('legacyReview') if month=='2026-11' else None) or {}).get('stage') for p in cohort]
    return {
        'bonus':('核清激励与工资差异','incentives',i['pending']+w['pending'],'笔'),
        'marketing':('核实营销原表待查行','incentives',modules['audit']['pending'],'行'),
        'feedback':('答复员工考评疑问','performance',issues,'条'),
        'reviews':('跟进待复核月考','performance',stages.count('scored'),'人'),
        'release':('核对待发布结果','performance',stages.count('reviewed'),'人'),
        'revisit':('跟进回访后的复查','relations',d.get('followPending',0),'人'),
        'learning':('完成带教与课程反馈','training',d['trainingPending'],'人'),
        'trial':('完成首次试用回访','relations',d['visitPending'],'人'),
        'contract':('核实合同与续签进度','relations',d.get('contractPending',0),'项'),
        'handoff':('办结人事交接','relations',modules['moves']['pending'],'项'),
        'requests':('办理福利与调薪原单','incentives',w['openCases'],'项'),
        'gap':('跟进已核编岗位缺口','staffing',s['gap'] or 0,'人'),
        'structure':('核实在岗员工部门','employees',owner_count,'人')
    }

def project(source,month):
    saved=entries('work')
    existing={r['topic']:r for r in saved if r['month']==month}
    previous=[dict(month=r['month'],topic=r['topic'],label=source[r['topic']][0],
                   due=r['due'],stage=r['stage']) for r in saved
              if r['month']<month and r['stage']!='closed' and r['topic'] in source]
    previous.sort(key=lambda r:r['due'])
    items=[]
    options=[]
    for key,(label,module,count,unit) in source.items():
        rec=existing.get(key)
        data=dict(topic=key,label=label,module=module,count=count,unit=unit)
        if not rec or rec['stage']=='closed':
            if count: options.append(data)
        if rec:
            stage='active' if rec['stage']=='reported' and count else rec['stage']
            items.append(dict(rec,**data,stage=stage))
    items.sort(key=lambda r:(r['stage']=='closed',r['due']))
    return dict(items=items,options=options,previous=previous)

def act(data,source,view):
    month=view['month']
    topic=text(data,'topic','事项',32)
    require(data.get('month')==month and topic in source,'请核对月份和工作事项')
    action=data['action']
    allowed={'boss':('work_assign','work_close'),'hr':('work_claim','work_report')}
    require(action in allowed.get(view['role'],()),'无权办理当前交办步骤')
    count=source[topic][2]
    key=month+'|'+topic
    row=fetch('work',key)
    if action=='work_assign':
        require(count>0 and (not row or row['stage']=='closed'),'当前没有待处理记录或已交办')
        due=text(data,'due','跟进期限',10)
        require(date.fromisoformat(due).isoformat()==due and due[:7]==month,'请选择当月有效日期')
        history=row['history'] if row else []
        if row: history.append({k:v for k,v in row.items() if k!='history'})
        row=dict(topic=topic,stage='assigned',month=month,initial=count,due=due,at=stamp(),history=history)
    else:
        require(row,'当前没有交办记录')
        if action=='work_claim':
            require(row['stage']=='assigned','已经有人接收，请刷新')
            row.update(handler=text(data,'handler','责任人',32),claimedAt=stamp(),stage='active')
        elif action=='work_report':
            require(row['stage']=='active' and not count,'原事项仍有待办或已提交，请刷新并核实')
            row.update(note=text(data,'note','办理说明',200),reportedAt=stamp(),stage='reported')
        else:
            require(row['stage']=='reported' and not count,'待办未清或尚未收到处理回执')
            row.update(closedAt=stamp(),stage='closed')
    put('work',key,row)
    return dict(topic=topic,stage=row['stage'])

def reopen(source,month):
    for row in entries('work'):
        if (row['month']==month and row['stage']=='reported' and source[row['topic']][2]):
            row.setdefault('previousReports',[]).append(dict(note=row.pop('note'),at=row.pop('reportedAt')))
            row.update(stage='active')
            put('work',month+'|'+row['topic'],row)
