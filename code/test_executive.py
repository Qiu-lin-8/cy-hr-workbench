"""Run against a fresh local database with py -B code/test_executive.py."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'frappe15'))
from local_store import LocalStore


class Executive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory(dir=BASE.parent/'work')
        cls.db=LocalStore(Path(cls.tmp.name)/'trial.sqlite3')
        cls.db.initialize()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def api(self,action='read',month='2027-01',actor='hr',**kw):
        return self.db.call('flow',dict(action=action,month=month,_view=dict(role=actor,month=month,subject=''),**kw))

    def boss(self):
        result=self.api(actor='boss')
        self.assertNotIn('PRIVATE-',json.dumps(result))
        self.assertNotIn('rows',result['pay'])
        self.assertNotIn('people',result['pay'])
        self.assertLessEqual(set(result['executive']),{'month','staff','confirmed','costThousands','sample'})
        return result['executive']

    def test_pay(self):
        hr=self.api()
        self.assertNotIn('executive',hr)
        people=[dict(employee=p['employee'],number=p['number']) for p in hr['pay']['people']]
        self.assertEqual(len(people),12)
        row=dict(noIncentive=True,incentiveRevision=0,exclusive=True,basic='5000',other='0',benefit='0',
                 insurance='100',fund='0',tax='0',deduction='0',employer='1000',actual='4900')
        for i,p in enumerate(people):
            self.api('pay_save',**p,**row,source='PRIVATE-'+str(i),revision=0)
            if i==11:
                x=self.boss()
                self.assertEqual(x['confirmed'],11)
                self.assertNotIn('costThousands',x)
            self.api('pay_confirm',**p,revision=1,reviewer='PRIVATE-reviewer')
        self.assertEqual(self.boss()['costThousands'],72)
        self.api('pay_save',**people[0],**row,source='PRIVATE-correction',revision=2)
        self.assertNotIn('costThousands',self.boss())

    def test_small(self):
        from cy_hr import executive
        raw=dict(people=[dict(employee=i,joined='2026-12-01',legacy=False,number=str(i)) for i in range(2)],reviews=[])
        view=dict(role='boss',month='2027-01')
        rows=[dict(employee=i,stage='confirmed',gross='10000',employer='10') for i in range(2)]
        with patch.object(executive.incentives,'project_pay',return_value=dict(rows=rows)):
            self.assertNotIn('costThousands',executive.project(raw,view))
        for role in ('employee','manager','hr'):
            self.assertEqual(executive.project(raw,dict(view,role=role)),{})

    def test_samples(self):
        result=self.api(actor='boss',month='2026-12')['executive']['sample']
        self.assertEqual((result['accepted'],result['tracked']),(3,4))
        self.assertEqual(float(result['sales']),282000)
        self.assertEqual(float(result['receipts']),237600)
        self.assertEqual(self.api(actor='boss',month='2026-11')['executive']['sample']['accepted'],0)

    def test_disputed_and_invalid_reviews(self):
        from cy_hr import executive
        raw=self.api(month='2026-12')
        active={p['employee'] for p in raw['people']}
        row=next(r for r in raw['reviews'] if r['month']=='2026-12' and r.get('salesActual')
                 and r['stage']=='reviewed')
        def sample():
            return executive.sales_summary(raw,'2026-12',active)
        row['disputed']=True
        self.assertEqual(sample()['accepted'],2)
        row['disputed']=False
        for amount in ('NaN','','-5','Infinity'):
            row['salesActual']=amount
            self.assertEqual(sample()['accepted'],2)
        row['salesActual']='0'
        self.assertEqual(sample()['accepted'],3)

    def test_duplicate_employee_number(self):
        from cy_hr import executive
        raw=self.api(month='2026-12')
        people={p['employee']:p for p in raw['people']}
        employees=[r['employee'] for r in raw['reviews'] if r['month']=='2026-12' and r.get('salesActual')
                   and r['stage'] in ('reviewed','published')]
        people[employees[0]]['number']=people[employees[1]]['number']
        sample=executive.sales_summary(raw,'2026-12',set(people))
        self.assertEqual((sample['accepted'],sample['tracked']),(1,4))


if __name__=='__main__':
    unittest.main()
