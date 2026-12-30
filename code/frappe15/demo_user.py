"""Create the dedicated local tester account. Do not log credentials."""
import frappe
from services import SITE,P,private
from frappe.utils.password import update_password
EMAIL='hr.demo@example.org'
def run():
    if frappe.local.site!=SITE or frappe.conf.db_name!='hrdemo065' or not frappe.conf.mute_emails:
        raise RuntimeError('Not the offline demo site')
    if not frappe.db.exists('User',EMAIL):
        account=frappe.new_doc('User')
        account.update(dict(first_name='演示人事',email=EMAIL,user_type='System User',
                            enabled=1,language='zh',send_welcome_email=0,time_zone='Asia/Shanghai'))
        account.append_roles('HR Manager','HR User')
        account.insert()
    account=frappe.get_doc('User',EMAIL)
    if 'HR Manager' not in frappe.get_roles(EMAIL):
        account.add_roles('HR Manager','HR User')
    pwd=private()['user']
    update_password(EMAIL,pwd)
    frappe.db.commit()
    dest=P/'local'/'演示账号.txt'
    dest.write_text('仅限本机虚构测试站点使用，请勿外发或复用密码。\n\n地址    http://127.0.0.1:18966/app/appraisal\n账号    '+EMAIL+'\n密码    '+pwd+'\n',encoding='utf-8-sig')
    frappe.set_user(EMAIL)
    try:
        return {dt:frappe.has_permission(dt,'read') for dt in ('Employee','Appraisal Cycle','Appraisal','Goal','Job Applicant')}
    finally:
        frappe.set_user('Administrator')
