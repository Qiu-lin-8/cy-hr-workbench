"""Run the fusion workbench against a separate copy of the local Frappe HR demo."""
from pathlib import Path
from contextlib import contextmanager
from concurrent.futures import ThreadPoolExecutor
import os, sys, json, secrets, shutil, subprocess, threading
import services

ROOT=Path(__file__).resolve().parents[2]
original_runtime=ROOT/'work/frappe15'
default_base=original_runtime if (original_runtime/'bench/sites'/services.SITE/'site_config.json').is_file() and (original_runtime/'local').is_dir() else ROOT.parent/'Project065_人力工作台/work/frappe15'
BASE=Path(os.environ.get('HR_FRAPPE_BASE',str(default_base))).resolve()
LOCAL=ROOT/'work/frappe-fusion' if BASE==original_runtime.resolve() else original_runtime
if LOCAL.resolve()==BASE:
    raise RuntimeError('隔离站点目录不得与原站点重合')
DB=BASE/'local'/services.DB.name
REDIS=BASE/'local'/services.REDIS.name
SITES=LOCAL/'bench/sites'
SITE=services.SITE
DB_PORT,CACHE_PORT=18316,18389
sys.path.insert(0,str(ROOT/'code'))
os.environ.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
sys.dont_write_bytecode=True

def prepare():
    original=BASE/'bench/sites'/SITE/'site_config.json'
    cfg=json.loads(original.read_text(encoding='utf-8'))
    if cfg['db_name']!='hrdemo065' or cfg['db_host']!='127.0.0.1' or int(cfg['db_port'])!=18306:
        raise RuntimeError('需要 065 本地专用演示站点')
    for p in ('tmp','logs','bench/logs','bench/sites/'+SITE+'/private/files',
              'bench/sites/'+SITE+'/public/files','bench/sites/'+SITE+'/logs','bench/sites/'+SITE+'/locks'):
        (LOCAL/p).mkdir(exist_ok=True,parents=True)
    copy=LOCAL/'data'
    if not copy.exists():
        if services.up(18306):
            raise RuntimeError('首次复制前请先关闭原 065 数据库')
        print('Creating isolated Frappe HR data directory',flush=True)
        staging=LOCAL/('data-'+secrets.token_hex(4))
        shutil.copytree(DB/'data',staging)
        if services.up(18306):
            raise RuntimeError('原站点已启动，请在原站点关闭后重试复制')
        staging.rename(copy)
    if not (copy/'hrdemo065').is_dir() or copy.resolve().parent!=LOCAL.resolve():
        raise RuntimeError('独立数据库目录异常')
    password=secrets.token_hex(20)
    redis='redis://:'+password+'@127.0.0.1:'+str(CACHE_PORT)+'/'
    common=dict(redis_cache=redis+'0',redis_queue=redis+'1',redis_socketio=redis+'2',default_site=SITE,
                db_host='127.0.0.1',db_port=DB_PORT,bench_id='hr068',disable_website_cache=1,pause_scheduler=1,
                mute_emails=1,disable_async=1,disable_update_notification=1,disable_telemetry=True)
    (SITES/'common_site_config.json').write_text(json.dumps(common))
    (SITES/'apps.txt').write_text('frappe\nerpnext\nhrms\ncy_hr\n')
    (SITES/SITE/'site_config.json').write_text(json.dumps(dict(db_name=cfg['db_name'],db_type='mariadb')))
    (LOCAL/'redis.conf').write_text('bind 127.0.0.1\nprotected-mode yes\nport 18389\nsave ""\nappendonly no\nrequirepass '+password+'\n')
    return cfg

