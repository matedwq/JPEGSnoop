#!/usr/bin/env python3
"""Verify exact baseline/new native validation evidence; no historical rewrite."""
import argparse, hashlib, json
from pathlib import Path
import shutil
import subprocess

QUALIFIED='aefaaf0913e7ae0c322ed316d038287ba2112039'
BASE_RUN='50254542254'
LANES=('portable','x64','ARM64')
PATH='evidence/validation/validation.jsonl'
MARKER='N0.2a complete pixel evidence controls PASS: 4 positive, 22 negative'
def info(p):
    raw=p.read_bytes(); return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def load(p):return json.loads(p.read_bytes())
def analyze(out,lane):
    before=load(out/'baseline-before.json')
    after=load(out/'baseline-after.json')
    assert before['context']==after['context'] and before['lane']==after['lane']==lane
    assert before['context']['source_sha']==QUALIFIED and before['context']['run_id']==BASE_RUN
    assert before['sources']==after['sources'] and not after['errors'] and after['previous_job_status']=='success'
    assert after['before']==info(out/'baseline-before.json')
    assert after['files'][PATH]==info(out/'baseline.jsonl')
    fresh=out/'fresh.jsonl';old=out/'baseline.jsonl'
    rows=[json.loads(s) for s in fresh.read_bytes().splitlines()]
    assert rows and rows[-1]['summary']=='PASS'
    assert old.read_bytes()==fresh.read_bytes(), 'legitimate native evidence changed'
    stat=rows[-1]['statistics']
    assert stat['maximum_native']==1
    assert all(stat[k]>0 for k in ('complete','partial','unavailable','failed','fallbacks'))
    count=0
    for row in rows[:-1]:
        if 'native' not in row:continue
        r=row['native'];count+=1
        full=r['status']=='FULL_DECODE'
        assert row['fallback_calls']==(0 if full else 1)
        if full:
            assert r['reason']=='NONE' and r['decode_attempted']
            assert r['width']>0 and r['height']>0 and r['supplied_bytes']>0
            assert r['frame_count_known'] and r['expected_frames']>0
            assert r['expected_frames']==r['decoded_frames']==r['composited_frames']
            assert r['poster_present']==r['poster_decoded']
            assert not r['unexamined_trailing_bytes'] and not r['untraversed_image_graph']
            assert not r['container_extent_known'] or r['container_bytes']==r['supplied_bytes']
            assert r['decoded_pixel_bytes']>0 and r['composited_pixel_bytes']>0
    assert count==rows[-1]['file_cases']
    assert (out/'test.log').read_text(encoding='utf-8-sig').count(MARKER)==1
    return {'status':'PASS_N0_2A_COMPLETE_EVIDENCE_CONTRACT','lane':lane,
        'baseline_commit':QUALIFIED,'baseline_run':BASE_RUN,
        'controller_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
        'file_cases':count,'synthetic_positive':4,'synthetic_negative':22,
        'statistics':stat,'exact_original_jsonl':info(fresh),
        'baseline_and_fresh_equal':True,'scope':'actual validation service harness; not ordinary EXE release qualification'}

def collect(root,baseline,out,lane):
    # The lane has already created out for build and test logs.
    shutil.copyfile(baseline/'qualification/before.json',out/'baseline-before.json')
    shutil.copyfile(baseline/'qualification/after.json',out/'baseline-after.json')
    shutil.copyfile(baseline/PATH,out/'baseline.jsonl')
    shutil.copyfile(root/'validation.jsonl',out/'fresh.jsonl')
    result=analyze(out,lane)
    (out/'report.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('collect','replay'));p.add_argument('--lane',choices=LANES)
    p.add_argument('--root',type=Path);p.add_argument('--baseline',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.mode=='collect':
        collect(a.root,a.baseline,a.out,a.lane)
    else:
        for lane in LANES:
            folder=a.out/lane
            assert analyze(folder,lane)==load(folder/'report.json')
        print(json.dumps({'status':'PASS_N0_2A_CROSS_REPLAY','lanes':list(LANES)}))
