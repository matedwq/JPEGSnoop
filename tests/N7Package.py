"""Audit a successful N6.2 run and stage exactly its six distribution files.

This tool never calls a remote write API and never changes any Git ref.
A review without the explicit owner decision only checks downloaded files.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tempfile
import time
import zipfile

if not __debug__:
    raise RuntimeError('Assertions required')

import N02FinalCandidate as final
import N61OfflineSource as offline
import N7Owner as owner
from N62Fuzz import verify_receipt
from N01DependencyCensus import STABLE
from P7ProductBatch import info, manifest, save
from P8CleanSource import verify as verify_source

REPO='matedwq/JPEGSnoop'
WORKFLOW='.github/workflows/n02-retained-qualification.yml'
QUALIFICATION='4fee5bb342fd515cb148850552a4d96b8294d84d'
RUN=52822099558
JOBS=64
VERSION='1.8.7'
RC='JPEGsnoop-1.8.7-RC'
REQUIRED=(RC,'offline-production-source','rc-evidence','owner-qualification-AMD64','owner-qualification-ARM64')
EXPECTED=dict(repository=REPO,commit=QUALIFICATION,run_id=RUN,run_attempt=1)


def read(path):
    return json.loads(path.read_bytes(),object_pairs_hook=owner.unique)


def git(*args,data=None,env=None):
    return subprocess.check_output(['git',*args],input=data,env=env,cwd=offline.ROOT)


def actions(run,jobs,artifacts):
    assert run['repository']['full_name']==run['head_repository']['full_name']==REPO
    assert run['id']==RUN and run['path']==WORKFLOW and run['head_sha']==QUALIFICATION
    assert run['head_branch']=='RC_1_8_7_N62' and run['event']=='push' and run['run_attempt']==1
    assert run['status']=='completed' and run['conclusion']=='success'
    assert jobs['total_count']==len(jobs['jobs'])==JOBS
    assert len({job['id'] for job in jobs['jobs']})==JOBS
    for job in jobs['jobs']:
        assert job['run_id']==RUN and job['run_attempt']==1 and job['head_sha']==QUALIFICATION
        assert job['status']=='completed' and job['conclusion']=='success'
        assert not any(s['conclusion'] in ('failure','cancelled','timed_out') for s in job['steps'])
    assert len(artifacts)==len(set(row['id'] for row in artifacts))
    result={}
    for name in REQUIRED:
        entry,=(row for row in artifacts if row['name']==name)
        assert entry['workflow_run']['id']==RUN and entry['workflow_run']['head_sha']==QUALIFICATION
        assert entry['expired'] is False and entry['size_in_bytes']>0
        assert re.fullmatch('sha256:[0-9a-f]{64}',entry['digest'])
        result[name]=dict(id=entry['id'],bytes=entry['size_in_bytes'],sha256=entry['digest'][7:])
    return result


def safe(name):
    assert name and name==str(PurePosixPath(name)) and not name.startswith('/')
    assert not any(c in name for c in ('\\',':','\0','\r','\n','\t'))
    assert all(c.lower() not in ('','.','..','.git') and c==c.rstrip(' .') for c in name.split('/'))
    return name


def unpack(raw,record,destination):
    assert info(raw)=={k:record[k] for k in ('bytes','sha256')}
    destination.mkdir(exist_ok=False,parents=True)
    with zipfile.ZipFile(raw) as z:
        seen=set()
        for item in z.infolist():
            assert stat.S_IFMT(item.external_attr>>16) in (0,stat.S_IFDIR,stat.S_IFREG)
            name=safe(item.filename.removesuffix('/'))
            assert name.casefold() not in seen
            seen.add(name.casefold())
            if not item.is_dir():
                p=destination/name
                p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(item) as src,p.open('xb') as target:
                    shutil.copyfileobj(src,target)


def verify_tree(clean):
    # N6.2 and the publication checkout have different HEADs. Compare the
    # actual ZIP, selected files and every development input to that N6.2 commit.
    git('merge-base','--is-ancestor',QUALIFICATION,'HEAD')
    git('diff','--exit-code',QUALIFICATION,'--','source','third_party','res','tests/N61SourceReadme.md')
    # The publication verifier may add N7 tooling, but all observation,
    # fixture and replay code must be the exact code from the measured run.
    git('diff','--exit-code',QUALIFICATION,'--','tests',':(exclude)tests/N7*.py',
        '.github/workflows',':(exclude).github/workflows/n7-*.yml')
    report=verify_source(clean)
    assert report['commit']==QUALIFICATION and report['stable']==STABLE
    assert report['version']==offline.version()==VERSION and report['numeric_version']==[1,8,7,0]
    assert len(report['files'])==496 and set(report['files'])==offline.file_set()
    for name,record in report['files'].items():
        body=offline.payload(safe(name),VERSION)
        assert body==(clean/'source'/name).read_bytes()
        if name not in offline.GENERATED:
            assert record['development']==info(offline.ROOT/name)
    assert report['audit']==offline.scan(clean/'source',report['files'])
    assert report['archive']==info(clean/final.ARCHIVE)
    final.check_zip(clean/final.ARCHIVE,{n:{k:row[k] for k in ('bytes','sha256')} for n,row in report['files'].items()})
    return report


def recovery_evidence(media,projection):
    # This is a separately pinned record of the disposition and row count
    # for each damaged input, including all four deliberately rejected copies.
    from N62Damage import TOTALS
    from N43Media import PIN
    expected=dict(**TOTALS,trace='b820cfcf8c0a9c6c7003424725806828b5275d796d6e4be5ee684d9427dfc961')
    assert media['status']==projection['status']=='PASS'
    assert media['context']==dict(commit=QUALIFICATION,run=str(RUN),attempt='1')
    assert media['checks']['trace']==PIN
    assert media['checks']['damage']==expected
    assert set(projection['results'])=={'portable','x64','ARM64'}
    for arch,item in projection['results'].items():
        assert item['arch']==arch and item['commit']==QUALIFICATION
        assert item['media']==media['checks']


def pressure_digest(lane,rows):
    fields=('workers','complete','decoders','scratch','shared','bytes','work','stop_ms','withdrawn')
    final_fields=('peak_rss','digest','shared_rasters','exclusive_rasters','repeated_rasters')
    end='\n' if lane=='portable' else '\r\n'
    raw=''.join(json.dumps({k:row[k] for k in (fields if i<8 else final_fields)},
                            separators=(',',':'))+end for i,row in enumerate(rows))
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def admission_evidence(record):
    import N51Admission as pressure
    context=dict(commit=QUALIFICATION,run=str(RUN),attempt='1')
    assert record['status']=='PASS' and record['context']==context
    assert set(record['results'])=={'x64','ARM64','portable'}
    probes=set()
    for lane,item in record['results'].items():
        report=item['report']
        rows=item['pressure']
        assert report['context']==context and report['status']=='PASS' and report['lane']==lane
        assert report['workers']==pressure.LEVELS and report['requests']==510 and report['controls']==13
        assert re.fullmatch('[0-9a-f]{64}',report['probe'])
        probes.add(report['probe'])
        pressure.verify(rows)
        pressure.guards(rows)
        assert report['trace']==pressure_digest(lane,rows)
    assert len(probes)==3


def evidence(candidate,folder,clean):
    record=read(candidate/'qualification.json')
    assert record['run']==record['producer']==EXPECTED
    assert record['commit']==QUALIFICATION and record['schema']=='N62-FINAL-CANDIDATE-1'
    assert record['receipts']==manifest(folder)
    assert record['native_application']==final.ownership.PASS and record['r5']==final.R5_PASS
    assert record['frame_evidence']==final.frame_check()
    assert record['navigation']==final.navigation.POLICY=='N02-NATIVE-SHELL-ENVIRONMENT-7'
    assert record['functional']==dict(status=final.FUNCTIONAL_PASS,cases_per_matrix=49,
                                       references=['1.8.6.6','1.8.6.8','1.8.6.9'])
    assert final.verify(candidate,record)['status']=='PASS_FINAL_PACKAGE_REPLAY'
    report=verify_tree(clean)
    assert info(candidate/final.ARCHIVE)==info(folder/'profiles'/final.ARCHIVE)==report['archive']
    assert record['source_archive']==dict(filename=final.ARCHIVE,files=len(report['files']),
                                           manifest=info(clean/'manifest.json'),**report['archive'])
    assert info(clean/'manifest.json')==info(folder/'profiles/clean-source-manifest.json')
    verify_receipt(read(folder/'fuzz/replay.json'),EXPECTED)
    recovery_evidence(read(folder/'pixels/media-cross.json'),read(folder/'offline/offline-cross.json'))
    for lane in ('pixels','offline'):
        admission_evidence(read(folder/lane/'admission-cross.json'))
    app=read(folder/'ownership/qualification.json')
    assert app['status']==final.ownership.PASS and app['source_sha']==QUALIFICATION
    assert app['context']==dict(repository=REPO,source_sha=QUALIFICATION,run_id=str(RUN),run_attempt='1')
    result=read(folder/'functional.json')
    assert result['status']==final.FUNCTIONAL_PASS and result['run']==EXPECTED
    for arch,product in record['products'].items():
        approval=read(folder/'profiles'/(arch+'.json'))
        assert approval['run']==EXPECTED and approval['approval']['selectable'] is True
        pin=product['identity']
        assert approval['inputs']['binaries']['pgo']==pin==result['reports'][arch]['executables']['candidate']
        assert info(folder/'profiles'/final.exe_name(arch))==pin
        binding=result['stable']['products'][arch+'/pgo']['binding']
        assert binding['producer']==EXPECTED and binding['binaries']['pgo']==pin
        verdict=read(folder/f'retained-runtime-verdict-{arch}/runtime-verdict.json')
        assert final.check_runtime(verdict,binding,EXPECTED,arch)==product['runtime']
        assert sum(mode['observations'] for mode in product['runtime'].values())==768
        for role in ('ltcg','pgo'):
            ui=folder/f'retained-ui-replay-{arch}-{role}'
            row=read(ui/'_ui-replay.json')
            final.check_ui_input(ui,row,binding,EXPECTED,arch,role)
            final.navigation.verify(read(ui/'navigation.json'),row)
            checked=final.check_ui(row,binding,EXPECTED,arch,role)
            if role=='pgo':
                assert checked==product['ui']
    return record


def tree(source):
    wanted=manifest(source)
    assert set(wanted)==offline.file_set()
    index=[]
    for name in sorted(wanted):
        blob=git('hash-object','-w','--stdin',data=(source/safe(name)).read_bytes()).decode().strip()
        index.append(f'100644 {blob}\t{name}\0'.encode('utf-8'))
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=str(Path(tmp)/'stage'))
        git('read-tree','--empty',env=env)
        git('update-index','-z','--index-info',env=env,data=b''.join(index))
        sha=git('write-tree',env=env).decode().strip()
    tracked={}
    for row in git('ls-tree','-rz',sha).split(b'\0'):
        if row:
            header,name=row.decode().split('\t',1)
            mode,kind,blob=header.split()
            assert mode=='100644' and kind=='blob'
            tracked[name]=offline.info(git('cat-file','blob',blob))
    assert tracked==wanted
    return sha


def decision_ok(record,decision):
    public=owner.public(record,decision['arch'])
    expected=dict(status='PASS_LOCAL_OWNER_REVIEW',arch=public['arch'],commit=QUALIFICATION,
                          candidate_sha256=public['sha256'],references=[x[1] for x in owner.PUBLIC[public['arch']]],
                          minimum_files=owner.MINIMUM,actual_dpi=list(owner.SCALES),visual_ok=True,
                          comparison='MATCH',independently_measured_by_ci=False)
    assert json.dumps(decision,sort_keys=True)==json.dumps(expected,sort_keys=True)


def clean_commit(source_tree,stamp):
    # Use the previous Stable release's public author and one timestamp so
    # the publishing host can independently reconstruct the identical object.
    assert type(stamp) is int and int(git('show','-s','--format=%ct',STABLE))<stamp<=int(time.time())
    assert re.fullmatch('[0-9a-f]{40}',source_tree)
    author,email=git('show','-s','--format=%an%n%ae',STABLE).decode().splitlines()
    assert (author,email)==('matedwq','matedwq@users.noreply.github.com')
    env=dict(os.environ)
    for role in ('AUTHOR','COMMITTER'):
        env['GIT_'+role+'_NAME']=author
        env['GIT_'+role+'_EMAIL']=email
        env['GIT_'+role+'_DATE']=f'@{stamp} +0000'
    commit=git('commit-tree',source_tree,'-p',STABLE,'-m',
               'JPEGsnoop 1.8.7 Stable from the verified production archive',env=env).decode().strip()
    assert git('rev-list','--parents','-n','1',commit).decode().split()==[commit,STABLE]
    assert git('rev-parse',commit+'^{tree}').decode().strip()==source_tree
    return commit


def distribution(candidate,record,dist):
    names={final.ARCHIVE}
    for product in record['products'].values():
        names.update((product['filename'],product['archive']['filename']))
    assert names=={final.ARCHIVE}|{f'JPEGsnoop-1.8.7-{label}.{suffix}'
                                   for label in ('AMD64','ARM64') for suffix in ('exe','zip')}
    dist.mkdir(exist_ok=False)
    for name in names:
        shutil.copyfile(candidate/name,dist/name)
        assert info(dist/name)==info(candidate/name)
    (dist/'SHA256SUMS.txt').write_bytes(final.checksums(dist))
    assert set(manifest(dist))==names|{'SHA256SUMS.txt'}
    assert (dist/'SHA256SUMS.txt').read_bytes()==final.checksums(dist)
    return manifest(dist)


def stage(raw,out,protocols):
    assert not out.exists()
    receipts=actions(read(raw/'run.json'),read(raw/'jobs.json'),read(raw/'artifacts.json'))
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        temp=Path(tmp)
        for name in REQUIRED[:3]:
            unpack(raw/(name+'.zip'),receipts[name],temp/name)
        clean=temp/'offline-production-source'
        record=evidence(temp/RC,temp/'rc-evidence',clean)
        proof=out/'proof'
        plan=dict(version=VERSION,qualification=EXPECTED,jobs=JOBS,artifacts=receipts,
                  status='PENDING_OWNER',published=False,source_tree=tree(clean/'source'),
                  products={arch:p['identity'] for arch,p in record['products'].items()})
        if protocols:
            decision=owner.verify(protocols,record)
            decision_ok(record,decision)
            assets=distribution(temp/RC,record,out/'dist')
            # Preserve all Stable history. This new commit is deliberately
            # unreachable until an independent publication step verifies it.
            stamp=int(time.time())
            commit=clean_commit(plan['source_tree'],stamp)
            plan.update(status='VERIFIED_READY_TO_PUBLISH',owner=decision,assets=assets,
                        clean_commit=commit,commit_epoch=stamp,previous_main=STABLE)
        save(proof/'plan.json',plan)
        for src in (temp/RC/'qualification.json',clean/'manifest.json',raw/'jobs.json',raw/'run.json'):
            shutil.copyfile(src,proof/src.name)
        assert 'owner' in plan or not (out/'dist').exists()
        print(plan['status'],plan['source_tree'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs',type=Path)
    parser.add_argument('out',type=Path)
    parser.add_argument('--protocols',type=Path,nargs=5)
    args=parser.parse_args()
    stage(args.inputs.resolve(),args.out.resolve(),args.protocols)
