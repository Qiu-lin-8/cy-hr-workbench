"""Local exceptions from a user-confirmed marketing workbook. No workbook, roles or amounts stored."""
import re
from .records import entries, fetch, put, stamp, text, require

def project(view):
    items=[r for r in entries('sheet_audit') if r['month']==view['month']]
    result=dict(batches=len(items),pending=0,confirmed=0,differences=0)
    for b in items:
        for v in b['rows']:
            done=str(v['row']) in b['proofs']
            result['confirmed' if done else 'pending']+=1
            if not done and v['diff']: result['differences']+=1
    if view['role']=='hr':
        result['batchesDetail']=sorted(items,key=lambda b:b['at'],reverse=True)
    return result

def act(data,view):
    month=view['month']
    require(view['role']=='hr' and month==data.get('month'),'请在 HR 视角核实本月原表')
    label=text(data,'ref','脱敏批号',32)
    require(re.fullmatch('[a-zA-Z0-9_-]{2,32}',label),'批号仅限 2 至 32 位字母、数字、横线和下划线')
    label=label.upper()
    key=month+'|'+label
    prior=fetch('sheet_audit',key)
    version=prior['version'] if prior else 0
    require(type(data.get('version')) is int and version==data['version'],'批次版本已变化，请刷新并核对')
    if data['action']=='audit_import':
        require(data.get('confirmed') is True,'请明确核实原表月份与批号')
        fingerprint=text(data,'fingerprint','批次摘要',64)
        require(re.fullmatch('[a-f0-9]{64}',fingerprint),'原表预览无效')
        rows=data.get('rows')
        require(isinstance(rows,list) and len(rows)<=1001 and type(data.get('total')) is int and
                0<data['total']<=1000,'原表行数异常')
        normalized=[]
        seen=set()
        for row in rows:
            keys=('row','diff','note','above','missing','formula','other')
            require(isinstance(row,dict) and all(type(row.get(k)) is int and 0<=row[k]<=1002 for k in keys)
                    and row['row'] not in seen and row['row']>=1,'预览行号或标记异常')
            seen.add(row['row'])
            normalized.append({k:row[k] for k in keys})
        require(not any(b['fingerprint']==fingerprint for b in entries('sheet_audit') if b['month']==month),
                '本月已登记这份原表，请沿用原批次')
        history=prior['history'] if prior else []
        if prior:
            require(data.get('replace') is True,'请确认换版，新版所列问题需要重新核实')
            history.append({k:v for k,v in prior.items() if k!='history'})
        row=dict(ref=label,month=month,version=version+1,at=stamp(),total=data['total'],
                 fingerprint=fingerprint,rows=normalized,proofs={},history=history)
    else:
        require(data['action']=='audit_answer' and prior,'未找到原表批次')
        line=data.get('row')
        require(type(line) is int and any(x['row']==line for x in prior['rows']),'未找到这条核查项')
        require(str(line) not in prior['proofs'],'原行已经处理，请刷新')
        proof=text(data,'proof','核对凭证编号',72)
        handler=text(data,'handler','经办人',30)
        outcome=text(data,'outcome','核对结果',25)
        require(outcome in ('原表已核实','已补凭证','已更正原单'),'请核对结果类型')
        prior['proofs'][str(line)]=dict(proof=proof,handler=handler,outcome=outcome,at=stamp())
        row=prior
    put('sheet_audit',key,row)
    return dict(ref=label,version=row['version'])
