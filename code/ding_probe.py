"""只读验证指定测试部门的第一页，不保存令牌、姓名和员工编号。"""
import json, os, urllib.request, urllib.parse, urllib.error, sys

TOKEN='https://api.dingtalk.com/v1.0/oauth2/accessToken'
MEMBERS='https://oapi.dingtalk.com/topapi/user/listsimple'

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def post(url, body):
    request=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=8) as r:
        return json.load(r)

def probe(env, send=post):
    app,secret,dept=(env.get('DINGTALK_'+k,'').strip() for k in ('APP_KEY','APP_SECRET','DEPT_ID'))
    if not (app and secret and dept.isascii() and dept.isdigit() and 0<len(dept)<20 and int(dept)>0):
        return False,'未配置测试应用凭据或部门 ID，未请求钉钉。'
    phase='取应用令牌'
    try:
        t=send(TOKEN,{'appKey':app,'appSecret':secret}).get('accessToken')
        if not t or not isinstance(t,str):
            return False,'应用鉴权未通过，未访问通讯录。'
        phase='读测试部门'
        d=send(MEMBERS+'?'+urllib.parse.urlencode({'access_token':t}),
               {'dept_id':int(dept),'cursor':0,'size':10})
        if d.get('errcode')!=0:
            return False,'读取失败，请核实部门 ID、通讯录权限及应用可见范围。'
        users=d['result']['list']
        if not isinstance(users,list) or any(not x.get('userid') for x in users):
            return False,'未取得有效的人员标识。'
        if not users:
            return False,'接口返回空列表，尚未验证员工可见性。'
        return True,f'已读到指定部门首页 {len(users)} 个用户标识。仅验证只读权限，未同步或写入。'
    except urllib.error.HTTPError as e:
        return False,f'{phase}失败，HTTP {e.code}。'
    except Exception:
        return False,phase+'失败，请检查网络、授权和响应格式。'

if __name__=='__main__':
    ok,message=probe(os.environ)
    print(message)
    sys.exit(0 if ok else 1)
