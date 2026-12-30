"""Offline controls only. Synthetic tests must never authorize a release."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import zipfile

import N7Package as gate
from N7Kits import compare
import N7Release as release
from N7Owner import KINDS, ROLES, SCALES, verify, public
from owner import protocol

rejected=0


def reject(fn,*args):
    global rejected
    try:
        fn(*args)
    except (AssertionError,KeyError,TypeError,ValueError):
        rejected+=1
        return
    raise AssertionError('negative control unexpectedly passed')


def owner_checks(folder):
    record=dict(version='1.8.7',commit=gate.QUALIFICATION,status=gate.final.STATUS,
                release_ready=False,published=False,
                owner_corpus=dict(status='PENDING_OWNER',minimum_files=500000,protocols_only=True),
                owner_dpi=dict(status='PENDING_OWNER',required_actual_dpi=list(SCALES)),
                products={a:dict(public_architecture=v,identity=gate.offline.info(a.encode()),
                                 optimization='PGO',decision='PGO_RUNTIME_ELIGIBLE')
                          for a,v in gate.final.PUBLIC.items()})
    files=[folder/f'input-{i}.json' for i in range(5)]

    def replay(reports):
        for path,row in zip(files,reports,strict=True):
            path.write_bytes(json.dumps(row).encode())
        return verify(list(reversed(files)),record)

    for arch in gate.final.PUBLIC.values():
        pin=public(record,arch)
        runs={role:dict(dict.fromkeys(KINDS,5),report=500000,dpi=168,batch_ms=99) for role in ROLES}
        comparisons={role:dict(equal=500030,different=0,missing=0,extra=0) for role in ROLES[:2]}
        ok=[protocol(pin,'finished',runs,comparisons,500000,0)]
        ok.extend(protocol(pin,'dpi',{},{},0,0,((dpi,2),True)) for dpi in SCALES)
        decision=replay(ok)
        gate.decision_ok(record,decision)
        reject(gate.decision_ok,record,{**decision,'input_path':'private'})
        reject(gate.decision_ok,record,{**decision,'comparison':'DIFFERENCES'})
        reject(gate.decision_ok,record,{**decision,'visual_ok':1})
        reject(gate.decision_ok,record,{**decision,'independently_measured_by_ci':0})
        reject(verify,files[:4],record)
        for index,field,value in (
            (1,'schema','foreign'),(0,'phase','scan'),(0,'status','INCOMPLETE'),(2,'commit','a'*40),
            (0,'version','1.8.6.9.3'),(0,'stage','REHEARSAL'),(1,'arch','ARM64' if arch=='AMD64' else 'AMD64'),
            (2,'candidate_sha256','0'*64),(0,'baseline_sha256',[]),(0,'local_path','unsafe'),
            (0,'workers',True),(0,'empty',-1),(0,'formats','JPEG'),(4,'actual_dpi',168),
            (1,'actual_dpi',96),(3,'awareness',1),(2,'visual_ok',False),(4,'inputs',1),
            (0,'auto_repair',False),(0,'workers',128)):
            corrupted=deepcopy(ok)
            corrupted[index][field]=value
            reject(replay,corrupted)
        for field,value in (('batch_ms',0),('report',500001),('dpi',0)):
            corrupted=deepcopy(ok)
            corrupted[0]['runs']['historical'][field]=value
            reject(replay,corrupted)
        corrupted=deepcopy(ok)
        corrupted[0]['runs']['stable']['modern_jpeg']-=1
        corrupted[0]['runs']['stable']['legacy_jpeg']+=1
        reject(replay,corrupted)
        different=deepcopy(comparisons)
        different['stable'].update(different=1,equal=500029)
        reject(replay,[protocol(pin,'finished',runs,different,500000,0),*ok[1:]])
        for row in runs.values():
            row['report']-=1
        for row in comparisons.values():
            row['equal']-=1
        reject(replay,[protocol(pin,'finished',runs,comparisons,499999,0),*ok[1:]])
        replay(ok)
        files[0].write_bytes(b'{"status":"INCOMPLETE",'+files[0].read_bytes()[1:])
        reject(verify,files,record)


def recovery_checks():
    from N62Damage import TOTALS
    from N43Media import PIN
    damage=dict(**TOTALS,trace='b820cfcf8c0a9c6c7003424725806828b5275d796d6e4be5ee684d9427dfc961')
    checks=dict(trace=PIN,damage=damage)
    record=dict(status='PASS',checks=checks,context=dict(
        commit=gate.QUALIFICATION,run=str(gate.RUN),attempt='1'))
    projection=dict(status='PASS',results={arch:dict(arch=arch,commit=gate.QUALIFICATION,
        media=deepcopy(checks)) for arch in ('x64','ARM64','portable')})
    gate.recovery_evidence(record,projection)
    for k in damage:
        broken=deepcopy(record)
        broken['checks']['damage'][k]=0
        reject(gate.recovery_evidence,broken,projection)
    for arch in projection['results']:
        broken=deepcopy(projection)
        broken['results'][arch]['media']['damage']['verified']=83
        reject(gate.recovery_evidence,record,broken)
        del broken['results'][arch]
        reject(gate.recovery_evidence,record,broken)


def pressure_checks():
    import N51Admission as pressure
    context=dict(commit=gate.QUALIFICATION,run=str(gate.RUN),attempt='1')
    record=dict(status='PASS',context=context,results={})
    for i,lane in enumerate(('portable','x64','ARM64')):
        rows=[dict(workers=n,complete=n,decoders=min(n,8),scratch=(8<<20)+n*192*1024,
                   shared=min(n,8),bytes=768<<20,work=512<<20,stop_ms=0,withdrawn=int(n==128))
              for n in pressure.LEVELS]
        rows.append(dict(peak_rss=1<<24,digest=1378516849572223712,shared_rasters=7,
                         exclusive_rasters=1,repeated_rasters=7))
        report=dict(context=context,status='PASS',lane=lane,requests=510,controls=13,
                    workers=pressure.LEVELS,probe=str(i+1)*64,trace=gate.pressure_digest(lane,rows))
        record['results'][lane]=dict(report=report,pressure=rows)
    gate.admission_evidence(record)
    for lane in record['results']:
        for key,value in (('controls',10),('controls',12),('requests',509),('trace','a'*64),('lane','other')):
            broken=deepcopy(record)
            broken['results'][lane]['report'][key]=value
            reject(gate.admission_evidence,broken)
        for row,key,value in ((7,'stop_ms',2000),(8,'shared_rasters',6),(8,'exclusive_rasters',0),
                              (8,'repeated_rasters',6)):
            broken=deepcopy(record)
            item=broken['results'][lane]
            item['pressure'][row][key]=value
            item['report']['trace']=gate.pressure_digest(lane,item['pressure'])
            reject(gate.admission_evidence,broken)
    record['results']['x64']['report']['probe']=record['results']['ARM64']['report']['probe']
    reject(gate.admission_evidence,record)


def action_checks():
    run=dict(id=gate.RUN,head_branch='RC_1_8_7_N62',head_sha=gate.QUALIFICATION,
             event='push',path=gate.WORKFLOW,status='completed',conclusion='success',
             repository=dict(full_name=gate.REPO),head_repository=dict(full_name=gate.REPO),run_attempt=1)
    jobs=dict(total_count=gate.JOBS,jobs=[dict(id=i,run_id=gate.RUN,run_attempt=1,
              head_sha=gate.QUALIFICATION,status='completed',conclusion='success',
              steps=[dict(conclusion='success')]) for i in range(gate.JOBS)])
    artifacts=[dict(id=i,name=n,workflow_run=run,expired=False,size_in_bytes=i+1,
                    digest='sha256:'+'a'*64) for i,n in enumerate(gate.REQUIRED)]
    assert len(gate.actions(run,jobs,artifacts))==5
    for key,value in [('head_sha','b'*40),('run_attempt',2),('event','workflow_dispatch'),
                      ('conclusion','failure'),('path','unexpected.yml')]:
        reject(gate.actions,{**run,key:value},jobs,artifacts)
    for key,value in [('conclusion','skipped'),('steps',[dict(conclusion='failure')]),
                      ('run_attempt',2),('id',1)]:
        bad=deepcopy(jobs)
        bad['jobs'][0][key]=value
        reject(gate.actions,run,bad,artifacts)
    reject(gate.actions,run,{**jobs,'jobs':jobs['jobs'][:-1]},artifacts)
    reject(gate.actions,run,jobs,artifacts[:-1])
    for key,value in [('expired',True),('digest','a'*64),('workflow_run',{**run,'id':1})]:
        reject(gate.actions,run,jobs,[{**artifacts[0],key:value},*artifacts[1:]])


def release_checks():
    files={name:gate.offline.info(name.encode()) for name in release.NAMES}
    assets=[dict(name=name,id=i+10,size=pin['bytes'],digest='sha256:'+pin['sha256'],state='uploaded')
            for i,(name,pin) in enumerate(files.items())]
    row=dict(tag_name=release.TAG,name=release.TITLE,id=1234,prerelease=False,draft=True,assets=assets)
    release.metadata(row,files,True)
    final=dict(row,draft=False,published_at='2026-01-01',html_url=release.LOCATION)
    release.metadata(final,files,False)
    for k,value in [('tag_name','v1.8.6.9'),('name','foreign'),('id',False),('draft',True),
                    ('prerelease',True),('published_at',None),('html_url','other'),('assets',assets[:-1]),
                    ('assets',assets+[assets[0]])]:
        reject(release.metadata,dict(final,**{k:value}),files,False)
    for key,value in [('name',assets[1]['name']),('size',0),('digest','sha256:'+'0'*64),
                      ('id',assets[1]['id']),('state','pending')]:
        invalid=[dict(assets[0],**{key:value}),*assets[1:]]
        reject(release.metadata,dict(row,assets=invalid),files,True)


def kit_checks(folder):
    sample=folder/'kit'
    (sample/'product').mkdir(parents=True)
    (sample/'README.txt').write_bytes(b'\xef\xbb\xbfRead me\n')
    (sample/'product/public.json').write_bytes(b'{}\n')
    (sample/'product/candidate.exe').write_bytes(b'fixture')
    received=folder/'windows'
    shutil.copytree(sample,received)
    (received/'README.txt').write_bytes(b'\xef\xbb\xbfRead me\r\n')
    (received/'product/public.json').write_bytes(b'{}\r\n')
    for i in range(5):
        scratch=folder/f'copy{i}'
        shutil.copytree(received,scratch)
        original=folder/f'ref{i}'
        shutil.copytree(sample,original)
        if i==0:
            assert compare(scratch,original)==3
            continue
        if i==1:
            (scratch/'product/candidate.exe').write_bytes(b'other')
        if i==2:
            (scratch/'README.txt').write_bytes(b'\xef\xbb\xbfRead me\n')
        if i==3:
            (scratch/'product/public.json').unlink()
        if i==4:
            (scratch/'unexpected.cmd').write_bytes(b'unexpected')
        reject(compare,scratch,original)


def archive_checks(folder):
    for name in ('../a','a/./b','/root','a\\.b','a:b','.Git/info','a./b','a\tb'):
        reject(gate.safe,name)
    good=folder/'fixture.zip'
    with zipfile.ZipFile(good,'x') as z:
        z.writestr('A/one',b'one')
    saved=gate.info(good)
    gate.unpack(good,saved,folder/'a')
    assert (folder/'a/A/one').read_bytes()==b'one'
    with zipfile.ZipFile(good,'a') as z:
        z.writestr('a/One',b'bad')
    reject(gate.unpack,good,saved,folder/'b')
    reject(gate.unpack,good,gate.info(good),folder/'c')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        owner_checks(folder)
        recovery_checks()
        pressure_checks()
        gate.final.navigation.preflight()
        action_checks()
        archive_checks(folder)
        kit_checks(folder)
        release_checks()
    print('PASS synthetic owner and publication controls, rejected',rejected)
