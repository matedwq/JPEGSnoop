"""Qualify full-range VP8 color and the scalar-to-dispatch transition."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from N11IndexedBmp import context,save,sha
import NativeApplicationTiming as timing


PATHS = {'portable':'SCALAR','x64':'AVX2','ARM64':'NEON'}
BLOCKS = 64
PASSES = {'color': 1152, 'decode': 32}


def analyze(raw,lane):
    lines = raw.decode('ascii').splitlines()
    assert lines[0].split() == [PATHS[lane],'16777216','2322','3']
    assert len(lines) == (1 if lane=='portable' else 1+BLOCKS*8)
    result = {'path':PATHS[lane],'yuv_triples':16777216,'edge_cases':2322,'short_planes':3}
    if lane=='portable':
        return result
    result['passes_per_position'] = PASSES.copy()
    for group, passes in PASSES.items():
        rows = []
        proofs = set()
        for line in lines[1:]:
            key,role,count,ns,proof = line.split()
            if key == group:
                assert int(count) == passes
                proofs.add(int(proof))
                rows.append({'role':role,'seconds':int(ns)/1e9})
        assert len(rows)==BLOCKS*4 and len(proofs)==1 and 0 < next(iter(proofs)) < 2**64
        result[group] = timing.analyze([rows[i:i+4] for i in range(0,len(rows),4)],expected_blocks=BLOCKS)
    return result


def validate(result,lane):
    if lane!='portable':
        for group in ('color','decode'):
            t = result[group]
            print(lane,group,t['status'],t['candidate_over_reference'],t['median_block_ratio'],
                  t['same_binary_median_spread'],flush=True)
            assert t['status']=='PASS' and t['control_gate_pass'] and t['slowdown_gate_pass']


def run(folder,build,lane):
    assert (os.name=='nt') == (lane!='portable')
    report = json.loads((folder/'webp/report.json').read_text())
    assert report['context']==context() and report['status']=='PASS' and report['lane']==lane
    target = build/('N14Vp8Test.exe' if os.name=='nt' else 'N14Vp8Test')
    args = [target]
    if lane!='portable':
        args.append(folder/'webp/fixtures')
    raw = subprocess.run(args,stdout=subprocess.PIPE,check=True,timeout=1500).stdout
    (folder/'vp8.txt').write_bytes(raw)
    result = analyze(raw,lane)
    save(folder/'vp8.json',dict(context=context(),lane=lane,exe=sha(target.read_bytes()),
                                raw=sha(raw),result=result))
    validate(result,lane)


def cross(folder):
    lanes = {}
    for lane in PATHS:
        root = folder/('n11-'+lane)
        doc = json.loads((root/'vp8.json').read_text())
        raw = (root/'vp8.txt').read_bytes()
        assert doc['context']==context() and doc['lane']==lane
        assert doc['raw']==sha(raw) and doc['result']==analyze(raw,lane)
        validate(doc['result'],lane)
        lanes[lane] = doc
    save(folder/'vp8-cross.json',dict(context=context(),lanes=lanes,status='PASS'))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--build',type=Path)
    p.add_argument('--lane',choices=PATHS)
    args = p.parse_args()
    if args.lane:
        run(args.folder.resolve(),args.build.resolve(),args.lane)
    else:
        assert not args.build
        cross(args.folder.resolve())
