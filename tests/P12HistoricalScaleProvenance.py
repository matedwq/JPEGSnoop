"""P1.2a6: published source ZIP provenance and native worker ceiling."""
import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import time
import traceback
import zipfile
from PIL import Image
from P12HistoricalBaseline import sha,input_manifest
from P12HistoricalRepair import difference
from P12HistoricalVideoPerformance import photo_outputs
import WindowsNativeBatchRegression as native

VERSIONS=('1.8.6.6','1.8.6.8')
WORKERS=(1,32,64,128)
COUNT=160
LIMIT=1536*1024*1024
NEW_SHA='67b0a955a4a457f530ca4feaec63f5502f2eed54aa223314bb83b704b5847259'
CLEAN='941dc68b7c2b74b283e867c8e57e04f6bca5258a'
X64_ARCHIVE_REF='1280b399c1dfad81069610c3d4f5c9e8095be073'
OLD={'x64':('1ff444ebd59c8b6cb2e00d54da660bd05002bec5','f443d82999ff8e4630bc03ae2633c676868d7c53cd7a7ccb724844357b0e5a4a'),
     'ARM64':('49943ad2e939e07ef3d8dee9a01ab5e3c2bc9c79','e9e202bea1f515fdd3a7f58f040eb08c0c2efe4fe539d7bb4248bc2d79bf453f')}


def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def git_tree(root,revision):
    actual=subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    assert actual==revision,(actual,revision)
    files={}
    for line in subprocess.check_output(['git','-C',str(root),'ls-tree','-r','-z',revision]).split(b'\0'):
        if not line:continue
        meta,name=line.split(b'\t',1)
        mode,kind,oid=meta.decode().split()
        assert kind=='blob' and mode in ('100644','100755'),(name,mode,kind)
        files[name.decode()]={'mode':mode,'blob':oid}
    assert files
    return files


def archive_inventory(path,tree,revision,require_comment=False):
    entries={};duplicates=[];unsafe=[]
    with zipfile.ZipFile(path) as z:
        comment=z.comment.decode('ascii',errors='replace')
        for entry in z.infolist():
            name=entry.filename
            p=PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:
                unsafe.append(name);continue
            if entry.is_dir():continue
            if name in entries:duplicates.append(name);continue
            data=z.read(entry)
            entries[name]={'bytes':len(data),'blob':blob(data),'sha256':sha(data)}
    missing=sorted(set(tree)-set(entries))
    extra=sorted(set(entries)-set(tree))
    modified=[n for n in sorted(set(entries)&set(tree)) if entries[n]['blob']!=tree[n]['blob']]
    comment_ok=comment==revision if require_comment else (not comment or comment==revision)
    status='PASS' if not (missing or extra or modified or duplicates or unsafe) and comment_ok else 'REVIEW'
    return {'status':status,'git_commit':revision,'archive_comment':comment,'comment_ok':comment_ok,
            'git_files':len(tree),'archive_files':len(entries),'missing':missing,'extra':extra,
            'modified':modified,'duplicates':duplicates,'unsafe':unsafe,'entries':entries,
            'scope':'exact paths and Git blob bytes; ZIP timestamps/permissions not compared'}


def tree_difference(build,packaged):
    return {'missing_from_archive_tree':sorted(set(build)-set(packaged)),
            'extra_in_archive_tree':sorted(set(packaged)-set(build)),
            'changed':{n:{'build':build[n],'archive':packaged[n]} for n in sorted(set(build)&set(packaged)) if build[n]!=packaged[n]}}


