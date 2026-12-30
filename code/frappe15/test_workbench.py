"""本地联调验收。仅适用于 Project065 内置演示站点和 2026-11 虚构草稿。

先启动 18965 工作台及 18966 Frappe，然后从项目根目录执行
work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_workbench.py
执行期间勿同时修改工号 0012。测试会暂改此人的销售进度并在 finally 恢复。
"""
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_web import LOGIN
from services import private

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import load_workbook, saved

WORKBENCH = 'http://127.0.0.1:18965'
FRAPPE = 'http://127.0.0.1:18966'
CYCLE = '销售月考 2026-11（演示）'
SALES_KRA = '销售达成率（演示）'
ORIGINAL = '91.70'
CHANGED = '81.20'


class WorkbenchAcceptance(unittest.TestCase):
    def setUp(self):
        self.web = requests.Session()
        self.erp = requests.Session()
        for session in (self.web, self.erp):
            self.addCleanup(session.close)
            session.trust_env = False
        self.web.headers.update({'Origin': WORKBENCH, 'X-HR-Demo': '1'})
        self.web.headers['X-View']=self.web.post(WORKBENCH+'/view',json=dict(role='hr',month='2026-12'),timeout=8).json()['token']
        health = self.web.get(WORKBENCH + '/health', timeout=8, allow_redirects=False)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json().get('app'), 'hr065')
        response = self.erp.post(FRAPPE + '/api/method/login',
                                 data={'usr': LOGIN, 'pwd': private()['user']},
                                 timeout=60, allow_redirects=False)
        self.assertEqual(response.status_code, 200, '本机测试用户登录失败')
        employee = self.single('Employee', ['name', 'employee_name'], {'employee_number': '0012'})
        self.assertEqual(employee['employee_name'], '林悦')
        self.employee = employee['name']
        self.filters = {'employee': self.employee, 'appraisal_cycle': CYCLE}
        self.appraisal = self.single('Appraisal', ['name'], self.filters)['name']
        self.check_frappe(ORIGINAL, 95)

    def single(self, kind, fields, filters):
        response = self.erp.get(FRAPPE + '/api/resource/' + kind,
                                params={'fields': json.dumps(fields), 'filters': json.dumps(filters),
                                        'limit_page_length': 2},
                                timeout=60, allow_redirects=False)
        self.assertEqual(response.status_code, 200, '无法回读 ' + kind)
        records = response.json()['data']
        self.assertEqual(len(records), 1, kind + ' 范围内需恰好一条记录')
        return records[0]

    def check_frappe(self, score, progress):
        appraisal = self.single('Appraisal', ['name', 'final_score', 'docstatus'], self.filters)
        self.assertEqual(appraisal['name'], self.appraisal)
        self.assertEqual(appraisal['docstatus'], 0, '只操作演示草稿')
        self.assertEqual(Decimal(str(appraisal['final_score'])), Decimal(score))
        goal = self.single('Goal', ['progress'], dict(self.filters, kra=SALES_KRA))
        self.assertEqual(Decimal(str(goal['progress'])), Decimal(progress))

    def post(self, route, batch=None, value=None, reject=False):
        headers = {'X-Batch': batch['batch'] if batch else ''}
        if isinstance(value, bytes):
            headers['Content-Type'] = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            body = value
        else:
            headers['Content-Type'] = 'application/json'
            body = b'' if value is None else json.dumps(value).encode()
        response = self.web.post(WORKBENCH + '/' + route, data=body, headers=headers,
                                 timeout=100, allow_redirects=False)
        if reject:
            self.assertIn(response.status_code, (400, 409, 422, 503), route + ' 应拒绝')
            message = response.json().get('message')
            self.assertTrue(isinstance(message, str) and message.strip(), '拒绝时需要给出说明')
            return
        self.assertEqual(response.status_code, 200, route + ' 请求失败')
        data = response.json()
        self.assertTrue(data['batch'])
        if route in ('review', 'sync'):
            self.assertTrue(data['batch'] == batch['batch'], '批次意外变化')
        return data

    def row(self, data, emp='0012'):
        matches = [r for r in data['rows'] if r['emp'] == emp]
        self.assertEqual(len(matches), 1)
        return matches[0]

    def synced(self, batch, score, changed=None):
        key = self.row(batch)['key']
        result = self.post('sync', batch, key)
        row = self.row(result)
        self.assertTrue(row['reviewed'])
        receipt = row['receipt']
        self.assertEqual(receipt['employee'], self.employee)
        self.assertEqual(receipt['appraisal'], self.appraisal)
        self.assertEqual(receipt['score'], score)
        self.assertEqual(receipt['owner'], '周岑')
        self.assertIsInstance(receipt['changed'], bool)
        if changed is not None:
            self.assertIs(receipt['changed'], changed)
        return result

    def modified_sheet(self):
        response = self.web.get(WORKBENCH + '/fixed.xlsx', timeout=15, allow_redirects=False)
        self.assertEqual(response.status_code, 200)
        book = load_workbook(BytesIO(response.content))
        try:
            roster = list(book['人员映射'].values)
            self.assertEqual([r[2] for r in roster if r[0] == '0012'], ['S-103'])
            cells = [r[3] for r in book['月度经营'].iter_rows(min_row=2)
                     if r[0].value == '2026-11' and r[1].value == 'S-103']
            self.assertEqual(len(cells), 1)
            self.assertEqual(cells[0].value, 285000)
            cells[0].value = 240000
            return saved(book)
        finally:
            book.close()

    def test_review_and_sync(self):
        dirty = self.post('demo')
        missing = self.row(dirty, '0034')
        self.assertTrue(missing['issues'])
        self.post('review', dirty, missing['key'], reject=True)
        self.post('sync', dirty, missing['key'], reject=True)
        print('PASS 异常行无法复核或同步', flush=True)

        original = self.post('fixed')
        key = self.row(original)['key']
        self.assertEqual(self.row(original)['score'], ORIGINAL)
        try:
            self.post('sync', original, key, reject=True)
            reviewed = self.post('review', original, key)
            self.assertTrue(self.row(reviewed)['reviewed'])
            weighted = self.post('weight', reviewed, 50)
            self.assertEqual(self.row(weighted)['score'], '89.50')
            self.assertFalse(self.row(weighted)['reviewed'])
            self.assertFalse(self.row(weighted).get('receipt'))
            self.post('sync', weighted, self.row(weighted)['key'], reject=True)
            self.post('sync', reviewed, key, reject=True)
            weighted = self.post('review', weighted, self.row(weighted)['key'])
            self.assertTrue(self.row(weighted)['reviewed'])
            self.post('sync', weighted, self.row(weighted)['key'], reject=True)
            self.check_frappe(ORIGINAL, 95)
            print('PASS 未复核、改权重及失效批次被拦截', flush=True)

            reset = self.post('weight', weighted, 70)
            reset = self.post('review', reset, self.row(reset)['key'])
            first = self.synced(reset, ORIGINAL)
            self.synced(first, ORIGINAL, changed=False)
            self.check_frappe(ORIGINAL, 95)
            print('PASS 复核后同步，重复请求未改写', flush=True)

            imported = self.post('import', value=self.modified_sheet())
            self.assertEqual(self.row(imported)['score'], CHANGED)
            self.assertFalse(self.row(imported)['reviewed'])
            self.post('sync', imported, self.row(imported)['key'], reject=True)
            self.check_frappe(ORIGINAL, 95)
            approved = self.post('review', imported, self.row(imported)['key'])
            changed = self.synced(approved, CHANGED, changed=True)
            self.check_frappe(CHANGED, 80)
            self.synced(changed, CHANGED, changed=False)
            self.check_frappe(CHANGED, 80)
            print('PASS 工作簿改值后回读 80% 和 81.20 分，重复同步幂等', flush=True)
        finally:
            restore = self.post('fixed')
            restore = self.post('review', restore, self.row(restore)['key'])
            self.synced(restore, ORIGINAL)
            self.check_frappe(ORIGINAL, 95)
            print('RESTORED 已从 Frappe 回读原值 95% 和 91.70 分', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
