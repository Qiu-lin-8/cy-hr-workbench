"""Local incentive reconciliation only. No salary, payment or appraisal writes."""
import re
from collections import Counter
from decimal import Decimal
from . import engine
frappe = engine.provider()
from .records import entries, fetch, put, require, stamp, text
from .release import MONTHS, verify_native

CATEGORY = 'incentive'


def sources(current, month, blocked=None):
    """Only a unique employee and a reviewed version can support an incentive."""
    reviews = {}
    for row in current['reviews']:
        if row['month'] == month:
            emp = row['employee']
            reviews[emp] = None if emp in reviews else row
    result = {}
    for emp, p in staff(current, month).items():
        r = p.get('legacyReview') if p['legacy'] and month == MONTHS[0] else reviews.get(emp)
        if (r and not r.get('disputed') and r.get('employee') == emp and r.get('month') == month
                and r['stage'] in ('reviewed', 'published') and r.get('basis')
                and r.get('version') and r.get('source') and r.get('score') is not None):
            result[emp] = (p, r)
        elif blocked is not None:
            if r and r.get('disputed'):
                blocked[emp] = '员工对本版考评提出异议，核实答复前暂停使用。'
            elif r and r['stage'] in ('scored', 'draft'):
                blocked[emp] = '原考评已更正或退回草稿，请先完成考评复核。'
            else:
                blocked[emp] = '未找到可用的已复核考评或来源，请核实本月考评记录。'
    return result


def basis(p, r):
    return dict(employee=p['employee'], number=p['number'], name=p['name'], month=r['month'],
                reviewVersion=r['version'], basis=r['basis'], score=r['score'], rule=r['rule'],
                reviewSource=r['source'], appraisal=r.get('appraisal') or '', reviewedBy=r.get('reviewer', ''))


def matches(row, pair):
    if not pair:
        return False
    p, r = pair
    return (row['number'] == p['number'] and row['reviewVersion'] == r['version']
            and row['basis'] == r['basis'])


def invalid_source(row, pair, blocked):
    if not pair:
        return blocked.get(row['employee'], '当月在岗状态或工号无法核实，请先核对员工档案。')
    p, r = pair
    if row['number'] != p['number']:
        return '工号与原档案不一致，请核对员工档案。'
    if row['reviewVersion'] != r['version']:
        return f"考评已从第 {row['reviewVersion']} 版更新到第 {r['version']} 版，请重核激励。"
    return '考评依据已变化，请重新核对原表和激励。'


def project(current, view):
    if view['role'] not in ('hr', 'boss'):
        return {}
    month = view['month']
    blocked = {}
    eligible = sources(current, month, blocked)
    result = dict(month=month, pending=0, confirmed=0, stale=0, unexplained=0, awaiting=0)
    if view['role'] == 'hr':
        result.update(rows=[], eligible=[basis(p, r) for p, r in eligible.values()])
    for row in entries(CATEGORY):
        if row['month'] != month:
            continue
        if not matches(row, eligible.get(row['employee'])):
            stage = 'stale'
        elif Decimal(row['remaining']):
            stage = 'unexplained'
        elif row.get('confirmedAt'):
            stage = 'confirmed'
        else:
            stage = 'awaiting'
        result[stage] += 1
        if stage != 'confirmed':
            result['pending'] += 1
        if view['role'] == 'hr':
            reason = invalid_source(row, eligible.get(row['employee']), blocked) if stage == 'stale' else ''
            result['rows'].append(dict(row, stage=stage, staleReason=reason))
    return result


def money(value, signed=False):
    require(isinstance(value, str) and re.fullmatch(r'-?[0-9]{1,10}(?:\.[0-9]{1,2})?', value.strip()),
            '金额必填，整数最多十位，小数最多两位')
    n = Decimal(value.strip())
    require(signed or n >= 0, '原表合计不能为负')
    return n


