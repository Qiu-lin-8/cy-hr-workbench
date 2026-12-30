"""Project065 仅限虚构站点：历史考评入档、重复导入、培训登记。可重复执行。

work\\frappe15\\env\\Scripts\\python.exe -B code\\frappe15\\test_archive.py
只确认预设模板的六条已审核成绩和一条虚构培训。篡改样例只发预览，绝不确认。
"""
from io import BytesIO
from pathlib import Path
import sys
import unittest

import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import load_workbook, saved

BASE = 'http://127.0.0.1:18965'
SHEET = '已审核考评'
HEADER = ('姓名', '工号', '考核期间', '考评分数', '审核状态', '审核人', '方案版本', '依据编号')
PERIODS = ('2026-H1', '2026-H2', '2026')
CASES = {
    '0012': ('周岑', ('89.25', '93.00', '92.10')),
    '0021': ('杨澄', ('91.00', '87.50', '90.00')),
}
TRAINING = dict(course='新员工入职培训（演示）', day='2026-12-02', note='已完成人事制度与系统操作培训。')


class ArchiveAcceptance(unittest.TestCase):
    def setUp(self):
        self.http = requests.Session()
        self.addCleanup(self.http.close)
        self.http.trust_env = False
        self.http.headers.update({'Origin': BASE, 'X-HR-Demo': '1'})
        self.http.headers['X-View']=self.http.post(BASE+'/view',json=dict(role='hr',month='2026-12'),timeout=8).json()['token']
        health = self.http.get(BASE + '/health', timeout=8, allow_redirects=False)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json().get('app'), 'hr065')

    def post(self, path, *, denied=False, **options):
        response = self.http.post(BASE + path, timeout=90, allow_redirects=False, **options)
        if denied:
            self.assertIn(response.status_code, (400, 409, 422), path + ' 应明确拒绝')
            message = response.json().get('message')
            self.assertTrue(isinstance(message, str) and message.strip())
            return
        self.assertEqual(response.status_code, 200, path + ' 失败')
        return response.json()

    def read(self):
        return self.post('/flow', json={'action': 'read'})

    def index(self, state):
        people = {row['number']: row for row in state['people']}
        self.assertEqual(len(people), len(state['people']), '工号不唯一')
        self.assertNotEqual(people['0012']['employee'], people['0021']['employee'])
        for number in CASES:
            self.assertEqual(people[number]['name'], '林悦')
            self.assertTrue(people[number]['legacy'])
        return people

    def template(self):
        response = self.http.get(BASE + '/periods.xlsx', timeout=20, allow_redirects=False)
        self.assertEqual(response.status_code, 200)
        book = load_workbook(BytesIO(response.content), data_only=False, keep_links=False)
        try:
            self.assertEqual(book.sheetnames, [SHEET])
            rows = list(book[SHEET].values)
            self.assertEqual(rows[0], HEADER)
            self.assertEqual(len(rows), 7)
            expected = {}
            for i, (name, num, period, score, status, reviewer, rule, ref) in enumerate(rows[1:], 2):
                self.assertIn(num, CASES)
                self.assertIn(period, PERIODS)
                self.assertEqual((name, status), ('林悦', '已审核'))
                self.assertEqual(reviewer, CASES[num][0])
                self.assertEqual(format(score, '.2f'), CASES[num][1][PERIODS.index(period)])
                self.assertEqual(ref, f'DEMO-{period}-{num}')
                self.assertEqual(rule, '演示·销售年度v1' if period == '2026' else '演示·销售半年度v1')
                self.assertNotIn((num, period), expected)
                expected[(num, period)] = dict(number=num, name=name, period=period, score=format(score, '.2f'),
                                               reviewer=reviewer, rule=rule, reference=ref, row=i)
            self.assertEqual(set(expected), {(n, p) for n in CASES for p in PERIODS})
            return response.content, expected
        finally:
            book.close()

    def change(self, raw, cell, value):
        book = load_workbook(BytesIO(raw))
        try:
            book[SHEET][cell] = value
            return saved(book)
        finally:
            book.close()

    def preview(self, raw, *, denied=False):
        return self.post('/period-preview', data=raw, denied=denied,
                         headers={'Content-Type': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})

    def confirm(self, stage):
        self.assertTrue(stage['batch'])
        return self.post('/period-confirm', headers={'X-Batch': stage['batch']}, data=b'')

    def check_counts(self, counters, added):
        self.assertEqual((counters['added'], counters['skipped']), (added, 6 - added))

    def archives(self, state, expected):
        people = self.index(state)
        found = {}
        for num in CASES:
            for item in people[num]['periods']:
                if item['period'] not in PERIODS:
                    continue
                key = (num, item['period'])
                self.assertNotIn(key, found, '同一员工、同一期间重复入档')
                for field, value in expected[key].items():
                    self.assertEqual(item[field], value, f'{num} {key[1]} 的 {field} 不符')
                self.assertEqual(item['employee'], people[num]['employee'])
                for field in ('batch', 'at', 'actor'):
                    self.assertTrue(item[field])
                found[key] = item
        return found

    def test_periods(self):
        raw, expected = self.template()
        initial = self.read()
        existing = self.archives(initial, expected)
        added = len(expected) - len(existing)
        cancelled = self.preview(raw)
        self.assertEqual(len(cancelled['rows']), 6)
        self.check_counts(cancelled, added)
        # 模拟关闭预览，不拿本批次令牌请求确认。新请求必须仍看到原有内容。
        self.assertEqual(self.index(self.read()), self.index(initial))
        self.preview(self.change(raw, 'A2', '张明'), denied=True)
        self.preview(self.change(raw, 'E2', '待审核'), denied=True)
        self.assertEqual(self.index(self.read()), self.index(initial))
        print('PASS 取消预览未入档，姓名不符及未审核状态拦截', flush=True)

        preview = self.preview(raw)
        self.check_counts(preview, added)
        result = self.confirm(preview)
        self.check_counts(result['result'], added)
        stored = self.archives(result, expected)
        self.assertEqual(set(stored), set(expected))
        for key, original in existing.items():
            self.assertEqual(stored[key], original, '重复导入不得改写旧记录')
        after = self.read()
        self.assertEqual(self.archives(after, expected), stored)
        old_people = self.index(initial)
        new_people = self.index(after)
        for num, person in old_people.items():
            self.assertEqual(new_people[num]['legacyScores'], person['legacyScores'])
            self.assertEqual(new_people[num]['training'], person['training'])
            if num not in CASES:
                self.assertEqual(new_people[num]['periods'], person['periods'])
        print(f'PASS 两位林悦各自 3 期考评独立回读，新增 {added} 条，跳过 {6-added} 条', flush=True)

        repeat = self.preview(raw)
        self.check_counts(repeat, 0)
        self.check_counts(self.confirm(repeat)['result'], 0)
        self.preview(self.change(raw, 'D2', 75.25), denied=True)
        self.assertEqual(self.index(self.read()), new_people)
        print('PASS 重复导入全部跳过，同一期改分被拒，原资料保持一致', flush=True)

    def test_training(self):
        people = self.index(self.read())
        target = people['0108']
        self.assertEqual((target['name'], target['code'], target['joined']), ('唐宁', 'S-408', '2026-12-01'))
        self.assertFalse(target['legacy'])
        event = dict(employee=target['employee'], **TRAINING)

        def matching(rows):
            matches = [r for r in rows if (r['course'], r['day']) == (event['course'], event['day'])]
            self.assertLessEqual(len(matches), 1)
            for item in matches:
                for key, value in event.items():
                    self.assertEqual(item[key], value, '同日同课程已有不同内容，停止重复提交')
                self.assertTrue(item['actor'] and item['at'])
            return matches

        before = matching(target['training'])
        self.post('/flow', json=dict(action='training', **event))
        recorded = self.index(self.read())
        first = matching(recorded['0108']['training'])
        self.assertEqual(len(first), 1)
        if before:
            self.assertEqual(first, before)
        for num, original in people.items():
            self.assertEqual(recorded[num]['periods'], original['periods'])
            if num != '0108':
                self.assertEqual(recorded[num]['training'], original['training'])
        self.post('/flow', json=dict(action='training', **event))
        self.assertEqual(self.index(self.read()), recorded)
        print('PASS 唐宁培训记录保存且重复登记不新增，不影响其他员工和历史考评', flush=True)


if __name__ == '__main__':
    unittest.main(verbosity=2)
