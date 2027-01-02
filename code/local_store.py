"""Single-computer demonstration store. No network, site credentials or Frappe process."""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import secrets
import sqlite3
from threading import local
from types import SimpleNamespace

import frappe_client


def nested(value):
    if isinstance(value,dict):
        return Row({k:nested(v) for k,v in value.items()})
    if isinstance(value,list):
        return [nested(v) for v in value]
    return value


class Row(dict):
    def __getattr__(self,k):
        try:
            return self[k]
        except KeyError as error:
            raise AttributeError(k) from error
    __setattr__=dict.__setitem__


class Document(Row):
    """Only the document operations used by hiring, score calculation and verification."""
    def __init__(self,store,fields):
        super().__init__(nested(fields))
        object.__setattr__(self,'store',store)
        self.setdefault('docstatus',0)

    def insert(self):
        kind=self.doctype
        if kind=='Employee':
            self.employee_name=self.first_name
            self.setdefault('department','')
        if kind=='Goal':
            self.setdefault('status','Open')
        self.setdefault('name', self.get('designation_name') or self.get('email_id') or
                        kind.replace(' ','-')+'-'+secrets.token_hex(7))
        if self.store.fetch(kind,self.name) is not None:
            raise ValueError('该记录已存在')
        return self.save()

    def save(self):
        if self.doctype=='Appraisal':
            self.store.recalculate(self)
        self.store.put(self.doctype,self.name,self)
        if self.doctype=='Goal':
            for record in self.store.matches('Appraisal',dict(employee=self.employee,appraisal_cycle=self.appraisal_cycle)):
                Document(self.store,record).save()
        return self

    def reload(self):
        fresh=self.store.get_doc(self.doctype,self.name)
        self.clear()
        self.update(fresh)
        return self

    def check_permission(self,permission):
        # Public requests have already passed flow.dispatch and access.validate.
        self.store.transaction()
        if permission not in ('read','write'):
            raise ValueError('不支持该操作')

    def submit(self):
        if self.doctype!='Job Offer' or self.status!='Accepted' or self.docstatus:
            raise ValueError('请核实录用状态')
        applicant=self.store.get_doc('Job Applicant',self.job_applicant)
        applicant.status='Accepted'
        applicant.save()
        self.docstatus=1
        return self.save()

    def set_kras_and_rating_criteria(self):
        from workbench_actions import WEIGHTS
        self.appraisal_kra=[Row(kra=k,per_weightage=w) for k,w in WEIGHTS.items()]