def archive_check(assets,old,clean,archive_source,arch):
    result={}
    archive_ref=X64_ARCHIVE_REF if arch=='x64' else OLD[arch][0]
    for version,folder,revision,pin,name in (
        (VERSIONS[0],archive_source,archive_ref,OLD[arch][1],f'JPEGsnoop-1.8.6.6-{arch}-source.zip'),
        (VERSIONS[1],clean,CLEAN,NEW_SHA,'JPEGsnoop-1.8.6.8-source.zip')):
        try:
            path=assets/name
            assert sha(path.read_bytes())==pin,('asset digest differs',name)
            tree=git_tree(folder,revision)
            r=archive_inventory(path,tree,revision,version==VERSIONS[1])
            r['archive_sha256']=pin
            if version==VERSIONS[0]:
                build=git_tree(old,OLD[arch][0])
                r['executable_build_commit']=OLD[arch][0]
                r['build_vs_archive_tree']=tree_difference(build,tree)
                delta=r['build_vs_archive_tree']
                if arch=='x64':
                    assert (len(build),len(tree))==(378,322)
                    assert (len(delta['missing_from_archive_tree']),len(delta['extra_in_archive_tree']),len(delta['changed']))==(56,0,10)
                    # Distinct historical identities are intentional; no claim
                    # that the archive reproduces the already published EXE.
                else:
                    assert not any(delta.values()),delta
            result[version]=r
            # ASCII-safe logging prevents console encodings from discarding a
            # completed inventory containing Unicode paths.
            print('Historical archive '+json.dumps({'version':version,**{k:v for k,v in r.items() if k!='entries'}},ensure_ascii=True),flush=True)
        except Exception as exc:
            result[version]={'status':'FAIL','error':repr(exc),'traceback':traceback.format_exc()}
            print('Historical archive error '+json.dumps({'version':version,'error':repr(exc)},ensure_ascii=True),flush=True)
    return result


def fixture(root,count=COUNT):
    root.mkdir(parents=True)
    expected={}
    # Reuse the qualified deterministic JPEG generator; no huge files or
    # artificial sparse data. Every source contains two exact occurrences.
    payload=native.fixture_images()['jpeg']
    assert native.MIN_BYTES<=len(payload)<=native.MAX_BYTES
    for i in range(count):
        name=f'worker{i:03}.bin'
        folder=root/('nested_Тест' if i%2 else 'nested_数据')
        folder.mkdir(exist_ok=True)
        (folder/name).write_bytes(payload+b'GAP'+payload)
        expected[name]={'bytes':len(payload),'sha256':sha(payload)}
    return expected


def check_worker_status(status,workers):
    return bool(re.search(r'Batch workers: requested '+str(workers)+r', started '+str(workers)+r', input files '+str(COUNT)+r'\b',status))