@contextmanager
def runtime():
    if any(services.up(p) for p in [DB_PORT,CACHE_PORT,18976]):
        raise RuntimeError('融合站点端口已占用，未启动其他副本')
    cfg=prepare()
    ps=[]
    try:
        for command,name,port in [
            ([str(DB/'bin/mariadbd.exe'),'--no-defaults','--console','--datadir=data','--bind-address=127.0.0.1',
              '--port=18316','--lower-case-table-names=2','--character-set-server=utf8mb4','--collation-server=utf8mb4_unicode_ci',
              '--innodb-buffer-pool-size=80M','--max-allowed-packet=64M','--max-connections=40','--skip-name-resolve'],'db',DB_PORT),
            ([str(REDIS/'redis-server.exe'),'redis.conf'],'redis',CACHE_PORT)]:
            with (LOCAL/'tmp'/(name+'.log')).open('ab') as log:
                proc=subprocess.Popen(command,cwd=LOCAL,creationflags=subprocess.CREATE_NO_WINDOW,
                                      stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
            ps.append(proc)
            services.ready(port,proc)
        yield cfg
    finally:
        if ps and ps[0].poll() is None:
            import pymysql
            try:
                auth=json.loads((BASE/'local/private.json').read_text())
                with pymysql.connect(host='127.0.0.1',port=DB_PORT,user='root',password=auth['db'],connect_timeout=3) as db:
                    db.cursor().execute('SHUTDOWN')
                ps[0].wait(25)
            except (pymysql.MySQLError,subprocess.TimeoutExpired):
                print('MariaDB did not acknowledge shutdown',flush=True)
        for p in ps:
            if p.poll() is None:
                p.terminate()
                p.wait(10)

def main():
    import server, frappe_client
    verify='--check' in sys.argv
    if not verify and '--serve' not in sys.argv:
        raise SystemExit('Use --check for rollback testing or --serve for persistent demo mode.')
    with runtime() as cfg, ThreadPoolExecutor(max_workers=1) as pool:
        import win_compat
        sys.path[:0]=[str(BASE/'bench/apps'/a) for a in ('frappe','erpnext','hrms')]
        os.environ.update(TEMP=str(LOCAL/'tmp'),TMP=str(LOCAL/'tmp'))
        os.chdir(SITES)
        win_compat.install()
        import frappe
        from cy_hr import api,flow
        def connect():
            frappe.init(site=SITE)
            if int(frappe.conf.db_port)!=DB_PORT or frappe.conf.db_host!='127.0.0.1':
                raise RuntimeError('Not the local copy')
            frappe.conf.db_password=cfg['db_password']
            frappe.conf.encryption_key=cfg.get('encryption_key')
            frappe.connect()
            frappe.set_user('hr.demo@example.org')
            api.scope()
            assert frappe.db.sql("SELECT @@port")[0][0]==DB_PORT and frappe.conf.disable_async
        def transaction(method,payload):
            try:
                api.scope()
                if method=='flow':
                    value=flow.run(json.dumps(payload))
                elif method=='sync':
                    value=api.sync(payload)
                elif method in ('hiring','snapshot'):
                    value=getattr(api,method)()
                else:
                    raise ValueError('未知操作')
                result=json.loads(json.dumps(value,default=str))
                if not verify:frappe.db.commit()
                return result
            except Exception as exc:
                if not verify:frappe.db.rollback()
                if isinstance(exc,frappe.ValidationError):raise ValueError(str(exc)) from exc
                raise
        class Backend:
            configured=staticmethod(lambda:True)
            @staticmethod
            def call(method,payload=None):
                return pool.submit(transaction,method,payload).result()
            @staticmethod
            def sync(data,key):
                frappe_client.sync(data,key,Backend.call)
        class Integrated(server.App):
            backend=Backend
        pool.submit(connect).result()
        try:
            with server.WorkbenchServer(('127.0.0.1',18976),Integrated) as app:
                server.HOST='127.0.0.1:18976'
                url='http://'+server.HOST
                state=Backend.call('flow',dict(action='read',_view=dict(role='hr',subject='',month='2026-12')))
                # This demo site and the independent SQLite fixture have different target plans.
                import sales_sheet
                from decimal import Decimal
                person=next(p for p in state['people'] if p['number']=='0012')
                plan=next(r for r in state['reviews'] if r['employee']==person['employee'] and r['month']=='2026-12')
                target=Decimal(plan['salesTarget'])
                wb=sales_sheet.Workbook()
                wb.remove(wb.active)
                sales_sheet.make_sheet(wb,'销售月报',sales_sheet.COLUMNS,[
                    ('2026-12','郑州',plan['owner'],'0012','厨房电器',float(target),
                     float(target*Decimal('0.95')),None,float(Decimal(plan['payTarget'])*Decimal('0.975')))
                ],[14,15,16,17,16,21,17,23,18])
                Integrated.link_sample=sales_sheet.saved(wb)
                print('Frappe HR · isolated MariaDB ·',len(state['people']),'employees',url,flush=True)
                if verify:
                    import test_modules_browser as journey
                    from unittest.mock import patch
                    journey.frappe=frappe
                    before=pool.submit(journey.snapshot).result()
                    thread=threading.Thread(target=app.serve_forever,daemon=True)
                    thread.start()
                    try:
                        with patch.object(pool.submit(lambda:frappe.local.db).result(),'commit',side_effect=AssertionError('Unexpected commit')):
                            journey.verify(url)
                            import test_handoff
                            manager=test_handoff.client(url,'boss')
                            hr=test_handoff.client(url,'hr')
                            invalid=hr.post('/ledger-preview',sales_sheet.link_example())
                            assert not invalid['ready'] and any(row['reason'] for row in invalid['items'])
                            from urllib.request import build_opener,ProxyHandler
                            with build_opener(ProxyHandler({})).open(url+'/ledger-example.xlsx') as response:
                                pending=manager.post('/sales-send',response.read())['handoff']
                            ticket=hr.post('/ledger-inbox',dict(id=pending['id']))
                            assert ticket['ready'],ticket['items']
                            saved=hr.post('/ledger-commit',dict(ticket=ticket['ticket'],confirmed=True,reference='FRAPPE-TEST'))
                            assert saved['handoff']['stage']=='accepted'
                            assert saved['ledger']['progress'][0]['score']=='95.75'
                            assert manager.flow(action='read')['ledger']['reference']=='FRAPPE-TEST'
                            print('PASS Frappe HR handoff, scores and refreshed sales ledger',flush=True)
                    finally:
                        app.shutdown()
                        thread.join()
                        pool.submit(lambda:frappe.db.rollback()).result()
                        assert before==pool.submit(journey.snapshot).result()
                        print('PASS Frappe rollback verified',flush=True)
                else:
                    app.serve_forever()
        finally:
            pool.submit(frappe.destroy).result()

if __name__=='__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
