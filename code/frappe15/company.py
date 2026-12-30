"""Initialize only the isolated Frappe v15 demo site. Caller sets Administrator."""
import frappe

COMPANY = "中原演示商贸"


def run():
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete
    from erpnext.setup.setup_wizard import setup_wizard as erp_wizard

    if frappe.session.user != "Administrator":
        raise PermissionError("请在演示站点使用 Administrator 初始化")
    if frappe.db.count("Company") and not frappe.db.exists("Company", COMPANY):
        raise RuntimeError("已存在其他公司，拒绝将演示数据写入非空站点")
    args = frappe._dict(
        language="English", lang="English", country="China", currency="CNY",
        timezone="Asia/Shanghai", time_zone="Asia/Shanghai",
        company_name=COMPANY, company_abbr="ZYSM", chart_of_accounts="Standard",
        fy_start_date="2026-01-01", fy_end_date="2026-12-31",
        setup_demo=0, enable_telemetry=0, allow_recording_first_session=0,
    )
    if not frappe.is_setup_complete():
        # Only override this process's flag. No background worker is required.
        original = frappe.conf.get("trigger_site_setup_in_background")
        frappe.conf.trigger_site_setup_in_background = 0
        try:
            status = setup_complete(args)
        finally:
            frappe.conf.trigger_site_setup_in_background = original
        if status.get("status") != "ok":
            raise RuntimeError(f"初始化未完成 {status}")
    elif not frappe.db.exists("Company", COMPANY):
        # Some test installations already completed Frappe before installing ERPNext.
        erp_wizard.setup_complete(args)

    if not frappe.db.exists("Company", COMPANY) or not frappe.is_setup_complete():
        raise RuntimeError("未创建公司或初始化未完成，请检查 ERPNext 安装状态")
    fy = frappe.db.get_value("Fiscal Year", {
        "year_start_date": args.fy_start_date, "year_end_date": args.fy_end_date
    }, "name")
    if not fy:
        raise RuntimeError("缺少演示用 2026 财年")
    # Keep the chart of accounts stable and localize the Administrator interface.
    language = frappe.db.get_value("Language", {"language_code": "zh", "enabled": 1}, "name") or "en"
    frappe.db.set_value("User", "Administrator", {"language": language, "time_zone": args.timezone})
    if "hrms" in frappe.get_installed_apps() and not frappe.db.get_single_value("HR Settings", "emp_created_by"):
        frappe.db.set_single_value("HR Settings", "emp_created_by", "Naming Series")
    frappe.db.commit()
    frappe.clear_cache()
    return dict(company=COMPANY, fiscal_year=fy, language=language, setup_complete=frappe.is_setup_complete(),
                employee_read=bool(frappe.has_permission("Employee", "read")),
                employee_create=bool(frappe.has_permission("Employee", "create")))
