"""Join a checked, monthly sales ledger to native appraisal plans. Never approve a result."""
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
from . import performance, incentives
from .records import require, put, fetch, entries, stamp, text
from .hire import ROLE
from .calendar_scope import MONTHS

def total(rows, key):
    return sum((Decimal(str(x[key])) for x in rows if x[key] is not None), Decimal(0))

def by_number(rows):
    groups=defaultdict(list)
    for row in rows:
        groups[row['employee']].append(row)
    return groups

def receipt(month):
    record=fetch('sales_handoff',month)
    return {k:v for k,v in record.items() if k!='sheet'} if record else None

def transfer(data, view):
    from secrets import token_hex
    month=view['month']
    record=fetch('sales_handoff',month) or {}
    if data['action']=='ledger_send':
        sheet=data['sheet']
        require(view['role']=='boss' and month==sheet['month'] and month!=MONTHS[0],
                '请将工作月份切换到表内月份，11 月请使用原表复核')
        require(record.get('stage')!='pending','本月已有原表待核对，请先由 HR 处理')
        require(sheet['rows']!=(fetch('sales_book',month) or {}).get('rows'),'该表已保存，未重复交接')
        record=dict(id=token_hex(12),stage='pending',month=month,count=len(sheet['rows']),at=stamp(),note='',sheet=sheet)
    else:
        require(view['role']=='hr' and record.get('stage')=='pending' and record['id']==data.get('id'),
                '交接状态已变更，请刷新查看最新原表')
        record.update(stage='returned',note=text(data,'note','退回原因'),handledAt=stamp())
        record.pop('sheet')
    put('sales_handoff',month,record)
    return dict(id=record['id'],stage=record['stage'])

def inspect(current,data,view):
    inbox=fetch('sales_handoff',view['month']) or {}
    if data['action']=='ledger_inbox_preview':
        require(inbox.get('stage')=='pending' and inbox['id']==data.get('id'),'交接状态已变更，请刷新再查')
        sheet=inbox['sheet']
    else:
        require(inbox.get('stage')!='pending','请先核对或退回管理层交来的原表')
        sheet=data['sheet']
    return dict(checked=preview(current,sheet,view),sheet=sheet)

def position(p,month):
    moves=[r for r in p.get('positions',[]) if r.get('transferred') and r['month']<=month]
    return max(moves,key=lambda r:r['month'])['role'] if moves else p['role']

def preview(current, sheet, view):
    month=view['month']
    require(view['role']=='hr' and month==sheet['month'],'请先将工作月份切换至销售表的经营月')
    require(month!=MONTHS[0],'2026 年 11 月请沿用原始月报的表格复核入口')
    last=fetch('sales_book',month) or {}
    previous=by_number(last.get('rows',[]))
    groups=by_number(sheet['rows'])
    omitted=sorted(set(previous)-set(groups))
    people={p['number']:p for p in incentives.staff(current,month).values()}
    plans={r['employee']:r for r in current['reviews'] if r['month']==month}
    items=[]
    for number,rows in groups.items():
        p=people.get(number)
        r=plans.get(p['employee']) if p else None
        sales,paid,target=(total(rows,k) for k in ('sales','paid','target'))
        reason=''
        if not p:reason='没有唯一的当月在岗工号'
        elif not r:reason='请先设置当月销售和回款目标'
        elif position(p,month)!=ROLE or r.get('kind')=='external' or not p['code']:reason='该岗位无销售考核方案或业务员编号'
        elif r.get('code')!=p['code']:reason='考评与档案的业务员编号不同'
        elif r['owner']!=performance.owner_at(p,month) or rows[0]['lead']!=r['owner']:reason='表内主管与当月考核人不一致，请核对归属'
        elif p.get('eligibleMonths',{}).get(month) is False:reason='不在已确认的应考名单中'
        elif r.get('disputed'):reason='当前考评有待答复的员工疑问'
        elif any(not row['target'] for row in rows):reason='有品类缺少销售目标'
        elif target!=Decimal(r['salesTarget']):reason='分项目标与考评销售目标不符'
        elif Decimal(r['payTarget'])<=0:reason='考评缺有效回款目标'
        sources=[x['id'] for x in rows]
        item=dict(number=number,employee=p['employee'] if p else '',name=p['name'] if p else '',
                  sources=sources,owner=r['owner'] if r else '',stage=r['stage'] if r else '',
                  revision=r['version'] if r else 0, basis=r.get('basis','') if r else '',
                  sales=str(sales),paid=str(paid),target=str(target),payTarget=(r or {}).get('payTarget'),
                  before=(r or {}).get('score'),reason=reason)
        if not reason:
            rates=[min(Decimal(100),a*100/Decimal(t)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
                   for a,t in [(sales,target),(paid,r['payTarget'])]]
            item['score']=str(((rates[0]*70+rates[1]*30)/100).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))
            item['same']=previous.get(number)==rows and same_score(last,number,r)
        items.append(item)
    inbox=receipt(month) or {}
    return dict(version=last.get('version',0),month=month,items=items,omitted=omitted,
                handoffId=inbox.get('id') if inbox.get('stage')=='pending' else None,
                ready=not omitted and not any(x['reason'] for x in items) and any(not x.get('same') for x in items))

