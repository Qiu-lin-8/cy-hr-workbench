"""受限的单行复核同步。仅在已认证的服务端调用，调用者负责提交或回滚。"""
import re
from decimal import Decimal, ROUND_HALF_UP
from html import unescape

from cy_hr import engine
frappe = engine.provider()

COMPANY = "中原演示商贸"
CYCLE = "销售月考 2026-11（演示）"
TEMPLATE = "销售月度 70-30（演示）"
WEIGHTS = {"销售达成率（演示）": 70, "回款达成率（演示）": 30}
STAFF = {
    "0012": ("林悦", "S-103", "周岑"), "0015": ("陈昭", "S-104", "周岑"),
    "0021": ("林悦", "S-201", "杨澄"), "0034": ("何川", "S-202", "杨澄"),
    "0040": ("赵晴", "S-305", "韩一"), "0052": ("乔淮", "S-306", "韩一"),
}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _two(number):
    return format(number.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "f")


def _check(payload):
    _require(isinstance(payload, dict) and payload.get("month") == "2026-11"
             and type(payload.get("weight")) is int and payload["weight"] == 70,
             "仅可同步 2026-11 月销售 70%、回款 30% 的演示批次")
    row = payload.get("row")
    _require(isinstance(row, dict) and row.get("reviewed") is True and row.get("issues") == [],
             "仅允许已复核并且没有异常的记录")
    _require(isinstance(row.get("emp"), str)
             and STAFF.get(row["emp"]) == (row.get("name"), row.get("code"), row.get("owner")),
             "工号、姓名、业务员编号或考核人与演示名单不一致")
    sales = row.get("salesRows")
    _require(isinstance(sales, list) and len(sales) == 1
             and all(type(i) is int and 2 <= i <= 1001 for i in [row.get("peopleRow"), sales[0]]),
             "请核实经营数据和人员映射的唯一源行")
    values = row.get("values")
    _require(isinstance(values, list) and len(values) == 4 and all(
        isinstance(s, str) and re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?", s) for s in values
    ), "销售、回款的目标和实际值须完整且非负")
    a, b, c, d = map(Decimal, values)
    _require(a > 0 and c > 0, "目标须大于零")
    ratios = [b / a, d / c]
    rates = [_two(r * 100) for r in ratios]
    parts = [min(r, Decimal(1)) * w for r, w in zip(ratios, WEIGHTS.values())]
    expected = _two(sum(parts))
    _require(row.get("rates") == rates and row.get("points") == list(map(_two, parts))
             and row.get("score") == expected, "来源金额与工作台试算不一致，请重新核对")
    expected_goals = {}
    for i, kra in enumerate(WEIGHTS):
        target, actual = values[i*2:i*2+2]
        pct = min(100, float(rates[i]))
        source = (f"虚构样表「月度经营」第 {sales[0]} 行，业务员 {row['code']}。"
                  f"实际 {actual} 元，目标 {target} 元，达成 {rates[i]}%，封顶后 {pct}%。")
        expected_goals[kra] = (pct, source)
    return row, expected, expected_goals


def _locked(dt, name, permission="read"):
    doc = frappe.get_doc(dt, name, for_update=True)
    doc.check_permission(permission)
    return doc


def _unique(dt, filters, permission="read"):
    names = frappe.get_all(dt, filters=filters, pluck="name", limit_page_length=2)
    _require(len(names) == 1, f"{dt} 记录缺失或重复")
    return _locked(dt, names[0], permission)


def _dates(doc):
    return str(doc.start_date) == "2026-11-01" and str(doc.end_date) == "2026-11-30"


def _text(value):
    return unescape(re.sub(r"<[^>]+>", "", value or "")).strip()


