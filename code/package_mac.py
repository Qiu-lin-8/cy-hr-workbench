"""Build the Mac offline demo from pinned runtimes and vendored pure-Python packages."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

CODE = Path(__file__).resolve().parent
PROJECT = CODE.parent
RUNTIMES = PROJECT / 'work' / 'mac-build'
OUTPUT = PROJECT / 'output' / 'HR-Workbench-macOS-fusion068.zip'
LAUNCHER = CODE / 'start-mac.command'
SERVER = ('index.html', 'core.py', 'period_import.py', 'roster.py', 'server.py',
          'frappe_client.py', 'resume_batch.py', 'sales_sheet.py', 'local_asr.py', 'planner.py', 'accounts.py', 'bonus_sheet.py', 'local_store.py', 'local_examples.py',
          'standalone.py', 'frappe15/seed_modules.py', 'frappe15/workbench_actions.py')


def files():
    for item in SERVER:
        yield CODE / item
    for pattern in ('*.js', '*.css', 'frappe15/cy_hr/*.py'):
        yield from sorted(CODE.glob(pattern))
    for name, version in (('defusedxml', '0.7.1'), ('et_xmlfile', '2.0.0'), ('openpyxl', '3.1.5'), ('pypdf', '7.4.2')):
        dep = CODE / '.deps' / name
        metadata = dep.with_name(name+'-'+version+'.dist-info')
        if not (dep / '__init__.py').is_file() or not (metadata / 'METADATA').is_file():
            raise RuntimeError('Missing dependency: '+str(dep))
        yield from sorted(dep.rglob('*.py'))
        yield from sorted(p for p in metadata.rglob('*') if p.is_file() and
                          (p.name == 'METADATA' or p.name.upper().startswith(('LICENSE', 'LICENCE', 'COPYING', 'NOTICE'))))


def build(brand=False):
    launcher = LAUNCHER.read_bytes()
    if b'\r' in launcher or not launcher.startswith(b'#!/bin/bash\n'):
        raise ValueError('Expected Unix line endings for the launcher')
    OUTPUT.parent.mkdir(exist_ok=True)
    temp = OUTPUT.with_suffix('.zip.tmp')
    with ZipFile(temp, 'w') as package:
        def add(name, body, mode=0o644, compression=ZIP_DEFLATED):
            info = ZipInfo('HR-Workbench/'+name)
            info.create_system = 3
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = compression
            package.writestr(info, body)

        add('启动 HR工作台.command', launcher, 0o755)
        add('使用说明.txt', (CODE/'mac-readme.txt').read_bytes())
        for path in files():
            add('app/code/'+path.relative_to(CODE).as_posix(), path.read_bytes())
        add('app/assets/sky.svg',(PROJECT/'assets'/'sky.svg').read_bytes())
        add('app/assets/demo-resume-fangqing.pdf',(PROJECT/'assets'/'demo-resume-fangqing.pdf').read_bytes())
        if brand:
            add('app/assets/SUPOR-logo-orange.png', (PROJECT/'assets/SUPOR-logo-orange.png').read_bytes())
        for arch in ('aarch64', 'x86_64'):
            filename = f'cpython-3.11.15+20260623-{arch}-apple-darwin-install_only_stripped.tar.gz'
            body = (RUNTIMES/filename).read_bytes()
            digest = hashlib.sha256(body).hexdigest()
            if ('digest='+digest+'\n').encode() not in launcher:
                raise ValueError('Unexpected checksum: '+filename)
            add('app/runtime/'+arch+'.tar.gz', body, compression=ZIP_STORED)
    temp.replace(OUTPUT)
    print(OUTPUT, OUTPUT.stat().st_size, hashlib.sha256(OUTPUT.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--local-brand', action='store_true', help='Include the customer-specific local artwork')
    build(parser.parse_args().local_brand)