def reconcile(data):
    source = text(data, 'source', '原表名称及行号或凭据编号', 120)
    total = money(data.get('total'))
    parts = data.get('parts')
    require(isinstance(parts, list) and 1 <= len(parts) <= 12, '请登记 1 至 12 条激励分项')
    lines = []
    subtotal = Decimal(0)
    for part in parts:
        require(isinstance(part, dict), '请核对激励明细')
        label = text(part, 'label', '原表分项名称', 50)
        amount = money(part.get('amount'), signed=True)
        lines.append(dict(label=label, amount=f'{amount:.2f}'))
        subtotal += amount
    difference = total - subtotal
    adjustment, voucher, reason = '', '', ''
    remaining = difference
    if data.get('adjustment') not in ('', None) or data.get('voucher') or data.get('reason'):
        value = money(data.get('adjustment'), signed=True)
        require(difference and value == difference, '凭证金额必须与原表合计减分项小计的差额一致')
        voucher = text(data, 'voucher', '补充凭证编号', 100)
        reason = text(data, 'reason', '差异核实说明', 300)
        adjustment = f'{value:.2f}'
        remaining -= value
    return dict(source=source, total=f'{total:.2f}', parts=lines, subtotal=f'{subtotal:.2f}',
                difference=f'{difference:.2f}', adjustment=adjustment, voucher=voucher, reason=reason,
                remaining=f'{remaining:.2f}')


def act(data, current, view):
    if data.get('action') in ('pay_save', 'pay_confirm', 'pay_case'):
        return pay_action(data, current, view)
    require(view['role'] == 'hr' and data.get('action') in ('incentive_save', 'incentive_confirm'),
            '仅 HR 可办理激励核对')
    month = data.get('month')
    require(month in MONTHS and month == view['month'], '请切换至对应月份再办理')
    employee = text(data, 'employee', '员工档案', 140)
    pair = sources(current, month).get(employee)
    require(pair, '未找到工号唯一且当月已复核的考评，请先核对绩效')
    p, r = pair
    require(data.get('number') == p['number'] and type(data.get('reviewVersion')) is int
            and data['reviewVersion'] == r['version'] and data.get('basis') == r['basis'],
            '工号或绩效依据已变化，请刷新重核')
    key = employee + '|' + month
    old = fetch(CATEGORY, key)
    revision = old['revision'] if old else 0
    require(type(data.get('revision')) is int and data['revision'] == revision,
            '本条激励已有更新，请刷新后再办理')
    require(not old or old['number'] == p['number'], '原工号有变，请先核实档案')
    verify_native(r)
    actor = frappe.session.user
    when = stamp()
    if data['action'] == 'incentive_save':
        fields = dict(**basis(p, r), **reconcile(data))
        if old and all(old[k] == value for k, value in fields.items()):
            return dict(employee=employee, month=month, revision=revision)
        history = []
        if old:
            history = [*old['history'], {k: v for k, v in old.items() if k != 'history'}]
        row = dict(**fields, history=history, savedAt=when, savedBy=actor,
                   reviewer='', confirmedAt='', confirmedBy='')
    else:
        require(old and matches(old, pair), '绩效依据已变更，请重新登记核对后再确认')
        require(not old.get('confirmedAt'), '这版激励已经确认')
        checked = reconcile(old)
        require(all(old[k] == value for k, value in checked.items()) and Decimal(checked['remaining']) == 0,
                '还有未解释的差额，请核实原表或补充凭证')
        row = dict(old, reviewer=text(data, 'reviewer', '复核人', 32), confirmedAt=when, confirmedBy=actor)
    row['revision'] = revision + 1
    put(CATEGORY, key, row)
    return dict(employee=employee, month=month, revision=row['revision'])


# Salary and benefit checks are separate from the original incentive projection. In
# particular the boss endpoint must never contain an employee, amount, or voucher.
PAY = 'paycheck'
CASE = 'paycase'
PAY_FIELDS = ('basic', 'other', 'benefit', 'insurance', 'fund', 'tax', 'deduction', 'employer', 'actual')
CASE_TYPES = ('福利办理', '社保办理', '调薪原单')