def preflight(root):
    import warnings
    revision='a'*40
    tree={'source/a.cpp':{'blob':blob(b'int x;\n'),'mode':'100644'}}
    p=root/'check.zip'
    def write(rows,comment=revision):
        with zipfile.ZipFile(p,'w') as z:
            z.comment=comment.encode()
            with warnings.catch_warnings():
                warnings.simplefilter('ignore',UserWarning)
                for name,data in rows:z.writestr(name,data)
    correct=[('source/a.cpp',b'int x;\n')]
    write(correct)
    assert archive_inventory(p,tree,revision,True)['status']=='PASS'
    for rows in ([],[('source/a.cpp',b'int y;\n')],correct+[('extra',b'x')],
                 correct+correct,correct+[('../bad',b'x')]):
        write(rows);assert archive_inventory(p,tree,revision,True)['status']=='REVIEW'
    write(correct,'b'*40);assert archive_inventory(p,tree,revision,True)['status']=='REVIEW'
    delta=tree_difference(tree,{'source/a.cpp':{'blob':blob(b'int y;\n'),'mode':'100644'},'new':{'blob':blob(b'x'),'mode':'100644'}})
    assert list(delta['changed'])==['source/a.cpp'] and delta['extra_in_archive_tree']==['new']
    expected=fixture(root/'inputs',4)
    assert len(expected)==len(input_manifest(root/'inputs'))==4
    print('Archive exact blob/path oracle negatives and nested worker fixture PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report','reference-source','clean-source','archive-source','assets'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();root=a.root.resolve();root.mkdir(parents=True,exist_ok=False)
    a.report.parent.mkdir(parents=True,exist_ok=True)
    result={'status':'RUNNING','architecture':a.arch,'archives':{},'runs':{},'comparisons':{}}
    failed=[]
    def save():a.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    try:
        result['archives']=archive_check(a.assets.resolve(),a.reference_source.resolve(),a.clean_source.resolve(),a.archive_source.resolve(),a.arch)
        failed.extend('archive-'+k for k,v in result['archives'].items() if v['status']!='PASS')
    except Exception as exc:
        result['archive_error']=repr(exc);result['archive_traceback']=traceback.format_exc();failed.append('archive')
    save()
    source=root/'inputs';expected=fixture(source)
    before=input_manifest(source);result['inputs']=before
    tools=dict(zip(VERSIONS,(a.reference_exe.resolve(),a.candidate_exe.resolve())))
    for repair in (False,True):
        for workers in WORKERS:
            for version,exe in tools.items():
                key=f'{version}-w{workers}-repair{int(repair)}'
                run={'status':'RUNNING'};result['runs'][key]=run
                metrics={}
                try:
                    start=time.perf_counter()
                    out,logs,status=native.invoke(exe,source,root/key,formats='JPG',workers=workers,
                        auto_repair=repair,memory_metrics=metrics,private_limit=LIMIT,timeout=300)
                    run['elapsed_seconds_diagnostic_only']=time.perf_counter()-start
                    (a.report.parent/(key+'-scale-status.txt')).write_text(status,encoding='utf-8')
                    run['files']=photo_outputs(out,expected)
                    run['logs']=input_manifest(logs)
                    assert len(run['files'])==COUNT*4
                    assert check_worker_status(status,workers),status
                    assert input_manifest(source)==before
                    run['status']='PASS'
                except Exception as exc:
                    run['status']='FAIL';run['error']=repr(exc);run['traceback']=traceback.format_exc()
                    failed.append(key)
                run['memory']=metrics
                save()
                print('Historical scale',key,run['status'],len(run.get('files',{})),
                      metrics.get('peak_private_bytes'),run.get('error',''),flush=True)
    def compare(key,left,right,field):
        x,y=result['runs'][left],result['runs'][right]
        value=difference(x[field],y[field]) if x['status']==y['status']=='PASS' else {'status':'BLOCKED'}
        result['comparisons'][key]=value
        if value['status']!='PASS':failed.append(key)
    for repair in (0,1):
        for workers in WORKERS:
            compare(f'versions-w{workers}-repair{repair}',f'{VERSIONS[0]}-w{workers}-repair{repair}',
                    f'{VERSIONS[1]}-w{workers}-repair{repair}','files')
        for version in VERSIONS:
            for workers in WORKERS[1:]:
                compare(f'{version}-w1-w{workers}-repair{repair}',f'{version}-w1-repair{repair}',
                        f'{version}-w{workers}-repair{repair}','files')
    for version in VERSIONS:
        for workers in WORKERS:
            compare(f'{version}-w{workers}-off-on',f'{version}-w{workers}-repair0',
                    f'{version}-w{workers}-repair1','files')
    if input_manifest(source)!=before:failed.append('input immutability')
    result['status']='FAIL' if failed else 'PASS';result['failures']=failed
    save()
    print('Historical scale/provenance summary '+json.dumps({'status':result['status'],'failures':failed,
        'archives':{k:v['status'] for k,v in result['archives'].items()},
        'runs':{k:v['status'] for k,v in result['runs'].items()},
        'comparisons':{k:v['status'] for k,v in result['comparisons'].items()}}),flush=True)
    assert not failed,failed


def cross(root,report):
    x,y=(json.loads((root/a/'scale-provenance.json').read_text(encoding='utf-8-sig')) for a in ('x64','ARM64'))
    assert (x['architecture'],y['architecture'])==('x64','ARM64')
    checks={'inputs':difference(x['inputs'],y['inputs'])}
    for key in sorted(set(x['runs'])|set(y['runs'])):
        a,b=x['runs'].get(key,{}),y['runs'].get(key,{})
        checks[key]=difference(a['files'],b['files']) if a.get('status')==b.get('status')=='PASS' else {'status':'BLOCKED'}
    a,b=x['archives'].get(VERSIONS[1],{}),y['archives'].get(VERSIONS[1],{})
    checks['shared-current-archive']=difference(a['entries'],b['entries']) if a.get('status')==b.get('status')=='PASS' else {'status':'BLOCKED'}
    failed=[k for k,v in checks.items() if v['status']!='PASS']
    result={'status':'PASS' if not failed and x['status']==y['status']=='PASS' else 'FAIL',
            'checks':checks,'failures':failed,'native_status':[x['status'],y['status']]}
    report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Scale/provenance cross architecture '+json.dumps({'status':result['status'],'checks':len(checks),'failures':failed}),flush=True)
    assert result['status']=='PASS'


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