def sync_row(payload):
    """从金额独立试算，更新两项原生 Goal，通过 HRMS 自身的保存钩子重算 Appraisal。"""
    _require(frappe.local.site == "hr.localhost" and frappe.conf.db_name == "hrdemo065"
             and frappe.conf.mute_emails, "只允许在禁止邮件外发的本地演示站点同步")
    if not set(frappe.get_roles()).intersection({"HR User", "HR Manager", "System Manager"}):
        raise frappe.PermissionError("当前用户无权同步销售考评")
    row, expected, expected_goals = _check(payload)
    cycle = _locked("Appraisal Cycle", CYCLE)
    _require(cycle.company == COMPANY and cycle.status == "In Progress" and _dates(cycle)
             and cycle.kra_evaluation_method == "Automated Based on Goal Progress"
             and cycle.calculate_final_score_based_on_formula == 1
             and cycle.final_score_formula == "goal_score_percentage", "考评周期、状态或计分规则已变更")
    template = _locked("Appraisal Template", TEMPLATE)
    _require(len(template.goals) == 2 and {x.key_result_area: x.per_weightage for x in template.goals} == WEIGHTS,
             "考评模板应为销售 70%、回款 30%")
    employee = _unique("Employee", dict(company=COMPANY, employee_number=row["emp"]))
    _require(employee.employee_name == row["name"] and employee.status == "Active"
             and employee.employee_number == row["emp"] and employee.company == COMPANY
             and employee.designation == "销售代表（演示）", "员工身份、状态或岗位不匹配")
    members = {m.employee: m.appraisal_template for m in cycle.appraisees}
    _require(len(cycle.appraisees) == len(members) == 6 and members.get(employee.name) == TEMPLATE,
             "考评名单、模板或员工不匹配")
    filters = dict(employee=employee.name, appraisal_cycle=CYCLE)
    app = _unique("Appraisal", filters, "write")
    _require(app.docstatus == 0 and app.company == COMPANY and app.employee == employee.name
             and app.appraisal_cycle == CYCLE and app.appraisal_template == TEMPLATE and not app.rate_goals_manually
             and len(app.appraisal_kra) == 2 and {x.kra: x.per_weightage for x in app.appraisal_kra} == WEIGHTS,
             "仅允许同步原始销售考核模板的自动计分草稿")
    names = frappe.get_all("Goal", filters=filters, pluck="name", limit_page_length=3)
    _require(len(names) == 2, "该员工的月度目标缺失或重复")
    goals = [_locked("Goal", name, "write") for name in sorted(names)]
    _require({g.kra for g in goals} == set(WEIGHTS) and all(
        g.docstatus == 0 and g.status in ("Pending", "In Progress", "Completed")
        and not g.parent_goal and not g.is_group and g.company == COMPANY
        and g.employee == employee.name and g.appraisal_cycle == CYCLE and _dates(g)
        and g.goal_name == f"{row['emp']} · {g.kra} · 2026-11" for g in goals
    ), "目标明细与当前员工、考核月份或考核项目不一致")
    changed = False
    for goal in goals:
        progress, source = expected_goals[goal.kra]
        if goal.progress != progress or _text(goal.description) != source:
            goal.progress = progress
            goal.description = source
            goal.save()
            changed = True
    # Never set final_score directly. Any native rounding or rule discrepancy must abort the caller's transaction.
    app.reload()
    employee.reload()
    _require(employee.employee_number == row["emp"] and employee.employee_name == row["name"]
             and app.employee == employee.name and app.docstatus == 0, "回读员工或考评状态不匹配")
    actual_kras = {x.kra: x.goal_completion for x in app.appraisal_kra}
    for goal in goals:
        goal.reload()
        progress, source = expected_goals[goal.kra]
        _require(goal.progress == progress == actual_kras.get(goal.kra) and _text(goal.description) == source,
                 "原生目标、来源或考评进度回读不一致")
    _require(all(Decimal(str(n)) == Decimal(expected) for n in [app.goal_score_percentage, app.final_score]),
             "Frappe 原生计分与工作台试算不一致，请检查分项舍入和权重")
    return dict(employee=employee.name, appraisal=app.name, score=expected, changed=changed, owner=row["owner"])
