"""Run project-only loopback services in the foreground."""
from pathlib import Path
import os, subprocess, sys, secrets, json, socket, time
P=Path(__file__).resolve().parents[2]/'work'/'frappe15'
DB=P/'local'/'mariadb-10.11.14-winx64'
REDIS=P/'local'/'Redis-8.12.2-Windows-x64-msys2'
SITE='hr.localhost'
def private():
    f=P/'local'/'private.json'
    if not f.exists():
        with f.open('x') as fp:
            json.dump({k:secrets.token_hex(16) for k in ('db','admin','redis','user')},fp)
    return json.loads(f.read_text())
def up(port):
    try:
        with socket.create_connection(('127.0.0.1',port),.4):return True
    except OSError:return False
def spawn(cmd,folder,name):
    with open(P/'tmp'/(name+'.log'),'ab') as f:
        return subprocess.Popen(cmd,cwd=folder,creationflags=subprocess.CREATE_NO_WINDOW,
                                 stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT)
def ready(port,proc):
    for i in range(480):
        if proc.poll() is not None:raise RuntimeError('Unable to start local service '+str(port))
        if up(port):return
        time.sleep(.25)
    raise TimeoutError(port)
def start():
    key=private()
    if not (DB/'data'/'mysql').is_dir():
        code=subprocess.call([str(DB/'bin'/'mariadb-install-db.exe'),'--datadir=data','--port=18306','--password='+key['db']],cwd=DB)
        if code:raise RuntimeError('db init failed')
    ps=[]
    if not up(18306):
        db=spawn([str(DB/'bin'/'mariadbd.exe'),'--no-defaults','--console','--datadir=data','--bind-address=127.0.0.1','--port=18306','--lower-case-table-names=2','--character-set-server=utf8mb4','--collation-server=utf8mb4_unicode_ci','--innodb-buffer-pool-size=80M','--max-allowed-packet=64M','--innodb-flush-log-at-trx-commit=2','--max-connections=40','--skip-name-resolve'],DB,'db')
        ps.append(db)
        ready(18306,db)
    if not up(18379):
        (REDIS/'local.conf').write_text('bind 127.0.0.1\nprotected-mode yes\nport 18379\nsave ""\nappendonly no\nrequirepass '+key['redis']+'\n')
        r=spawn([str(REDIS/'redis-server.exe'),'local.conf'],REDIS,'redis')
        ps.append(r)
        ready(18379,r)
    print('MariaDB and Redis ready',flush=True)
    return ps
if __name__=='__main__':
    os.environ.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',PYTHONIOENCODING='utf-8')
    ps=start()
    if '--web' in sys.argv and not up(18966):
        ps.append(spawn([str(P/'env'/'Scripts'/'python.exe'),str(Path(__file__).with_name('manage.py')),'serve'],P,'web'))
        ready(18966,ps[-1])
        print('http://127.0.0.1:18966/',flush=True)
    if '--workbench' in sys.argv:
        import webbrowser
        if not up(18965):
            ps.append(spawn([str(P/'env'/'Scripts'/'python.exe'),str(P.parents[1]/'code'/'server.py')],P.parents[1],'workbench'))
            ready(18965,ps[-1])
        webbrowser.open('http://127.0.0.1:18965/')
    elif '--open' in sys.argv:
        import webbrowser
        webbrowser.open('http://127.0.0.1:18966/app/appraisal')
        info=P/'local'/'演示账号.txt'
        if info.is_file():os.startfile(info)
    if ps:print('Local demo running. Use the stop launcher to shut down the dedicated services.')
    while ps and all(p.poll() is None for p in ps):time.sleep(2)
