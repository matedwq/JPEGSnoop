"""Compare the two real Windows Batch binaries on a synthetic P0 workload."""
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import struct
import sys
import time
import zlib

from NativeApplicationTiming import analyze, plan, BLOCKS, ROLES
from P0Recovery import chunk
from WindowsNativeBatchRegression import invoke

if not __debug__:
    raise RuntimeError('Assertions required')

BASE = '4fee5bb342fd515cb148850552a4d96b8294d84d'
COUNT = 512
REPEATS = 48
FIELDS = ('seconds','integrity','repair')


def generate():
    rng = random.Random(187009)
    header = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',320,320,8,6,0,0,0))
    result = {}
    for i in range(COUNT):
        stripe = b''.join(b'\0'+rng.randbytes(1280) for _ in range(16))
        # Complete zlib streams. Half the images have only 240 of 320 rows
        # and no IEND. Repeating stripes also exercise overlapping matches.
        data = header+chunk(b'IDAT',zlib.compress(stripe*(15 if i%2 else 20)))
        result[f'p{i:04}.bin'] = data if i%2 else data+chunk(b'IEND')
    return result


def sha(data):
    return hashlib.sha256(data).hexdigest()


def observation(exe, role, source, dest, expected):
    assert not dest.exists()
    start = time.perf_counter()
    out,logs,status = invoke(exe,source,dest,formats='PNG',workers=8,auto_repair=True)
    elapsed = time.perf_counter()-start
    assert f'Batch workers: requested 8, started 8, input files {COUNT}' in status,status
    assert f'PNG/APNG: PNG {COUNT}, APNG 0, deep checked {COUNT}, repaired copies 0' in status,status
    match = re.search(r'integrity ([0-9.]+) s, repair ([0-9.]+) s; files ',status)
    assert match and not any(p.is_file() for p in logs.rglob('*')),status
    assert {p.name:p.read_bytes() for p in source.iterdir()}==expected
    originals = {}
    actual = {}
    for p in out.rglob('*'):
        if not p.is_file():
            continue
        rel=p.relative_to(out).as_posix()
        if rel.startswith('PNG/'):
            key=re.fullmatch(r'PNG/\d{8}_(p\d{4}\.bin)\.png\.export\.000001(?:\.partial)?\.png',rel)
            assert key and key[1] not in originals and p.read_bytes()==expected[key[1]],rel
            originals[key[1]]=p.name
        else:
            assert rel not in actual
            actual[rel]=p.read_bytes()
    assert set(originals)==set(expected)
    wanted={}
    details={}
    if role=='candidate':
        times=re.search(r'PNG repair \(worker seconds\): prepare ([0-9.]+), verify ([0-9.]+), publish ([0-9.]+)',status)
        assert times,status
        details=dict(zip(('prepare','verify','publish'),map(float,times.groups()),strict=True))
        assert f'partial copies retained {COUNT//2}, total PNG/APNG copies saved {COUNT//2}' in status,status
        for k,leaf in originals.items():
            if int(k[1:5])%2:
                key='!repair/PNG/02_partial/50-100pct/'+leaf+'.recovered.export.iend.export.png'
                wanted[key]=expected[k]+chunk(b'IEND')
    assert set(actual)==set(wanted),(list(actual)[:2],list(wanted)[:2],status)
    assert actual==wanted
    digest=sha(json.dumps(originals,sort_keys=True).encode())
    shutil.rmtree(dest)
    return dict(seconds=elapsed,integrity=float(match[1]),repair=float(match[2]),
                identity=digest,originals=len(originals),checked_copies=len(actual),**details)


def decision(blocks):
    assert len(blocks)==BLOCKS
    decisions={}
    for field in FIELDS:
        rows=[]
        for i,block in enumerate(blocks):
            assert [row['role'] for row in block]==list(plan(i))
            assert all(len(row['runs'])==REPEATS for row in block)
            rows.append([dict(role=r['role'],seconds=sum(x[field] for x in r['runs'])) for r in block])
        decisions[field]=analyze(rows)
    return decisions


def run(lane, old, new, work):
    work.mkdir()
    expected=generate()
    source=work/'inputs'
    source.mkdir()
    for name,data in expected.items():
        (source/name).write_bytes(data)
    tools=dict(zip(ROLES,(old,new),strict=True))
    report=dict(base=BASE,lane=lane,inputs={k:sha(v) for k,v in expected.items()},workers=8,
                images={k:sha(v.read_bytes()) for k,v in tools.items()},blocks=[])
    assert len(set(report['images'].values()))==2
    result=work/'result.json'
    names=set()
    for i in range(-1,BLOCKS):
        block=[dict(role=k,runs=[]) for k in plan(i)]
        for _ in range(REPEATS):
            for row in block:
                role=row['role']
                entry=observation(tools[role],role,source,work/'batch',expected)
                names.add(entry['identity'])
                assert len(names)==1
                row['runs'].append(entry)
        if i<0:
            report['warmup']=block
        else:
            report['blocks'].append(block)
        result.write_text(json.dumps(report,indent=2))
        stages={k:sum(x[k] for row in block if row['role']=='candidate' for x in row['runs'])/(2*REPEATS)
                for k in ('seconds','integrity','repair','prepare','verify','publish')}
        print(lane,'paired block',i,stages,flush=True)
    summary=decision(report['blocks'])
    report['decisions']=summary
    result.write_text(json.dumps(report,indent=2))
    for k,v in summary.items():
        print(lane,k,v['median_seconds'],v['candidate_over_reference'],v['status'],flush=True)
    assert all(v['status']=='PASS' for v in summary.values()),summary


if __name__=='__main__':
    run(sys.argv[1],*map(lambda name:Path(name).resolve(),sys.argv[2:]))
