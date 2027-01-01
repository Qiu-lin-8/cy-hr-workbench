"""按员工主键和生效月登记已核实的岗位。仅保存演示档案，不重写原生员工、考核关系或考评。"""
from . import engine
frappe = engine.provider()

from .hire import lock
from .calendar_scope import MONTHS
from .records import entries, fetch, put, require, stamp, text


def enrich(people):
    by_employee = {p["employee"]: p for p in people}
    for p in people:
        p["positions"] = []
    for item in entries("position"):
        p = by_employee.get(item["employee"])
        if p is not None:
            p["positions"].append(item)
    for p in people:
        p["positions"].sort(key=lambda item: item["month"])
    return people


def change(data, person):
    """外层 flow.run 先验证人事身份、锁定本次事务。同一人同一月只允许一份已核实凭据。"""
    require(person and person.get("employee") and data.get("employee") == person["employee"],
            "请刷新后选择一位在职员工")
    employee = person["employee"]
    doc = lock("Employee", employee, "write")
    require(doc.status == "Active" and doc.employee_number == person["number"]
            and str(doc.date_of_joining) == person["joined"], "员工档案已变更，请重新核对")
    month = data.get("month")
    require(month in MONTHS and month >= person["joined"][:7]
            and (not person.get("exitMonth") or month < person["exitMonth"]),
            "请选入职当月或之后的演示月份")
    fields = {
        "department": text(data, "department", "已核实部门", 48),
        "role": text(data, "role", "已核实岗位", 48),
        "reference": text(data, "reference", "核实依据", 100),
    }
    key = employee + "|" + month
    old = fetch("position", key)
    if old:
        require(all(old[k] == v for k, v in fields.items()),
                "该月已有不同的岗位记录，请先核对原凭据。原记录已保留。")
        return old
    row = dict(employee=employee, month=month, effective=max(month + "-01", person["joined"]),
               **fields, at=stamp(), actor=frappe.session.user)
    if any(x.get("transferred") and x["month"] < month for x in person.get("positions", [])):
        row["transferred"] = True
    put("position", key, row)
    return row
