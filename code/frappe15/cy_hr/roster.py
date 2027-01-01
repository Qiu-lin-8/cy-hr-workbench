"""按月留存完整应考名单。调用者在同一 Frappe 事务中持有流程写锁。"""
import re

from . import engine
frappe = engine.provider()
from .performance import owner_at
from .records import entries, require, put, stamp
from .release import MONTHS


def _latest():
    latest = {}
    for item in entries('roster'):
        month = item['month']
        if month not in latest or item['version'] > latest[month]['version']:
            latest[month] = item
    return latest


def history():
    """HR 查看各版确认时的原表信息，不从当前档案或考核关系回填。"""
    result = {}
    for item in entries('roster'):
        rows = [{key: row[key] for key in ('number', 'name', 'owner', 'row')} for row in item['rows']]
        result.setdefault(item['month'], []).append(dict(version=item['version'], at=item['at'], rows=rows))
    for versions in result.values():
        versions.sort(key=lambda rec: rec['version'], reverse=True)
    return result


def enrich(people):
    """月份缺席表示未导入，False 表示已确认的名单外员工。"""
    current = _latest()
    members = {m: {r['employee'] for r in rec['rows']} for m, rec in current.items()}
    for p in people:
        p['eligibleMonths'] = {m: p['employee'] in ids for m, ids in members.items()}
    return {m: rec['version'] for m, rec in current.items()}


def _identity(rows):
    return {r['employee']: (r['number'], r['name'], r['owner']) for r in rows}


def handle(action, data, people):
    require(action in ('roster_preview', 'roster_confirm'), '请选择预览或确认应考名单')
    month, supplied = data.get('month'), data.get('rows')
    view = data.get('_view', {})
    require(view.get('role') == 'hr', '仅 HR 可导入应考名单')
    require(month in MONTHS and month == view.get('month'), '表内月份须与工作台当前考核月一致')
    require(isinstance(supplied, list) and 0 < len(supplied) <= 1000, '应考名单须包含 1 至 1000 行员工')
    latest = _latest().get(month, dict(version=0, rows=[]))
    version = latest['version']
    if action == 'roster_confirm':
        require(type(data.get('expectedVersion')) is int and data['expectedVersion'] == version,
                '本月名单已变更，请重新预览后再确认')
    by_number = {}
    for p in people:
        by_number.setdefault(p['number'], []).append(p)
    rows, seen = [], set()
    for item in supplied:
        require(isinstance(item, dict) and type(item.get('row')) is int and 2 <= item['row'] <= 1001,
                '应考名单缺少有效源行')
        pos = item['row']
        label = f'第 {pos} 行'
        number = item.get('number')
        require(isinstance(number, str) and re.fullmatch('[A-Z0-9][A-Z0-9-]{2,14}', number),
                label+'工号格式有误，请核实文本工号和前导零')
        require(number not in seen, label+'工号重复')
        seen.add(number)
        matched = by_number.get(number, [])
        require(len(matched) == 1, label+'工号未找到唯一员工，请核实档案')
        person = matched[0]
        require(person['name'] and item.get('name') == person['name'], label+'姓名与工号对应的档案不符')
        require(person.get('joined') and person['joined'][:7] <= month, label+'考核月早于入职或缺少入职日期')
        require(not person.get('exitMonth') or month < person['exitMonth'], label+'该员工本月已离岗')
        owner = owner_at(person, month)
        require(owner and item.get('owner') == owner, label+'考核人与当月考核关系不符，请核对生效月份')
        rows.append(dict(row=pos, employee=person['employee'], number=number, name=person['name'], owner=owner))

    old, new = _identity(latest['rows']), _identity(rows)
    require(len(new) == len(rows), '同一员工不可重复列入应考名单')
    changed = old != new
    outside = [dict(number=p['number'], name=p['name'], owner=owner_at(p, month),
                    removed=p['employee'] in old) for p in people
               if p.get('joined') and p['joined'][:7] <= month and p['employee'] not in new
               and (not p.get('exitMonth') or month < p['exitMonth'])]
    if action == 'roster_confirm' and changed:
        version += 1
        put('roster', f'{month}|{version:06d}', dict(month=month, version=version, rows=rows,
                                                    at=stamp(), actor=frappe.session.user))
    return dict(month=month, version=version, changed=changed, outside=outside,
                rows=[dict(r, added=r['employee'] not in old) for r in rows],
                added=len(new.keys()-old.keys()), removed=len(old.keys()-new.keys()))
