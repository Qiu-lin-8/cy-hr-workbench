"""本机有写入的流程验收。只续办陆青 0126 的固定样例，保留两次发布记录。"""
import unittest
from decimal import Decimal

import requests

BASE = 'http://127.0.0.1:18965'
MONTH, OWNER = '2026-12', '周岑'
QUOTE = '负责渠道销售和门店回款核对'
APPLY = dict(name='陆青', requestRef='DEMO-P0-12', email='lu.qing126@example.org',
             source='内部推荐', resume=f'曾{QUOTE}，每月整理销售台账。',
             aiNote='有渠道销售经验。曾独立负责跨区域销售团队。')
QUESTIONS = [
    dict(judgment='有渠道销售经验', evidence=QUOTE, question='你平时如何核对门店回款？'),
    dict(judgment='曾独立负责跨区域销售团队', evidence='', question='简历未提及带队经历，是否独立负责过跨区域团队？'),
]
ANSWERS = ['按门店核对订单、到账凭证和差额，再请财务确认。', '只参与过跨区域协作，未独立带队。']
HIRE = dict(number='0126', code='S-426', owner=OWNER, joined='2026-12-01',
            birthday='1995-05-06', gender='Prefer not to say')
TRAINING = dict(day='2026-12-02', course='渠道销售与回款核对', note='已完成演示订单对账练习。')
POSITION = dict(month=MONTH, role='渠道销售代表', department='渠道销售部', reference='DEMO-P0-12-调岗')
TARGET = dict(salesTarget='100000', payTarget='80000')
FIRST = dict(salesActual='115000', payActual='72000', source='演示月度经营 DEMO-P0-12 第 2 行')
FIXED = dict(salesActual='115000', payActual='76000', source='演示回款更正 DEMO-P0-12 第 2 行')
RELEASES = [(3, '97.00', '72000'), (5, '98.50', '76000')]


