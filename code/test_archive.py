"""Standalone worksheet snapshots, running strictly against a throwaway SQLite site."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib import request, error
from core import example, BytesIO, load_workbook

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def service(directory):
    proc = subprocess.Popen([sys.executable,'-B','-X','utf8',str(ROOT/'code/standalone.py'),
                             '--port','0','--data-dir',directory,'--no-open'],
                            stdout=subprocess.PIPE,encoding='utf8',cwd=ROOT)
    try:
        for line in proc.stdout:
            if line.startswith('http://127.0.0.1:'):
                yield line.strip().split('/#')[0]
                break
        else:
            raise RuntimeError('The isolated SQLite service failed to launch')
    finally:
        proc.terminate()
        proc.wait(10)
        proc.stdout.close()


class ArchiveTests(unittest.TestCase):
    def client(self,base,role='hr',subject=''):
        opener=request.build_opener(request.ProxyHandler({}))
        headers={'X-HR-Demo':'1'}

        def send(path,data=None,batch='',expected=200):
            body=data if isinstance(data,bytes) else json.dumps(data).encode()
            req=request.Request(base+path,body,dict(headers,**{'X-Batch':batch}))
            try:
                with opener.open(req,timeout=25) as resp:
                    self.assertEqual(resp.status,expected,path)
                    return resp.read() if path=='/export' else json.load(resp)
            except error.HTTPError as e:
                self.assertEqual(e.code,expected,(path,e.read().decode(errors='replace')[:150]))
        view=send('/view',dict(role=role,subject=subject,month='2026-11'))
        headers['X-View']=view['token']
        return send

    def test_restart_correction_limits_and_scopes(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'work') as directory:
            with service(directory) as url:
                hr=self.client(url)
                self.assertEqual(hr('/work-list'),[])
                hr('/work-save',expected=400)
                hr('/work-open','absent',expected=400)
                draft=hr('/import',example())
                first=draft['batch']
                hr('/review',3,first,400)
                before=hr('/review',0,first)
                initial=hr('/work-save',batch=first)
                self.assertEqual((initial['count'],initial['done'],initial['weight']),(7,1,70))
                self.assertEqual(hr('/work-save',batch=first),initial)
                self.assertEqual(hr('/work-list'),[initial])
                print('PASS archive rejects missing batches, blocks review errors and deduplicates',flush=True)

                # Import a corrected source in the same session. Its review state starts fresh.
                fixed=hr('/import',example(True),first)
                second=fixed['batch']
                self.assertNotEqual(second,first)
                self.assertFalse(any(row['reviewed'] or row['issues'] for row in fixed['rows']))
                hr('/work-save',batch=first,expected=400)
                reviewed=hr('/review',3,second)
                revised=hr('/work-save',batch=second)
                self.assertNotEqual(initial['id'],revised['id'])
                self.assertEqual((revised['count'],revised['done']),(6,1))
                self.assertEqual(hr('/work-list'),[revised,initial])
                for role,subject in [('boss',''),('manager','周岑'),('employee','0126')]:
                    other=self.client(url,role,subject)
                    for path in ['/work-list','/work-open','/work-save']:
                        other(path,revised['id'],second,403)
                print('PASS corrected workbook, invalidated session and non-HR access checks',flush=True)
            with service(directory) as url:
                hr=self.client(url)
                hr('/resume',batch=second,expected=400)
                self.assertEqual(hr('/work-list'),[revised,initial])
                for label,version in [(initial,before),(revised,reviewed)]:
                    report=hr('/work-open',label['id'])
                    restored=report.pop('batch')
                    self.assertNotEqual(restored,version['batch'])
                    self.assertEqual(report,{k:v for k,v in version.items() if k!='batch'})
                self.assertEqual(hr('/work-save',batch=restored),revised)
                workbook=load_workbook(BytesIO(hr('/export',batch=restored)),read_only=True)
                try:
                    self.assertEqual(workbook.active['F5'].value,'已复核')
                    self.assertEqual(workbook.active['F2'].value,'待复核')
                finally:
                    workbook.close()
                weighted=hr('/weight',71,restored)
                self.assertEqual(weighted['rows'][0]['score'],'91.81')
                self.assertFalse(any(row['reviewed'] for row in weighted['rows']))
                self.assertEqual(hr('/work-open',revised['id'])['rows'],reviewed['rows'])
                print('PASS restart, export, original source reweight, no overwriting prior review',flush=True)
                label_ids=[]
                for weight in range(71,82):
                    if weight!=71:
                        weighted=hr('/weight',weight,weighted['batch'])
                    label_ids.append(hr('/work-save',batch=weighted['batch'])['id'])
                self.assertEqual([r['id'] for r in hr('/work-list')],label_ids[::-1][:10])
                hr('/work-open',label_ids[0],expected=400)
                self.assertEqual(hr('/work-open',label_ids[-1])['weight'],81)
                print('PASS last ten snapshots and stale ID rejection',flush=True)


if __name__=='__main__':
    unittest.main()
