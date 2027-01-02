"""Run the requested browser journeys against one disposable demo database."""
import os,sys,subprocess,tempfile
from pathlib import Path
from urllib.parse import urlsplit
root=Path(__file__).resolve().parent.parent
os.chdir(root)
for part in ['sales','interview','resume']:
    (root/'work'/part).mkdir(exist_ok=True,parents=True)
with tempfile.TemporaryDirectory(dir=root/'work') as base:
    process=subprocess.Popen([sys.executable,'-B','code/standalone.py','--data-dir',base,'--port','0','--no-open'],stdout=subprocess.PIPE,encoding='utf-8',env=dict(os.environ, PYTHONUTF8='1'))
    try:
        for line in process.stdout:
            if line.startswith('http://127.0.0.1:'):
                port=str(urlsplit(line.strip()).port)
                break
        else:
            raise SystemExit('Preview failed to start')
        for test in sys.argv[1:] or ['dual','resume_batch','interview','sales_insights']:
            subprocess.run(['node',f'code/test_{test}.cjs'],check=True,env=dict(os.environ,HR_TEST_PORT=port),timeout=300)
    finally:
        process.terminate()
        process.wait(10)
