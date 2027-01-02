"""Month-end staffing, keyed by verified department and role. All writes use flow.run's lock."""
from datetime import date, datetime
from unicodedata import normalize
from uuid import uuid4

from .calendar_scope import MONTHS
from .records import entries, put, require, stamp, text


def _norm(value):
    return normalize('NFKC', value or '').strip().casefold()


def _job(row):
    return _norm(row.get('department')), _norm(row.get('role'))


def for_request(requestRef):
    ref = _norm(requestRef)
    if ref:
        matches = [p for p in entries('staffing') if _norm(p['requestRef']) == ref]
        require(len(matches)<=1,'原申请编号重复，无法确定岗位，请核对原记录')
        return matches[0] if matches else None


def _positions(current, month):
    """Match growth.positionRecordAt: latest effective assignment, otherwise original profile."""
    jobs = {}
    seen = set()
    for person in current['people']:
        employee = person['employee']
        if employee in seen or not person.get('joined') or person['joined'][:7] > month:
            continue
        if person.get('exitMonth') and person['exitMonth'] <= month:
            continue
        seen.add(employee)
        position = max((p for p in person.get('positions', []) if p['month'] <= month),
                       key=lambda p: p['month'], default=person)
        job = jobs.setdefault(_job(position), dict(department=position.get('department') or '',
                              role=position.get('role') or '', people={}))
        job['people'][employee] = person
    return jobs


def _candidates(current, plan):
    ref = _norm(plan['requestRef'])
    if not ref:
        return []
    return [c for c in current['candidates'] if _norm(c.get('requestRef')) == ref]


def _matches(candidate, plan):
    return (candidate.get('role') == plan['role']
            and (not candidate.get('planId') or candidate['planId'] == plan.get('id'))
            and (not candidate.get('department') or _norm(candidate['department']) == _norm(plan['department']))
            and (not candidate.get('planMonth') or candidate['planMonth'] == plan['month']))


PHASES = dict(apply='applied', screen='screened', interview='interviewed', offer='offered',
              onboard='hired', reject='rejected')


def _phase(c, month):
    """Old candidates have no business-month stamps. Never count a future arrival early."""
    events = [e for e in c.get('events', []) if e.get('month') and e['action'] in PHASES]
    future = next((e for e in events if e['month'] > month), None)
    if future:
        return future.get('previous', '')
    if c['stage'] == 'hired' and c.get('joined', '')[:7] > month:
        return 'offered'
    return c['stage']


def recruitment(current, month, active=None):
    """Count all active candidates at month end, including requests without a staffing plan."""
    counts = dict(applied=0, screened=0, interviewed=0, offered=0)
    phases = [(_norm(c.get('requestRef')), _phase(c, month)) for c in current['candidates']]
    arrived = {}
    for ref, phase in phases:
        if phase == 'hired':
            arrived[ref] = arrived.get(ref, 0) + 1
    closed = {_norm(p['requestRef']) for p in entries('staffing')
              if p['requestRef'] and p['month'] <= month
              and ((p.get('closedAt') and p.get('closedMonth', '') <= month)
                   or arrived.get(_norm(p['requestRef']), 0) >= p['requested'])}
    for candidate, (ref, phase) in zip(current['candidates'], phases):
        if phase in counts and (phase == 'offered' or ref not in closed):
            counts[phase] += 1
            if active is not None:
                active.append(dict(id=candidate['id'], stage=phase))
    return counts


def arrival_month(joined):
    try:
        day = date.fromisoformat(joined)
    except (TypeError, ValueError):
        raise ValueError('请填写有效的实际到岗日') from None
    require(day.isoformat() == joined and joined[:7] in MONTHS,
            f'请选择 {MONTHS[0]} 至 {MONTHS[-1]} 内的实际到岗日')
    return joined[:7]


def _opened(plan, month, current):
    if not plan['requestRef'] or plan['month'] > month:
        return False
    if plan['month'] == month:
        return True
    closed = plan.get('closedSeats', 0) if plan.get('closedMonth', '') < month else 0
    prior = {c['employee'] for c in _candidates(current, plan) if c['stage'] == 'hired'
             and c.get('employee') and c.get('joined') and c['joined'][:7] < month}
    return len(prior) + closed < plan['requested']


