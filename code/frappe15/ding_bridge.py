"""只读验证一张经确认的钉钉账号与 Frappe 工号对应表。

无参数运行只用虚构数据。verify(employees) 接收由调用者读取的 Employee 列表。
本文件不联系钉钉，不改数据，不生成登录会话。真实只读权限探针另见 ../ding_probe.py。
"""
from collections import Counter, defaultdict
import argparse
import json
import os
from urllib.parse import urlencode
from urllib.request import build_opener, Request, HTTPRedirectHandler, ProxyHandler

EXAMPLE = [
    ('0012', '林悦'), ('0015', '陈昭'), ('0021', '林悦'),
    ('0034', '何川'), ('0040', '赵晴'), ('0052', '乔淮')
]
DEMO_CORP = 'demo-corp-only'


def _text(value):
    # 数字型工号可能已经丢失前导零，不做猜测。
    return value.strip() if isinstance(value, str) else ''


def reconcile(employees, corp, members, bindings):
    """单一企业一次快照内核查对应关系。输入来自同一范围，输出仅含计数。"""
    corp = _text(corp)
    if not corp:
        raise ValueError('企业标识缺失')
    employees = list(employees)
    by_number = defaultdict(list)
    records = Counter()
    for employee in employees:
        number = _text(employee.get('employee_number'))
        key = _text(employee.get('name'))
        by_number[number].append(employee)
        records[key] += 1

    links = defaultdict(list)
    assigned = Counter()
    for row in bindings:
        if _text(row.get('corp_id')) != corp:
            continue
        uid = _text(row.get('userid'))
        number = _text(row.get('employee_number'))
        links[uid].append(number)
        assigned[number] += 1

    users = Counter(_text(m.get('userid')) for m in members)
    reasons = Counter()
    matched_keys = set()
    matched_names = Counter()
    for uid, count in users.items():
        if not uid:
            reasons['missing_userid'] += count
        elif count != 1:
            reasons['duplicate_userid'] += count
        elif not links[uid]:
            reasons['unbound_userid'] += 1
        elif len(links[uid]) != 1:
            reasons['multiple_bindings'] += 1
        else:
            number = links[uid][0]
            if not number:
                reasons['invalid_number'] += 1
            elif assigned[number] != 1:
                reasons['shared_number'] += 1
            elif not by_number[number]:
                reasons['unknown_number'] += 1
            elif len(by_number[number]) != 1:
                reasons['duplicate_number'] += 1
            else:
                employee = by_number[number][0]
                key = _text(employee.get('name'))
                if not key or records[key] != 1:
                    reasons['invalid_employee_key'] += 1
                    continue
                matched_keys.add(key)
                label = _text(employee.get('employee_name'))
                if label:
                    matched_names[label] += 1
    return dict(employee_rows=len(employees), member_rows=sum(users.values()),
                matched=len(matched_keys), held=sum(reasons.values()),
                matched_namesake_groups=sum(n > 1 for n in matched_names.values()),
                reasons=dict(reasons))


def verify(employees):
    """仅钉钉侧固定使用虚构用户及映射，实际输入来源由调用者注明。"""
    employees = list(employees)
    links = [dict(corp_id=DEMO_CORP, userid='mock-'+n, employee_number=n)
             for n, _ in EXAMPLE]
    members = [dict(userid='mock-'+n, name=name) for n, name in EXAMPLE]
    extra = [dict(userid='mock-unbound', name='林悦')]
    normal = reconcile(employees, DEMO_CORP, members, links)
    unknown = reconcile(employees, DEMO_CORP, members+extra, links)
    changed = [*links[:-1], dict(links[-1], employee_number='0012')]
    conflict = reconcile(employees, DEMO_CORP, members, changed)
    foreign = reconcile(employees, 'another-demo-corp', members, links)
    ok = (normal['matched'] == 6 and normal['matched_namesake_groups'] == 1
          and unknown['reasons'] == {'unbound_userid': 1}
          and conflict['reasons'] == {'shared_number': 2}
          and foreign['matched'] == 0 and foreign['held'] == 6)
    return dict(dingtalk_source='synthetic', real_dingtalk_called=False, writes=0,
                passed=ok, baseline=normal, unbound_namesake=unknown,
                conflict=conflict, different_corp=foreign)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def local_employees(port, token, site=None):
    """仅查询本机 Frappe 的六个测试工号，遵循当前用户权限。"""
    if not token or ':' not in token or not 1 <= port <= 65535:
        raise ValueError('需要本机端口和专用只读令牌')
    fields = ['name', 'employee_number', 'employee_name']
    filters = [['employee_number', 'in', [n for n, _ in EXAMPLE]]]
    params = urlencode(dict(fields=json.dumps(fields), filters=json.dumps(filters), limit_page_length=100))
    req = Request(f'http://127.0.0.1:{port}/api/resource/Employee?{params}',
                  headers={'Authorization':'token '+token, 'Accept':'application/json'})
    if site:
        req.add_header('X-Frappe-Site-Name', site)
    with build_opener(ProxyHandler({}), _NoRedirect()).open(req, timeout=15) as response:
        rows = json.load(response)['data']
    if not isinstance(rows, list) or len(rows) >= 100:
        raise ValueError('测试数据不完整，停止核对')
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-port', type=int, help='本机 Frappe 端口。只用 FRAPPE_DEMO_TOKEN 读取测试工号。')
    args = parser.parse_args()
    if args.local_port is not None:
        try:
            rows = local_employees(args.local_port, os.getenv('FRAPPE_DEMO_TOKEN'), os.getenv('FRAPPE_DEMO_SITE'))
        except Exception:
            parser.exit(2, '未读取到本机 Employee，请核查端口、测试用户令牌、站点及读取权限。\n')
        source = 'local_frappe_rest'
    else:
        rows = [dict(name='example-'+n, employee_number=n, employee_name=m) for n, m in EXAMPLE]
        source = 'synthetic'
    report = verify(rows)
    print(json.dumps(dict(employee_source=source, **report), indent=2))
    raise SystemExit(0 if report['passed'] else 1)
