"""Optional machine-local account mode. No network identity provider or default passwords."""
from datetime import datetime
import hashlib, hmac, secrets, threading, time, re
from collections import OrderedDict

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()

def initialize(db):
    with db.unit():
        db.context.conn.execute('CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY, at TEXT, principal TEXT, role TEXT, period TEXT, action TEXT, target TEXT)')

def audit(db,view,action,target=''):
    db.context.conn.execute('INSERT INTO activity(at,principal,role,period,action,target) VALUES(?,?,?,?,?,?)',
        (datetime.now().isoformat(timespec='seconds'),view.get('_principal','演示'),view['role'],view['month'],action,str(target or '')[:80]))

def history(db):
    with db.unit(write=False):
        return [dict(zip(('id','at','name','role','month','action','target'),row))
                for row in db.context.conn.execute('SELECT * FROM activity ORDER BY id DESC LIMIT 150')]

def configure(db,name,password,role,subject=''):
    if not re.fullmatch(r'[a-zA-Z0-9_.-]{2,40}',name) or not 12<=len(password)<=128:
        raise ValueError('用户名限 2–40 位字母、数字、点、短横线或下划线，口令为 12–128 位')
    if role not in ('hr','boss','manager','employee') or bool(subject)!=(role in ('manager','employee')) or len(subject)>32:
        raise ValueError('主管须指定考核人姓名，员工须指定工号，其他角色请省略绑定')
    salt=secrets.token_hex(16)
    row=dict(name=name,role=role,subject=subject,salt=salt,verifier=password_hash(password,salt))
    with db.unit():
        db.put('login',name,row)

class Accounts:
    def __init__(self,db):
        self.db=db
        self.lock=threading.Lock()
        self.tokens=OrderedDict()
        self.failures=[]

    def user(self,name):
        with self.db.unit(write=False):
            return self.db.fetch('login',name)

    def login(self,d):
        if not isinstance(d,dict) or not isinstance(d.get('name'),str) or not isinstance(d.get('password'),str):
            raise ValueError('请输入账号和口令')
        with self.lock:
            now=time.monotonic()
            self.failures=[at for at in self.failures if at>now-60]
            if len(self.failures)>=8:
                raise ValueError('尝试次数过多，请稍后再试')
            row=self.user(d['name'][:41])
            digest=password_hash(d['password'][:129],row['salt'] if row else '00'*16)
            if not row or not hmac.compare_digest(digest,row['verifier']):
                self.failures.append(now)
                raise ValueError('账号或口令不正确')
            token=secrets.token_urlsafe(32)
            self.tokens[token]=(row,now+8*3600)
            if len(self.tokens)>128:self.tokens.popitem(last=False)
            return dict(token=token,**self.public(row))

    @staticmethod
    def public(row):
        return {k:row[k] for k in ('name','role','subject')}

    def check(self,token,logout=False):
        with self.lock:
            row,until=self.tokens.get(token,(None,0))
            if logout or time.monotonic()>=until or not row or row!=self.user(row['name']):
                self.tokens.pop(token,None)
                return None
            return self.public(row)