def staff(current, month):
    numbers = Counter(p['number'] for p in current['people'])
    return {p['employee']: p for p in current['people']
            if p['number'] and numbers[p['number']] == 1 and p['joined'][:7] <= month
            and (not p.get('exitMonth') or month < p['exitMonth'])}


def bonus_state(row, pair):
    if not row:
        return 'none'
    if not matches(row, pair):
        return 'stale'
    return 'confirmed' if row.get('confirmedAt') and not Decimal(row['remaining']) else 'pending'


def linked(pay, bonus, pair):
    state = bonus_state(bonus, pair)
    if state == 'none':
        return pay['noIncentive'] and pay['incentiveRevision'] == 0 and pay['incentiveAmount'] == '0.00'
    return (state == 'confirmed' and not pay['noIncentive'] and pay['incentiveRevision'] == bonus['revision']
            and pay['incentiveAmount'] == bonus['total'] and pay['basis'] == bonus['basis'])


def project_pay(current, view):
    role, month = view['role'], view['month']
    if role not in ('hr', 'boss'):
        return {}
    blocked = {}
    people, reviews = staff(current, month), sources(current, month, blocked)
    bonuses = {r['employee']: r for r in entries(CATEGORY) if r['month'] == month}
    result = dict(month=month, pending=0, confirmed=0, stale=0, mismatch=0, awaiting=0,
                  openCases=0, closedCases=0)
    if role == 'hr':
        result.update(people=[], rows=[], cases=[])
        for emp, p in people.items():
            b = bonuses.get(emp)
            result['people'].append(dict(employee=emp, number=p['number'], name=p['name'],
                                         incentiveState=bonus_state(b, reviews.get(emp))))
    for row in entries(PAY):
        if row['month'] != month:
            continue
        emp = row['employee']
        bonus, pair = bonuses.get(emp), reviews.get(emp)
        reason = ''
        if emp not in people or people[emp]['number'] != row['number']:
            reason = '工号或在岗状态变化，请核实员工档案。'
        elif not linked(row, bonus, pair):
            if not bonus:
                reason = '未找到原核对记录所引激励，请核查本月凭证。'
            elif not matches(bonus, pair):
                reason = invalid_source(bonus, pair, blocked)
            elif row['noIncentive']:
                reason = '本月已新增激励，原记录按无激励核对，请重算。'
            elif not bonus.get('confirmedAt'):
                reason = '本月激励已更正，等待重新确认。'
            else:
                reason = f"激励已从第 {row['incentiveRevision']} 版更新到第 {bonus['revision']} 版，请重新核对工资。"
        if reason:
            stage = 'stale'
        elif Decimal(row['difference']):
            stage = 'mismatch'
        elif row.get('confirmedAt'):
            stage = 'confirmed'
        else:
            stage = 'awaiting'
        result[stage] += 1
        if stage != 'confirmed':
            result['pending'] += 1
        if role == 'hr':
            result['rows'].append(dict(row, stage=stage, staleReason=reason))
    for row in entries(CASE):
        if row['month'] == month:
            result['openCases' if row['status'] == '跟进中' else 'closedCases'] += 1
            if role == 'hr':
                result['cases'].append(row)
    return result


def pay_amounts(data, bonus):
    # Non-cash/company-paid benefits are tracked separately and never added to net pay.
    require(data.get('exclusive') is True, '请确认其他应发、其他扣款不重复包含单列项目')
    amounts = {k: money(data.get(k)) for k in PAY_FIELDS}
    gross = amounts['basic'] + amounts['other'] + amounts['benefit'] + Decimal(bonus)
    deductions = sum(amounts[k] for k in ('insurance', 'fund', 'tax', 'deduction'))
    net = gross - deductions
    amounts.update(gross=gross, deductions=deductions, net=net, difference=net - amounts['actual'])
    return {k: f'{n:.2f}' for k, n in amounts.items()}


