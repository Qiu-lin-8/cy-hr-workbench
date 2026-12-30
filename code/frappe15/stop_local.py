"""Stop only the three Project065 services once the user has finished testing."""
import psutil,os,time
from pathlib import Path
from services import P,DB,REDIS,up,private
import pymysql,redis

def local_owner(port):
    listeners=[c for c in psutil.net_connections('tcp') if c.status=='LISTEN'
               and c.laddr.ip=='127.0.0.1' and c.laddr.port==port]
    if len(listeners)!=1:raise RuntimeError('Not a single loopback listener')
    return psutil.Process(listeners[0].pid)
def checked(port):
    p=local_owner(port)
    if port==18966:
        cmd=p.cmdline()
        if Path(p.cwd()).resolve()!=(P/'bench'/'sites').resolve() or cmd[-1]!='serve' or not any((P/v).resolve()==Path(__file__).with_name('manage.py').resolve()
          for v in cmd if v.endswith('manage.py')):
            raise RuntimeError('Web service does not belong to this project')
    elif port==18306:
        if not Path(p.exe()).is_relative_to(DB):raise RuntimeError('Unexpected database')
    elif port==18379:
        if not Path(p.exe()).is_relative_to(REDIS):raise RuntimeError('Unexpected Redis')
    else: raise ValueError(port)
    return p

if __name__=='__main__':
    import sys
    running={port:checked(port) for port in (18966,18379,18306) if up(port)}
    print('Project065 ports verified:',list(running))
    if '--check' in sys.argv:sys.exit(0)
    if 18966 in running:
        web=running[18966]
        web.terminate()
        web.wait(timeout=15)
    if 18379 in running:
        redis.Redis(host='127.0.0.1',port=18379,password=private()['redis']).shutdown(nosave=True)
    if 18306 in running:
        with pymysql.connect(host='127.0.0.1',port=18306,user='root',password=private()['db']) as db:
            with db.cursor() as c:
                c.execute('select @@datadir')
                if Path(c.fetchone()[0]).resolve()!=(DB/'data').resolve():raise RuntimeError('Unexpected data directory')
                c.execute('SHUTDOWN')
        running[18306].wait(timeout=30)
    print('Demo stopped.')
