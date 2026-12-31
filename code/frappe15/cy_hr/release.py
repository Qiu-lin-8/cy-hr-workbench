"""Workstation decisions. Native appraisals remain drafts, including after local publication."""
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from .records import entries, put, require, stamp, text
from .hire import lock
from .calendar_scope import MONTHS

RULE = '演示销售月考 v1 · 销售 70% / 回款 30%'
EFFECTIVE = '2026-11-01'


def subset(record, fields):
    return {k:record[k] for k in fields.split() if k in record}


def legacy(p):
    if not p['legacy'] or len(p['legacyScores']) != 1:
        return None
    original=p['legacyScores'][0]
    goals=[next((g for g in p['legacyGoals'] if g['kra'].startswith(label)),None)
           for label in ('销售','回款')]
    r=dict(employee=p['employee'],month=MONTHS[0],owner=p['owner'],appraisal=original['name'],
           score=format(Decimal(str(original['final_score'])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP),'f'),
           nativeScore=str(original['final_score']),stage='draft',rule=RULE,
           rates=[str(g['progress']) if g else None for g in goals],
           goals=[g['name'] for g in goals if g],history=[],version=0,source='',note='')
    log=next((x['versions'] for x in p['sheetHistory'] if x['appraisal']==r['appraisal']),[])
    if not log or not all(goals):
        return r
    v=log[-1]
    a,b,c,d=map(Decimal,v['values'])
    capped=[min(Decimal(100),actual*100/target).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
            for target,actual in ((a,b),(c,d))]
    if (v['score']!=r['score'] or v['owner']!=p['owner'] or v['code']!=p['code']
        or list(map(Decimal,r['rates']))!=capped):
        return r
    r['salesTarget'],r['salesActual'],r['payTarget'],r['payActual']=v['values']
    if v.get('referenceScore') is not None:
        r.update(referenceScore=v['referenceScore'],scoreDelta=v.get('scoreDelta'))
    r.update(version=v['version'],updated=v['at'],batch=v['batch'],rule=v['rule'],
             source=f"月度经营第 {v['salesRow']} 行 · 人员映射第 {v['peopleRow']} 行 · {v['code']}")
    return r


def digest(row):
    raw=json.dumps(row,sort_keys=True,ensure_ascii=False,default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def enrich(people,reviews):
    """A change of source or plan invalidates sign-off even if the final rounded score is identical."""
    decisions={(x['employee'],x['month']):x for x in entries('decisions')}
    records={(r['employee'],r['month']):r for r in reviews}
    for p in people:
        p['legacyReview']=legacy(p)
        if p['legacyReview']:
            records[p['employee'],MONTHS[0]]=p['legacyReview']
        prior=''
        for m in MONTHS:
            key=p['employee'],m
            r=records.get(key)
            if not r:
                prior=''
                continue
            r.setdefault('effective',EFFECTIVE)
            r.setdefault('rule',RULE)
            item=decisions.get(key,{})
            r['basis']=digest(subset(r,'employee month owner code batch appraisal goals salesTarget payTarget salesActual payActual rates source score rule effective version nativeScore criteria'))
            approvals=item.get('reviews',[])
            if r['stage']=='draft' and approvals:
                latest=approvals[-1]
                if latest['basis']==r['basis']:
                    r.update(stage='reviewed',note=latest['note'],reviewer=latest['by'],reviewedAt=latest['at'])
                r['history']=[dict(v,stage='reviewed',updated=v['at']) for v in approvals if v['basis']!=r['basis']]
            releases=item.get('releases',[])
            r['releases']=releases
            if r['stage']=='reviewed' and releases and releases[-1]['basis']==r['basis']:
                r.update(stage='published',publishedAt=releases[-1]['at'])
            # A review advances the workflow version without changing the numbers being cited.
            summary_basis=r['basis']
            history=r.get('history') or []
            if r['stage'] in ('reviewed','published') and history and history[-1]['stage']=='scored':
                summary_basis=digest(dict(subset(r,'employee month owner code batch appraisal goals salesTarget payTarget salesActual payActual rates source score rule effective nativeScore criteria'),version=history[-1]['version']))
            r['summaryKey']=digest([prior,summary_basis])
            if item.get('summary'):
                valid_keys=(r['summaryKey'],digest([prior,r['basis']]))
                r['summary']=dict(item['summary'],stale=item['summary']['key'] not in valid_keys)
                if not r['summary']['stale']:
                    r['summary'].update(key=r['summaryKey'],version=r['version'])
            prior=summary_basis


def verify_native(r):
    if r.get('kind')=='external':
        from .records import fetch
        current=fetch('review',r['employee']+'|'+r['month'])
        stage='reviewed' if r['stage']=='published' else r['stage']
        require(current and current['stage']==stage and current.get('criteria')==r.get('criteria') and all(current[k]==r[k] for k in ('source','rule','score','version','owner')),
                '岗位考评来源已变化，请重新核实')
        return
    doc=lock('Appraisal',r['appraisal'])
    require(doc.employee==r['employee'] and doc.docstatus==0 and
            Decimal(str(doc.final_score))==Decimal(r['nativeScore']),'原生考评已变更，请重新核对')
    require(len(r['goals'])==2 and len(r['rates'])==2,'目标依据不完整')
    for name,rate in zip(r['goals'],r['rates']):
        goal=lock('Goal',name)
        require(goal.employee==r['employee'] and goal.appraisal_cycle==doc.appraisal_cycle and
                Decimal(str(goal.progress))==Decimal(rate),'原生目标已变更，请重新核对')


def decide(data,person,records,view):
    from .records import fetch
    m=data.get('month')
    emp=person['employee']
    r=person['legacyReview'] if person['legacy'] and m==MONTHS[0] else next(
        (v for v in records if v['employee']==emp and v['month']==m),None)
    require(r and r.get('score') is not None and r.get('source'),'请先核对来源并保存实绩，再办理确认')
    require(type(data.get('version'))==int and data['version']==r['version'] and
            data.get('basis')==r['basis'],'数据或版本已变化，请刷新后重新核对')
    verify_native(r)
    key=emp+'|'+m
    entry=fetch('decisions',key) or dict(employee=emp,month=m,reviews=[],releases=[])
    by=view['subject'] if view['role']=='manager' else 'HR（演示）'
    event=dict(basis=r['basis'],version=r['version'],at=stamp(),by=by,score=r['score'])
    if data['action']=='review':
        require(r['stage']=='draft','当前草稿不可重复复核')
        entry['reviews'].append(dict(event,note=text(data,'note','复核意见',500),source=r['source']))
    elif data['action']=='summary':
        require(data.get('summaryKey')==r['summaryKey'],'对比月份已变化，请刷新后核对摘要')
        require(not r.get('summary') or r['summary']['stale'],'本版摘要已确认')
        entry['summary']=dict(key=r['summaryKey'],confirmedAt=event['at'],by=by,version=r['version'])
    elif data['action']=='publish':
        require(r['stage']=='reviewed' and data.get('confirmed') is True,'请先完成复核并明确确认发布')
        entry['releases'].append(dict(event,**subset(r,'rule effective salesTarget payTarget salesActual payActual rates month')))
    else:
        raise ValueError('不支持此确认类型')
    put('decisions',key,entry)
    return dict(employee=emp,month=m)