def _progress(plan, current, month, hr):
    """Count a confirmed arrival once at its original post, even after transfer or exit."""
    arrivals, pipeline = {}, []
    for c in _candidates(current, plan):
        stage = _phase(c, month)
        if stage in ('applied', 'screened', 'interviewed', 'offered'):
            pipeline.append(dict(id=c['id'], name=c['name'], stage=stage))
        elif stage == 'hired':
            joined = c.get('joined', '')[:7]
            if not plan['month'] <= joined <= month:
                continue
            people = _positions(current, joined).get(_job(plan), {}).get('people', {})
            p = people.get(c.get('employee'))
            if p and p.get('candidate') == c['id'] and p['joined'] == c['joined']:
                arrivals[p['employee']] = {k:p[k] for k in ('number', 'name', 'joined')}
    item = dict(plan, carried=plan['month'] < month)
    for prefix in ('tracked', 'accepted', 'closed'):
        if item.get(prefix+'Month', '') > month:
            for key in [k for k in item if k.startswith(prefix)]:
                del item[key]
    for key in ('trackedAt','acceptedAt','closedAt'):
        item.setdefault(key, '')
    item['followups'] = [e for e in plan.get('followups', []) if e['month'] <= month]
    arrived = len(arrivals)
    remaining = max(0, plan['requested'] - arrived - item.get('closedSeats', 0))
    waiting = sum(c['stage']=='offered' for c in pipeline)
    stopped = item['closedAt'] or not remaining
    if stopped:
        for c in pipeline:
            if c['stage']!='offered':
                c['requestClosed']=True
    item.update(arrived=arrived, waiting=waiting, active=0 if stopped else len(pipeline)-waiting,
                remaining=remaining, complete=arrived >= plan['requested'], settled=remaining == 0,
                receipts=sorted(arrivals.values(), key=lambda r:(r['joined'],r['number'])))
    if hr:
        item['candidates'] = pipeline
    return item


def _prior_budgets(saved, month):
    if month==MONTHS[0]:
        return []
    previous=MONTHS[MONTHS.index(month)-1]
    known={_job(r) for r in saved if r['month']==month}
    prior={_job(r):r for r in saved if r['month']==previous and _job(r) not in known}
    return [{k:r[k] for k in ('id','month','department','role','capacity','reference')}
            for r in sorted(prior.values(),key=_job)]


def _carry(data,month):
    rows=data.get('rows')
    require(data.get('confirmed') is True and isinstance(rows,list) and 1<=len(rows)<=100,
            '请确认本月核编依据并选择 1 至 100 个岗位')
    reference=text(data,'reference','本月核编依据',100)
    available={x['id']:x for x in _prior_budgets(entries('staffing'),month)}
    plans=[]
    for row in rows:
        require(isinstance(row,dict) and isinstance(row.get('id'),str),'请重新核实所选岗位')
        prior=available.pop(row['id'],None)
        require(prior and row==prior and type(row['capacity']) is int,
                '已有编制、岗位重复或依据已变，请刷新重新核实')
        plans.append(dict(id=uuid4().hex,month=month,department=prior['department'],role=prior['role'],
                          capacity=prior['capacity'],reference=reference,priorBudget=prior['id'],
                          requestRef='',requested=0,due='',trackedAt='',acceptedAt='',at=stamp()))
    for plan in plans:
        put('staffing',plan['id'],plan)
    return dict(count=len(plans),month=month)


def project(current, view):
    if view['role'] not in ('hr', 'boss'):
        return {}
    month = view['month']
    jobs = _positions(current, month)
    actual = sum(len(j['people']) for j in jobs.values())
    saved = entries('staffing')
    # Older records contained one capacity and one request. Keep a single capacity per job/month.
    budgets = {_job(s):s for s in saved if s['month']==month}
    requests = [_progress(s, current, month, view['role']=='hr') for s in saved if _opened(s, month, current)]
    requests.sort(key=lambda r:(r['settled'], r['due'], r['requestRef']))
    plans, unplanned = [], []
    for key in dict.fromkeys([*budgets, *jobs, *map(_job, requests)]):
        budget = budgets.get(key)
        job = jobs.get(key, {})
        items = [r for r in requests if _job(r)==key]
        actual_here = len(job.get('people', {}))
        gap = max(0, budget['capacity']-actual_here) if budget else None
        waiting = sum(r['waiting'] for r in items)
        reserved = sum(r['remaining'] for r in items)
        for r in items:
            r.update(gap=gap, canRecruit=not r['closedAt'] and r['remaining']>r['waiting']
                     and gap is not None and gap>waiting)
        if not budget:
            base = job or items[0]
            unplanned.append(dict(department=base['department'], role=base['role'], actual=actual_here, requests=items))
            continue
        # Keep the v1.3 single-request shape for existing consumers.
        # Do not reintroduce a later month's close reason or tracking dates via the raw budget.
        plan = dict(items[0] if items else budget)
        plan.update(month=month, reference=budget['reference'], capacity=budget['capacity'], actual=actual_here,
                    gap=gap, waiting=waiting, requests=items, reserved=reserved, available=max(0, gap-reserved),
                    complete=bool(items) and all(r['complete'] for r in items),
                    arrived=sum(r['arrived'] for r in items), active=sum(r['active'] for r in items))
        plans.append(plan)
    pending = [r for r in requests if r['trackedAt'] and not r['settled']]
    plans.sort(key=lambda p:(not any(r in pending for r in p['requests']), -p['gap'], _job(p)))
    result=dict(month=month, actual=actual, plans=plans, unplanned=unplanned, requests=requests,
                gap=sum(p['gap'] for p in plans) if plans else None, tracking=len(pending),
                accepting=sum(not p['acceptedAt'] for p in pending))
    if view['role']=='hr':
        result['priorBudgets']=_prior_budgets(saved,month)
    return result


