"""Run a complete HR journey in both layouts, with a new SQLite store for each browser."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from test_standalone import client
from contextlib import contextmanager
import subprocess
import os
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'code/frappe15'))
import test_modules_browser as journey

@contextmanager
def start(base,*args):
    p=subprocess.Popen([sys.executable,'-B','-X','utf8',str(root/'code/standalone.py'),'--port','0','--data-dir',base,'--no-open',*args],stdout=subprocess.PIPE,encoding='utf-8')
    try:
        for line in p.stdout:
            if line.startswith('http://127.0.0.1:'):
                yield line.strip().split('/#')[0]
                break
        else:
            raise RuntimeError('Test service did not start')
    finally:
        p.terminate()
        p.wait(10)
        p.stdout.close()

if __name__=='__main__':
    for layout in sys.argv[1:] or ['classic','fusion']:
        print('Testing',layout,flush=True)
        with TemporaryDirectory(dir=root/'work') as base:
            with start(base) as url:
                journey.verify(url,webkit=os.environ.get('HR_WEBKIT')=='1',layout=layout)
            with start(base) as url:
                state=client(url)('/flow',dict(action='read'))
                assert len(state['people'])==13
                assert any(p['requestRef']==journey.REF and p['gap']==0 for p in state['staffing']['plans'])
                print('PASS restart and receipt',flush=True)
