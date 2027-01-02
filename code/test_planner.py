"""Personal calendar tests against a throwaway SQLite file."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from local_store import LocalStore
import planner

BASE = Path(__file__).resolve().parents[1]/'work'
VIEW = {'role':'hr','subject':'','month':'2026-12'}
EVENT = dict(id='demo0',date='2027-01-02',time='09:00',title='面试',m=2,note='说明',done=False,sample=True)


class PlannerTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=BASE)
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)/'calendar.sqlite3'
        self.store=LocalStore(self.path)
        with self.store.unit():
            self.store.context.conn.execute('CREATE TABLE records(kind TEXT,ref TEXT,body TEXT,PRIMARY KEY(kind,ref))')

    def call(self, view=VIEW, data=None):
        return planner.handle(self.store,view,data if data is not None else {})

    def test_reload(self):
        self.assertEqual(self.call(),dict(revision=0,events=None))
        self.call(data=dict(revision=0,events=[EVENT]))
        self.store=LocalStore(self.path)
        self.assertEqual(self.call(dict(VIEW,month='2027-01')),dict(revision=1,events=[EVENT]))
        self.assertEqual(self.call(data=dict(revision=1,events=[])),dict(revision=2,events=[]))

    def test_separate(self):
        for role in ('hr','manager','employee','boss'):
            view=dict(VIEW,role=role,subject='0126',_principal='A')
            self.call(view,dict(revision=0,events=[dict(EVENT,m=0)]))
            for other in [dict(view,subject='0127'),dict(view,_principal='B'),dict(view,_principal='')]:
                self.assertIsNone(self.call(other)['events'])
        self.assertIsNone(self.call()['events'])

    def test_conflict(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses=list(pool.map(lambda name:self.call(data=dict(revision=0,events=[dict(EVENT,title=name)])),('甲','乙')))
        self.assertEqual(sum(bool(r.get('conflict')) for r in responses),1)
        self.assertEqual(responses[0]['events'],responses[1]['events'])
        self.assertEqual(self.call()['revision'],1)

    def test_validation(self):
        for entry in (dict(date='2027-02-29'),dict(time='24:00'),dict(title=' '),dict(note='.'*301),
                      dict(id='a"'),dict(m=True),dict(done=1),dict(sample=''),dict(resume='bad')):
            with self.assertRaises(ValueError):self.call(data=dict(revision=0,events=[dict(EVENT,**entry)]))
        for data in ([],dict(revision=False,events=[]),dict(events=[]),dict(revision=0,events=[EVENT,EVENT])):
            with self.assertRaises(ValueError):self.call(data=data)
        with self.assertRaises(ValueError):self.call(dict(VIEW,role='employee'),dict(revision=0,events=[EVENT]))
        self.assertIsNone(self.call()['events'])

    def test_unavailable(self):
        self.assertTrue(planner.handle(None,VIEW,{})['browserOnly'])


if __name__=='__main__':
    unittest.main()
