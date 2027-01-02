"""Extract preview text in memory. Parsing never creates an applicant or stores the file."""
from io import BytesIO
import re
import subprocess
import sys
from xml.etree import ElementTree
from zipfile import ZipFile, BadZipFile

LIMIT = 2 * 1024 * 1024
TEXT_LIMIT = 6000


def _docx(raw):
    try:
        with ZipFile(BytesIO(raw)) as z:
            part = z.getinfo('word/document.xml')
            if part.file_size > 4 * LIMIT:
                raise ValueError('Word 文档解压后过大，请另存为纯文本')
            data = z.read(part)
        if b'<!' in data or b'\0' in data:
            raise ValueError('请使用标准 UTF-8 DOCX 或 TXT 文件')
        root = ElementTree.fromstring(data)
    except (KeyError, BadZipFile, RuntimeError, ElementTree.ParseError, LookupError) as exc:
        raise ValueError('无法读取 DOCX，请确认文件完好且未加密') from exc
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    return '\n'.join(''.join(t.text or '' for t in p.iter(ns+'t')) for p in root.iter(ns+'p'))


def _pdf(raw):
    # Bound processing time even for malformed documents. No network or temporary files.
    try:
        child = subprocess.run([sys.executable, '-I', '-S', '-B', __file__], input=raw,
                               capture_output=True, timeout=9, check=False,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError('PDF 解析超时，请改用 DOCX 或 TXT') from exc
    if child.returncode == 3:
        raise ValueError('本机缺少 PDF 解析组件，请改用 DOCX 或 TXT')
    if child.returncode == 4:
        raise ValueError('PDF 超过 10 页，请先整理为文字简历')
    if child.returncode:
        raise ValueError('无法读取 PDF，请确认文件完好且未加密')
    return child.stdout.decode('utf-8')


def preview(raw):
    if not 0 < len(raw) <= LIMIT:
        raise ValueError('简历不能为空，单份不超过 2 MB')
    if raw.startswith(b'%PDF-'):
        text = _pdf(raw)
    elif raw.startswith(b'PK\x03\x04'):
        text = _docx(raw)
    else:
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                text = raw.decode('gb18030')
            except UnicodeDecodeError as exc:
                raise ValueError('请上传 TXT、DOCX 或文字版 PDF') from exc
    if re.search(r'[\x00-\x08\x0b\x0e-\x1f]', text):
        raise ValueError('文件含有不可读内容，请另存为 UTF-8 TXT')
    cleaned = '\n'.join(s.strip() for s in text.splitlines() if s.strip())
    if not cleaned:
        raise ValueError('没有识别到正文，扫描件请先转为文字')
    if len(cleaned)>TEXT_LIMIT:
        raise ValueError(f'正文超过 {TEXT_LIMIT} 字，请精简后再导入')
    name = re.search(r'(?:姓名|名字|Name)\s*[：:]?\s*([\u3400-\u9fff·]{2,12}|[A-Za-z][A-Za-z .-]{1,28})', cleaned, re.I)
    email = re.search(r'[a-z0-9][a-z0-9._+-]*@[a-z0-9.-]+\.[a-z]{2,}', cleaned, re.I)
    return dict(name=name[1].strip() if name else '', email=email[0] if email else '', text=cleaned)


def original_file(name, encoded):
    import base64
    import hashlib
    from pathlib import PurePath
    if not isinstance(name, str) or not 1 <= len(name) <= 160 or any(c in name for c in '/\\<>\r\n\0'):
        raise ValueError('请使用有效的简历文件名')
    if not isinstance(encoded, str) or len(encoded) > 4*((LIMIT+2)//3):
        raise ValueError('原始简历单份不超过 2 MB')
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError('原始简历数据无效，请重新选择') from exc
    suffix = PurePath(name).suffix.lower()
    kind = 'pdf' if raw.startswith(b'%PDF-') else 'docx' if raw.startswith(b'PK\x03\x04') else 'txt'
    if suffix != '.'+kind:
        raise ValueError('简历文件扩展名与实际内容不符')
    parsed = preview(raw)
    return dict(name=name, kind=kind, size=len(raw), digest=hashlib.sha256(raw).hexdigest(),
                text=parsed['text'], content=encoded)


if __name__ == '__main__':
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent/'.deps'))
    try:
        from pypdf import PdfReader
    except ImportError:
        sys.exit(3)
    pdf = PdfReader(BytesIO(sys.stdin.buffer.read(LIMIT+1)))
    if pdf.is_encrypted:
        sys.exit(2)
    if len(pdf.pages)>10:
        sys.exit(4)
    content = '\n'.join((page.extract_text() or '')[:TEXT_LIMIT+1] for page in pdf.pages)
    sys.stdout.buffer.write(content.encode('utf-8'))
