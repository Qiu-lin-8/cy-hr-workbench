"""在专用测试站点执行。调用前需 frappe.init / connect，已安装 HRMS 并有测试公司。"""
import importlib.util
import os
import sys
from pathlib import Path

import frappe

CYCLE = "销售月考 2026-11（演示）"
TEMPLATE = "销售月度 70-30（演示）"
KRAS = ("销售达成率（演示）", "回款达成率（演示）")
START, END = "2026-11-01", "2026-11-30"


def _samples():
    """复用工作台的转换及异常拦截逻辑，绝不导入真实资料。"""
    path = Path(__file__).resolve().parents[1] / "core.py"
    spec = importlib.util.spec_from_file_location("sales_demo_core", path)
    demo = importlib.util.module_from_spec(spec)
    old_path = sys.path.copy()
    old_flag = os.environ.get("OPENPYXL_LXML")
    try:
        spec.loader.exec_module(demo)
        dirty = demo.calculate(demo.parse(demo.example()), 70)
        clean = demo.calculate(demo.parse(demo.example(clean=True)), 70)
    finally:
        sys.path[:] = old_path
        if old_flag is None:
            os.environ.pop("OPENPYXL_LXML", None)
        else:
            os.environ["OPENPYXL_LXML"] = old_flag
    issues = [r["issues"] for r in dirty["rows"] if r["issues"]]
    if len(issues) != 3 or len(clean["rows"]) != 6 or any(r["issues"] for r in clean["rows"]):
        raise ValueError("演示样表校验未通过，已停止导入")
    return issues, clean["rows"]


def _ensure(doctype, lookup, **values):
    found = frappe.get_all(doctype, filters=lookup, pluck="name", limit_page_length=2)
    if len(found) > 1:
        raise ValueError(f"{doctype} 存在重复记录 {lookup}")
    if found:
        return frappe.get_doc(doctype, found[0])
    return frappe.get_doc(dict(doctype=doctype, **lookup, **values)).insert()


def _overlap_check(appraisal):
    """仅调用官方重叠校验，不落库半年度单据。"""
    draft = frappe.get_doc(dict(
        doctype="Appraisal", employee=appraisal.employee, employee_name=appraisal.employee_name,
        company=appraisal.company, appraisal_cycle="第二个周期（仅检查）", name="demo-overlap-check",
        start_date="2026-07-01", end_date="2026-12-31",
    ))
    try:
        draft.validate_duplicate()
    except frappe.DuplicateEntryError:
        frappe.clear_messages()
        return "blocked"
    return "allowed"


def run():
    from hrms.hr.doctype.appraisal_cycle.appraisal_cycle import create_appraisals_for_cycle

    issues, rows = _samples()
    companies = frappe.get_all("Company", pluck="name", order_by="creation asc", limit_page_length=1)
    if not companies:
        raise ValueError("请先在专用测试站点创建演示公司")
    company = companies[0]
    for name in KRAS:
        _ensure("KRA", {"title": name})
    template = _ensure(
        "Appraisal Template", {"template_title": TEMPLATE},
        goals=[dict(key_result_area=name, per_weightage=w) for name, w in zip(KRAS, (70, 30))],
    )
    role = _ensure("Designation", {"designation_name": "销售代表（演示）"}, appraisal_template=template.name)
    gender = frappe.db.get_value("Gender", {"name": "Prefer not to say"}, "name") or frappe.db.get_value("Gender", {}, "name")
    if not gender:
        raise ValueError("缺少系统 Gender 基础资料，请先完成系统初始化")
    appraisees = []
    for row in rows:
        emp = _ensure(
            "Employee", {"company": company, "employee_number": row["emp"]},
            first_name=row["name"], status="Active", designation=role.name, gender=gender,
            date_of_birth="1995-01-01", date_of_joining="2025-01-01", naming_series="HR-EMP-",
        )
        if emp.employee_name != row["name"]:
            raise ValueError("演示工号已对应其他人员，已停止")
        row["employee"] = emp.name
        appraisees.append(dict(employee=emp.name, employee_name=emp.employee_name,
                               designation=emp.designation, appraisal_template=template.name))
    cycle = _ensure(
        "Appraisal Cycle", {"cycle_name": CYCLE}, company=company,
        start_date=START, end_date=END, status="In Progress", appraisees=appraisees,
        kra_evaluation_method="Automated Based on Goal Progress",
        calculate_final_score_based_on_formula=1, final_score_formula="goal_score_percentage",
        description="虚构样本。销售占 70%，回款占 30%，各项按 100% 封顶。结果仅用于演示。",
    )
    if cycle.company != company or {a.employee for a in cycle.appraisees} != {r["employee"] for r in rows}:
        raise ValueError("已存在的演示周期与本批员工或公司不一致")
    for row in rows:
        for i, kra in enumerate(KRAS):
            target, actual = row["values"][2*i:2*i+2]
            pct = min(100, float(row["rates"][i]))
            _ensure(
                "Goal", {"employee": row["employee"], "appraisal_cycle": cycle.name, "kra": kra},
                goal_name=f"{row['emp']} · {kra} · 2026-11",
                company=company, start_date=START, end_date=END, progress=pct,
                description=(f"虚构样表「月度经营」第 {row['salesRows'][0]} 行，业务员 {row['code']}。"
                             f"实际 {actual} 元，目标 {target} 元，达成 {row['rates'][i]}%，封顶后 {pct}%。"),
            )
    filters = {"appraisal_cycle": cycle.name, "docstatus": ["!=", 2]}
    if frappe.db.count("Appraisal", filters) < len(rows):
        create_appraisals_for_cycle(cycle, publish_progress=False)
    scores = []
    for row in rows:
        name = frappe.db.get_value("Appraisal", dict(filters, employee=row["employee"]), "name")
        if not name:
            raise ValueError(f"工号 {row['emp']} 未生成考评，请检查同一期间是否已有其他考评")
        doc = frappe.get_doc("Appraisal", name)
        scores.append(dict(number=row["emp"], name=doc.employee_name, employee=doc.employee,
                           appraisal=doc.name, goal_percentage=doc.goal_score_percentage,
                           five_point_score=doc.total_score, final=doc.final_score,
                           reference=float(row["score"]), matches=round(doc.final_score, 2) == float(row["score"])))
    result = dict(company=company, template=template.name, cycle=cycle.name, formula=cycle.final_score_formula,
                  blocked_before_import=issues, employees=len(appraisees),
                  goals=frappe.db.count("Goal", {"appraisal_cycle": cycle.name}), scores=scores,
                  half_year_overlap=_overlap_check(doc))
    frappe.db.commit()
    return result
