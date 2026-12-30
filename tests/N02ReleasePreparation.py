#!/usr/bin/env python3
"""Prepare and inspect a preliminary 1.8.6.9.1 ordinary-product build.
No release/publication or final qualification claim.
"""
import argparse, hashlib, json, re, shutil, struct, subprocess, zipfile
from pathlib import Path
from P8CleanSource import readme
from P121UiResourceBaseline import pe_resources
from P7OrdinaryProductUi import version_tree
from N01DependencyCensus import pe_imports

STABLE='096c322f3175d8be074957f931da4e60eca3453f'
PRODUCER='aefaaf0913e7ae0c322ed316d038287ba2112039'
PARENT='e2b2cbb558aeaf6e7a6defcccc5532e36246eb68'
VERSION='1.8.6.9.1'
FIXED=(1,8,6,901)
EXTRA={'source/RepairVerification.h','source/native_app/ValidationEvidence.h','source/native_app/ValidationRoutes.h'}
VERSION_FILES={'source/native_forensic/Definitions.h','source/NativeJPEGsnoop.rc'}
CHANGED={f'source/{stem}.{ext}' for stem in ('CameraRawRecovery','ExtraImageRecovery','HeifAvifRecovery','JpegRepair','PngRecovery','TiffDngRecovery','WebpRecovery') for ext in ('h','cpp')} | {
 'source/native_app/Batch.cpp','source/native_app/Batch.h','source/native_app/ImageValidation.cpp','source/native_app/ImageValidation.h'} | VERSION_FILES
