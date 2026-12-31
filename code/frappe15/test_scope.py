"""角色与月份隔离验收。只读本机演示站点，拒绝测试使用缺少版本的无效写请求。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_scope.py
只跑离线样例时在命令末尾添加 SampleScope。
"""
from copy import deepcopy
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

import requests

BASE = 'http://127.0.0.1:18965'
NOV, DEC = '2026-11', '2026-12'
MONTHS = (NOV, DEC, '2027-01', '2027-02')
VERSION_FIELDS = set('month score version rule effective at salesTarget salesActual payTarget payActual rates'.split())
PERSONAL = set('employee number name joined role department positions training results'.split())


def roster(people, month, manager):
    return {p['employee'] for p in people if month >= p['joined'][:7] and
            (not p.get('exitMonth') or month < p['exitMonth']) and
            max((a for a in p['assignments'] if a['month'] <= month), key=lambda a:a['month'], default=p)['owner'] == manager}


class SampleScope(unittest.TestCase):
    """即使本站没有移交或发布记录，仍用固定样例验收真实投影逻辑。"""
    def setUp(self):
        with patch.dict(sys.modules, frappe=SimpleNamespace(),
                        workbench_actions=SimpleNamespace(COMPANY='', TEMPLATE='', STAFF={}, WEIGHTS={})):
            from cy_hr import access
        self.scope = access
        first = dict(employee='EMP-A', number='0012', name='林悦', joined='2026-10-02', owner='周岑',
                     assignments=[dict(month=DEC, owner='杨澄', history=[dict(reason='内部调动')])],
                     candidate='C-A', positions=[], training=[], periods=[], legacy=True, sheetHistory=[],
                     legacyReview=dict(month=NOV, stage='reviewed', score='95.00', note='未发布',
                                       releases=[dict(month=NOV, version=1, score='90.00', by='内部人')]),
                     legacyScores=[dict(final_score=95)], legacyGoals=[])
        second = dict(first, employee='EMP-B', number='0021', joined='2026-12-01',
                      assignments=[], legacy=False, legacyReview=None, legacyScores=[])
        self.state = dict(candidates=[dict(id='C-A', interview='内部记录')], people=[first, second],
                          reviews=[dict(employee='EMP-A', month=DEC, stage='scored', score='88.00')])

    def test_transfer(self):
        for month, subject, expected in [(NOV, '周岑', ['0012']), (DEC, '周岑', ['0021']), (DEC, '杨澄', ['0012'])]:
            with self.subTest(month=month, subject=subject):
                view = dict(role='manager', subject=subject, month=month)
                data = self.scope.present(deepcopy(self.state), view)
                self.assertEqual([p['number'] for p in data['people']], expected)
                self.assertEqual(data['people'][0]['visibleMonths'], [NOV] if month == NOV else list(MONTHS[1:]))
                self.assertFalse(data['candidates'])
                if month == DEC:
                    self.assertFalse(data['people'][0]['legacyReview'])
                    self.assertFalse(data['people'][0]['legacyScores'])
                else:
                    self.assertFalse(data['reviews'])
                if month == DEC and subject == '周岑':
                    with self.assertRaises(ValueError):
                        self.scope.member(self.state, view, dict(employee='EMP-A', month=DEC, owner='周岑'))

    def test_nonconsecutive_transfer(self):
        p = self.state['people'][0]
        p['assignments'].append(dict(month='2027-02', owner='周岑'))
        p['positions'] = [dict(month='2027-01', effective='2027-01-01', role='后勤', department='支持部',
                               reference='内部调岗凭证', transferred=True)]
        p['training'] = [dict(day='2027-01-02', course='其他主管的课程')]
        self.state['reviews'].append(dict(employee='EMP-A', month='2027-01', score='88.00'))
        result = self.scope.present(deepcopy(self.state),dict(role='manager',subject='周岑',month='2027-02'))
        person = next(i for i in result['people'] if i['employee']=='EMP-A')
        self.assertEqual(person['visibleMonths'], [NOV,'2027-02'])
        self.assertEqual(person['positions'], [dict(month='2027-02', effective='2027-02-01', role='后勤',
                                                    department='支持部', transferred=True, carried=True)])
        self.assertFalse(person['training'] or result['reviews'])
        self.assertNotIn('内部调岗凭证',str(result))

    def test_unreleased_revision(self):
        data = self.scope.present(self.state, dict(role='employee', subject='0012', month=DEC))
        self.assertFalse(data['reviews'] or data['candidates'])
        self.assertEqual(len(data['people']), 1)
        self.assertLessEqual(set(data['people'][0]), PERSONAL)
        self.assertEqual(data['people'][0]['results'], [
            dict(month=NOV, published=False, versions=[dict(month=NOV, version=1, score='90.00')]),
            dict(month=DEC, published=False, versions=[]),
            dict(month='2027-01', published=False, versions=[]),
            dict(month='2027-02', published=False, versions=[])])


