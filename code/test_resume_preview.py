"""Synthetic, self-contained fixtures. No local resumes required."""
from io import BytesIO
import unittest
from zipfile import ZipFile

from resume_batch import preview


def _pdf():
    stream = b'BT /F1 11 Tf 24 740 Td (Email: test.resume@example.org) Tj ET'
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        b'<< /Length %d >>\nstream\n%s\nendstream' % (len(stream), stream),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    raw = b'%PDF-1.4\n'
    offsets = []
    for i,obj in enumerate(objects,1):
        offsets.append(len(raw))
        raw += b'%d 0 obj\n%s\nendobj\n' % (i,obj)
    xref = len(raw)
    raw += b'xref\n0 6\n0000000000 65535 f \n'
    for offset in offsets:
        raw += b'%010d 00000 n \n' % offset
    return raw+b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n' % xref


class PreviewTests(unittest.TestCase):
    def test_txt(self):
        for codec in ('utf-8-sig','gb18030'):
            item=preview('姓名：陈薇\n邮箱：cv@example.org'.encode(codec))
            self.assertEqual(item['name'],'陈薇')
            self.assertEqual(item['email'],'cv@example.org')

    def test_docx(self):
        stream=BytesIO()
        with ZipFile(stream,'w') as z:
            z.writestr('word/document.xml', """<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
            <w:body><w:p><w:r><w:t>姓名：</w:t></w:r><w:r><w:t>王林</w:t></w:r></w:p>
            <w:p><w:r><w:t>邮箱：cv@example.org</w:t></w:r></w:p></w:body></w:document>""")
        item=preview(stream.getvalue())
        self.assertEqual(item['name'],'王林')
        self.assertEqual(item['email'],'cv@example.org')

    def test_pdf(self):
        self.assertEqual(preview(_pdf())['email'],'test.resume@example.org')

    def test_bad_data(self):
        for blob in [b'',b'\0',b' \r\n ',b'%PDF-1.4\nempty',b'PK\x03\x04corrupt',
                     b'X'*6001,b'X'*2097153]:
            with self.assertRaises(ValueError):
                preview(blob)


if __name__=='__main__':
    unittest.main()
