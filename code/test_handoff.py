"""Boss-to-HR hand-off: source replacement must invalidate a live HR preview."""
from decimal import Decimal
from io import BytesIO
from tempfile import TemporaryDirectory
import unittest

from test_layout_flow import start, root
import test_ledger
import sales_sheet

MONTH = '2026-12'


def client(url,role,subject='',month=MONTH):
    # Keep independent sessions alive. Reusing one session to switch roles
    # would invalidate the ticket even when the actual handoff check is broken.
    api=test_ledger.Ledger()
    api.url=url
    api.token=api.post('/view',dict(role=role,subject=subject,month=month))['token']
    return api


def change_book(raw,month=MONTH,amount=115000):
    book=sales_sheet.load_workbook(BytesIO(raw))
    try:
        for cell in ('A2','A3','A4'):
            book.active[cell]=month
        book.active['G2']=amount
        return sales_sheet.saved(book)
    finally:
        book.close()


class Handoff(unittest.TestCase):
    def test_submission_return_replace_accept_restart(self):
        raw=sales_sheet.link_example()
        note='请核对郑州厨房电器的本月销售额'
        with TemporaryDirectory(dir=root/'work') as base:
            with start(base) as url:
                boss=client(url,'boss')
                hr=client(url,'hr')
                second_hr=client(url,'hr')
                team=[client(url,'manager','周岑'),client(url,'employee','0126')]
                initial=hr.flow(action='read')
                self.assertFalse(initial.get('ledger'))
                self.assertFalse(initial.get('handoff'))
                for api in [hr,*team]:
                    api.post('/sales-send',raw,403)
                client(url,'boss',month='2027-01').post('/sales-send',raw,400)
                client(url,'boss',month='2026-11').post('/sales-send',change_book(raw,'2026-11'),400)
                self.assertFalse(hr.flow(action='read').get('handoff'))
                sent=boss.post('/sales-send',raw)
                pending=sent['handoff']
                self.assertEqual((pending['stage'],pending['month'],pending['count'],pending['note']),
                                 ('pending',MONTH,3,''))
                self.assertTrue(pending['at'])
                self.assertNotIn('sheet',pending)
                first_id=pending['id']
                self.assertTrue(first_id)
                self.assertFalse(sent.get('ledger'))
                boss.post('/sales-send',raw,400)
                inbox=dict(id=first_id)
                for api in [boss,*team]:
                    api.post('/ledger-inbox',inbox,403)
                    api.post('/ledger-return',dict(inbox,note=note),403)
                for api in team:
                    self.assertFalse(api.flow(action='read').get('handoff'))
                self.assertFalse(client(url,'hr',month='2027-01').flow(action='read').get('handoff'))
                current=hr.flow(action='read')
                self.assertEqual(current['handoff']['id'],first_id)
                self.assertEqual(current['reviews'],initial['reviews'])
                hr.post('/ledger-preview',raw,400)
                second_hr.post('/ledger-return',dict(inbox,note='   '),400)
                print('PASS sender, month, scope, duplicate check, no premature posting',flush=True)

                preview=hr.post('/ledger-inbox',inbox)
                self.assertTrue(preview['ready'])
                self.assertEqual(preview['rows'],sales_sheet.preview(raw)['rows'])
                self.assertEqual(preview['items'][0]['score'],'95.75')
                second_hr.post('/ledger-return',dict(inbox,note=note))
                receipt=boss.flow(action='read')['handoff']
                self.assertEqual((receipt['stage'],receipt['note']),('returned',note))
                self.assertFalse(hr.flow(action='read').get('ledger'))
                corrected=change_book(raw,amount=114000)
                replaced=boss.post('/sales-send',corrected)['handoff']
                self.assertEqual(replaced['stage'],'pending')
                self.assertNotEqual(replaced['id'],first_id)
                second_hr.post('/ledger-inbox',inbox,400)
                second_hr.post('/ledger-return',dict(inbox,note=note),400)

                def commit(batch,status=200):
                    return hr.post('/ledger-commit',dict(confirmed=True,reference='HANDOFF-DEMO',ticket=batch['ticket']),status)

                commit(preview,400)
                after=hr.flow(action='read')
                self.assertFalse(after.get('ledger'))
                self.assertEqual(after['reviews'],initial['reviews'])
                self.assertEqual(after['handoff']['stage'],'pending')
                print('PASS returned note, resubmission, invalidated prior preview across two active HR sessions',flush=True)

                fresh=hr.post('/ledger-inbox',dict(id=replaced['id']))
                self.assertTrue(fresh['ready'])
                self.assertEqual(fresh['rows'],sales_sheet.preview(corrected)['rows'])
                self.assertEqual(Decimal(fresh['items'][0]['sales']),Decimal(189000))
                self.assertNotEqual(fresh['items'][0]['score'],preview['items'][0]['score'])
                accepted=commit(fresh)
                self.assertEqual(accepted['handoff']['stage'],'accepted')
                self.assertEqual(accepted['ledger']['rows'],fresh['rows'])
                self.assertEqual(accepted['ledger']['version'],1)
                self.assertEqual(accepted['ledger']['handoffId'],replaced['id'])
                self.assertEqual(len(accepted['ledger']['progress']),2)
                self.assertEqual(accepted['result']['changed'],2)
                self.assertEqual(boss.flow(action='read')['handoff']['stage'],'accepted')
                commit(fresh,400)
                for api in team:
                    state=api.flow(action='read')
                    self.assertFalse(state.get('handoff'))
                    self.assertFalse(state.get('ledger'))
                print('PASS HR confirmation, corrected category rows, two employees, no ticket reuse',flush=True)

            with start(base) as url:
                client(url,'boss').post('/sales-send',corrected,400)
                for role in ('hr','boss'):
                    state=client(url,role).flow(action='read')
                    self.assertEqual(state['handoff']['stage'],'accepted')
                    self.assertEqual(state['handoff']['id'],replaced['id'])
                    self.assertEqual(state['ledger']['version'],1)
                    self.assertEqual(state['ledger']['rows'],fresh['rows'])
                self.assertEqual(client(url,'hr').flow(action='read')['reviews'],accepted['reviews'])
                print('PASS process restart preserves ledger, status and monthly reviews',flush=True)


if __name__=='__main__':
    unittest.main()
