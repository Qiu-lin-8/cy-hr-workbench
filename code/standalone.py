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
        return Path.home()/'Library'/'Application Support'/'CY-HR-Workbench'
    return HERE.parent/'work'/'independent'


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
    parser.add_argument('--port',type=int,default=18965)
    parser.add_argument('--no-open',action='store_true')
    args=parser.parse_args()
    os.umask(0o077)
    db=LocalStore(args.data_dir/'workbench.sqlite3')
    class Standalone(server.App):
        backend=db
        standalone=True
    try:
        service=server.WorkbenchServer(('127.0.0.1',args.port),Standalone)
    except OSError:
        url='http://127.0.0.1:'+str(args.port)
        if not args.no_open and running(url):
            webbrowser.open(url+'/#desk')
            return
        raise SystemExit('本机端口已占用，请先关闭正在运行的服务，或使用 --port 指定其他端口。')
    with service:
        server.HOST='127.0.0.1:'+str(service.server_port)
        db.initialize()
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
