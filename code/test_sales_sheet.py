import csv
import io
import unittest

import sales_sheet as ss


def source(*rows):
    data=io.StringIO()
    writer=csv.writer(data)
    writer.writerow(ss.COLUMNS)
    writer.writerows(rows)
    return data.getvalue().encode('utf-8-sig')


class SalesSheet(unittest.TestCase):
    row=['2026-12','豫西','主管X','XS01','炊具','100000','90000.12','87000','80000']

    def test_template(self):
        template=ss.preview(ss.example())
        self.assertEqual(len(template['rows']),4)
        self.assertEqual(sum(x['sales'] for x in template['rows']),330000)
        self.assertIsNone(template['rows'][2]['target'])
        self.assertIsNone(template['rows'][2]['prior'])

    def test_csv(self):
        row=ss.preview(source(self.row))['rows'][0]
        self.assertEqual(row['sales'],90000.12)
        self.assertEqual(row['employee'],'XS01')

    def test_incomplete_and_invalid(self):
        for col,val in [(0,'2026-13'),(1,'=2'),(3,''),(5,'-42'),(6,'0.001'),(8,'94000')]:
            raw=self.row.copy()
            raw[col]=val
            with self.assertRaisesRegex(ValueError,'第 2 行'):
                ss.preview(source(raw))
        with self.assertRaisesRegex(ValueError,'品类重复'):
            ss.preview(source(self.row,self.row))
        with self.assertRaisesRegex(ValueError,'月份不同'):
            ss.preview(source(self.row,['2026-11',*self.row[1:]]))

    def test_reject_formula(self):
        book=ss.load_workbook(io.BytesIO(ss.example()))
        book.active['G2']='=1234'
        with self.assertRaisesRegex(ValueError,'公式'):
            ss.preview(ss.saved(book))


if __name__=='__main__':
    unittest.main()