def git(*args):return subprocess.check_output(['git',*args])
def digest(raw):return hashlib.sha256(raw).hexdigest()
def info(raw):return {'bytes':len(raw),'sha256':digest(raw)}
def load(path):return json.loads(path.read_bytes())
def save(path,value):path.write_text(json.dumps(value,sort_keys=True,indent=2)+'\n',encoding='utf-8')
def identity(path):return info(path.read_bytes())
def prepare(out):
    assert not out.exists();out.mkdir()
    source=out/'source';source.mkdir()
    old=set(git('ls-tree','-r','--name-only','-z',STABLE).decode().split('\0'))-{''}
    assert len(old)==222 and not old&EXTRA and CHANGED<=old
    actual=set(git('diff','--name-only','-z',PRODUCER,'HEAD','--','source','BuildNativeProduct.ps1','Restore_WebP.ps1','third_party','res').decode().split('\0'))-{''}
    assert actual==CHANGED|EXTRA,(sorted(actual-(CHANGED|EXTRA)),sorted((CHANGED|EXTRA)-actual))
    assert set(git('diff','--name-only','-z',PARENT,'HEAD','--','source').decode().split('\0'))-{''}==VERSION_FILES
    files={}
    for name in sorted(old|EXTRA):
        if name=='README.md':raw=readme(VERSION).encode()
        elif name=='.gitignore':raw=git('show',STABLE+':'+name)
        else:
            raw=git('show','HEAD:'+name)
            if name not in CHANGED|EXTRA:assert raw==git('show',STABLE+':'+name),name
        dest=source/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw)
        files[name]={**info(raw),'reasons':['clean release build documentation' if name in ('README.md','.gitignore') else 'retained stable closure or explicit reviewed N0 source change']}
    assert len(files)==225
    defs=(source/'source/native_forensic/Definitions.h').read_text()
    assert re.findall(r'^#define\s+VERSION_STR\s+L"([^"]+)"$',defs,re.M)==[VERSION]
    rc=(source/'source/NativeJPEGsnoop.rc').read_text()
    for field in ('FILEVERSION','PRODUCTVERSION'):
        assert re.findall(r'^\s*'+field+r'\s+([\d,]+)\s*$',rc,re.M)==[','.join(map(str,FIXED))]
    for field in ('FileVersion','ProductVersion'):
        assert f'VALUE "{field}", "{VERSION}"' in rc
    for arch in ('AMD64','ARM64'):
        assert rc.count(f'JPEGsnoop-{VERSION}-{arch}.exe')==2
    assert 'JPEGsnoop Modern x64' not in rc
    archive=out/f'JPEGsnoop-{VERSION}-source.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for name in sorted(files):
            entry=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0));entry.external_attr=0o100644<<16
            z.writestr(entry,(source/name).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    report={'status':'PREPARED_NOT_QUALIFIED','release_ready':False,'version':VERSION,'numeric_version':list(FIXED),
            'stable':STABLE,'previous_qualified_source':PRODUCER,'n02_parent':PARENT,
            'commit':git('rev-parse','HEAD').decode().strip(),'files':files,'archive':identity(archive),
            'modified_stable_files':sorted(CHANGED),'added_headers':sorted(EXTRA)}
    save(out/'manifest.json',report);verify_source(out)
    print(json.dumps({k:v for k,v in report.items() if k!='files'}))
def verify_source(root):
    m=load(root/'manifest.json')
    assert m['status']=='PREPARED_NOT_QUALIFIED' and not m['release_ready'] and m['version']==VERSION
    assert m['commit']==git('rev-parse','HEAD').decode().strip()
    zpath=root/f'JPEGsnoop-{VERSION}-source.zip'
    assert identity(zpath)==m['archive']
    with zipfile.ZipFile(zpath) as z:
        assert z.testzip() is None and len(z.namelist())==225 and set(z.namelist())==set(m['files'])
        for name,expected in m['files'].items():
            raw=z.read(name);assert info(raw)=={k:expected[k] for k in ('bytes','sha256')}
            if (root/'source').exists():assert (root/'source'/name).read_bytes()==raw
    return m
def inspect(exe,arch,text=VERSION,numeric=FIXED):
    raw=exe.read_bytes();machine={'AMD64':0x8664,'ARM64':0xaa64}[arch]
    imports=pe_imports(raw,machine)
    assert not any(re.search(r'mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt|libwebp',x,re.I)
                   for x in imports['normal_import_dlls']+imports['delay_import_dlls'])
    versions=[data for keys,data,_ in pe_resources(raw) if keys[0]==16]
    assert len(versions)==1
    tree=version_tree(versions[0]);fixed=struct.unpack('<13I',tree['value'])
    assert fixed[:2]==(0xfeef04bd,0x10000)
    a,b,c,d=numeric
    assert fixed[2:6]==((a<<16)|b,(c<<16)|d,(a<<16)|b,(c<<16)|d)
    assert fixed[7]==0
    tables=tree['children']['StringFileInfo']['children'];assert tables
    name=f'JPEGsnoop-{text}-{arch}.exe'
    for table in tables.values():
        children=table['children']
        for key,value in {'FileVersion':text,'ProductVersion':text,'FileDescription':f'JPEGsnoop Modern {arch}',
                          'InternalName':name,'OriginalFilename':name}.items():
            assert children[key]['value']==(value+'\0').encode('utf-16-le'),key
    return {'identity':info(raw),'imports':imports,'numeric_version':list(numeric),'text_version':text,'public_architecture':arch,'filename':name}
def package(exe,arch,source,out):
    manifest=verify_source(source);out.mkdir(exist_ok=False)
    report=inspect(exe,arch);name=report['filename']
    shutil.copyfile(exe,out/name)
    archive=out/name.replace('.exe','.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        entry=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0));entry.external_attr=0o100644<<16
        z.writestr(entry,exe.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    report.update(status='PRELIMINARY_BUILD_NOT_QUALIFIED',release_ready=False,source_commit=manifest['commit'],
                  source_archive=manifest['archive'],archive=identity(archive),link_mode='ordinary LTCG, no fresh PGO qualification')
    save(out/'report.json',report);print(json.dumps(report))
def replay(root,source):
    m=verify_source(source)
    for arch in ('AMD64','ARM64'):
        folder=root/arch;r=load(folder/'report.json')
        assert r['status']=='PRELIMINARY_BUILD_NOT_QUALIFIED' and not r['release_ready']
        assert r['source_commit']==m['commit'] and r['source_archive']==m['archive']
        exe=folder/r['filename'];assert inspect(exe,arch)=={k:r[k] for k in inspect(exe,arch)}
        zpath=folder/r['filename'].replace('.exe','.zip')
        assert identity(zpath)==r['archive']
        with zipfile.ZipFile(zpath) as z:
            assert z.namelist()==[exe.name] and z.read(exe.name)==exe.read_bytes()
    print(json.dumps({'status':'PASS_PRELIMINARY_SOURCE_PE_PACKAGING','version':VERSION,'files':225,'architectures':['AMD64','ARM64'],'release_ready':False}))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','package','replay'));p.add_argument('--out',type=Path,required=True)
    p.add_argument('--source',type=Path);p.add_argument('--exe',type=Path);p.add_argument('--arch',choices=('AMD64','ARM64'));a=p.parse_args()
    if a.mode=='prepare':prepare(a.out)
    elif a.mode=='package':package(a.exe,a.arch,a.source,a.out)
    else:replay(a.out,a.source)