def same_score(book,number,r):
    return bool(r and book.get('sources',{}).get(number) and book['sources'][number]==r.get('source')
                and book['values'][number]==[r.get('salesActual'),r.get('payActual')])

def commit(current, data, view):
    sheet=data['sheet']
    checked=preview(current,sheet,view)
    require(checked==data.get('checked'),'考评版本、人员或源表发生变化，请重新核对')
    require(checked['ready'] and data.get('confirmed') is True,'存在异常或没有新数据，未写入考评')
    month=view['month']
    version=checked['version']+1
    ref=text(data,'reference','来源单号',48)
    last=fetch('sales_book',month)
    if last:
        put('sales_archive',month+'|'+str(last['version']),last)
    people={p['employee']:p for p in current['people']}
    sources,values={},{}
    for item in checked['items']:
        number=item['number']
        if item['same']:
            sources[number],values[number]=last['sources'][number],last['values'][number]
            continue
        p=people[item['employee']]
        source=f'销售实绩单 {month} v{version} · {ref} · {number} · {item["sources"][0]} 等 {len(item["sources"])} 行'
        score=performance.act(dict(action='score',salesActual=item['sales'],payActual=item['paid'],
            month=month,source=source,version=item['revision']),dict(p,owner=item['owner'],role=position(p,month)))
        require(Decimal(score['score'])==Decimal(item['score']),'试算与考评回读结果不一致，整单已撤销')
        sources[number]=source
        values[number]=[score['salesActual'],score['payActual']]
    book=dict(month=month,reference=ref,version=version,at=stamp(),rows=sheet['rows'],
              sources=sources,values=values)
    if checked['handoffId']:
        record=fetch('sales_handoff',month)
        require(record['sheet']==sheet,'交接原表已更新，请重新预览')
        record.update(stage='accepted',handledAt=stamp(),version=version)
        record.pop('sheet')
        book['handoffId']=record['id']
        put('sales_handoff',month,record)
    put('sales_book',month,book)
    return dict(version=version,changed=sum(not x['same'] for x in checked['items']))

def project(current,view):
    month=view['month']
    book=fetch('sales_book',month)
    if not book:return None
    plans={r['employee']:r for r in current['reviews'] if r['month']==month}
    people={p['number']:p for p in incentives.staff(current,month).values()}
    progress=[]
    for number in book['sources']:
        p=people.get(number)
        r=plans.get(p['employee']) if p else None
        linked=same_score(book,number,r)
        progress.append(dict(number=number,employee=p['employee'] if p else '',stage=r['stage'] if linked else 'detached',
                             score=r['score'] if linked else None,disputed=bool(r and r.get('disputed'))))
    result=dict(book,progress=progress)
    if view['role']=='hr':
        result['history']=sorted([x for x in entries('sales_archive') if x['month']==month],key=lambda x:-x['version'])
    return result
