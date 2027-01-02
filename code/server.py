"""仅绑定回环地址。显式确认后可写入专属演示站点考评草稿。"""
import frappe_client, period_import, roster
from frappe15.cy_hr.calendar_scope import MONTHS
import json, sys, secrets, webbrowser, threading
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from collections import OrderedDict
from core import ROOT,parse,example,comparison_example,calculate,review,review_many,export,LIMIT

HERE=ROOT/'code'
HOST='127.0.0.1:18965'
XLSX='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
samples={'/compare.xlsx':comparison_example(),'/sample.xlsx':example(),'/fixed.xlsx':example(True),'/periods.xlsx':period_import.example()}
assets={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
assets.update({'/flow.js':('flow.js','text/javascript'),'/flow.css':('flow.css','text/css')})
for part in ('archive','efficiency','evidence','growth','assist','analytics','desk','roster','compare','worksheet','staffing','incentives','development','hub','bonus_sheet','operations','interview','sales_insights','resume_batch','fusion_search','fusion_agenda','fusion_stats','fusion','rules','ledger','copilot','local_access','executive'):
    assets['/'+part+'.js']=(part+'.js','text/javascript')
    assets['/'+part+'.css']=(part+'.css','text/css')
# Brand artwork stays local to this customer's installation.
BRAND=ROOT/'assets'/'SUPOR-logo-orange.png'
views=OrderedDict()
sessions=OrderedDict()
previews=OrderedDict()
rosters=OrderedDict()
audit_previews=OrderedDict()
ledger_previews=OrderedDict()
lock=threading.Lock()

class App(BaseHTTPRequestHandler):
    backend=frappe_client
    standalone=False
    auth=None
    def log_message(self,*_):
        pass
    def check(self):
        return self.headers.get('Host')==HOST and self.headers.get('Origin','http://'+HOST)=='http://'+HOST
    def output(self,body,kind='application/json',status=200,filename=None):
        if kind=='application/json':
            body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',kind+('' if kind==XLSX else '; charset=utf-8'))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; media-src 'self' blob:; object-src 'none'; frame-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length',str(len(body)))
        if filename:
            self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError):
            pass
    def do_GET(self):
        if not self.check(): return self.send_error(403)
        if self.path.startswith('/?'):
            self.path='/'
        if self.path=='/sky.svg':
            return self.output((ROOT/'assets'/'sky.svg').read_bytes(),'image/svg+xml')
        if self.path=='/supor.png' and BRAND.is_file():
            return self.output(BRAND.read_bytes(),'image/png')
        if self.path in assets:
            path,kind=assets[self.path]
            raw=(HERE/path).read_bytes()
            if self.path=='/' and self.standalone:
                raw=raw.replace(b'<html ',b'<html data-mode="standalone" ',1)
            if self.path=='/' and self.auth:
                raw=raw.replace(b'<html ',b'<html data-accounts="on" ',1)
            if self.path=='/' and BRAND.is_file():
                raw=raw.replace(b'<!--region-logo-->',b'<img src="/supor.png" alt="SUPOR" width="136">')
            return self.output(raw,kind)
        if self.path in ('/roster-template','/bonus-template'):
            with lock:
                view,_=views.get(self.headers.get('X-View',''),(None,None))
            if self.auth:
                identity=self.auth.check(self.headers.get('X-HR-Session',''))
                if not identity or not view or identity['name']!=view.get('_principal') or identity['role']!='hr':
                    return self.output({'message':'请使用 HR 账号登录'},status=403)
            if not view or view['role']!='hr':
                return self.output({'message':'请先选择 HR 演示视角'},status=403)
            if self.path=='/bonus-template':
                import bonus_sheet
                return self.output(bonus_sheet.example(),XLSX,filename='incentive-example.xlsx')
            return self.output(roster.template(view['month']),XLSX,filename='roster-'+view['month']+'.xlsx')
        if self.path=='/ledger-example.xlsx':
            import sales_sheet
            return self.output(getattr(self,'link_sample',None) or sales_sheet.link_example(),XLSX,filename='HR-sales-2026-12.xlsx')
        if self.path=='/sales-template.xlsx':
            import sales_sheet
            return self.output(sales_sheet.example(),XLSX,filename='sales-template.xlsx')
        if self.path in samples:
            return self.output(samples[self.path],XLSX,filename=self.path[1:])
        if self.path=='/health':
            return self.output({'app':'hr065','mode':'standalone'} if self.standalone else {'app':'hr065'})
        if self.path=='/favicon.ico':return self.output(b'','image/x-icon',204)
        self.send_error(404)
    def do_POST(self):
        if not self.check() or self.headers.get('X-HR-Demo')!='1':
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<=n<=(4*((LIMIT+2)//3)+32768 if self.path=='/resume-save' else LIMIT):
                raise ValueError('每个文件最多 2 MB')
            payload=self.rfile.read(n)
            token=self.headers.get('X-View','')
            identity=None
            if self.auth:
                if self.path=='/login' and n<=1024:
                    return self.output(self.auth.login(json.loads(payload)))
                identity=self.auth.check(self.headers.get('X-HR-Session',''),self.path=='/logout')
                if self.path=='/logout':return self.output({'ok':True})
                if not identity:return self.output({'message':'登录已失效，请重新登录'},status=401)
                if self.path=='/whoami':return self.output(identity)
            if self.path=='/view':
                if n>1024:raise ValueError('请选择有效演示视角')
                v=json.loads(payload)
                if not isinstance(v,dict) or v.get('role') not in ('hr','manager','boss','employee') or v.get('month') not in MONTHS:
                    raise ValueError('请选择有效演示视角及月份')
                subject=v.get('subject','')
                if not isinstance(subject,str) or len(subject)>32 or (v['role'] in ('manager','employee') and not subject.strip()):
                    raise ValueError('请指定演示考核人或工号')
                scope=dict(role=v['role'],subject=subject.strip(),month=v['month'])
                if identity:
                    if scope['role']!=identity['role'] or scope['subject']!=identity['subject']:
                        return self.output({'message':'当前账号无此权限'},status=403)
                    scope['_principal']=identity['name']
                issued=secrets.token_urlsafe(24)
                with lock:
                    old=views.get(token)
                    if identity and old and old[0].get('_principal')!=identity['name']:
                        return self.output({'message':'请核对工作台账号'},status=403)
                    views.pop(token,None)
                    group=old[1] if old else secrets.token_urlsafe(18)
                    views[issued]=(scope,group)
                    if len(views)>128:views.popitem(last=False)
                return self.output(dict(token=issued))
            with lock:
                view,group=views.get(token,(None,None))
            if not view or (identity and (identity['name'],identity['role'],identity['subject'])!=(view.get('_principal'),view['role'],view['subject'])):
                return self.output({'message':'视角已失效，请刷新后重试'},status=403)
            if self.path=='/planner':
                import planner
                return self.output(planner.handle(self.backend,view,json.loads(payload)))
            if self.path in ('/sales-preview','/sales-send'):
                if view['role']!='boss':
                    return self.output({'message':'销售分析仅限管理层演示视角'},status=403)
                import sales_sheet
                sheet=sales_sheet.preview(payload)
                if self.path=='/sales-send':
                    return self.output(self.backend.call('flow',dict(action='ledger_send',sheet=sheet,_view=view)))
                return self.output(sheet)
            if self.path!='/flow' and view['role']!='hr':
                return self.output({'message':'此操作仅限 HR 演示视角'},status=403)
            if self.path in ('/ledger-inbox','/ledger-return','/ledger-preview'):
                if self.path=='/ledger-preview':
                    import sales_sheet
                    data=dict(action='ledger_preview',sheet=sales_sheet.preview(payload))
                else:
                    params=json.loads(payload)
                    if not isinstance(params,dict):raise ValueError('请选择正确的交接记录')
                    data=dict(action='ledger_inbox_preview',id=params.get('id'))
                    if self.path=='/ledger-return':
                        data.update(action='ledger_return',note=params.get('note'),_view=view)
                        return self.output(self.backend.call('flow',data))
                result=self.backend.call('flow',dict(data,_view=view))
                checked,sheet=result['checked'],result['sheet']
                ticket=secrets.token_urlsafe(24)
                with lock:
                    ledger_previews[group]=(ticket,token,sheet,checked)
                    if len(ledger_previews)>12:ledger_previews.popitem(last=False)
                return self.output(dict(checked,ticket=ticket,rows=sheet['rows']))
            if self.path=='/ledger-commit':
                confirm=json.loads(payload)
                with lock:
                    prior=ledger_previews.get(group)
                    if not prior or not isinstance(confirm,dict) or prior[:2]!=(confirm.get('ticket'),token) or token not in views:
                        raise ValueError('销售表预览已失效，请重新核对')
                    ledger_previews.pop(group)
                return self.output(self.backend.call('flow',dict(action='ledger_commit',sheet=prior[2],checked=prior[3],
                    confirmed=confirm.get('confirmed'),reference=confirm.get('reference'),_view=view)))
            if self.path=='/activity' and self.standalone:
                import accounts
                return self.output(accounts.history(self.backend))
            if self.path in ('/work-list','/work-save','/work-open') and self.standalone:
                import accounts
                who=view.get('_principal','演示')
                with lock:
                    if token not in views:raise ValueError('视角已切换，请重试')
                    with self.backend.unit(write=self.path=='/work-save'):
                        slot=self.backend.fetch('monthly_work',who) or {'items':[]}
                        items=slot['items']
                        if self.path=='/work-list':
                            return self.output([i['label'] for i in items])
                        if self.path=='/work-save':
                            current=sessions.get((group,self.headers.get('X-Batch','')))
                            if not current:raise ValueError('请先加载当月表格')
                            source,report=current
                            from datetime import datetime
                            label=dict(month=report['month'],origin=report['origin'],weight=report['weight'],
                                       id=secrets.token_hex(12),at=datetime.now().isoformat(timespec='seconds'),
                                       count=len(report['rows']),done=sum(1 for r in report['rows'] if r['reviewed']))
                            if items and items[0]['data']==report and items[0]['source']==json.loads(json.dumps(source)):
                                return self.output(items[0]['label'])
                            items.insert(0,dict(source=source,data=report,label=label))
                            self.backend.put('monthly_work',who,dict(items=items[:10]))
                            accounts.audit(self.backend,dict(view,month=report['month']),'work_save',label['id'])
                        else:
                            wanted=json.loads(payload)
                            saved=next((i for i in items if i['label']['id']==wanted),None)
                            if not saved:raise ValueError('所选存档不可用，请刷新存档列表')
                            key=(group,secrets.token_urlsafe(24))
                            sessions[key]=(saved['source'],saved['data'])
                            if len(sessions)>12:sessions.popitem(last=False)
                if self.path=='/work-save':return self.output(label)
                return self.output(dict(batch=key[1],**saved['data']))
            if self.path=='/asr-status':
                import local_asr
                return self.output(local_asr.status())
            if self.path=='/asr-transcribe':
                import local_asr
                return self.output(local_asr.transcribe(payload,self.headers.get('X-ASR-Consent','')))
            if self.path=='/resume-original':
                d=json.loads(payload)
                if not isinstance(d,dict):raise ValueError('请选择候选人')
                return self.output(self.backend.call('flow',dict(action='resume_original',id=d.get('id'),_view=view)))
            if self.path=='/resume-save':
                import resume_batch
                d=json.loads(payload)
                if not isinstance(d,dict):raise ValueError('请选择候选人与简历')
                file=resume_batch.original_file(d.get('filename'),d.get('content'))
                if d.get('action')=='apply':
                    data=d.get('candidate')
                    if not isinstance(data,dict):raise ValueError('请核对候选人信息')
                    allowed=('name','email','resume','source','resumeOriginal','planId','role','department','requestRef')
                    data={k:data[k] for k in allowed if k in data}
                    data['action']='apply'
                elif d.get('action')=='attach':
                    data=dict(action='resume_attach',id=d.get('id'))
                else:raise ValueError('请选择原始简历的保存方式')
                return self.output(self.backend.call('flow',dict(data,_resumeFile=file,_view=view)))
            if self.path=='/resume-preview':
                import resume_batch
                return self.output(resume_batch.preview(payload))
            if self.path=='/bonus-check':
                import bonus_sheet
                checked=bonus_sheet.inspect(payload)
                ticket=secrets.token_urlsafe(24)
                filtered=bonus_sheet.checklist(checked)
                with lock:
                    audit_previews[group]=(ticket,token,filtered)
                    if len(audit_previews)>12:audit_previews.popitem(last=False)
                return self.output(dict(checked,ticket=ticket,flagged=len(filtered['rows'])))
            if self.path=='/bonus-register':
                d=json.loads(payload)
                with lock:
                    prior=audit_previews.get(group)
                    if not isinstance(d,dict) or not prior or prior[:2]!=(d.get('ticket'),token) or token not in views:
                        raise ValueError('原表预览已过期，请重新选择文件')
                result=self.backend.call('flow',dict(action='audit_import',_view=view,month=d.get('month'),
                    ref=d.get('ref'),version=d.get('version'),confirmed=d.get('confirmed'),replace=d.get('replace'),**prior[2]))
                with lock:
                    if audit_previews.get(group)==prior:audit_previews.pop(group)
                return self.output(result)
            if self.path=='/flow':
                if n>32768: raise ValueError('本次输入内容过长')
                data=json.loads(payload)
                if not isinstance(data,dict) or str(data.get('action','')).startswith(('ledger_','period_','roster_','audit_import','resume_')) or '_resumeFile' in data:
                    raise ValueError('请检查操作参数或通过界面导入已审结果')
                data['_view']=view
                return self.output(self.backend.call('flow',data))
            if self.path=='/roster-preview':
                sheet=roster.parse(payload)
                if sheet['month']!=view['month']:
                    raise ValueError('名单月份与工作台不同，请先切换至相应考核月')
                checked=self.backend.call('flow',dict(sheet,action='roster_preview',_view=view))
                ticket=secrets.token_urlsafe(24)
                with lock:
                    rosters[group]=(ticket,token,sheet,checked['version'])
                    if len(rosters)>12:rosters.popitem(last=False)
                return self.output(dict(checked,ticket=ticket))
            if self.path=='/roster-confirm':
                confirmation=json.loads(payload)
                with lock:
                    prior=rosters.get(group)
                    if (not isinstance(confirmation,dict) or not prior or prior[0]!=confirmation.get('ticket')
                        or prior[1]!=token or prior[2]['month']!=view['month']):
                        raise ValueError('预览已失效，请重新核对应考名单')
                    _,_,sheet,version=rosters.pop(group)
                return self.output(self.backend.call('flow',dict(sheet,action='roster_confirm',expectedVersion=version,_view=view)))
            if self.path=='/import-preview':
                return self.output(dict(calculate(parse(payload),70),origin='本地导入'))
            if self.path=='/period-preview':
                rows=period_import.parse(payload)
                token=secrets.token_urlsafe(24)
                ref='HR-'+secrets.token_hex(6).upper()
                checked=self.backend.call('flow',dict(action='period_preview',rows=rows,batch=ref,_view=view))
                with lock:
                    previews[group,token]=(rows,ref)
                    if len(previews)>8:previews.popitem(last=False)
                return self.output(dict(batch=token,reference=ref,rows=rows,**checked))
            if self.path in ('/period-cancel','/period-confirm'):
                with lock:
                    entry=previews.pop((group,self.headers.get('X-Batch','')),None)
                if self.path=='/period-cancel':return self.output({'cancelled':True})
                if not entry:raise ValueError('预览已失效，请重新选择文件')
                rows,ref=entry
                return self.output(self.backend.call('flow',dict(action='period_confirm',rows=rows,batch=ref,_view=view)))
            if self.path in ('/snapshot','/hiring'):
                return self.output(self.backend.call(self.path[1:]))
            if self.path in ('/review-check','/review-many'):
                # Fetch the current month scope at both selection and confirmation. Never hold the
                # worksheet lock while waiting for the HR service.
                state=self.backend.call('flow',dict(action='read',_view=view)) if self.backend.configured() else {}
            with lock:
                if token not in views:
                    raise ValueError('视角已变化，请重新打开工作台')
                key=(group,self.headers.get('X-Batch',''))
                if self.path in ('/demo','/import','/fixed','/compare'):
                    raw=payload if self.path=='/import' else samples[{'/fixed':'/fixed.xlsx','/compare':'/compare.xlsx','/demo':'/sample.xlsx'}[self.path]]
                    source=parse(raw)
                    data=calculate(source,70)
                    data['origin']={'/demo':'虚构样例','/fixed':'修正样例','/compare':'分差样例','/import':'本地导入'}[self.path]
                    if key in sessions: del sessions[key]
                    key=(group,secrets.token_urlsafe(24))
                    sessions[key]=(source,data)
                    if len(sessions)>12: sessions.popitem(last=False)
                else:
                    if key not in sessions:
                        raise ValueError('本批次已失效，请重新导入')
                    source,data=sessions[key]
                    if self.path=='/resume':sessions.move_to_end(key)
                    elif self.path=='/review':
                        review(data,json.loads(payload))
                    elif self.path in ('/review-check','/review-many'):
                        scope=roster.review_scope(state,data)
                        if self.path=='/review-check':
                            return self.output(scope)
                        selection=json.loads(payload)
                        if (not isinstance(selection,dict) or type(selection.get('version'))!=int
                            or selection['version']!=scope['version']):
                            raise ValueError('应考名单已变化，请重新核对')
                        review_many(data,selection.get('keys'),scope['blocked'])
                    elif self.path=='/sync':
                        if self.standalone:
                            self.backend.sync(data,json.loads(payload),view)
                        else:
                            self.backend.sync(data,json.loads(payload))
                    elif self.path=='/weight':
                        new=calculate(source,json.loads(payload))
                        new['origin']=data['origin']
                        del sessions[key]
                        key=(group,secrets.token_urlsafe(24))
                        data=new
                        sessions[key]=(source,data)
                    elif self.path=='/export':
                        return self.output(export(data),XLSX,filename='review-'+data['month']+'.xlsx')
                    else:
                        return self.send_error(404)
            return self.output(dict(batch=key[1],**data))
        except frappe_client.Unavailable as e:
            return self.output({'message':str(e)},status=503)
        except ValueError as e:
            return self.output({'message':str(e)},status=400)
        except Exception:
            return self.output({'message':'操作未完成，请检查样例格式或重启本地服务'},status=500)

class WorkbenchServer(ThreadingHTTPServer):
    # Concurrent tabs can open more sockets than the default five while loading assets.
    request_queue_size=64

if __name__=='__main__':
    with WorkbenchServer(('127.0.0.1',18965),App) as server:
        if '--open' in sys.argv: webbrowser.open('http://'+HOST)
        server.serve_forever()
