"""Exercise an extracted offline zip using only the host Python standard library."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib import request, error
from zipfile import ZipFile

from package_mac import CODE, OUTPUT, RUNTIMES


@contextmanager
def service(root):
    entry = root/'HR-Workbench/app/code/standalone.py'
    proc = subprocess.Popen([sys.executable, '-I', '-S', '-B', '-X', 'utf8', str(entry),
                             '--port', '0', '--no-open', '--data-dir', str(root/'本机 测试库')],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            cwd=root, encoding='utf8')
    try:
        for line in proc.stdout:
            if line.startswith('http://127.0.0.1:'):
                yield line.strip().split('/#')[0]
                return
            print(line.strip(), flush=True)
        raise RuntimeError('Offline launch failed')
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=10)
        proc.stdout.close()


def client(url):
    opener = request.build_opener(request.ProxyHandler({}))
    headers = {'X-HR-Demo': '1'}

    def call(path, body=None, status=200):
        data = None if body is None else json.dumps(body).encode()
        try:
            with opener.open(request.Request(url+path, data=data, headers=headers), timeout=15) as r:
                assert r.status == status, path
                return json.load(r)
        except error.HTTPError as exc:
            if status != exc.code:
                raise AssertionError((path, exc.code, exc.read())) from exc
    assert call('/health') == dict(app='hr065', mode='standalone')
    call('/flow', {'action': 'read'}, 403)
    headers['X-View'] = call('/view', dict(role='hr', month='2026-12'))['token']
    headers['X-Batch'] = call('/fixed', {})['batch']
    return call


def check(root, webkit):
    with ZipFile(OUTPUT) as z:
        assert not z.testzip()
        launcher = 'HR-Workbench/启动 HR工作台.command'
        assert z.getinfo(launcher).external_attr >> 16 == 0o100755 and b'\r' not in z.read(launcher)
        assert all(n.endswith(('.py','.css','.js','.html','.command','.txt','.tar.gz','.png','.svg','.pdf')) or
                   '/.deps/' in n for n in z.namelist())
        z.extractall(root)
    training = dict(action='training', employee='HR-EMP-0012', day='2026-12-04',
                    course='独立演示重启测试', note='已记录')
    with service(root) as url:
        opener=request.build_opener(request.ProxyHandler({}))
        for path in ('/?layout=classic','/?layout=fusion','/sky.svg','/fusion.js','/fusion_stats.js','/fusion_agenda.js','/fusion_search.js','/sales-template.xlsx'):
            with opener.open(url+path,timeout=10) as response:
                assert response.status==200 and response.read(),path
        from test_resume_preview import _pdf
        payload=json.dumps(dict(role='hr',month='2026-12')).encode()
        headers={'X-HR-Demo':'1'}
        with opener.open(request.Request(url+'/view',data=payload,headers=headers),timeout=10) as response:
            headers['X-View']=json.load(response)['token']
        with opener.open(request.Request(url+'/resume-preview',data=_pdf(),headers=headers),timeout=15) as response:
            assert json.load(response)['email']=='test.resume@example.org'
        print('PASS extracted layout links, scripts, skyline, sales template and isolated PDF import',flush=True)
        call = client(url)
        initial=call('/flow', {'action':'read'})
        assert len(initial['people']) == 12
        demo=next(c for c in initial['candidates'] if c['id']=='sales.ready@example.org')
        assert demo['resumeFile']['kind']=='pdf'
        import base64
        original=call('/resume-original', {'id':demo['id']})
        assert base64.b64decode(original['content'])==(root/'HR-Workbench/app/assets/demo-resume-fangqing.pdf').read_bytes()
        assert '方晴' in original['text']
        call('/sync', 0, 400)
        call('/review', 0)
        assert call('/sync', 0)['rows'][0]['receipt']['employee'] == training['employee']
        call('/flow', training)
        call('/flow', training)
        call('/flow', dict(training, note='冲突'), 400)
        print('PASS fresh zip, isolated imports, monthly worksheet, duplicate and conflict', flush=True)
        if webkit:
            sys.path.insert(0, str(CODE/'frappe15'))
            import test_modules_browser
            test_modules_browser.verify(url, webkit=True)
    with service(root) as url:
        state = client(url)('/flow', {'action':'read'})
        assert len(state['people']) == (13 if webkit else 12)
        employee = next(p for p in state['people'] if p['employee'] == training['employee'])
        events = [t for t in employee['training'] if t['course'] == training['course']]
        assert len(events) == 1 and events[0]['note'] == training['note']
        if webkit:
            plan = next(p for p in state['staffing']['plans'] if p['requestRef'] == test_modules_browser.REF)
            assert plan['actual'] == 1 and plan['gap'] == 0
        print('PASS persisted after process restart, no duplicate seed or write', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--webkit', action='store_true', help='Also exercise the six-module Playwright journey')
    args = parser.parse_args()
    RUNTIMES.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIMES, prefix='解压 测试 ') as folder:
        check(Path(folder), args.webkit)
