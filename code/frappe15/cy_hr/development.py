"""首次带教、培训、试用与合同跟进。写入由调用方持有流程事务锁，培训完成沿用员工档案。"""
from calendar import monthrange
from collections import Counter
from datetime import date

from . import engine
frappe = engine.provider()
from .archive import training
from .records import entries, fetch, put, require, stamp, text
from .calendar_scope import MONTHS

STEPS = (('completion', 'finished'), ('assessment', 'feedback'), ('visit', 'visited'))


def _day(data, month, since):
    day = text(data, 'day', '记录日期', 10)
    try:
        valid = date.fromisoformat(day).isoformat() == day
    except ValueError:
        valid = False
    require(valid and day[:7] == month, '请选择当前工作月份内的有效日期')
    require(day >= since, '日期不可早于入职或前一步记录')
    return day


def _position(person, month):
    return max((p for p in person.get('positions', []) if p['month'] <= month),
               key=lambda p: p['month'], default=person)


def act(data, current, view):
    require(view.get('role') == 'hr', '仅 HR 可登记带教和回访')
    month, action = data.get('month'), data.get('action')
    require(month in MONTHS and month == view.get('month'), '请先切换到相应工作月份')
    employee = data.get('employee')
    matches = [p for p in current['people'] if p['employee'] == employee]
    require(len(matches) == 1 and matches[0].get('joined'), '请选择已入职的员工')
    person = matches[0]
    require(not person.get('exitMonth') or person['exitMonth'] > month, '该员工本月已不在岗')
    day = _day(data, month, person['joined'])
    if action in ('dev_plan','dev_complete','dev_assess','dev_followup','dev_regular','dev_contract','dev_renew'):
        fields = dict(day=day, reference=text(data, 'reference', '原单编号或核实凭据', 100))
        if action in ('dev_plan','dev_complete','dev_assess'):
            return _course(data, person, fields)
        if action in ('dev_followup','dev_regular'):
            return _follow(data, employee, fields)
        return _contract(data, person, fields)
    item = fetch('coach', employee)
    if action == 'coach_plan':
        position = _position(person, month)
        require(position.get('role'), '请先在员工档案中核实岗位')
        fields = dict(day=day, month=month, course=text(data, 'course', '培训内容', 60),
                      mentor=text(data, 'mentor', '带教人', 32),
                      reference=text(data, 'reference', '学习资料名称或编号', 100))
        if item:
            require(all(item[k] == v for k, v in fields.items()), '已有首次带教记录，请打开原记录继续办理')
            return item
        item = dict(id='T-'+frappe.generate_hash(length=10), employee=employee,
                    department=position.get('department') or '', role=position['role'],
                    at=stamp(), actor=frappe.session.user, stage='planned', **fields)
    else:
        require(item and item['id'] == data.get('id'), '请先选择对应员工的带教记录')
        if action == 'coach_finish' and data.get('step') == 'finish':
            key, stage, previous = 'completion', 'finished', item
            fields = dict(day=day, note=text(data, 'note', '完成记录', 300))
        elif action == 'coach_finish' and data.get('step') == 'feedback':
            key, stage, previous = 'assessment', 'feedback', item.get('completion')
            require(previous, '请先登记培训完成，再核对带教反馈')
            require(data.get('ability') in ('independent', 'practice'), '请明确选择带教人的胜任判断')
            fields = dict(day=day, ability=data['ability'], feedback=text(data, 'feedback', '带教反馈', 300))
        elif action == 'probation_visit':
            key, stage, previous = 'visit', 'visited', item.get('assessment')
            require(previous, '请先取得培训记录与带教反馈')
            fields = dict(day=day, conclusion=text(data, 'conclusion', '回访结论', 300),
                          nextStep=text(data, 'nextStep', '下一步跟进', 300))
        else:
            raise ValueError('无法识别带教办理步骤')
        require(day >= previous['day'], '日期不可早于上一步记录')
        if key in item:
            require(all(item[key][k] == v for k, v in fields.items()), '该步骤已经办理，不能覆盖原记录')
            return item
        if key == 'completion':
            saved = training(dict(course=item['course'], **fields), person)
            fields['archiveAt'] = saved['at']
        item[key] = dict(**fields, at=stamp(), actor=frappe.session.user)
        item['stage'] = stage
    put('coach', employee, item)
    return item


def _date(data, field, label):
    value = text(data, field, label, 10)
    try:
        require(date.fromisoformat(value).isoformat() == value, label+'应填写有效日期')
    except ValueError:
        raise ValueError(label+'应填写有效日期') from None
    return value


def _same(old, fields):
    return all(old.get(k) == v for k, v in fields.items())


def _event(fields):
    return dict(fields, at=stamp(), actor=frappe.session.user)