class LocalStore:
    @property
    def session(self):
        return SimpleNamespace(user=getattr(self.context,'principal','本机演示'))
    utils=SimpleNamespace(now_datetime=datetime.now,today=lambda:date.today().isoformat())

    def __init__(self,path):
        self.path=Path(path)
        self.context=local()
        self.db=self

    @staticmethod
    def generate_hash(length):
        return secrets.token_hex((length+1)//2)[:length]

    @contextmanager
    def unit(self,write=True):
        conn=sqlite3.connect(self.path,timeout=12)
        try:
            self.context.conn=conn
            with conn:
                conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                yield
        finally:
            del self.context.conn
            conn.close()

    def transaction(self):
        if not self.context.conn.in_transaction:
            raise RuntimeError('本地事务已结束')

    def fetch(self,kind,key):
        row=self.context.conn.execute('SELECT body FROM records WHERE kind=? AND ref=?',(kind,key)).fetchone()
        return json.loads(row[0]) if row else None

    def entries(self,kind):
        return [json.loads(row[0]) for row in self.context.conn.execute(
            'SELECT body FROM records WHERE kind=? ORDER BY ref',(kind,))]

    def put(self,kind,key,obj):
        self.transaction()
        self.context.conn.execute('INSERT INTO records(kind,ref,body) VALUES(?,?,?) '
            'ON CONFLICT(kind,ref) DO UPDATE SET body=excluded.body',
            (kind,key,json.dumps(obj,ensure_ascii=False,default=str)))

    def get_doc(self,kind,key=None,for_update=False):
        if isinstance(kind,dict):
            return Document(self,kind)
        row=self.fetch(kind,key)
        if not row:
            raise ValueError('找不到关联记录，请刷新工作台')
        return Document(self,row)

    def matches(self,kind,filters):
        def match(row,k,v):
            if isinstance(v,list) and v[0]=='in':
                return row.get(k) in v[1]
            return row.get(k)==v
        return [r for r in self.entries(kind) if all(match(r,k,v) for k,v in filters.items())]

    def exists(self,kind,filters):
        if isinstance(filters,str):
            return self.fetch(kind,filters) is not None
        return bool(self.matches(kind,filters))

    def get_list(self,kind,filters,fields,limit_page_length=0):
        rows=self.matches(kind,filters)
        return [Row({k:r.get(k) for k in fields}) for r in rows[:limit_page_length or None]]

    def make_employee(self,offer):
        self.get_doc('Job Offer',offer)
        return self.get_doc(dict(doctype='Employee'))

    def recalculate(self,doc):
        goals=self.matches('Goal',dict(employee=doc.employee,appraisal_cycle=doc.appraisal_cycle))
        rates={g['kra']:Decimal(str(g['progress'])) for g in goals}
        if len(rates)!=2 or len(goals)!=2:
            raise ValueError('销售目标或回款目标缺失')
        total=sum(rates[k.kra]*k.per_weightage for k in doc.appraisal_kra)/100
        doc.final_score=str(total.quantize(Decimal('.0001'),rounding=ROUND_HALF_UP))

    def snapshot(self):
        from workbench_actions import CYCLE
        rows=[]
        for emp in self.entries('Employee'):
            fields={k:emp[k] for k in ('name','employee_name','employee_number','designation','date_of_joining','department')}
            where=dict(employee=emp['name'],appraisal_cycle=CYCLE)
            fields['scores']=self.get_list('Appraisal',where,['name','employee','final_score','docstatus'])
            fields['goals']=self.get_list('Goal',where,['name','employee','kra','progress'])
            rows.append(Row(fields))
        return dict(cycle=CYCLE,people=sorted(rows,key=lambda r:r.employee_number))

    def import_row(self,data):
        from workbench_actions import CYCLE,_check
        from cy_hr.records import record_sheet
        row,expected,goals=_check(data)
        key='HR-EMP-'+row['emp']
        emp=self.get_doc('Employee',key)
        if emp.employee_name!=row['name'] or emp.employee_number!=row['emp']:
            raise ValueError('人员信息已变更')
        doc=self.get_doc('Appraisal','NOV-'+row['emp'])
        changed=False
        for goal in self.matches('Goal',dict(employee=key,appraisal_cycle=CYCLE)):
            pct,source=goals[goal['kra']]
            if goal.get('description')!=source or goal['progress']!=pct:
                goal.update(progress=pct,description=source)
                Document(self,goal).save()
                changed=True
        doc.reload()
        if doc.employee!=key or doc.appraisal_cycle!=CYCLE or Decimal(doc.final_score).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)!=Decimal(expected):
            raise ValueError('按分项进度回算与原表不一致，请核实舍入规则')
        result=dict(employee=key,appraisal=doc.name,score=expected,changed=changed,owner=row['owner'])
        record_sheet(data,result)
        return result

    def configured(self):
        return True

    def sync(self,data,key,view=None):
        frappe_client.sync(data,key,lambda action,row:self.call(action,dict(row,_view=view)))

    def call(self,action,payload=None):
        from cy_hr import flow
        read=action!='sync' and (action!='flow' or payload.get('action') in ('read','detail','resume_original'))
        with self.unit(write=not read):
            if action=='flow':
                view=payload.get('_view') or {}
                self.context.principal=view.get('_principal','本机演示')
                try:
                    result=flow.dispatch(payload)
                    if view and not read and not payload['action'].endswith('_preview'):
                        import accounts
                        target=payload.get('employee') or payload.get('id') or payload.get('requestRef') or ''
                        accounts.audit(self,view,payload['action'],target)
                    return result
                finally:
                    del self.context.principal
            if action=='snapshot':
                return self.snapshot()
            if action=='hiring':
                return dict(candidates=flow.hire.list_candidates())
            if action=='sync':
                import accounts
                view=payload.pop('_view',None)
                self.context.principal=(view or {}).get('_principal','本机演示')
                try:
                    result=self.import_row(payload)
                    if view and result['changed']:
                        accounts.audit(self,dict(view,month=payload['month']),'sync',result['employee'])
                    return result
                finally:
                    del self.context.principal
            raise ValueError('未提供该本地操作')

    def initialize(self):
        from cy_hr import engine
        if engine.local is not None and engine.local is not self:
            raise RuntimeError('本进程只能打开一个独立演示库')
        engine.local=self
        self.path.parent.mkdir(parents=True,exist_ok=True)
        import accounts
        accounts.initialize(self)
        with self.unit():
            self.context.conn.execute('CREATE TABLE IF NOT EXISTS records '
                '(kind TEXT NOT NULL,ref TEXT NOT NULL,body TEXT NOT NULL,PRIMARY KEY(kind,ref))')
            if not self.fetch('control','initialized'):
                if self.context.conn.execute('SELECT 1 FROM records LIMIT 1').fetchone():
                    raise RuntimeError('现有数据版本无法识别。请保留原目录，检查备份。')
                from local_examples import populate
                populate(self)
                self.put('control','initialized',dict(version=1))
            if not self.fetch('control','demo_resume_v1'):
                from local_examples import populate_demo_resume
                populate_demo_resume(self)
                self.put('control','demo_resume_v1',dict(version=1))
