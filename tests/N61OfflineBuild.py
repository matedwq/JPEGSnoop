#!/usr/bin/env python3
"""Build from the isolated source ZIP and audit the product and its actual archives."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from N01DependencyCensus import pe_imports
import N43Media as media
import N51Admission as pressure
from N52NativeProfile import no_external, check_compile
from N61OfflineSource import verify
from P6NativeProductPgo import (ROOT, info, load, save, manifest, run, build_mode,
                               dependency_evidence, retained_profile_link_options)
from P7OrdinaryProductUi import verify_version
from P8CleanSource import compiler_closure
from P13ReachabilityCensus import parse_map


def extraction_root(temp):
    # TEMP can be an 8.3 path on Windows. CMake records its spelling while
    # MSVC may expand it for only a subset of /showIncludes. Pass the actual
    # long name to every producer before collecting any dependency evidence.
    parent=Path(temp)
    canonical=parent.resolve(strict=True)
    assert canonical.is_dir() and canonical.samefile(parent)
    assert not any(canonical.iterdir())
    return canonical/'production'


def disabled(root):
    # Two independent controls. A restored archive in the checkout must
    # not be able to satisfy the isolated build.
    assert not (root/'Restore_WebP.ps1').exists()
    assert not list((root/'third_party').rglob('*.lib'))
    assert not (root/'tests').exists()


def exercise(out,arch):
    with tempfile.TemporaryDirectory() as scratch:
        path=Path(scratch)
        expected=media.prepare(path)
        before=manifest(path)
        suffix='' if arch=='portable' else '.exe'
        subprocess.run([out/'build'/('N43MediaTest'+suffix),path],timeout=360,check=True)
        shutil.copyfile(path/'trace.jsonl',out/'trace.jsonl')
        assert manifest(path)==dict(before,**{'trace.jsonl':info(out/'trace.jsonl')})
    pressure.run(out/'build',arch,out/'admission')
    media.damage.run(out/'build'/('N43MediaTest'+suffix),out/'damage',arch)
    return media.inspect(out,expected,arch)


def probes(out,arch,root,inputs):
    # Link the observers separately against the very same application
    # archives. The shipped GUI never includes any test entry point.
    build=out/'build'
    if arch=='portable':
        libraries=sorted(build.rglob('libJpegsnoop*.a'))
    else:
        libraries=sorted(build/k for k in inputs if k.endswith('.lib'))
        for lib in libraries:
            assert inputs[lib.relative_to(build).as_posix()]==info(lib)
    assert len(libraries)==8,libraries
    test=root.parent/'probes'
    test.mkdir()
    # A private include tree, with precisely the headers from the archive.
    shutil.copytree(root/'source',test/'source')
    suite=test/'tests'
    suite.mkdir()
    for name in ('N43MediaTest.cpp','N51AdmissionTest.cpp','P51Report.h'):
        shutil.copyfile(ROOT/'tests'/name,suite/name)
    for name in ('N43MediaTest','N51AdmissionTest'):
        src=suite/(name+'.cpp')
        if arch=='portable':
            command=['c++','-O2','-std=c++23','-Wall','-Wextra','-Werror','-DNDEBUG','-DUNICODE',
                     '-D_UNICODE','-DNOMINMAX','-DJPEGSNOOP_NATIVE_VERIFICATION',src,
                     '-o',build/name,'-Wl,--start-group',*libraries,'-Wl,--end-group','-pthread']
        else:
            command=['cl','/nologo','/std:c++latest','/O2','/EHsc','/MT','/W4','/WX',
                     '/utf-8','/permissive-','/fp:precise','/DNDEBUG','/DUNICODE','/D_UNICODE',
                     '/DNOMINMAX','/DJPEGSNOOP_NATIVE_VERIFICATION',src,*libraries,
                     '/Fo'+str(build/(name+'.obj')),'/Fe'+str(build/(name+'.exe')),'/link',
                     '/LTCG','/OPT:REF','/OPT:ICF','ole32.lib','advapi32.lib','psapi.lib',
                     'shell32.lib','shlwapi.lib','user32.lib','gdi32.lib','uuid.lib']
        run(command,out/(name+'.log'),cwd=build)
    return exercise(out,arch)


def link(out,arch,root):
    if arch=='portable':
        run(['cmake','-S',root/'source/native_runtime','-B',out/'build','-G','Ninja',
             '-DCMAKE_BUILD_TYPE=Release','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON'],
            out/'configure.log',cwd=root)
        run(['cmake','--build',out/'build','--parallel','3'],out/'build.log',cwd=root)
        return {},{}
    from P44NativeProductResources import inspect
    assert os.environ['RUNNER_ARCH'].casefold()==arch.casefold()
    exe,commands,inputs=build_mode(out,'OFF',out/'unused.pgd',root,arch)
    assert list(exe.parent.glob('*.exe'))==[exe] and not list(exe.parent.glob('*.dll'))
    shutil.copyfile(exe,out/'JPEGsnoop.exe')
    inspect(exe,arch,out/'admission-pe.json')
    dependency_evidence(exe,out/'OFF-product.map',out/'OFF-build.log',arch,out/'link.json')
    closure=compiler_closure(commands,(out/'OFF-dependencies.txt').read_text(encoding='utf-8-sig'))
    save(out/'closure.json',closure)
    check_compile(commands,arch)
    assert not list(out.rglob('*.pgd'))
    return inputs,dict(exe=info(exe),closure=info(out/'closure.json'))


def check_link(out,arch,report):
    exe=out/'JPEGsnoop.exe'
    verify_version(exe,report['version'])
    admission=load(out/'admission-pe.json')
    dependency=load(out/'link.json')
    assert admission['arch']==arch==dependency['arch'] and admission['status']=='PASS'
    assert info(exe)==admission['exe']==dependency['exe']
    imports=pe_imports(exe.read_bytes(),{'x64':0x8664,'ARM64':0xaa64}[arch])
    assert not imports['delay_import_dlls'] and imports['normal_import_dlls']
    assert {n.casefold() for n in imports['normal_import_dlls']}=={n.casefold() for n in admission['imports']}
    no_external(imports['normal_import_dlls'])
    assert dependency['map']==info(out/'OFF-product.map')
    assert dependency['link_log']==info(out/'OFF-build.log')
    segments,symbols=parse_map((out/'OFF-product.map').read_text(encoding='utf-8-sig'))
    assert segments and len(symbols)>100 and not any(s['family']=='mfc_atl' for s in symbols)
    assert dependency['modules']==sorted({s['module'] for s in symbols})
    no_external(dependency['modules'])
    no_external(load(out/'OFF-inputs.json'))
    for suffix in ('commands.txt','responses.txt','dependencies.txt','build.log'):
        no_external((out/('OFF-'+suffix)).read_text(encoding='utf-8-sig').splitlines())
    cache=(out/'OFF-cache.txt').read_text(encoding='utf-8-sig').splitlines()
    assert {'JPEGSNOOP_NATIVE_VERIFICATION:BOOL=ON','JPEGSNOOP_RUNTIME_TESTS:BOOL=OFF',
            'JPEGSNOOP_WEBP_SIMD:BOOL=ON','JPEGSNOOP_PGO_MODE:STRING=OFF'}<=set(cache)
    database,=[line.split('=',1)[1] for line in cache if line.startswith('JPEGSNOOP_PGO_DATABASE:FILEPATH=')]
    retained_profile_link_options(out,'OFF',arch,database)
    commands=load(out/'OFF-compiler.json')
    check_compile(commands,arch)
    closure=compiler_closure(commands,(out/'OFF-dependencies.txt').read_text(encoding='utf-8-sig'))
    assert closure==load(out/'closure.json')
    used=set(closure['translation_units']+closure['headers'])
    assert used<=report['files'].keys(),used-report['files'].keys()
    return dict(exe=info(exe),closure=info(out/'closure.json')),used


def build(clean,out,arch):
    report=verify(clean)
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=os.environ.get('RUNNER_TEMP')) as temp:
        root=extraction_root(temp)
        with zipfile.ZipFile(clean/('JPEGsnoop-'+report['version']+'-source.zip')) as z:
            z.extractall(root)
        assert root.resolve(strict=True)==root
        disabled(root)
        original=manifest(clean/'source')
        assert original==manifest(root)
        inputs,image=link(out,arch,root)
        checks=probes(out,arch,root,inputs)
        assert manifest(root)==original
        disabled(root)
    assert verify(clean)==report
    save(out/'offline.json',dict(arch=arch,manifest=info(clean/'manifest.json'),
        archive=report['archive'],commit=report['commit'],media=checks,product=image,release_ready=False))
    print(arch,checks,image)


def cross(clean,root):
    report=verify(clean)
    corpus=media.prepare(None)
    used=set()
    results={}
    for arch in ('portable','x64','ARM64'):
        out=root/('n11-'+arch)
        image={}
        if arch!='portable':
            image,seen=check_link(out,arch,report)
            used.update(seen)
        checks=media.inspect(out,corpus,arch)
        if results:
            assert checks==results['portable']['media']
        row=load(out/'offline.json')
        assert row==dict(arch=arch,manifest=info(clean/'manifest.json'),archive=report['archive'],
            commit=report['commit'],media=checks,product=image,release_ready=False)
        results[arch]=row
    pressure.cross(root)
    sources={k for k in report['files'] if k.endswith(('.cpp','.rc')) and '/patches/' not in k}
    assert sources-used=={'source/build-tools/NativeUiResourceGenerator.cpp'},sorted(sources-used)
    save(root/'offline-cross.json',dict(status='PASS',results=results,
        compiled_sources=sorted(sources),used=sorted(used),audit=report['audit'],release_ready=False))
    print('PASS three native dispatch traces, two independently checked ordinary images, one clean archive')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['x64','ARM64','portable','cross'])
    parser.add_argument('clean',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    if args.action=='cross':
        cross(args.clean.resolve(),args.out.resolve())
    else:
        build(args.clean.resolve(),args.out.resolve(),args.action)