class Journey(unittest.TestCase):
    def setUp(self):
        self.http = requests.Session()
        self.addCleanup(self.http.close)
        self.http.trust_env = False
        self.http.headers.update({'X-HR-Demo': '1', 'Origin': BASE})
        health = self.http.get(BASE + '/health', timeout=10, allow_redirects=False)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json().get('app'), 'hr065')
        self.views = {}
        for role, subject in [('hr', ''), ('manager', OWNER), ('employee', HIRE['number'])]:
            token = self.post('/view', dict(role=role, subject=subject, month=MONTH))['token']
            self.assertTrue(token)
            self.views[role] = token

    def post(self, path, payload, token=''):
        res = self.http.post(BASE + path, headers={'X-View': token}, json=payload,
                             allow_redirects=False, timeout=120)
        if res.status_code != 200:
            msg = res.json().get('message', '') if 'application/json' in res.headers.get('Content-Type', '') else ''
            self.fail(f"{payload.get('action', path)} 返回 {res.status_code} {msg[:150]}")
        return res.json()

    def flow(self, view, action='read', **fields):
        state = self.post('/flow', dict(action=action, **fields), self.views[view])
        if action != 'read':
            self.assertIsInstance(state['result'], dict)
            print('PASS', view, action, flush=True)
        return state

    def matches(self, row, expected):
        for k, v in expected.items():
            self.assertEqual(row[k], v, f'{k} 与固定验收样例不一致，停止续办')

    def candidate(self, state):
        rows = [c for c in state['candidates'] if c['email'] == APPLY['email']
                or c.get('requestRef') == APPLY['requestRef']]
        self.assertLessEqual(len(rows), 1, '申请编号或邮箱重复')
        if rows:
            self.matches(rows[0], APPLY)
            return rows[0]

    def person(self, state):
        rows = [p for p in state['people'] if p['number'] == HIRE['number'] or p['code'] == HIRE['code']
                or p.get('candidate') == self.cid or p['employee'] == self.employee]
        self.assertEqual(len(rows), 1, '工号、业务编号和候选人必须对应唯一员工')
        self.matches(rows[0], dict(employee=self.employee, candidate=self.cid, name=APPLY['name'],
                                   legacy=False, **{k: HIRE[k] for k in ('number', 'code', 'owner', 'joined')}))
        return rows[0]

    def recruit(self):
        state = self.flow('hr')
        c = self.candidate(state)
        if not c or c['stage'] != 'hired':
            self.assertFalse(any(p['number'] == HIRE['number'] or p['code'] == HIRE['code']
                                 or (c and p.get('candidate') == c['id']) for p in state['people']),
                             '工号、业务编号或申请已关联其他档案')
        if not c:
            state = self.flow('hr', 'apply', **APPLY)
            c = self.candidate(state)
            self.assertEqual(c['stage'], 'applied')
        self.cid = c['id']
        self.assertTrue(self.cid)
        if c['stage'] in ('applied', 'screened') and not c['questions']:
            c = self.candidate(self.flow('hr', 'questions', id=self.cid, questions=QUESTIONS,
                                         questionVersion=c['questionVersion']))
        self.assertEqual(c['questionVersion'], 1)
        self.assertEqual(len(c['questions']), len(QUESTIONS))
        for question, expected in zip(c['questions'], QUESTIONS):
            self.matches(question, expected)
        for before, action, after, payload in [
            ('applied', 'screen', 'screened', dict(evidence=QUOTE, note='渠道销售经历可核对，带队情况待面试。')),
            ('screened', 'interview', 'interviewed',
             dict(interviewer=OWNER, note='核实了回款流程，候选人未独立带队，建议按销售岗位录用。',
                  questionVersion=c['questionVersion'],
                  answers=[dict(question=q['question'], answer=a) for q, a in zip(QUESTIONS, ANSWERS)])),
            ('interviewed', 'offer', 'offered', {}),
            ('offered', 'onboard', 'hired', HIRE),
        ]:
            if c['stage'] != before:
                continue
            state = self.flow('hr', action, id=self.cid, **payload)
            c = self.candidate(state)
            self.matches(c, dict(id=self.cid, stage=after))
        self.matches(c, dict(stage='hired', evidence=QUOTE, interviewer=OWNER))
        self.assertTrue(c['offer'] and c['employee'])
        self.assertEqual(c['questions'], [dict(q, answer=a) for q, a in zip(QUESTIONS, ANSWERS)])
        self.assertEqual([e['action'] for e in c['events']],
                         ['apply', 'questions', 'screen', 'interview', 'offer', 'onboard'])
        self.employee = c['employee']
        self.person(state)
        # 已办结时服务端幂等返回原申请，事件及员工主键均不能增加。
        duplicate = self.flow('hr', 'onboard', id=self.cid, **HIRE)
        self.assertEqual(duplicate['result']['employee'], self.employee)
        self.assertEqual(self.candidate(duplicate), c)
        p = self.person(duplicate)
        for action, key, fields, identity in [('training', 'training', TRAINING, ('day', 'course')),
                                               ('position', 'positions', POSITION, ('month',))]:
            def selected(person):
                return [r for r in person[key] if all(r[k] == fields[k] for k in identity)]
            if not selected(p):
                p = self.person(self.flow('hr', action, employee=self.employee, **fields))
            rows = selected(p)
            self.assertEqual(len(rows), 1)
            self.matches(rows[0], fields)
        print('PASS 证据与答复、重复入职、培训和岗位记录', flush=True)

    def review(self, state):
        rows = [r for r in state['reviews'] if r['employee'] == self.employee and r['month'] == MONTH]
        self.assertLessEqual(len(rows), 1, '同一员工同月存在多份考评')
        if rows:
            self.matches(rows[0], dict(owner=OWNER, code=HIRE['code'], **TARGET))
            return rows[0]

    def employee_view(self, r, count):
        state = self.flow('employee')
        self.assertFalse(state['candidates'] or state['reviews'] or state.get('result'))
        self.assertEqual(len(state['people']), 1)
        p = state['people'][0]
        self.matches(p, dict(employee=self.employee, number=HIRE['number'], name=APPLY['name']))
        self.assertLessEqual(set(p), set('employee number name joined role department positions training results'.split()))
        self.assertEqual(len(p['results']), 1)
        result = p['results'][0]
        self.matches(result, dict(month=MONTH, published=r['stage'] == 'published'))
        versions = result['versions']
        self.assertEqual([(v['version'], v['score'], v['payActual']) for v in versions], RELEASES[:count])
        allowed = set('month score version rule effective at salesTarget salesActual payTarget payActual rates'.split())
        self.assertEqual(versions, [{k: v for k, v in rel.items() if k in allowed} for rel in r['releases']])

    def test_journey(self):
        self.recruit()
        key = dict(employee=self.employee, month=MONTH)
        r = self.review(self.flow('hr'))
        if r is None:
            r = self.review(self.flow('manager', 'plan', **key, **TARGET))
            self.matches(r, dict(stage='planned', score=None, version=1))
        cycle, goals, appraisal = r['cycle'], r['goals'], r['appraisal']
        self.assertTrue(cycle)
        self.assertEqual(len(set(goals)), 2)
        # 允许从任一已经提交的步骤续办。未识别的来源、版本及阶段一律停止。
        for _ in range(12):
            version, stage = r['version'], r['stage']
            self.assertIn((version, stage), [(1, 'planned'), (2, 'scored'), (3, 'reviewed'),
                                           (3, 'published'), (4, 'scored'), (5, 'reviewed'), (5, 'published')])
            self.assertEqual((r['cycle'], r['goals']), (cycle, goals))
            self.assertEqual([h['version'] for h in r['history']], list(range(1, version)))
            count = int(version >= 4) + int(stage == 'published')
            self.assertEqual([(v['version'], v['score'], v['payActual']) for v in r['releases']], RELEASES[:count])
            if version == 1:
                self.assertIsNone(r['score'])
                self.assertFalse(appraisal or r['salesActual'] or r['payActual'])
                r = self.review(self.flow('hr', 'score', **key, version=version, **FIRST))
                continue
            fixed = version >= 4
            self.matches(r, FIXED if fixed else FIRST)
            self.assertEqual(r['score'], '98.50' if fixed else '97.00')
            self.assertEqual(Decimal(r['nativeScore']), Decimal(r['score']))
            self.assertEqual(list(map(Decimal, r['rates'])), [100, 95 if fixed else 90])
            appraisal = appraisal or r['appraisal']
            self.assertTrue(appraisal)
            self.assertEqual(r['appraisal'], appraisal)
            summary = r.get('summary')
            if fixed:
                self.matches(r['history'][2], dict(stage='reviewed', score='97.00', reviewer=OWNER, **FIRST))
                self.assertTrue(summary)
                if summary['version'] == 3:
                    self.assertTrue(summary['stale'], '更正后旧摘要必须失效')
            self.employee_view(r, count)
            args = dict(**key, version=version, basis=r['basis'])
            if stage == 'scored':
                self.assertFalse(r['reviewer'] or r['reviewedAt'] or r['note'])
                if fixed:
                    self.matches(summary, dict(stale=True, version=3))
                    print('PASS 旧发布版保留，原摘要失效，员工不可见待复核更正值', flush=True)
                note = '已核对销售封顶与回款更正凭据。' if fixed else '已核对销售封顶与门店回款。'
                r = self.review(self.flow('manager', 'review', **args, note=note))
                self.matches(r, dict(stage='reviewed', version=version+1, note=note))
                continue
            self.assertEqual(r['reviewer'], OWNER)
            self.assertTrue(r['reviewedAt'])
            if stage == 'reviewed' and (not summary or summary['stale']):
                r = self.review(self.flow('manager', 'summary', **args, summaryKey=r['summaryKey']))
                summary = r['summary']
            self.matches(summary, dict(stale=False, version=version, by=OWNER, key=r['summaryKey']))
            self.assertTrue(summary['confirmedAt'])
            if stage == 'reviewed':
                r = self.review(self.flow('hr', 'publish', **args, confirmed=True))
                self.matches(r, dict(stage='published', version=version))
                continue
            self.matches(r['releases'][-1], dict(by='HR（演示）', basis=r['basis']))
            if not fixed:
                r = self.review(self.flow('hr', 'score', **key, version=version, **FIXED))
                self.matches(r, dict(stage='scored', version=4))
                continue
            self.assertEqual(self.review(self.flow('hr')), r)
            print('PASS 陆青 0126，主管复核和摘要确认、HR 两次发布，员工可查 97.00 与 98.50', flush=True)
            return
        self.fail('未到达第二次发布完成状态')


if __name__ == '__main__':
    unittest.main(verbosity=2)