def _job_state(current, month, plan):
    state = project(current, dict(role='hr', month=month))
    job = next((p for p in state['plans'] if _job(p)==_job(plan)), None)
    row = next((r for r in state['requests'] if r['id']==plan.get('id')), None)
    return job, row


def check_slot(c, current, action, joined='', month=None):
    """Use the arrival month's capacity and the original request's remaining headcount."""
    plan = for_request(c.get('requestRef'))
    if not plan:
        return None
    if c['stage']=='hired':
        return dict(plan, month=c['joined'][:7])
    require(_matches(c, plan), '候选岗位、部门或月份与原申请不一致，请核对')
    require(action in ('offer', 'onboard'), '请选择录用或入职步骤')
    when = month or plan['month']
    if action == 'onboard':
        when = arrival_month(joined)
    require(when in MONTHS and when >= plan['month'], '到岗或录用月份不得早于原申请')
    require(when >= max((e.get('month','') for e in c.get('events', [])), default=''),
            '到岗或录用月份不得早于上次办理月份')
    job, row = _job_state(current, when, plan)
    require(job, '请先核实并登记到岗或录用月份的岗位编制')
    require(row and row['remaining'] and job['gap'], '申请名额或岗位编制已满，请核对在岗记录')
    if action == 'offer':
        require(not plan.get('closedAt'), '该原申请已关闭剩余名额')
        committed = {x['id'] for x in _candidates(current, plan) if x['stage'] in ('hired', 'offered')}
        require(len(committed) < plan['requested'] and row['waiting'] < row['remaining']
                and job['waiting'] < job['gap'],
                '已有足额人选接受录用，请核对待到岗名单')
    return dict(plan, month=when)


def _update_request(data, current, view, action):
    month = view['month']
    plan = for_request(text(data, 'requestRef', '原招聘申请号', 60))
    require(plan and plan['month'] <= month, '本月未找到对应的原申请')
    job, state = _job_state(current, month, plan)
    require(state and not state['settled'], '本单已到齐或关闭，请查看原记录')
    require(all(plan.get(k,'') <= month for k in ('trackedMonth','acceptedMonth','closedMonth'))
            and all(e['month'] <= month for e in plan.get('followups', [])), '请切换到最近办理月份后再更新')
    now = stamp()
    if action == 'staffing_track':
        require(not job or state['gap'], '岗位已无缺口，请先核对在岗情况')
        if not plan.get('trackedAt'):
            plan.update(trackedAt=now, trackedMonth=month)
    elif action == 'staffing_save':
        require(state['trackedAt'], '该申请尚未交办')
        if not plan.get('acceptedAt'):
            plan.update(acceptedAt=now, acceptedMonth=month)
    elif action == 'staffing_close':
        require(not plan.get('closedAt'), '剩余名额已关闭，请刷新')
        require(all(e.get('month','') <= month for c in _candidates(current, plan) for e in c.get('events', [])),
                '后续月份已有候选记录，请切换到最新办理月')
        seats = state['remaining'] - state['waiting']
        require(seats>0, '已有足额人选接受录用，不可关闭待到岗名额')
        require(type(data.get('seats')) is int and data['seats'] == seats, '可关闭人数已变化，请刷新后核对')
        plan.update(closedAt=now, closedMonth=month, closedSeats=seats,
                    closedReason=text(data,'reason','终止原因及依据',180))
    else:
        day = text(data,'when','跟进时间',16)
        try:
            time = datetime.strptime(day,'%Y-%m-%dT%H:%M')
        except ValueError:
            raise ValueError('请填写有效的跟进时间') from None
        require(time.isoformat(timespec='minutes') == day and day[:7]==month, '跟进时间须在当前月份内')
        event = dict(month=month, when=day, owner=text(data,'owner','跟进人',32),
                     note=text(data,'note','下一步安排',180))
        history = plan.setdefault('followups', [])
        if not history or any(history[-1][k]!=v for k,v in event.items()):
            history.append(dict(event, at=now))
    put('staffing', plan['id'], plan)
    return dict(month=month, requestRef=plan['requestRef'], trackedAt=plan.get('trackedAt',''),
                acceptedAt=plan.get('acceptedAt',''))


