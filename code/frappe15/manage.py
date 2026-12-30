"""Management entry point for the local Frappe HR trial."""
import os, sys, json, inspect, time
from pathlib import Path
from services import P,DB,private,SITE
B=P/'bench'
sites=B/'sites'
APPS=['frappe','erpnext','hrms']
os.environ.update(TEMP=str(P/'tmp'),TMP=str(P/'tmp'),PATH=str(DB/'bin')+os.pathsep+os.environ['PATH'])
sys.path[:0]=[str(B/'apps'/a) for a in APPS]
os.chdir(sites)
import win_compat
win_compat.install()
import frappe
def conf():
    (sites/'assets'/'local_desk.js').write_bytes(Path(__file__).with_name('local_desk.js').read_bytes())
    apps_file=sites/'apps.txt'
    apps=[a for a in APPS if (B/'apps'/a/a/'modules.txt').exists()]
    if apps_file.exists() and 'cy_hr' in apps_file.read_text().splitlines():
        apps.append('cy_hr')
    apps_file.write_text('\n'.join(apps)+'\n')
    r='redis://:'+private()['redis']+'@127.0.0.1:18379/'
    cfg={'redis_cache':r+'0','redis_queue':r+'1','redis_socketio':r+'2','db_host':'127.0.0.1','db_port':18306,
         'bench_id':'hr065','default_site':SITE,'developer_mode':0,'disable_website_cache':1,'pause_scheduler':1,
         'mute_emails':1,'disable_async':1,'disable_update_notification':1,'host_name':'http://127.0.0.1:18966','allow_tests':False,'disable_telemetry':True}
    cfg['app_include_js']=['/assets/local_desk.js']
    (sites/'common_site_config.json').write_text(json.dumps(cfg))
def connect():
    frappe.init(site=SITE)
    frappe.connect()
    frappe.set_user('Administrator')
def create():
    conf()
    from frappe.installer import _new_site
    if (sites/SITE).exists():raise RuntimeError('Site exists. Use resume.')
    frappe.init(site=SITE,new_site=True)
    _new_site(db_name='hrdemo065',site=SITE,db_root_username='root',db_root_password=private()['db'],
              admin_password=private()['admin'],db_type='mariadb',db_host='127.0.0.1',db_port=18306,
              mariadb_user_host_login_scope='127.0.0.1',install_apps=['erpnext'],verbose=True)
def resume():
    conf()
    from frappe.installer import install_app
    connect()
    frappe.conf.admin_password=private()['admin']
    for app in APPS:
        if app not in frappe.get_installed_apps():
            install_app(app,verbose=True,set_as_patched=True)
    frappe.db.commit()
    print(frappe.get_installed_apps())
def serve():
    from waitress import serve
    import frappe.app as app
    from werkzeug.middleware.shared_data import SharedDataMiddleware
    assets={'/assets/'+a:str(B/'apps'/a/a/'public') for a in APPS}
    assets['/assets']=str(sites/'assets')
    app._site=SITE
    web=SharedDataMiddleware(app.application,assets,cache=False)
    def local(environ,respond):
        if environ.get('HTTP_HOST')!='127.0.0.1:18966' or environ.get('HTTP_ORIGIN','http://127.0.0.1:18966')!='http://127.0.0.1:18966':
            respond('403 Forbidden',[('Content-Type','text/plain')])
            return [b'Local demo only']
        environ['HTTP_X_FRAPPE_SITE_NAME']=SITE
        return web(environ,respond)
    serve(local,host='127.0.0.1',port=18966,threads=4)
if __name__=='__main__':
    op=sys.argv[1]
    if op=='create':create()
    elif op=='resume':resume()
    elif op=='serve':serve()
    elif op=='check':
        conf()
        import redis,pymysql
        print('Redis',redis.Redis(host='127.0.0.1',port=18379,password=private()['redis']).ping())
        with pymysql.connect(host='127.0.0.1',port=18306,user='root',password=private()['db']) as db:
            cur=db.cursor();cur.execute('select @@version,@@lower_case_table_names');print('db',cur.fetchone())
        frappe.init(site=SITE,new_site=True)
        from frappe.installer import _new_site
        print(frappe.__version__)
    elif op=='do':
        connect()
        exec(sys.stdin.read())
    elif op=='scenario':
        connect()
        import scenarios
        result=scenarios.run()
        frappe.db.commit()
        (P/'tmp'/'scenarios.json').write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
        print('Saved results')
