"""Run the six-module desktop demonstration with its own SQLite file."""
import argparse
import json
import os
from pathlib import Path
import sys
import webbrowser
from urllib import request

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE/'frappe15'))
import server
from local_store import LocalStore


def data_dir():
    if sys.platform=='darwin':
        return Path.home()/'Library'/'Application Support'/'CY-HR-Fusion068'
    return HERE.parent/'work'/'fusion'


def running(url):
    try:
        client=request.build_opener(request.ProxyHandler({}))
        with client.open(url+'/health',timeout=2) as reply:
            return json.load(reply)==dict(app='hr065',mode='standalone')
    except (OSError, ValueError):
        return False


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--data-dir',type=Path,default=data_dir())
    parser.add_argument('--port',type=int,default=18974)
    parser.add_argument('--no-open',action='store_true')
    parser.add_argument('--accounts',action='store_true',help='使用独立账号库')
    parser.add_argument('--set-user',metavar='NAME')
    parser.add_argument('--role',choices=('hr','boss','manager','employee'))
    parser.add_argument('--subject',default='')
    args=parser.parse_args()
    os.umask(0o077)
    import accounts
    db=LocalStore(args.data_dir/('private.sqlite3' if args.accounts or args.set_user else 'workbench.sqlite3'))
    if args.set_user:
        from getpass import getpass
        if not args.role:parser.error('--set-user requires --role')
        first=getpass('设置本机账号口令（至少 12 位）: ')
        if first!=getpass('再次输入: '):raise SystemExit('输入不一致，未保存')
        db.initialize()
        accounts.configure(db,args.set_user,first,args.role,args.subject.strip())
        print('已保存账号配置。该用户原登录令牌已失效。')
        return
    if args.accounts and args.port==18974:args.port=18975
    class Standalone(server.App):
        backend=db
        standalone=True
    if args.accounts:
        Standalone.auth=accounts.Accounts(db)
    try:
        service=server.WorkbenchServer(('127.0.0.1',args.port),Standalone)
    except OSError:
        url='http://127.0.0.1:'+str(args.port)
        if not args.accounts and not args.no_open and running(url):
            webbrowser.open(url+'/#desk')
            return
        raise SystemExit('本机端口已占用，请先关闭正在运行的服务，或使用 --port 指定其他端口。')
    with service:
        server.HOST='127.0.0.1:'+str(service.server_port)
        db.initialize()
        if args.accounts:
            with db.unit(write=False):
                if not db.entries('login'):raise SystemExit('请用 --set-user 配置本机账号后再启动账号模式。')
        url='http://'+server.HOST+'/#desk'
        print('独立演示 · SQLite · 未连接 Frappe HR 或客户系统',flush=True)
        print('数据保存在',db.path,flush=True)
        print(url,flush=True)
        print('请保留此窗口。按 Control + C 关闭服务。',flush=True)
        if not args.no_open:
            webbrowser.open(url)
        try:
            service.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    main()
