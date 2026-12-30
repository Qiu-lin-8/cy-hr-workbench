"""Execute repeatable tests on the isolated, synthetic demonstration site."""
import importlib,json,sys,traceback
import manage
from manage import frappe,P
def main(steps):
    manage.connect()
    if frappe.conf.db_name!='hrdemo065' or frappe.local.site!='hr.localhost':
        raise RuntimeError('Only the Project065 local test DB is supported')
    frappe.flags.mute_emails=True
    if set(manage.APPS)-set(frappe.get_installed_apps()):
        raise RuntimeError('Incomplete installation')
    for module in steps:
        if module not in ('company','scenarios','demo_user','check_cycle','recruitment'):
            raise ValueError(module)
        print('Running',module,flush=True)
        try:
            result=importlib.import_module(module).run()
            (P/'tmp'/(module+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf8')
            print('Passed',module,flush=True)
        except Exception:
            traceback.print_exc()
            frappe.db.rollback()
            frappe.clear_messages()
            if module=='company':raise
        finally:
            frappe.set_user('Administrator')
    frappe.destroy()
if __name__=='__main__':
    main(sys.argv[1:] or ['company','scenarios','demo_user','check_cycle','recruitment'])
