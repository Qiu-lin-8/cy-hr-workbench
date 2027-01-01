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
for part in ('archive','efficiency','evidence','growth','assist','analytics','desk','roster','compare','worksheet','staffing','incentives','development','hub','bonus_sheet','operations'):
    assets['/'+part+'.js']=(part+'.js','text/javascript')
    assets['/'+part+'.css']=(part+'.css','text/css')
# Brand artwork stays local to this customer's installation.
BRAND=ROOT/'assets'/'SUPOR-logo-orange.png'
views=OrderedDict()
sessions=OrderedDict()
previews=OrderedDict()
rosters=OrderedDict()
audit_previews=OrderedDict()
lock=threading.Lock()

class App(BaseHTTPRequestHandler):
    backend=frappe_client
    standalone=False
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
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header('Content-Length',str(len(body)))
        if filename:
            self.send_header('Content-Disposition','attachment; filename="'+filename+'"')
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if not self.check(): return self.send_error(403)
        if self.path=='/supor.png' and BRAND.is_file():
            return self.output(BRAND.read_bytes(),'image/png')
        if self.path in assets:
            path,kind=assets[self.path]
            raw=(HERE/path).read_bytes()
            if self.path=='/' and self.standalone:
                raw=raw.replace(b'<html ',b'<html data-mode="standalone" ',1)
            if self.path=='/' and BRAND.is_file():
                raw=raw.replace(b'<!--region-logo-->',b'<img src="/supor.png" alt="SUPOR" width="136">')
            return self.output(raw,kind)
        if self.path in ('/roster-template','/bonus-template'):
            with lock:
                view,_=views.get(self.headers.get('X-View',''),(None,None))
            if not view or view['role']!='hr':
                return self.output({'message':'请先选择 HR 演示视角'},status=403)
            if self.path=='/bonus-template':
                import bonus_sheet
                return self.output(bonus_sheet.example(),XLSX,filename='incentive-example.xlsx')
            return self.output(roster.template(view['month']),XLSX,filename='roster-'+view['month']+'.xlsx')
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
            if not 0<=n<=LIMIT:
                raise ValueError('每个工作簿最多 2 MB')
            payload=self.rfile.read(n)
            token=self.headers.get('X-View','')
            if self.path=='/view':
                if n>1024:raise ValueError('请选择有效演示视角')
                v=json.loads(payload)
                if not isinstance(v,dict) or v.get('role') not in ('hr','manager','boss','employee') or v.get('month') not in MONTHS:
                    raise ValueError('请选择有效演示视角及月份')
                subject=v.get('subject','')
                if not isinstance(subject,str) or len(subject)>32 or (v['role'] in ('manager','employee') and not subject.strip()):
                    raise ValueError('请指定演示考核人或工号')
                issued=secrets.token_urlsafe(24)
                with lock:
                    old=views.pop(token,None)
                    group=old[1] if old else secrets.token_urlsafe(18)
                    views[issued]=(dict(role=v['role'],subject=subject.strip(),month=v['month']),group)
                    if len(views)>128:views.popitem(last=False)
                return self.output(dict(token=issued))
            with lock:
                view,group=views.get(token,(None,None))
            if not view:
                return self.output({'message':'视角已失效，请刷新后重试'},status=403)
            if self.path!='/flow' and view['role']!='hr':
                return self.output({'message':'此操作仅限 HR 演示视角'},status=403)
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
                if not isinstance(data,dict) or str(data.get('action','')).startswith(('period_','roster_','audit_import')):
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
