"""Project API on Frappe 15. All access uses the authenticated HR role."""
import frappe

def scope():
    if (frappe.local.site!='hr.localhost' or frappe.conf.db_name!='hrdemo065'
        or frappe.session.user!='hr.demo@example.org' or 'HR Manager' not in frappe.get_roles()
        or not frappe.conf.mute_emails):
        frappe.throw('仅限专用的本机人事演示账户',frappe.PermissionError)

@frappe.whitelist(methods=['GET'])
def snapshot():
    scope()
    from scenarios import CYCLE
    people=frappe.get_list('Employee',filters={'company':'中原演示商贸','status':'Active'},
        fields=['name','employee_name','employee_number','designation','department','date_of_joining'],limit_page_length=0)
    scores=frappe.get_list('Appraisal',filters={'appraisal_cycle':CYCLE,'docstatus':['!=',2]},
        fields=['name','employee','final_score','docstatus'],limit_page_length=50)
    goals=frappe.get_list('Goal',filters={'appraisal_cycle':CYCLE},
        fields=['name','employee','kra','progress'],limit_page_length=100)
    for person in people:
        person['scores']=[a for a in scores if a.employee==person.name]
        person['goals']=[g for g in goals if g.employee==person.name]
    people.sort(key=lambda p:p.employee_number or '')
    return dict(cycle=CYCLE,people=people)

@frappe.whitelist(methods=['GET'])
def hiring():
    scope()
    people=frappe.get_list('Job Applicant',filters={'name':'candidate.hr065@example.com'},
        fields=['name','applicant_name','status','job_title','designation'],limit_page_length=1)
    for person in people:
        person['offers']=frappe.get_list('Job Offer',filters={'job_applicant':person.name},
                fields=['name','status','docstatus'],limit_page_length=5)
        person['hired']=bool(frappe.get_list('Employee',filters={'job_applicant':person.name},limit_page_length=1))
    return dict(candidates=people)

@frappe.whitelist(methods=['POST'])
def sync(payload):
    scope()
    from workbench_actions import sync_row
    from .records import transaction
    data=frappe.parse_json(payload)
    if not isinstance(data,dict) or data.get('row',{}).get('reviewed') is not True:
        frappe.throw('尚未复核，不能写入')
    try:
        transaction()
        result=sync_row(data)
        from .records import record_sheet
        record_sheet(data,result)
    except ValueError as e:
        frappe.throw(str(e))
    return result
