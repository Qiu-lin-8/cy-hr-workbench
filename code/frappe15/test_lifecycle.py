"""Project065 本机联调验收，固定虚构候选人沈遥，最终保留一条已复核考评。

从项目根目录运行 work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_lifecycle.py
启动前确认 18965 与 18966 均为本地演示服务。仅在固定邮箱、工号、月份上继续。
"""
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from services import private
from smoke_web import LOGIN

WEB = 'http://127.0.0.1:18965'
ERP = 'http://127.0.0.1:18966'
EMAIL = 'yao.lifecycle@example.org'
NAME = '沈遥'
MONTH = '2026-12'
ONBOARD = dict(number='0107', code='S-407', owner='周岑', gender='Female',
               birthday='1998-05-08', joined='2026-12-01')
REJECT = (400, 409, 422, 503)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.web = requests.Session()
        self.erp = requests.Session()
        for session in (self.web, self.erp):
            self.addCleanup(session.close)
            session.trust_env = False
        self.web.headers.update({'X-HR-Demo': '1', 'Origin': WEB})
        self.web.headers['X-View']=self.web.post(WEB+'/view',json=dict(role='hr',month='2026-12'),timeout=8).json()['token']
        response = self.web.get(WEB + '/health', allow_redirects=False, timeout=10)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['app'], 'hr065')
        response = self.erp.post(ERP + '/api/method/login', data={'usr': LOGIN, 'pwd': private()['user']},
                                 allow_redirects=False, timeout=60)
        self.assertEqual(response.status_code, 200, '本地 Frappe 演示用户登录失败')

    def flow(self, action, *, reject=False, repeat=False, **fields):
        response = self.web.post(WEB + '/flow', json=dict(action=action, **fields),
                                 allow_redirects=False, timeout=120)
        if reject or (repeat and response.status_code != 200):
            self.assertIn(response.status_code, REJECT, action + ' 应返回业务错误')
            message = response.json().get('message')
            self.assertTrue(isinstance(message, str) and message.strip(), action + ' 缺少拒绝说明')
            return None
        self.assertEqual(response.status_code, 200, action + ' 调用失败')
        data = response.json()
        for key in ('candidates', 'people', 'reviews'):
            self.assertIsInstance(data[key], list)
        if action == 'read':
            self.assertFalse(data.get('result'))
        else:
            self.assertIsInstance(data['result'], dict)
        return data

    def native(self, kind, fields, filters):
        response = self.erp.get(ERP + '/api/resource/' + kind, params={
            'fields': json.dumps(fields), 'filters': json.dumps(filters), 'limit_page_length': 2,
        }, allow_redirects=False, timeout=60)
        self.assertEqual(response.status_code, 200, 'Frappe 无法读取 ' + kind)
        return response.json()['data']

    def candidate(self, data):
        rows = [row for row in data['candidates'] if row['email'] == EMAIL]
        self.assertLessEqual(len(rows), 1, '同一演示邮箱出现多个候选人')
        if rows:
            self.assertEqual(rows[0]['name'], NAME)
            self.assertTrue(rows[0]['id'])
            return rows[0]

    def staff(self):
        return self.native('Employee', ['name', 'employee_name', 'date_of_joining'],
                           {'employee_number': ONBOARD['number']})

    def hire(self):
        state = self.flow('read')
        candidate = self.candidate(state)
        if not candidate:
            self.assertFalse(self.staff(), '工号被占用，停止创建')
            self.assertFalse(any(row.get('code') == ONBOARD['code'] for row in state['people']))
            state = self.flow('apply', name=NAME, email=EMAIL, source='内部推荐',
                              resume='有三年渠道销售经验，负责门店维护、客户回访及回款核对。')
            candidate = self.candidate(state)
            self.assertEqual(state['result']['id'], candidate['id'])
            self.assertEqual(candidate['stage'], 'applied')
        cid = candidate['id']
        if candidate['stage'] in ('applied', 'screened', 'interviewed'):
            self.flow('onboard', id=cid, reject=True, **ONBOARD)
            self.assertFalse(self.staff(), '未录用即建档')
            self.assertEqual(self.candidate(self.flow('read'))['stage'], candidate['stage'])
            print('PASS 未录用时拒绝入职，Employee 仍为空', flush=True)
        for before, action, after, details in [
            ('applied', 'screen', 'screened', dict(note='销售经验与岗位匹配，建议面试核实回款经历。')),
            ('screened', 'interview', 'interviewed',
             dict(note='能说明门店销售目标与回款差异，建议录用。', interviewer='周岑')),
            ('interviewed', 'offer', 'offered', {}),
            ('offered', 'onboard', 'hired', ONBOARD),
        ]:
            if candidate['stage'] != before:
                continue
            state = self.flow(action, id=cid, **details)
            candidate = self.candidate(state)
            self.assertEqual((candidate['id'], candidate['stage']), (cid, after))
            self.assertEqual((state['result']['id'], state['result']['stage']), (cid, after))
            print('PASS', action, after, flush=True)
        self.assertEqual(candidate['stage'], 'hired')
        self.employee = candidate['employee']
        self.assertTrue(self.employee)
        # 允许幂等返回或明确拒绝。以两个系统独立读取的人员记录为准。
        duplicate = self.flow('onboard', id=cid, repeat=True, **ONBOARD)
        if duplicate:
            self.assertEqual(duplicate['result']['employee'], self.employee)
        state = self.flow('read')
        hired = self.candidate(state)
        self.assertEqual((hired['stage'], hired['employee']), ('hired', self.employee))
        for key in ('number', 'code', 'owner'):
            self.assertEqual(hired[key], ONBOARD[key])
        matches = [row for row in state['people'] if row['number'] == ONBOARD['number']
                   or row['employee'] == self.employee or row['code'] == ONBOARD['code']]
        self.assertEqual(len(matches), 1)
        for key, value in dict(employee=self.employee, name=NAME, number='0107', code='S-407',
                               owner='周岑', joined=ONBOARD['joined']).items():
            self.assertEqual(matches[0][key], value)
        self.assertEqual(self.staff(), [dict(name=self.employee, employee_name=NAME,
                                             date_of_joining=ONBOARD['joined'])])
        print('PASS 重复入职未重复建人，原生 Employee 已核实', flush=True)

    def current(self):
        reviews = self.flow('read')['reviews']
        rows = [r for r in reviews if r['employee'] == self.employee and r['month'] == MONTH]
        self.assertLessEqual(len(rows), 1, '同人同月的工作台考评重复')
        return rows[0] if rows else None

    def check_native(self, record):
        rows = self.native('Appraisal', ['name', 'employee', 'appraisal_cycle', 'docstatus', 'final_score'],
                           {'employee': self.employee, 'appraisal_cycle': record['cycle']})
        self.assertEqual(len(rows), 1, '原生考评必须存在且唯一')
        row = rows[0]
        self.assertEqual(row['name'], record['appraisal'])
        self.assertEqual(row['employee'], self.employee)
        self.assertEqual(row['appraisal_cycle'], record['cycle'])
        self.assertEqual(row['docstatus'], 0, '演示只复核草稿，不提交正式考评')
        self.assertEqual(Decimal(str(row['final_score'])), Decimal(record['score']))

    def check(self, record, stage, score, previous=None):
        self.assertEqual((record['employee'], record['month']), (self.employee, MONTH))
        self.assertEqual((record['stage'], record['score']), (stage, score))
        self.assertIs(type(record['version']), int)
        self.assertIsInstance(record['history'], list)
        if previous is not None:
            self.assertGreater(record['version'], previous['version'])
            for field in ('cycle', 'appraisal'):
                if previous.get(field):
                    self.assertEqual(record[field], previous[field])
        if score is not None:
            self.check_native(record)

    def score(self, record, actual, expected):
        result = self.flow('score', **self.target, salesActual=actual, payActual='64000',
                           version=record['version'], source='测试月报第 2 行')['result']
        self.check(result, 'scored', expected, record)
        print('PASS 试算及原生草稿回读', expected, flush=True)
        return result

    def review(self, record, note):
        result = self.flow('review', **self.target, version=record['version'], note=note)['result']
        self.check(result, 'reviewed', record['score'], record)
        self.assertEqual(result['note'], note)
        print('PASS 人工复核', result['score'], flush=True)
        return result

    def test_lifecycle(self):
        self.hire()
        self.target = dict(employee=self.employee, month=MONTH)
        record = self.current()
        if record is None:
            record = self.flow('plan', **self.target, salesTarget='100000', payTarget='80000')['result']
            self.check(record, 'planned', None)
        # 只尝试对不存在的计划写分，禁止通过 plan 创建额外周期。
        for invalid in (dict(self.target, employee='HR-EMP-NOT-EXIST-0107'),
                        dict(self.target, month='2026-11')):
            self.flow('score', **invalid, salesActual='90000', payActual='64000',
                      source='测试月报第 2 行', version=record['version'], reject=True)
        self.assertEqual(self.current()['version'], record['version'])
        print('PASS 不存在的员工与入职前月份拒绝计分', flush=True)

        # 三个不同的数值也作为断点。正常重跑不会重复写入任何已有考评版本。
        if record['stage'] == 'planned':
            record = self.score(record, '88000', '85.60')
        if (record['stage'], record['score']) == ('scored', '85.60'):
            before = record
            record = self.score(before, '90000', '87.00')
            self.flow('review', **self.target, version=before['version'], note='过期的复核请求', reject=True)
            self.assertEqual(self.current()['stage'], 'scored')
            print('PASS 未复核重算，过期复核被拒绝', flush=True)
        if (record['stage'], record['score']) == ('scored', '87.00'):
            record = self.review(record, '已核实测试月报第 2 行与回款数据。')
        if (record['stage'], record['score']) == ('reviewed', '87.00'):
            before = record
            record = self.score(before, '95000', '90.50')
            self.assertGreater(len(record['history']), len(before['history']), '更正后需留存旧版本')
            self.flow('review', **self.target, version=before['version'], note='旧分数的复核意见', reject=True)
            self.assertEqual(self.current()['stage'], 'scored')
            print('PASS 已复核后更正重回待复核，旧版本不可操作', flush=True)
        if (record['stage'], record['score']) == ('scored', '90.50'):
            record = self.review(record, '已核对更正后的销售额 95000 元，回款 64000 元。')
        self.check(record, 'reviewed', '90.50')
        self.assertTrue(record['history'])
        self.assertTrue(record['note'])
        self.flow('score', **self.target, version=record['version'] - 1, salesActual='90000',
                  payActual='64000', source='测试月报第 2 行', reject=True)
        final = self.current()
        self.assertEqual(final['version'], record['version'])
        self.assertEqual(final['appraisal'], record['appraisal'])
        self.assertEqual(final['history'], record['history'])
        self.check(final, 'reviewed', '90.50')
        print('PASS 最终保留 0107 的 2026-12 已复核 90.50 分，原生考评仍为草稿', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