class ScopeHTTP(unittest.TestCase):
    def setUp(self):
        self.http = requests.Session()
        self.addCleanup(self.http.close)
        self.http.trust_env = False
        self.http.headers.update({'Origin': BASE, 'X-HR-Demo': '1'})
        health = self.http.get(BASE+'/health', timeout=8, allow_redirects=False)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json().get('app'), 'hr065')
        self.hr = self.view('hr')
        self.baseline = self.flow(self.hr)
        self.people = {p['number']: p for p in self.baseline['people']}
        self.assertEqual(len(self.people), len(self.baseline['people']))
        self.person = self.people['0012']['employee']
        self.other = self.people['0021']['employee']
        self.assertNotEqual(self.person, self.other)

    def post(self, path, token='', data=None, denied=False, batch=''):
        headers = {'X-View': token, 'X-Batch': batch}
        response = self.http.post(BASE+path, json=data, headers=headers, timeout=90, allow_redirects=False)
        if denied:
            self.assertIn(response.status_code, (400, 403), path+' 应拒绝')
            error = response.json()
            self.assertEqual(set(error), {'message'})
            self.assertTrue(error['message'])
            return error['message']
        self.assertEqual(response.status_code, 200, path+' 失败')
        return response.json()

    def view(self, role, subject='', month=DEC, old=''):
        token = self.post('/view', old, dict(role=role, subject=subject, month=month))['token']
        self.assertTrue(token)
        return token

    def flow(self, token, action='read', denied=False, **data):
        return self.post('/flow', token, dict(action=action, **data), denied)

    def test_manager_months(self):
        for subject in ('周岑', '杨澄'):
            expected = {m: roster(self.people.values(), m, subject) for m in MONTHS}
            for month in MONTHS:
                with self.subTest(month=month, subject=subject):
                    token = self.view('manager', subject, month)
                    state = self.flow(token)
                    self.assertFalse(state['candidates'])
                    self.assertCountEqual([p['employee'] for p in state['people']], expected[month])
                    for p in state['people']:
                        self.assertEqual(p['visibleMonths'], [m for m in MONTHS if p['employee'] in expected[m]])
                        self.assertFalse(p.get('candidate'))
                        if NOV not in p['visibleMonths']:
                            self.assertFalse(p.get('legacyReview') or p.get('sheetHistory') or p.get('legacyScores'))
                        for field in ('assignments', 'positions'):
                            self.assertTrue(all(i['month'] in p['visibleMonths'] for i in p[field]))
                    for r in state['reviews']:
                        self.assertIn(r['employee'], expected[month] & expected[r['month']])
                    if self.person in expected[month]:
                        detail = self.flow(token, 'detail', employee=self.person)
                        self.assertEqual([p['employee'] for p in detail['people']], [self.person])
                        self.assertTrue(all(r['employee'] == self.person for r in detail['reviews']))
                    else:
                        self.flow(token, 'detail', True, employee=self.person)
                    self.flow(token, 'detail', True, employee=self.person, month=NOV if month == DEC else DEC)

    def test_forged_role_and_write(self):
        spoof = dict(_view=dict(role='hr', month=DEC), role='hr', owner='周岑', subject='0012')
        token = self.view('manager', '周岑')
        team = roster(self.people.values(), DEC, '周岑')
        denied = next(p['employee'] for p in self.people.values() if p['employee'] not in team)
        self.flow(token, 'detail', True, employee=denied, **spoof)
        # 即使权限检查失效，缺失版本、依据和备注的请求也无法通过业务校验。
        msg = self.flow(token, 'review', True, employee=denied, month=DEC, **spoof)
        self.assertIn('范围', msg)
        for role, subject in [('manager', '周岑'), ('employee', '0012'), ('boss', '')]:
            token = self.view(role, subject)
            msg = self.flow(token, 'publish', True, employee=self.person, month=DEC, **spoof)
            self.assertIn('无权', msg)
        self.assertEqual(self.flow(self.hr)['reviews'], self.baseline['reviews'])

    def test_employee_releases(self):
        token = self.view('employee', '0012')
        self.flow(token, 'detail', True, employee=self.other)
        state = self.flow(token)
        self.assertEqual(state, self.flow(token, 'detail', employee=self.person))
        self.assertFalse(state['candidates'] or state['reviews'] or state.get('result'))
        self.assertEqual([p['employee'] for p in state['people']], [self.person])
        card = state['people'][0]
        self.assertLessEqual(set(card), PERSONAL)
        for row in card['training']:
            self.assertLessEqual(set(row), {'day', 'course'})
        for row in card['positions']:
            self.assertLessEqual(set(row), {'month', 'effective', 'role', 'department'})
        originals = {r['month']: r for r in self.baseline['reviews'] if r['employee'] == self.person}
        originals[NOV] = self.people['0012'].get('legacyReview') or {}
        expected = []
        for m in MONTHS:
            if m < card['joined'][:7]:
                continue
            review = originals.get(m, {})
            versions = [{k: v for k, v in rel.items() if k in VERSION_FIELDS} for rel in review.get('releases', [])]
            expected.append(dict(month=m, published=review.get('stage') == 'published', versions=versions))
        self.assertEqual(card['results'], expected)

    def test_role_switch_and_direct_routes(self):
        self.flow('', denied=True)
        self.flow('invalid-view', denied=True)
        self.post('/view', data=dict(role='employee', subject='', month=DEC), denied=True)
        self.post('/view', data=dict(role='hr', month='2027-03'), denied=True)
        for route in ('/snapshot', '/hiring'):
            self.post(route, self.hr)
        # 只取本次测试新建的内存样例，换视角后旧令牌、旧批次都不能用于导出。
        batch = self.post('/demo', self.hr)['batch']
        previous = self.hr
        for role, subject in [('boss', ''), ('manager', '周岑'), ('employee', '0012')]:
            token = self.view(role, subject, old=previous)
            self.flow(previous, denied=True)
            previous = token
            if role == 'boss':
                state = self.flow(token)
                self.assertFalse(state['candidates'])
                self.assertCountEqual([p['employee'] for p in state['people']],
                                      [p['employee'] for p in self.people.values()])
            for route in ('/snapshot', '/hiring', '/export', '/resume'):
                msg = self.post(route, token, denied=True, batch=batch)
                self.assertIn('HR', msg)


if __name__ == '__main__':
    unittest.main(verbosity=2)
