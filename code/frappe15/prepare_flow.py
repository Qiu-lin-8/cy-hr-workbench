"""One-time schema for the Cy HR extension, isolated demo database only."""
from manage import connect,frappe
connect()
if frappe.local.site!='hr.localhost' or frappe.conf.db_name!='hrdemo065' or not frappe.conf.mute_emails:
    raise RuntimeError('Requires the project test site')
frappe.db.sql_ddl("""CREATE TABLE IF NOT EXISTS cy_hr_flow (
  category VARCHAR(20) NOT NULL,
  ref VARCHAR(160) NOT NULL,
  payload LONGTEXT NOT NULL,
  PRIMARY KEY(category, ref)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci""")
frappe.db.sql("INSERT IGNORE INTO cy_hr_flow VALUES ('control','transaction','{}')")
frappe.db.commit()
frappe.set_user('hr.demo@example.org')
for dt in ['Job Applicant','Job Offer','Employee','Appraisal Cycle','Goal','Appraisal']:
    print(dt,[p for p in ['read','create','write','submit'] if frappe.has_permission(dt,p)])
print('Opening',frappe.get_list('Job Opening',fields=['name','status','publish']))
print('Gender',frappe.get_all('Gender',pluck='name'))
frappe.destroy()
