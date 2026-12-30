"""仅用于专属演示站点。保留招聘记录，Employee 只预填、不保存。"""
import frappe

COMPANY = "中原演示商贸"
ROLE = "销售代表（演示）"
TITLE = "销售代表招聘（本地演示）"
CANDIDATE = "许沐（虚构）"
EMAIL = "candidate.hr065@example.com"


def _document(doctype, lookup, **fields):
    names = frappe.get_all(doctype, filters=lookup, pluck="name", limit_page_length=2)
    if len(names) > 1:
        raise ValueError(f"发现多条演示 {doctype}，请检查")
    if names:
        return frappe.get_doc(doctype, names[0])
    return frappe.get_doc(dict(doctype=doctype, **lookup, **fields)).insert()


def _preview(doc):
    columns = ("first_name", "employee_name", "personal_email", "company", "designation",
               "job_applicant", "status", "gender", "date_of_birth", "date_of_joining")
    return {
        "unsaved": bool(doc.is_new()),
        "values": {name: str(doc.get(name) or "") for name in columns},
        "missing_required": [f.fieldname for f in doc.meta.fields if f.reqd and not doc.get(f.fieldname)],
        "invalid_status": doc.status not in (doc.meta.get_field("status").options or "").splitlines(),
    }


def run():
    from hrms.hr.doctype.job_offer.job_offer import make_employee as from_offer
    from hrms.hr.doctype.job_applicant.job_applicant import make_employee as from_applicant

    if frappe.session.user != "Administrator" or not frappe.db.exists("Company", COMPANY):
        raise RuntimeError("仅允许演示站点管理员执行")
    if not frappe.db.exists("Designation", ROLE):
        raise RuntimeError("请先完成 scenarios.run() 创建演示岗位")
    if frappe.db.exists("Webhook", {"enabled": 1}):
        raise RuntimeError("请使用没有外发 Webhook 的独立演示站点")
    count_before = frappe.db.count("Employee")
    queue_before = frappe.db.count("Email Queue")
    saved_mute = frappe.flags.mute_emails
    frappe.flags.mute_emails = True
    frappe.db.savepoint("hr065_local_hiring")
    try:
        opening = _document(
            "Job Opening", {"company": COMPANY, "job_title": TITLE},
            designation=ROLE, status="Open", currency="CNY", publish=0, publish_applications_received=0,
            description="仅用于本机演示招聘资料如何转入员工档案，不对外发布。",
        )
        if opening.publish or opening.designation != ROLE:
            raise RuntimeError("演示岗位设置异常，已停止")
        applicant = _document(
            "Job Applicant", {"email_id": EMAIL, "job_title": opening.name},
            applicant_name=CANDIDATE, designation=ROLE, status="Open", country="China", currency="CNY",
            cover_letter="虚构样本。有销售渠道维护经验，希望从事区域销售工作。",
        )
        if applicant.applicant_name != CANDIDATE:
            raise RuntimeError("遇到非演示申请人，已停止")
        offer = _document(
            "Job Offer", {"job_applicant": applicant.name}, applicant_name=CANDIDATE,
            applicant_email=EMAIL, company=COMPANY, designation=ROLE, offer_date=frappe.utils.today(),
            status="Awaiting Response", terms="仅验证本地录用与人员预填，不构成实际录用或对外通知。",
        )
        if offer.docstatus == 0:
            offer.status = "Accepted"
            offer.submit()
        applicant.reload()
        if offer.docstatus != 1 or offer.status != "Accepted" or applicant.status != "Accepted":
            raise RuntimeError("录用单提交或申请人状态联动未通过")
        by_offer = _preview(from_offer(offer.name))
        by_applicant = _preview(from_applicant(applicant.name))
        count_after = frappe.db.count("Employee")
        queue_after = frappe.db.count("Email Queue")
        if count_after != count_before or not by_offer["unsaved"] or not by_applicant["unsaved"]:
            raise RuntimeError("预填阶段出现员工写入，已回滚")
        if queue_after != queue_before:
            raise RuntimeError("检测到邮件队列变化，已回滚")
        result = dict(opening=opening.name, published=bool(opening.publish), applicant=applicant.name,
                      applicant_status=applicant.status, offer=offer.name, offer_status=offer.status,
                      submitted=bool(offer.docstatus == 1), from_offer=by_offer, from_applicant=by_applicant,
                      employees_before=count_before, employees_after=count_after,
                      email_queue_delta=queue_after-queue_before)
    except Exception:
        frappe.db.rollback(save_point="hr065_local_hiring")
        raise
    finally:
        frappe.flags.mute_emails = saved_mute
    frappe.db.commit()
    return result
