"""离线回归。同名、编号冲突、空值、跨企业隔离、仅限本地 GET。"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import json
import io
from urllib.parse import urlsplit, parse_qs
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(1,str(Path(__file__).resolve().parents[1]))
import ding_bridge as bridge
import ding_probe


class Identity(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(name='frappe-'+n, employee_number=n, employee_name=name)
                     for n, name in bridge.EXAMPLE]
        self.links = [dict(corp_id='local', userid='A', employee_number='0012')]
        self.members = [dict(userid='A', name='林悦')]

    def check(self):
        return bridge.reconcile(self.rows, 'local', self.members, self.links)

    def test_offline(self):
        with patch('socket.socket.connect',side_effect=AssertionError('联网')):
            result = bridge.verify(self.rows)
        self.assertTrue(result['passed'])
        self.assertEqual(result['baseline']['matched_namesake_groups'],1)
        raw = json.dumps(result,ensure_ascii=False)
        for field in ('林悦','0012','frappe-'):
            self.assertNotIn(field, raw)

    def test_number_zeros(self):
        self.rows[0]['employee_number'] = 12
        self.assertEqual(self.check()['reasons'], {'unknown_number': 1})
        self.links[0]['employee_number'] = 12
        self.assertEqual(self.check()['reasons'], {'invalid_number': 1})

    def test_duplicate(self):
        self.rows[1]['employee_number'] = '0012'
        self.assertEqual(self.check()['reasons'], {'duplicate_number': 1})

    def test_employee_key(self):
        self.rows[0]['name'] = None
        self.assertEqual(self.check()['reasons'],{'invalid_employee_key': 1})

    def test_phantom_user(self):
        self.members[0]['userid'] = ''
        self.assertEqual(self.check()['reasons'],{'missing_userid': 1})

    def test_one_user_multiple_links(self):
        self.links.append(dict(self.links[0],employee_number='0021'))
        self.assertEqual(self.check()['reasons'],{'multiple_bindings': 1})

    def test_duplicate_member(self):
        self.members.append(dict(self.members[0]))
        self.assertEqual(self.check()['reasons'],{'duplicate_userid': 2})

    def test_other_tenant(self):
        self.links[0]['corp_id']='tenant2'
        self.assertEqual(self.check()['reasons'],{'unbound_userid': 1})

    def test_read_only_loopback_request(self):
        with patch('ding_bridge.build_opener') as fake:
            fake.return_value.open.return_value=io.BytesIO(json.dumps({'data':self.rows}).encode())
            rows = bridge.local_employees(18966,'local-example:test-key')
            request=fake.return_value.open.call_args.args[0]
            url=urlsplit(request.full_url)
            self.assertEqual(url.netloc,'127.0.0.1:18966')
            self.assertEqual(request.get_method(),'GET')
            self.assertEqual(url.path,'/api/resource/Employee')
            self.assertEqual(json.loads(parse_qs(url.query)['filters'][0])[0][:2],
                             ['employee_number','in'])
            self.assertNotIn('test-key',request.full_url)
            self.assertEqual(rows,self.rows)

    def test_no_credentials(self):
        called=[]
        ok,_=ding_probe.probe({},lambda *args: called.append(args))
        self.assertFalse(ok)
        self.assertFalse(called)

    def test_mock_probe_then_reconcile(self):
        captured=[]
        def fake(url,payload):
            if url==ding_probe.TOKEN:
                return {'accessToken':'synthetic-token'}
            self.assertTrue(url.startswith(ding_probe.MEMBERS+'?'))
            self.assertEqual(payload['dept_id'],20)
            captured.extend(self.members)
            return {'errcode':0,'result':{'list':self.members,'has_more':False}}
        ok,_=ding_probe.probe({'DINGTALK_APP_KEY':'test-key','DINGTALK_APP_SECRET':'test-secret',
                               'DINGTALK_DEPT_ID':'20'},fake)
        self.assertTrue(ok)
        self.assertEqual(bridge.reconcile(self.rows,'local',captured,self.links)['matched'],1)


if __name__=='__main__':
    unittest.main(verbosity=2)
