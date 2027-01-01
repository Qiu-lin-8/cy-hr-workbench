"""Strict local-only API adapter for the Project065 desktop prototype."""
import json
from pathlib import Path
from urllib import request,error
from http.client import HTTPException

CRED=Path(__file__).resolve().parents[1]/'work'/'frappe15'/'local'/'workbench.json'
BASE='http://127.0.0.1:18966/api/method/cy_hr.api.'

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

class Unavailable(Exception):pass

def call(action,payload=None):
    if action not in ('sync','snapshot','hiring','flow'):
        raise ValueError('不支持该操作')
    try:
        cred=json.loads(CRED.read_text(encoding='utf8'))
        headers={'Accept':'application/json','Content-Type':'application/json',
                 'Authorization':'token '+cred['api_key']+':'+cred['api_secret']}
        post=None if payload is None else json.dumps({'payload':payload}).encode()
        endpoint=BASE+action if action!='flow' else 'http://127.0.0.1:18966/api/method/cy_hr.flow.run'
        req=request.Request(endpoint,data=post,headers=headers)
        with request.build_opener(request.ProxyHandler({}),NoRedirect()).open(req,timeout=90) as response:
            return json.load(response)['message']
    except error.HTTPError as e:
        if e.code in (400,417,422,409):
            try:
                msg=json.loads(json.loads(json.loads(e.read()).get('_server_messages','[]'))[-1])['message']
                if isinstance(msg,str) and len(msg)<125 and '<' not in msg:
                    raise ValueError(msg) from None
            except (IndexError,KeyError,TypeError,json.JSONDecodeError):pass
            raise ValueError('人员、规则或考评状态未通过后台校验，未保存') from None
        if e.code in (401,403):raise Unavailable('人事后台权限不足，请检查本机测试账号') from None
        raise Unavailable('人事后台无法完成请求，请核对草稿后重试') from None
    except (OSError,KeyError,HTTPException,json.JSONDecodeError):
        raise Unavailable('暂时无法连接人事后台，请启动本机 Frappe HR 后重试') from None

def configured():
    return CRED.is_file()

def sync(data,key,dispatch=None):
    if type(key)!=int or not 0<=key<len(data['rows']):
        raise ValueError('请选择有效员工')
    r=data['rows'][key]
    if not r['reviewed'] or r['issues'] or r['score'] is None:
        raise ValueError('请先处理异常并复核这一行')
    if data['month']!='2026-11' or data['weight']!=70:
        raise ValueError('本地演示只对接 2026 年 11 月销售 70% 的考核方案')
    payload={'month':data['month'],'weight':data['weight'],'row':{k:v for k,v in r.items() if k!='receipt'}}
    result=(dispatch or call)('sync',payload)
    if not result or result.get('score')!=r['score']:
        raise Unavailable('回读不一致，请核对考评草稿')
    r['receipt']=result
