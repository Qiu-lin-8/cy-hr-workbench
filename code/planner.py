"""Optimistic, per-principal planner storage, separated from HR workflow actions."""
from datetime import date
import json
import re

MODULES = {'hr':range(7), 'boss':range(7), 'manager':range(5), 'employee':(0,1,3,4)}
FIELDS = {'id','title','date','time','m','done','note','sample'}


def _check(events, role):
    if not isinstance(events, list) or len(events)>1000:
        raise ValueError('每个日程表最多保存 1000 项。')
    seen=set()
    for event in events:
        if (not isinstance(event, dict) or event.keys()!=FIELDS
                or not all(isinstance(event[k],str) for k in ('id','date','time','title','note'))
                or not re.fullmatch('[a-zA-Z0-9_-]{1,64}',event['id']) or event['id'] in seen
                or not event['title'].strip() or len(event['title'])>60 or len(event['note'])>300
                or type(event['m']) is not int or event['m'] not in MODULES[role]
                or not all(isinstance(event[k],bool) for k in ('sample','done'))
                or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',event['time'])):
            raise ValueError('日程的名称、时间、关联模块或标识有误，请重新核对。')
        try:
            day=date.fromisoformat(event['date'])
            if not 1900<=day.year<=2099 or day.isoformat()!=event['date']:
                raise ValueError
        except ValueError:
            raise ValueError('请核对日程日期。') from None
        seen.add(event['id'])


def handle(backend,view,data):
    if not hasattr(backend,'unit'):
        return dict(browserOnly=True)
    role=view['role']
    key=json.dumps([view.get('_principal',''),role,view.get('subject','')],ensure_ascii=False)
    if not isinstance(data,dict) or role not in MODULES:
        raise ValueError('日程请求无效。')
    if data:
        if data.keys()!={'revision','events'} or type(data['revision']) is not int or data['revision']<0:
            raise ValueError('日程版本信息有误，请刷新。')
        _check(data['events'],role)
    with backend.unit(write=bool(data)):
        snapshot=backend.fetch('planner',key) or dict(revision=0,events=None)
        if not data:
            return snapshot
        if data['revision']!=snapshot['revision']:
            return dict(snapshot,conflict=True)
        next_state=dict(revision=snapshot['revision']+1,events=data['events'])
        backend.put('planner',key,next_state)
        return next_state
