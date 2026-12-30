#!/usr/bin/env python3
"""Exercise the production projection, including failures of the source audit."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

from N61OfflineSource import RECOVERY, ROOT, scan, verify
from N61OfflineBuild import extraction_root
from P8CleanSource import compiler_closure


def path_controls():
    with tempfile.TemporaryDirectory() as temp:
        base=Path(temp).resolve()
        parent=base/'runneradmin'
        parent.mkdir()
        alias=base/'RUNNER~1'
        alias.symlink_to(parent,target_is_directory=True)
        assert extraction_root(alias)==parent/'production'
        (parent/'foreign.h').write_bytes(b'x')
        try:
            extraction_root(alias)
        except AssertionError:
            pass
        else:
            raise AssertionError('nonempty production staging area')
    # The original two-spelling trace must still fail. A similar sibling
    # directory and a parent escape are not project header dependencies.
    root='C:/Users/runneradmin/Temp/production'
    tools=['C:/VS/VC/Tools/MSVC/14.52/bin/Hostarm64/arm64/cl.exe',
           'C:/Windows Kits/10/bin/10.0/arm64/rc.exe']
    rows=[dict(file=f'{root}/source/{i}.cpp',directory='D:/build',
               command=f'"{tools[i%2]}" /c test',output=f'{i}.obj') for i in range(42)]
    def inspect(header):
        deps=''.join(f'{i}.obj: #deps 1, deps mtime 32 (VALID)\n    {header}\n' for i in range(42))
        return compiler_closure(rows,deps)
    name='/source/native_codecs/upstream/apng.hpp'
    assert inspect(root+name)['headers']==[name[1:]]
    for other in (root.replace('runneradmin','RUNNER~1'),root+'-external',root+'/../outside'):
        try:
            inspect(other+name)
        except AssertionError as exc:
            assert exc.args[0][0]=='external non-SDK dependency'
        else:
            raise AssertionError('unbound source path')


def preprocessed(root, name):
    return subprocess.check_output(['c++','-std=c++23','-E','-P','-DNDEBUG',
        '-DUNICODE','-D_UNICODE','-DNOMINMAX','-DJPEGSNOOP_NATIVE_VERIFICATION',name],cwd=root)


def negative(source,files):
    # Operate on a separate tree. No changes to the release source are allowed.
    with tempfile.TemporaryDirectory() as temp:
        copied=Path(temp)/'source'
        shutil.copytree(source,copied)
        for name,injection in [
            ('BuildNativeProduct.ps1','Invoke-WebRequest "https://example.invalid"'),
            ('BuildNativeProduct.ps1','& ./Restore_WebP.ps1'),
            ('source/CameraRawRecovery.cpp','#include <wincodec.h>'),
            ('source/ExtraImageRecovery.cpp','LoadLibraryExW(other, nullptr, 0);'),
            ('source/HeifAvifRecovery.cpp','heif_context_alloc();'),
            ('source/JpegRepair.cpp','CoCreateInstance(clsid, nullptr, ctx, iid, obj);'),
            ('source/WebpRecovery.cpp','WebPDecodeRGBA(p, n, &w, &h);'),
            ('source/native_runtime/CMakeLists.txt','target_link_libraries(Test PRIVATE libwebp.lib)'),
            ('source/native_ui/CMakeLists.txt','include(FetchContent)')]:
            file=copied/name
            raw=file.read_bytes()
            file.write_bytes(raw+b'\n'+injection.encode()+b'\n')
            try:
                scan(copied,files)
            except AssertionError:
                pass
            else:
                raise AssertionError(('unreported dependency',name,injection))
            finally:
                file.write_bytes(raw)


def parity(out):
    path_controls()
    report=verify(out)
    for name in sorted(RECOVERY):
        a=preprocessed(ROOT,name)
        b=preprocessed(out/'source',name)
        assert a==b,(name,len(a),len(b))
    negative(out/'source',report['files'])
    verify(out)
    print('PASS all eight native preprocessor streams and nine rejection controls')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parity(parser.parse_args().root.resolve())
