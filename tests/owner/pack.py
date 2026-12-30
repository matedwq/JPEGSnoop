"""Assemble an offline test kit, kept separate from any single-EXE release."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from owner import ARCH, HERE, PUBLIC, ROLES, binary, binding, identity

RUNTIME = {
    'AMD64': (11441267, '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38'),
    'ARM64': (10813980, '7b58787a047b400edbfcb539aa3cdb4e2ed77bf0f22cae42b7c01cedd7dd6614')}
ROOT = HERE.parents[1]
sys.path.insert(0,str(ROOT/'tests'))
from P7OrdinaryProductUi import verify_version
NOTICES = ('LICENSE.txt','source/native_codecs/LICENSE','source/native_media/LICENSE',
           'source/native_codecs/THIRD_PARTY_NOTICES.txt',
           'third_party/libwebp/COPYING','third_party/libwebp/PATENTS')


def assemble(destination,assets,exe,arch,version,commit):
    assert __debug__ and not destination.exists()
    verify_version(exe,version)
    runtime = assets/('python-3.13.17-embed-'+arch.lower()+'.zip')
    assert identity(runtime) == RUNTIME[arch]
    historical = 'x64' if arch=='AMD64' else arch
    product = destination/'product'
    product.mkdir(parents=True)
    for v,role,expected in zip(('1.8.6.6','1.8.6.9'),ROLES[:2],PUBLIC[arch],strict=True):
        path = assets/f'JPEGsnoop-{v}-{historical}.exe'
        assert binary(path,arch) == expected
        verify_version(path,v)
        shutil.copyfile(path,product/(role+'.exe'))
    size,digest = binary(exe,arch)
    shutil.copyfile(exe,product/'candidate.exe')
    assert version=='1.8.7'
    qualification=json.loads((exe.parent/'qualification.json').read_bytes())
    assert qualification['version']==version and qualification['commit']==commit
    assert qualification['status']=='AUTOMATED_GATES_PASSED_PENDING_OWNER'
    assert qualification['release_ready'] is False and qualification['published'] is False
    product_record=qualification['products'][historical]
    assert product_record['filename']==exe.name and product_record['public_architecture']==arch
    assert product_record['identity']==dict(bytes=size,sha256=digest)
    assert product_record['optimization']=='PGO' and product_record['decision']=='PGO_RUNTIME_ELIGIBLE'
    info = dict(arch=arch,stage='QUALIFICATION',version=version,bytes=size,sha256=digest,commit=commit)
    (product/'public.json').write_text(json.dumps(info,indent=2)+'\n',encoding='ascii')
    assert binding(product) == info
    with zipfile.ZipFile(runtime) as z:
        assert z.testzip() is None
        assert 'LICENSE.txt' in z.namelist()
        assert all(Path(k).name==k and ':' not in k and '\\' not in k for k in z.namelist())
        z.extractall(destination/'runtime')
    for name in ('desktop.py','inventory.py','owner.py'):
        shutil.copyfile(HERE/name,destination/'runtime'/name)
    for name in NOTICES:
        target = destination/'licenses'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,target)
    for name,args in [('Start',''),('DPI',' --dpi')]:
        script = ('@echo off\nsetlocal\ncd /d "%~dp0" || exit /b 1\n'
                  'runtime\\python.exe -X utf8 -I -B runtime\\owner.py'+args+'\n'
                  'set "code=%errorlevel%"\npause\nexit /b %code%\n')
        (destination/(name+'.cmd')).write_bytes(script.replace('\n','\r\n').encode('ascii'))
    readme = (HERE/'README.ru.md').read_text(encoding='utf-8')
    source = 'https://github.com/matedwq/JPEGSnoop/tree/'
    readme += f'\nИсходный код проверяемой сборки и проверяющей программы\n\n{source}{commit}\n'
    for tag in ['v1.8.6.6','v1.8.6.9']:
        readme += f'\n{source}{tag}\n'
    readme += '\nhttps://www.python.org/ftp/python/3.13.17/'+runtime.name+'\n'
    (destination/'README.txt').write_text(readme,encoding='utf-8-sig')
    print('Verified kit for',info)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('assets',type=Path)
    p.add_argument('candidate',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('arch',choices=ARCH)
    args = p.parse_args()
    version = (ROOT/'VERSION.txt').read_text(encoding='utf-8-sig').split()[0]
    commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    assemble(args.folder,args.assets,args.candidate,args.arch,version,commit)
