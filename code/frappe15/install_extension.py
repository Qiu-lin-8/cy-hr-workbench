"""Install the project-owned app into the private test site, once."""
import json,os
from manage import connect,frappe,sites,SITE,P
from demo_user import EMAIL
from frappe.installer import install_app
from frappe.core.doctype.user.user import generate_keys
connect()
assert frappe.local.site==SITE and frappe.conf.db_name=='hrdemo065' and frappe.conf.mute_emails
assert 'hrms' in frappe.get_installed_apps()
apps=sites/'apps.txt'
if 'cy_hr' not in apps.read_text().splitlines():
    apps.write_text(apps.read_text().rstrip()+'\ncy_hr\n')
    frappe.destroy()
    connect()
if 'cy_hr' not in frappe.get_installed_apps():
    install_app('cy_hr')
assert 'HR Manager' in frappe.get_roles(EMAIL) and 'System Manager' not in frappe.get_roles(EMAIL)
f=P/'local'/'workbench.json'
if not f.is_file():
    if frappe.db.get_value('User',EMAIL,'api_key'):
        raise RuntimeError('An earlier integration key exists. No changes made.')
    cred=generate_keys(EMAIL)
    with f.open('x',encoding='utf8') as fp:
        json.dump(cred,fp)
frappe.db.commit()
frappe.clear_cache()
print(frappe.get_installed_apps())
frappe.destroy()
