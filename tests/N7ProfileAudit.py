"""Retain the complete N5.2 timing rows without repackaging any product."""
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import zipfile

from N7Package import REPO, info, save, owner
from P6NativeProductPgo import BLOCKS, MODES, ROLES, REPEATS, analyze, optimization_verdict, ordered

RUN=52712857356
COMMIT='ab753c29a5c7e0f6ae7685bee3a13e49bf652333'
RAW={
    'x64':(18227883346,154325258,'711d55d4817173e145255aaca0fcf6e6cdfe74c0a600b23244c46404517dadc9'),
    'ARM64':(18228826525,154570649,'0dbb2d6296f4c45d53a370c1bf892a0582cdbfb019166c52a2deab4e09d868ad')}


def verify_report(report,arch):
    assert report['arch']==arch and report['commit']==COMMIT
    assert report['status']=='PASS_EXPERIMENT' and not report['feasibility_only']
    assert not report['release_ready'] and not report['clean_source_build']
    original=optimization_verdict(report)
    assert all(report[k]==v for k,v in original.items())
    metrics={}
    for name,_,_,_ in MODES:
        mode=report['performance'][name]
        assert mode['invocations']==(BLOCKS+1)*len(ROLES)*2*REPEATS
        for index,rows in enumerate([mode['warmup'],*mode['blocks']],-1):
            assert tuple(row['role'] for row in rows)==ordered(index)
            for pos,row in enumerate(rows):
                assert row['position']==pos and len(row['observations'])==REPEATS
                assert sum(v['seconds'] for v in row['observations'])==row['seconds']
        summary=analyze(mode['blocks'])
        assert all(mode[k]==v for k,v in summary.items())
        for role in ROLES:
            samples=[v for block in mode['blocks'] for row in block if row['role']==role for v in row['observations']]
            assert len(samples)==2*BLOCKS*REPEATS
            summary[role]=dict(wall=statistics.median(v['seconds'] for v in samples),
                               cpu=statistics.median(v['cpu_seconds'] for v in samples),
                               poll=sorted(set(v['poll_seconds'] for v in samples)))
        metrics[name]=summary
    return dict(status='DIAGNOSTIC_ONLY',producer=RUN,commit=COMMIT,arch=arch,decision=original,
                binaries=report['executables'],performance=metrics)


def collect(directory):
    directory.mkdir(exist_ok=False,parents=True)
    for arch,(identifier,size,digest) in RAW.items():
        api=f'repos/{REPO}/actions/artifacts/{identifier}'
        data=json.loads(subprocess.check_output(['gh','api',api]))
        assert data['name']=='n52-native-product-'+arch and not data['expired']
        assert data['workflow_run']['id']==RUN and data['workflow_run']['head_sha']==COMMIT
        assert data['size_in_bytes']==size and data['digest']=='sha256:'+digest
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/'original.zip'
            with archive.open('xb') as raw:
                subprocess.run(['gh','api',api+'/zip'],stdout=raw,check=True)
            assert info(archive)==dict(bytes=size,sha256=digest)
            with zipfile.ZipFile(archive) as z:
                assert z.testzip() is None and z.namelist().count('report.json')==1
                payload=z.read('report.json')
        original=json.loads(payload,object_pairs_hook=owner.unique)
        (directory/(arch+'-report.json')).write_bytes(payload)
        summary=verify_report(original,arch)
        save(directory/(arch+'-diagnosis.json'),summary)
        print(arch,json.dumps(summary['performance']))


if __name__=='__main__':
    collect(Path('_review/profiles'))