def _course(data, person, fields):
    """指派、完成和验收分别保留凭据。复训可以再引用上次未达标的验收记录。"""
    employee, action = person['employee'], data['action']
    day = fields['day']
    if action == 'dev_plan':
        due = _date(data, 'due', '完成期限')
        require(day <= due, '完成期限不能早于指派日期')
        kind = data.get('kind')
        require(kind in ('course','retrain'), '请选择培训或复训')
        previous = data.get('previous', '')
        require(isinstance(previous, str) and len(previous) <= 32, '请核对复训来源')
        own = [c for c in entries('course') if c['employee'] == employee]
        if previous:
            prior = next((c for c in own if c['id'] == previous), None)
            assessment = (prior or {}).get('assessment')
            require(kind == 'retrain' and assessment and assessment['ability'] == 'practice'
                    and assessment['day'] <= day, '请核对本人复训依据和验收日期')
        fields.update(course=text(data, 'course', '课程名称', 60), kind=kind, previous=previous, due=due,
                      mentor=text(data, 'mentor', '培训负责人', 32))
        for row in own:
            if (row['day'] == day and row['course'] == fields['course']) or (previous and row['previous'] == previous):
                require(_same(row, fields), '同日同课程或本次复训已有安排，请核对原记录')
                return row
        role = _position(person, day[:7]).get('role')
        require(role, '请先在档案中核实岗位')
        row = dict(_event(fields), employee=employee, role=role, id='L-'+frappe.generate_hash(length=12))
    else:
        key = text(data, 'id', '培训编号', 32)
        row = fetch('course', key)
        require(row and row['employee'] == employee and row['id'] == key, '本人的培训记录不存在')
        if action == 'dev_complete':
            section = 'completion'
            require(day >= row['day'], '完成日期早于指派日期')
            fields.update(note=text(data, 'note', '完成记录', 300))
        else:
            section = 'assessment'
            require(row.get('completion') and day >= row['completion']['day'], '请先登记课程完成并核对日期')
            require(data.get('ability') in ('independent','practice'), '请选择验收结果')
            fields.update(feedback=text(data, 'feedback', '验收反馈', 300), ability=data['ability'])
        if row.get(section):
            require(_same(row[section], fields), '已保留该步骤的原始记录，不可覆盖')
            return row
        if section == 'completion':
            require(not any(other['employee'] == employee and other['course'] == row['course']
                            and other.get('completion', {}).get('day') == day for other in entries('course')),
                    '该员工同日同课程已有完成记录，请核对')
            archived = training(dict(course=row['course'], day=day, note=fields['note']), person)
            fields['archiveAt'] = archived['at']
        row[section] = _event(fields)
    put('course', row['id'], row)
    return row


def _append(row, data, fields):
    timeline = row['history']
    version = data.get('version')
    require(type(version) is int and version >= 0, '请核对跟进记录版本')
    if version < len(timeline) and _same(timeline[version], fields):
        return False
    require(version == len(timeline), '此事项已有新的跟进，请刷新后核对')
    require(not timeline or timeline[-1]['status'] != 'closed', '该跟进已办结')
    require(not timeline or fields['day'] >= timeline[-1]['day'], '跟进日期早于上一条记录')
    require(not any(_same(event, fields) for event in timeline), '相同跟进已登记')
    timeline.append(_event(fields))
    row['version'] = len(timeline)
    return True


def _follow(data, employee, fields):
    item = fetch('coach', employee)
    require(item and item['id'] == data.get('id') and item.get('visit')
            and fields['day'] >= item['visit']['day'], '请先核对本人的试用回访记录和日期')
    row = fetch('followup', employee) or dict(employee=employee, id=item['id'], history=[], version=0)
    if data['action'] == 'dev_regular':
        if row.get('regular'):
            require(_same(row['regular'], fields), '已登记转正原单，不可覆盖')
            return row
        row['regular'] = _event(fields)
    else:
        require(data.get('status') in ('continue','closed'), '请选择复查后续状态')
        fields.update(status=data['status'], conclusion=text(data, 'conclusion', '复查结论', 300),
                      nextStep=text(data, 'nextStep', '后续安排或办结说明', 300))
        if not _append(row, data, fields):
            return row
    put('followup', employee, row)
    return row