def _number(data, key, label, minimum=0):
    value = data.get(key)
    require(type(value) is int and minimum <= value <= 9999, f'{label}须为 {minimum} 至 9999 的整数')
    return value


def act(data, current, view):
    month = data.get('month')
    require(month in MONTHS and month == view['month'], '请先切换到对应的编制月份')
    action = data.get('action')
    allowed = ('staffing_save', 'staffing_follow', 'staffing_close', 'staffing_carry')
    require((action in allowed and view['role']=='hr') or
            (action=='staffing_track' and view['role']=='boss'), '当前视角无权办理这项规划')
    if action=='staffing_carry':
        return _carry(data,month)
    if action != 'staffing_save' or data.get('accept') is True:
        return _update_request(data, current, view, action)

    plan = dict(month=month, department=text(data, 'department', '部门', 48), role=text(data, 'role', '岗位', 48),
                capacity=_number(data, 'capacity', '核定编制'), reference=text(data, 'reference', '核编依据', 100),
                requestRef='', requested=0, due='', trackedAt='', acceptedAt='')
    if data.get('requestRef'):
        plan.update(requestRef=text(data, 'requestRef', '原招聘申请号', 60),
                    requested=_number(data, 'requested', '需求人数', 1), due=text(data, 'due', '希望到岗日', 10))
        try:
            day = date.fromisoformat(plan['due'])
        except ValueError:
            raise ValueError('请填写有效的希望到岗日') from None
        require(day.isoformat() == plan['due'] and plan['due'][:7] == month, '希望到岗日须在编制月份内')
        linked = for_request(plan['requestRef'])
        require(not linked or (linked['month'] == month and _job(linked) == _job(plan)),
                '原申请已关联其他月份或岗位，请沿用原记录')
    else:
        require(not data.get('requested') and not data.get('due'), '请补齐原招聘申请号、人数和希望到岗日')

    old, _ = _job_state(current, month, plan)
    if old:
        require(old['capacity'] == plan['capacity'] and old['reference'] == plan['reference'],
                '本月该岗位已有不同的核编依据或人数，请核对原记录')
        require(old['department']==plan['department'] and old['role']==plan['role'],
                '部门或岗位写法与已有编制不一致，请从原岗位关联')
        if not plan['requestRef']:
            return dict(month=month, department=old['department'], role=old['role'], capacity=old['capacity'])
    if plan['requestRef']:
        if linked:
            require(all(plan[k]==linked[k] for k in ('requested','due','capacity','reference')),
                    '该申请号已有不同的原单记录，请核对')
            return linked
        matched = _candidates(current, plan)
        require(all(_matches(c, plan) for c in matched), '已有候选人的岗位、部门或月份与原申请不一致')
        state = _progress(plan, current, month, True)
        require(state['arrived'] == sum(c['stage']=='hired' for c in matched),
                '已有入职记录与本月岗位不符，请核对原申请及入职档案')
        require(state['waiting'] + state['arrived'] <= plan['requested'], '已录用及到岗人数超过本单需求')
        people = _positions(current, month).get(_job(plan), {}).get('people', {})
        pending = sum(r['remaining'] for r in project(current, view)['requests'] if _job(r)==_job(plan))
        available = max(0, plan['capacity'] - len(people) - pending)
        require(state['remaining'] <= available, '申请人数超过扣除在办名额后的可补编制，请核对同岗原申请')
    # Fill a prior empty budget in place. Never overwrite an original or a carried request.
    bare = next((x for x in entries('staffing') if x['month']==month and _job(x)==_job(plan)
                 and not x['requestRef']), None)
    if bare and bare.get('priorBudget'):
        plan['priorBudget']=bare['priorBudget']
    plan.update(id=bare['id'] if bare else uuid4().hex, at=stamp())
    put('staffing', plan['id'], plan)
    return plan
