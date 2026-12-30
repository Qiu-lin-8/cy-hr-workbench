"""在独立站点内以事务回滚测试重叠周期与更正重算。"""
import frappe
from scenarios import CYCLE, TEMPLATE, KRAS
def run():
    emp=frappe.db.get_value('Employee',{'employee_number':'0012'},'name')
    a=frappe.get_doc('Appraisal',{'employee':emp,'appraisal_cycle':CYCLE})
    s=dict(monthly_record=a.name,begin=str(a.start_date),end=str(a.end_date),score=a.final_score)
    for period,begin in [('half','2026-07-01'),('year','2026-01-01')]:
        frappe.db.savepoint('probe')
        step='new_cycle'
        try:
            cycle=frappe.get_doc(dict(doctype='Appraisal Cycle',cycle_name='临时验证 '+period,company=a.company,
                start_date=begin,end_date='2026-12-31',status='In Progress',
                kra_evaluation_method='Automated Based on Goal Progress',
                calculate_final_score_based_on_formula=1,final_score_formula='goal_score_percentage',
                appraisees=[dict(employee=emp,employee_name=a.employee_name,designation=a.designation,appraisal_template=TEMPLATE)])).insert()
            step='new_appraisal'
            draft=frappe.get_doc(dict(doctype='Appraisal',appraisal_cycle=cycle.name,employee=emp,company=a.company,appraisal_template=TEMPLATE))
            draft.set_kras_and_rating_criteria()
            draft.insert()
            s[period]=dict(allowed=True,start=str(draft.start_date),end=str(draft.end_date),docstatus=draft.docstatus)
        except frappe.ValidationError as e:
            s[period]=dict(allowed=False,step=step,kind=type(e).__name__,reason=str(e)[:300])
        except frappe.DuplicateEntryError as e:
            s[period]=dict(allowed=False,step=step,kind=type(e).__name__,reason=str(e)[:300])
        finally:
            frappe.db.rollback(save_point='probe')
            frappe.clear_messages()
    frappe.db.savepoint('progress')
    try:
        goal=frappe.get_doc('Goal',dict(appraisal_cycle=CYCLE,employee=emp,kra=KRAS[0]))
        s['original_progress']=goal.progress
        goal.progress=80
        goal.save()
        s['changed_score']=frappe.db.get_value('Appraisal',a.name,'final_score')
    finally:
        frappe.db.rollback(save_point='progress')
    s['after_rollback']=frappe.db.get_value('Appraisal',a.name,'final_score')
    frappe.db.savepoint('over_target')
    try:
        over=frappe.get_doc('Goal',goal.name)
        over.progress=110
        over.save()
        s['over_100']='allowed'
    except frappe.ValidationError as e:
        s['over_100']='blocked'
        s['over_100_reason']=str(e)[:200]
    finally:
        frappe.db.rollback(save_point='over_target')
        frappe.clear_messages()
    s['saved_progress']=frappe.db.get_value('Goal',goal.name,'progress')
    s['appraisal_count']=frappe.db.count('Appraisal')
    return s