def _contract(data, person, fields):
    employee = person['employee']
    if data['action'] == 'dev_contract':
        fields['until'] = _date(data, 'until', '合同到期日')
        require(fields['until'] >= person['joined'], '合同到期日早于入职')
        for item in entries('contract'):
            if item['employee'] != employee:
                continue
            if _same(item, fields):
                return item
            require(item['reference'] != fields['reference'], '合同编号已登记，请核对原单')
            require(item['history'] and item['history'][-1]['status'] == 'closed'
                    and item['history'][-1]['day'] <= fields['day'], '已有合同在跟进，请从原记录登记续签')
        row = dict(_event(fields), employee=employee, id='C-'+frappe.generate_hash(length=12), history=[], version=0)
    else:
        key = text(data, 'id', '合同记录编号', 32)
        row = fetch('contract', key)
        require(row and row['employee'] == employee and row['id'] == key, '本人的合同记录不存在')
        status = data.get('status')
        require(status in ('tracking','renewed','closed'), '请核对续签跟进状态')
        fields.update(status=status, note=text(data, 'note', '续签进度或原单说明', 300))
        require(fields['day'] >= row['day'], '跟进日期早于原合同登记')
        if status == 'renewed':
            fields['until'] = _date(data, 'until', '新合同到期日')
        if not _append(row, data, fields):
            return row
        if status == 'renewed':
            earlier = row['history'][:-1]
            last = next((e['until'] for e in reversed(earlier) if 'until' in e), row['until'])
            require(fields['until'] > max(last, fields['day']), '续签须填写晚于原到期日及登记日的新期限')
            require(fields['reference'] != row['reference'] and
                    not any(e.get('until') and e['reference'] == fields['reference'] for e in earlier),
                    '请填写本次续签的新凭据')
    put('contract', row['id'], row)
    return row


def _visible(event):
    return {k: v for k, v in event.items() if k not in ('actor','at','history','regular','assessment','completion','visit','version')}


def _asof(item, month):
    row = _visible(item)
    if 'history' in item:
        row['history'] = [_visible(e) for e in item['history'] if e['day'][:7] <= month]
        row['version'] = len(row['history'])
    for part in ('completion','assessment','visit','regular'):
        if item.get(part) and item[part]['day'][:7] <= month:
            row[part] = _visible(item[part])
    return row


def project(current, view):
    """根据业务日期还原所选月末的待办，管理层只取数量和状态。"""
    if view.get('role') not in ('hr','boss'):
        return {}
    month, hr = view['month'], view['role']=='hr'
    y, m = map(int, month.split('-'))
    end = date(y, m, monthrange(y, m)[1])
    people = {p['employee']: p for p in current['people'] if p.get('joined') and p['joined'][:7] <= month
              and (not p.get('exitMonth') or p['exitMonth'] > month)}
    def records(category):
        return [_asof(row, month) for row in entries(category)
                if row['employee'] in people and row['day'][:7] <= month]

    items = records('coach')
    follow = {r['employee']: _asof(r, month) for r in entries('followup') if r['employee'] in people}
    for item in items:
        item['stage'] = next((s for k,s in reversed(STEPS) if k in item), 'planned')
        if item.get('visit'):
            record = follow.get(item['employee'], {})
            item['history'] = record.get('history', [])
            item['version'] = len(item['history'])
            item['regular'] = record.get('regular')
            item['followPending'] = not item['history'] or item['history'][-1]['status'] != 'closed'

    courses = records('course')
    repeated = {row['previous'] for row in courses if row.get('previous')}
    for row in courses:
        if row.get('assessment'):
            row['stage'] = ('passed' if row['assessment']['ability']=='independent'
                            else 'reassigned' if row['id'] in repeated else 'retry')
        elif row.get('completion'):
            row['stage'] = 'completed'
        else:
            row['stage'] = 'overdue' if row['due'] < end.isoformat() else 'planned'

    contracts = records('contract')
    for row in contracts:
        last = row['history'][-1]['status'] if row['history'] else 'registered'
        row['expires'] = next((e['until'] for e in reversed(row['history']) if 'until' in e), row['until'])
        days = (date.fromisoformat(row['expires'])-end).days
        row['stage'] = ('closed' if last == 'closed' else 'expired' if days < 0 else 'due' if days <= 30 else last)
        row['pending'] = row['stage'] in ('due','expired','tracking')

    planned = {r['employee'] for r in items}
    missing = {k for k,p in people.items() if p['joined'][:7] in MONTHS and k not in planned}
    first = {r['employee'] for r in items if r['stage'] in ('planned','finished')}
    more = [r for r in courses if r['stage'] not in ('passed','reassigned')]
    visit = sum(r['stage']=='feedback' for r in items)
    reviews = sum(bool(r.get('followPending')) for r in items)
    reminders = sum(r['pending'] for r in contracts)
    stats = dict(unplanned=len(missing), trainingPending=len(missing | first | {r['employee'] for r in more}),
                 coachPending=len(first), visitPending=visit, followPending=reviews, coursePending=len(more),
                 regularCount=sum(bool(r.get('regular')) for r in items),
                 contractPending=reminders, relationPending=visit+reviews+reminders,
                 courseCounts=dict(Counter(r['stage'] for r in courses)),
                 contractCounts=dict(Counter(r['stage'] for r in contracts)))
    if hr:
        return dict(stats, items=items, courses=courses, contracts=contracts)
    # employee 仅供首页按部门关联任务状态，不返回培训内容、胜任结论、合同资料或私人意见。
    return dict(stats, items=[dict(employee=r['employee'], stage=r['stage']) for r in items])
