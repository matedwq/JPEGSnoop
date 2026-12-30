#!/usr/bin/env python3
"""Prepare and verify the isolated production tree with no restoration step."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import subprocess
import zipfile

from N01DependencyCensus import STABLE
from N02VersionPolicy import numeric_version
from P8CleanSource import ROOT, info, save, verify as verify_archive

# The development branch still runs both controls. Resolve only the reviewed
# selectors below for publication. Preserve Windows / portable, ISA and all
# other preprocessor decisions, including their nesting and exact source bytes.
RECOVERY = {'source/'+stem+'.cpp' for stem in (
    'CameraRawRecovery','ExtraImageRecovery','HeifAvifRecovery','JpegIntegrity',
    'JpegRepair','PngRecovery','TiffDngRecovery','WebpRecovery')}
RUNTIME = 'source/native_runtime/CMakeLists.txt'
CODECS = 'source/native_codecs/CMakeLists.txt'
REMOVED = {'Restore_WebP.ps1','source/HeifBuiltinDecoder.h','source/HeifBuiltinDecoder.cpp'}
LEGAL = {'third_party/libwebp/COPYING','third_party/libwebp/PATENTS'}
GENERATED = {'README.md', '.gitignore'}
OPTIONS = {
    '#ifdef JPEGSNOOP_NATIVE_VERIFICATION': True,
    '#ifndef JPEGSNOOP_NATIVE_VERIFICATION': False,
    '#if defined(_WIN32) || defined(JPEGSNOOP_NATIVE_VERIFICATION)': True,
    '#ifdef WEBP_BUNDLED_CODEC': False,
}


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)


def active_text(raw):
    result=[]
    stack=[]
    active=True
    for line in raw.splitlines(keepends=True):
        directive=line.strip()
        if directive == '#if !defined(_WIN32) && !defined(WEBP_BUNDLED_CODEC)':
            line=line.replace(directive,'#ifndef _WIN32')
            directive=line.strip()
        tag=re.match(r'^\s*#\s*(if|ifdef|ifndef|else|elif|endif)\b',line)
        if tag:
            tag=tag[1]
            if tag in ('if','ifdef','ifndef'):
                decision=OPTIONS.get(directive)
                stack.append((active,decision))
                if decision is not None:
                    active=active and decision
                    continue
            else:
                parent,decision=stack[-1]
                if tag=='endif':
                    stack.pop()
                    active=parent
                    if decision is not None:
                        continue
                elif decision is not None:
                    # Only #elif in a removed sub-tree may be discarded.
                    if tag=='elif':
                        assert not parent
                    active=parent and not decision
                    continue
        if active:
            result.append(line)
    assert not stack and active
    body=''.join(result)
    assert 'JPEGSNOOP_NATIVE_VERIFICATION' not in body and 'WEBP_BUNDLED_CODEC' not in body
    return body


def cmake_clean(name,body):
    if name==CODECS:
        section='if(JPEGSNOOP_CODEC_TESTS)\n'
        assert body.count(section)==1 and body.endswith('endif()\n')
        return body.split(section)[0].replace(
            'option(JPEGSNOOP_CODEC_TESTS "Build the isolated P5.1 tests (no product integration)" ON)\n','')
    assert name==RUNTIME
    def span(start,end,replacement):
        nonlocal body
        assert body.count(start)==1 and body.count(end)==1
        a=body.index(start)
        b=body.index(end,a)
        body=body[:a]+replacement+body[b:]
    span('option(JPEGSNOOP_NATIVE_VERIFICATION', 'set(JPEGSNOOP_CODEC_TESTS OFF', '''set(JPEGSNOOP_NATIVE_VERIFICATION ON CACHE BOOL "Only the native verifier is available" FORCE)
set(JPEGSNOOP_RUNTIME_TESTS OFF CACHE BOOL "Production source" FORCE)
''')
    span('if(JPEGSNOOP_NATIVE_VERIFICATION)\n  target_compile_definitions',
         'target_compile_definitions(JpegsnoopRecoveryModules PRIVATE NDEBUG',
         '''target_compile_definitions(JpegsnoopRecoveryModules PUBLIC JPEGSNOOP_NATIVE_VERIFICATION)
if(WIN32)
  target_link_libraries(JpegsnoopRecoveryModules PUBLIC ole32)
endif()
''')
    span('# This probe exercises ownership composition only;', 'add_library(JpegsnoopNativeRuntime STATIC','')
    return body


def product_bytes(name):
    data=(ROOT/name).read_bytes()
    if name in RECOVERY:
        return active_text(data.decode()).encode()
    if name in (RUNTIME,CODECS):
        return cmake_clean(name,data.decode()).encode()
    return data


def version():
    versions=re.findall(r'^#define\s+VERSION_STR\s+L"([^"]+)"$',
        (ROOT/'source/native_forensic/Definitions.h').read_text(encoding='utf-8-sig'),re.M)
    value,=versions
    fixed=','.join(map(str,numeric_version(value)))
    rc=(ROOT/'source/NativeJPEGsnoop.rc').read_text(encoding='utf-8-sig')
    for key in ('FILEVERSION','PRODUCTVERSION'):
        assert re.findall(r'^\s*'+key+r'\s+([\d,]+)\s*$',rc,re.M)==[fixed]
    for key in ('FileVersion','ProductVersion'):
        assert rc.count(f'VALUE "{key}", "{value}"')==1
    for arch in ('AMD64','ARM64'):
        assert rc.count(f'JPEGsnoop-{value}-{arch}.exe')==2
    assert 'JPEGsnoop Modern x64' not in rc
    return value


def file_set():
    assert git('rev-parse',STABLE+'^{tree}').decode().strip()=='a1aabeb098b54f5fd6a9af9785d2a705f48ab370'
    stable=set(git('ls-tree','-r','--name-only','-z',STABLE).decode().split('\0'))-{''}
    assert len(stable)==222 and REMOVED | LEGAL <= stable
    retained=stable-REMOVED-{n for n in stable if n.startswith('third_party/') and n not in LEGAL}
    paths=set(git('ls-files','-z').decode().split('\0'))-{''}
    added={'source/RepairVerification.h'}
    for name in paths-stable:
        if name.startswith(('source/native_media/','source/native_app/','source/native_codecs/')):
            if name.endswith(('.md','.vcxproj')):
                continue
            assert name.endswith(('.h','.hpp','.cpp','.inc','.patch','.json','.cmake','CMakeLists.txt','LICENSE'))
            added.add(name)
    assert (retained-GENERATED)|added <= paths
    return retained|added


def generated(name,v):
    if name=='.gitignore':
        return b'/_native_product/\n/out/\n'
    assert name=='README.md'
    return (ROOT/'tests/N61SourceReadme.md').read_bytes().replace(b'@VERSION@',v.encode())


def payload(name,v):
    return generated(name,v) if name in GENERATED else product_bytes(name)


def scan(folder,files):
    from N52NativeProfile import no_external
    assert not REMOVED & set(files)
    assert {n for n in files if n.startswith('third_party/')}==LEGAL
    loaders=[]
    routes=[]
    for name in sorted(files):
        p=folder/name
        assert p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(folder.resolve())
        assert p.suffix.lower() not in ('.lib','.dll','.exe','.zip','.gz','.o','.obj','.pdb')
        if name in LEGAL or '/patches/' in name:
            continue
        no_external([name])
        if name.endswith(('.ps1','.cmake','.vcxproj','CMakeLists.txt')):
            text=p.read_text(encoding='utf-8-sig')
            assert not re.search(r'(?i)(FetchContent|ExternalProject|file\s*\(\s*DOWNLOAD|Invoke-WebRequest|Start-BitsTransfer|DownloadFile|curl\.exe|\.\./tests/)',text),name
            no_external(text.splitlines())
        if name.endswith(('.h','.hpp','.cpp','.inc','.inl','.rc')):
            code=p.read_text(encoding='utf-8-sig')
            for line in code.splitlines():
                statement=line.split('//',1)[0].strip()
                no_external([statement])
                assert not re.search(r'(?i)\b(IWIC\w+|CLSID_WIC\w*|wincodec\.h|WEBP_BUNDLED_CODEC|WebPDecode\w*|WebPDemux\w*|heif_context_\w*)\b',statement),(name,statement)
                if re.search(r'\b(LoadLibrary\w*|GetProcAddress|CoCreateInstance\w*|CoGetClassObject|dlopen|dlsym)\s*\(',statement):
                    loaders.append([name,statement])
            if name in RECOVERY and 'mediaapp::VerifyMedia(' in code:
                assert code.count('mediaapp::VerifyMedia(')==1
                routes.append(name)
    assert set(routes)==RECOVERY-{'source/JpegRepair.cpp'}
    assert loaders==[
        ['source/native_ui/Application.cpp','const HMODULE module = LoadLibraryExW(server.data(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);'],
        ['source/native_ui/Application.cpp','const FARPROC entry = GetProcAddress(module, "DllGetClassObject");'],
        ['source/native_ui/Application.cpp','HRESULT result = CoCreateInstance(save ? CLSID_FileSaveDialog : CLSID_FileOpenDialog, nullptr,'],
        ['source/native_ui/MainFrame.cpp','richEditModule_ = LoadLibraryExW(L"Msftedit.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);']],loaders
    return dict(native_recovery_calls=routes,desktop_integration=loaders)


def bind(report):
    v=version()
    assert report['status']=='PREPARED_NOT_QUALIFIED' and not report['release_ready']
    assert report['version']==v and report['numeric_version']==list(numeric_version(v))
    assert report['commit']==git('rev-parse','HEAD').decode().strip()
    assert set(report['files'])==file_set()
    assert report['stable']==STABLE
    for name,record in report['files'].items():
        assert info(payload(name,v))=={k:record[k] for k in ('bytes','sha256')},name
        if name not in GENERATED:
            assert record['development']==info((ROOT/name).read_bytes()),name


def verify(out):
    report=verify_archive(out)
    bind(report)
    assert report['audit']==scan(out/'source',report['files'])
    assert report['archive']==info((out/f"JPEGsnoop-{report['version']}-source.zip").read_bytes())
    return report


def prepare(out):
    v=version()
    out.mkdir(parents=True,exist_ok=False)
    source=out/'source'
    files={}
    for name in sorted(file_set()):
        data=payload(name,v)
        record=info(data)
        if name in GENERATED:
            reason='clean release build documentation'
        else:
            record['development']=info((ROOT/name).read_bytes())
            reason='native production selection' if name in RECOVERY|{RUNTIME,CODECS} else 'verbatim production input or notice'
        record['reasons']=[reason]
        dest=source/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
        files[name]=record
    audit=scan(source,files)
    archive=out/f'JPEGsnoop-{v}-source.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name in files:
            entry=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0))
            entry.external_attr=0o100644<<16
            z.writestr(entry,(source/name).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    save(out/'manifest.json',dict(status='PREPARED_NOT_QUALIFIED',release_ready=False,
        version=v,numeric_version=list(numeric_version(v)),commit=git('rev-parse','HEAD').decode().strip(),
        stable=STABLE,files=files,audit=audit,archive=info(archive.read_bytes())))
    return verify(out)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('task',choices=['prepare','verify'])
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    report=(prepare if args.task=='prepare' else verify)(args.folder.resolve())
    print(report['version'],len(report['files']),report['archive'],report['status'])
