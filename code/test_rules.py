"""Isolated non-sales template lifecycle. Run with py -B code/test_rules.py."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE/'frappe15'))
from local_store import LocalStore

JAN='2027-01'
FEB='2027-02'
NAME='订单专员'
WEIGHTS=[dict(label='准确率',weight='65'),dict(label='时效',weight='35')]

class TemplateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory(dir=BASE.parent/'work')
        cls.db=LocalStore(Path(cls.tmp.name)/'trial.sqlite3')
        cls.db.initialize()
        cls.people={p['number']:p['employee'] for p in cls.api('read')['people']}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def api(cls,action,month=JAN,actor='hr',subject='',**kw):
        return cls.db.call('flow',dict(action=action,month=month,_view=dict(role=actor,month=month,subject=subject),**kw))

    def test_validation(self):
        payload=dict(role='专员甲',title='模板',reference='DEMO-01',version=0,criteria=WEIGHTS)
        for item in [dict(role='销售代表（演示）'),dict(role=''),dict(month='2028-01'),dict(title=''),
                     dict(version=1),dict(version=False),dict(criteria=[]),dict(criteria=[0]),
                     dict(criteria=[dict(label='x',weight='99.99')]),
                     dict(criteria=[dict(label='x',weight='0'),dict(label='y',weight='100')]),
                     dict(criteria=[dict(label='x',weight='50'),dict(label=' x',weight='50')])]:
            with self.subTest(item=item),self.assertRaises(ValueError):
                self.api('rule_save',**dict(payload,**item))
        for role in ('employee','boss','manager'):
            with self.assertRaises(ValueError):
                self.api('rule_save',actor=role,subject='季岚',**payload)
            self.assertNotIn('roleRules',self.api('read',actor=role,subject='季岚'))

    def test_versions(self):
        create=dict(role=NAME,title='月评',reference='DEMO-01',version=0,criteria=WEIGHTS)
        one=self.api('rule_save',**create)['result']
        with self.assertRaises(ValueError):self.api('rule_save',**create)
        create.update(version=1,reference='DEMO-02')
        two=self.api('rule_save',month=FEB,**create)['result']
        self.assertEqual(two['version'],2)
        with self.assertRaises(ValueError):self.api('rule_save',month=FEB,**dict(create,version=2))
        rows=[dict(c,score=s) for c,s in zip(WEIGHTS,['99.99','0'])]
        entry=dict(employee=self.people['S031'],version=0,source='E1',ruleId=one['id'],criteria=rows,score='100')
        for changes in [dict(employee=self.people['P021']),dict(month=FEB),dict(ruleId=two['id']),
                        dict(month='2026-12'),dict(criteria=[dict(rows[0],weight='64'),dict(rows[1],weight='36')]),
                        dict(criteria=[dict(rows[0],label='另一个'),rows[1]])]:
            with self.subTest(item=changes),self.assertRaises(ValueError):
                self.api('weighted_result',**dict(entry,**changes))
        first=self.api('weighted_result',**entry)['result']
        self.assertEqual((first['score'],first['stage'],first['ruleId']),('64.99','scored',one['id']))
        with self.assertRaises(ValueError):self.api('weighted_result',**entry)
        reviewed=self.api('review',actor='manager',subject='季岚',employee=entry['employee'],version=1,note='已核实')
        check=next(x for x in reviewed['reviews'] if x['month']==JAN and x['employee']==entry['employee'])
        self.api('publish',employee=entry['employee'],version=2,basis=check['basis'],confirmed=True)
        revised=self.api('rule_save',**dict(create,reference='DEMO-03',version=2))['result']
        self.assertEqual(revised['version'],3)
        with self.assertRaises(ValueError):self.api('weighted_result',**dict(entry,version=2))
        updated=self.api('weighted_result',**dict(entry,ruleId=revised['id'],version=2))
        check=next(x for x in updated['reviews'] if x['month']==JAN and x['employee']==entry['employee'])
        self.assertEqual(check['stage'],'scored')
        self.assertEqual(check['history'][-1]['ruleId'],one['id'])
        self.assertEqual(check['releases'][-1]['score'],'64.99')
        self.assertEqual(check['ruleId'],revised['id'])
        later=self.api('weighted_result',**dict(entry,month=FEB,ruleId=two['id']))['result']
        self.assertEqual(later['effective'],FEB+'-01')
        self.assertEqual(later['ruleId'],two['id'])

if __name__=='__main__':
    unittest.main()