def case_fields(data):
    kind, status = data.get('kind'), data.get('status')
    require(kind in CASE_TYPES and status in ('跟进中', '已办结', '已撤回'), '请选择原单类型和办理状态')
    return dict(kind=kind, status=status, reference=text(data, 'reference', '原单编号', 64),
                handler=text(data, 'handler', '经办人', 32),
                note=text(data, 'note', '跟进说明或办结回执', 250))


def pay_action(data, current, view):
    action, month = data['action'], data.get('month')
    require(view['role'] == 'hr', '仅 HR 可办理工资福利核对')
    require(month in MONTHS and month == view['month'], '请切换至对应月份再办理')
    employee = text(data, 'employee', '员工档案', 140)
    p = staff(current, month).get(employee)
    require(p and data.get('number') == p['number'], '请核实工号与当月在岗状态')
    key = employee + '|' + month
    category = PAY
    if action == 'pay_case':
        fields = case_fields(data)
        category = CASE
        key += '|' + fields['kind'] + '|' + fields['reference']
        require(len(key) <= 160, '原单编号过长，请使用简短编号')
    old = fetch(category, key)
    revision = old['revision'] if old else 0
    require(type(data.get('revision')) is int and data['revision'] == revision,
            '该记录已有更新，请刷新后再核对')
    require(not old or old['number'] == p['number'], '工号发生变化，原记录已保留')
    if category == PAY:
        bonus = fetch(CATEGORY, key)
        pair = sources(current, month).get(employee)
        status = bonus_state(bonus, pair)
        require(status in ('confirmed', 'none'), '本月激励尚未确认或已失效，请先重核激励')
        if bonus:
            verify_native(pair[1])
            checked = reconcile(bonus)
            require(all(bonus[k] == value for k, value in checked.items()), '激励原始分项已变，请重核')
        if action == 'pay_save':
            require(data.get('noIncentive') is (bonus is None), '请核实本月是否有激励，不能漏计或重复计入')
            require(not any(k in data for k in ('incentiveAmount', 'gross', 'deductions', 'net', 'difference')),
                    '激励和合计由工作台复核，不能另行填入')
            require(type(data.get('incentiveRevision')) is int
                    and data['incentiveRevision'] == (bonus['revision'] if bonus else 0),
                    '激励版本已更新，请刷新后重新核对')
            amount = bonus['total'] if bonus else '0.00'
            fields = dict(**pay_amounts(data, amount), exclusive=True, source=text(data, 'source', '工资原表及行号', 120),
                          noIncentive=not bonus, incentiveRevision=data['incentiveRevision'], incentiveAmount=amount,
                          incentiveSource=bonus['source'] if bonus else '', basis=bonus['basis'] if bonus else '',
                          reviewVersion=bonus['reviewVersion'] if bonus else None)
        else:
            require(old and not old.get('confirmedAt'), '请先登记待核对的工资记录')
            require(linked(old, bonus, pair), '激励依据已变，请重新保存并复核工资记录')
            checked = pay_amounts(old, old['incentiveAmount'])
            require(all(old[k] == value for k, value in checked.items()) and Decimal(checked['difference']) == 0,
                    '复算结果与原表实发不一致，不能确认归档')
    actor, when = frappe.session.user, stamp()
    if action == 'pay_confirm':
        row = dict(old, reviewer=text(data, 'reviewer', '复核人', 32), confirmedAt=when, confirmedBy=actor)
    else:
        if old and all(old[k] == value for k, value in fields.items()):
            return dict(employee=employee, month=month, revision=revision)
        history = [] if not old else [*old['history'], {k: v for k, v in old.items() if k != 'history'}]
        row = dict(employee=employee, number=p['number'], name=p['name'], month=month, history=history,
                   savedBy=actor, savedAt=when, **fields)
        if category == PAY:
            row.update(confirmedAt='', confirmedBy='', reviewer='')
    row['revision'] = revision + 1
    put(category, key, row)
    return dict(employee=employee, month=month, revision=row['revision'])
