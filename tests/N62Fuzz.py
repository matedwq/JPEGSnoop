"""Require the existing fixed validation regression and independent replay."""
import argparse
import json
import os
from pathlib import Path
from N02FuzzEvidence import analyze, load, save, ROUTES, RUNS, PARENT, RUN, info


def verify_receipt(proof,run):
    assert proof['run']==run and proof['status']=='PASS'
    assert proof['previous_stress']==dict(commit=PARENT,run_id=RUN)
    assert proof['count']==RUNS*len(ROUTES)==65536
    assert set(proof['routes'])==set(ROUTES)
    for row in proof['routes'].values():
        assert row['executed']==RUNS and row['coverage']>0 and row['features']>0
        assert row['log']['bytes']>0 and len(row['log']['sha256'])==64
    assert proof['report']['bytes']>0 and len(proof['report']['sha256'])==64


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    report=analyze(args.folder)
    assert report==load(args.folder/'report.json')
    assert report['status']=='PASS_N0_2C2_COVERAGE_FUZZ'
    assert report['commit']==os.environ['GITHUB_SHA']
    assert report['previous_stress_per_record_parity'] is True
    assert report['previous_run']==RUN and report['previous_commit']==PARENT
    commands=load(args.folder/'compile_commands.json')
    assert any('JPEGSNOOP_NATIVE_VERIFICATION' in c['command'] for c in commands)
    assert not any('HeifBuiltinDecoder' in c['file'] for c in commands)
    run=dict(repository=os.environ['GITHUB_REPOSITORY'],commit=report['commit'],
             run_id=int(os.environ['GITHUB_RUN_ID']),run_attempt=int(os.environ['GITHUB_RUN_ATTEMPT']))
    proof=dict(run=run,status='PASS',previous_stress=dict(commit=PARENT,run_id=RUN),
               report=info(args.folder/'report.json'),count=report['total_units'],
               routes={name:{k:v for k,v in value.items() if k!='corpus'} for name,value in report['routes'].items()})
    verify_receipt(proof,run)
    save(Path('replay.json'),proof)
    print(json.dumps(proof))
