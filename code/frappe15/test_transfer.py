"""Two real months for the synthetic 0012 only. Preserve prior scores and stop if data was edited."""
import unittest
import requests

BASE = 'http://127.0.0.1:18965'

class Transfer(unittest.TestCase):
    def setUp(self):
        self.http = requests.Session()
        self.addCleanup(self.http.close)
        self.http.trust_env = False
        self.http.headers.update({'X-HR-Demo':'1','Origin':BASE})
        self.http.headers['X-View']=self.http.post(BASE+'/view',json=dict(role='hr',month='2026-12'),timeout=8).json()['token']
        self.assertEqual(self.http.get(BASE+'/health',timeout=6).json()['app'],'hr065')

    def api(self,action,denied=False,**data):
        response = self.http.post(BASE+'/flow',json=dict(action=action,**data),timeout=60,allow_redirects=False)
        if denied:
            self.assertEqual(response.status_code,400)
            return
        self.assertEqual(response.status_code,200,response.json().get('message'))
        return response.json()

    def test_shift(self):
        state = self.api('read')
        staff = next(p for p in state['people'] if p['number']=='0012')
        self.assertEqual((staff['name'],staff['code'],staff['owner']),('林悦','S-103','周岑'))
        employee = staff['employee']
        month = dict(employee=employee,month='2026-12')
        match = lambda records: next((r for r in records if r['employee']==employee and r['month']=='2026-12'),None)
        assigned = match(staff['assignments'])
        previous = match(state['reviews'])
        if not assigned:
            self.assertIsNone(previous)
            assigned = self.api('assign',**month,previous='周岑',owner='杨澄',reason='演示 12 月销售组调整，保留 11 月原考核人。')['result']
        self.assertEqual((assigned['owner'],assigned['effective']),('杨澄','2026-12-01'))
        self.api('assign',True,**month,previous='周岑',owner='韩一',reason='过期请求')
        if previous is None:
            target = dict(salesTarget='300000',payTarget='250000')
            self.api('plan',True,**month,owner='周岑',**target)
            previous=self.api('plan',**month,owner='杨澄',**target)['result']
        self.assertEqual((previous['owner'],previous['salesTarget'],previous['payTarget']),('杨澄','300000','250000'))
        self.api('assign',True,**month,previous='杨澄',owner='周岑',reason='已有计划后应该锁定')
        if previous['stage']=='planned':
            previous = self.api('score',**month,version=previous['version'],salesActual='270000',payActual='250000',
                                source='虚构 12 月经营汇总 · S-103')['result']
        self.assertEqual(previous['score'],'93.00')
        final = self.api('read')
        now = next(p for p in final['people'] if p['employee']==employee)
        self.assertEqual(now['legacyScores'],staff['legacyScores'])
        self.assertEqual(now['owner'],'周岑')
        self.assertEqual(match(now['assignments']),assigned)
        self.assertEqual(match(final['reviews'])['score'],'93.00')
        print('PASS 原始月考不变，12 月考核人及 93.00 分独立留存，拒绝使用上期考核人及覆盖已定关系')

if __name__=='__main__':
    unittest.main(verbosity=2)
