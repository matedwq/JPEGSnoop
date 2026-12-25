#!/usr/bin/env python3
"""Independently reconstruct fixed mutation inputs and validate raw evidence."""
import argparse, collections, hashlib, json, re, shutil, subprocess
from pathlib import Path
LANES=('linux-asan-ubsan','x64','ARM64')
SEEDS={'png':'PNG','apng':'APNG','bmp':'BMP','gif':'GIF','webp':'WEBP','webp_anim':'WEBP','tiff':'TIFF','psd':'PSD','psb':'PSB'}
LIMIT=8*1024*1024
MAX=(1<<64)-1
def info(p):
    with p.open('rb') as f: return {'bytes':p.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}
def digest(raw):
    h=14695981039346656037
    for b in raw:h=((h^b)*1099511628211)&MAX
    return h
def read(p):return json.loads(p.read_bytes())
def analyze(folder,lane):
    rows=[json.loads(s) for s in (folder/'stress.jsonl').read_bytes().splitlines()]
    ranges=[x for x in rows if x['kind']=='range']
    values=(0,1,32,63,64,65,MAX-1,MAX)
    assert ranges==[{'kind':'range','offset':o,'count':n,'accepted':o<=64 and n<=64-o} for o in values for n in values]
    seeds={r['name']:r for r in rows if r['kind']=='seed'}
    assert len([r for r in rows if r['kind']=='seed'])==9 and set(seeds)==set(SEEDS)
    cases=[r for r in rows if r['kind']=='case'];assert len(cases)==948
    expected=[]
    for name,route in SEEDS.items():
        seed=seeds[name];assert seed['route']==route
        raw=bytes.fromhex(seed['hex']);assert 0<len(raw)<65536
        expected.append((name,'valid',0,route,raw))
        for i in range(32):expected.append((name,'truncate',i,route,raw[:len(raw)*i//32]))
        for i in range(64):
            b=bytearray(raw);b[(i*37+11)%len(b)]^=1<<(i%8)
            expected.append((name,'flip',i,route,bytes(b)))
        for i in range(1,9):expected.append((name,'append',i,route,raw+bytes([0xa0+i])*i))
    raw=bytes.fromhex(seeds['png']['hex'])
    expected.extend([('boundary','at_limit',0,'PNG',raw.ljust(LIMIT,b'\0')),
                     ('boundary','over_limit',0,'PNG',raw.ljust(LIMIT+1,b'\0')),
                     ('boundary','missing',0,'PNG',b'')])
    statuses=collections.Counter();reasons=collections.Counter();reads=0;admitted=0
    for r,(seed,op,index,route,raw) in zip(cases,expected,strict=True):
        assert (r['seed'],r['operation'],r['index'],r['route'])==(seed,op,index,route)
        assert r['input_bytes']==len(raw) and r['input_digest']==digest(raw)
        n=r['native'];status=n['status'];full=status=='FULL_DECODE'
        assert status in ('FULL_DECODE','STRUCTURE_ONLY','CODEC_UNAVAILABLE','DECODE_FAILED')
        assert r['fallback_calls']==(0 if full else 1)
        assert r['read_bytes']==(len(raw) if len(raw)<=LIMIT else 0)
        if full:
            assert n['reason']=='NONE' and n['decode_attempted'] and n['width']>0 and n['height']>0
            assert n['supplied_bytes']>0 and n['decoded_pixel_bytes']>0 and n['composited_pixel_bytes']>0
            assert n['frame_count_known'] and n['expected_frames']>0
            assert n['decoded_frames']==n['expected_frames']==n['composited_frames']
            assert n['poster_present']==n['poster_decoded']
            assert not n['unexamined_trailing_bytes'] and not n['untraversed_image_graph']
            assert not n['container_extent_known'] or n['container_bytes']==n['supplied_bytes']
        if op=='valid':assert full
        if op=='at_limit':assert not full
        if op=='over_limit':assert status=='CODEC_UNAVAILABLE' and n['reason']=='LIMIT_EXCEEDED' and not n['decode_attempted']
        if op=='missing':assert status=='CODEC_UNAVAILABLE' and n['reason']=='RESOURCE_UNAVAILABLE'
        statuses[status]+=1;reasons[n['reason']]+=1;reads+=r['read_bytes'];admitted+=r['admitted']
    summary=rows[-1];assert summary['kind']=='summary' and summary['cases']==948
    stats=summary['statistics']
    assert stats=={'requests':948,'admitted':admitted,'complete':statuses['FULL_DECODE'],'partial':statuses['STRUCTURE_ONLY'],
                   'unavailable':statuses['CODEC_UNAVAILABLE'],'failed':statuses['DECODE_FAILED'],
                   'fallbacks':948-statuses['FULL_DECODE'],'input_bytes':reads,'maximum_native':1}
    sparse=[r for r in rows if r['kind']=='sparse']
    sanitized=lane=='linux-asan-ubsan'
    assert sparse==([{'kind':'sparse','offset':(1<<32)+7,'bytes':(1<<32)+8,'read_bytes':0,'status':'PASS'}] if sanitized else [])
    assert len(rows)==64+9+948+1+int(sanitized)
    log=(folder/'test.log').read_text(encoding='utf-8-sig')
    assert log.count('N0.2c1 deterministic stress PASS: 948 cases, 64 range controls')==1
    assert not re.search(r'ERROR: AddressSanitizer|runtime error:|LeakSanitizer|AddressSanitizer:DEADLYSIGNAL',log)
    if sanitized:
        deps=(folder/'linked-sanitizers.txt').read_text()
        assert 'libasan.so' in deps and 'libubsan.so' in deps
        commands=read(folder/'compile_commands.json')
        assert commands and all('-fsanitize=address,undefined' in c['command'] and '-fno-sanitize-recover=all' in c['command'] for c in commands)
        assert any('ImageValidation.cpp' in c['file'] for c in commands)
        assert any('Validation.cpp' in c['file'] for c in commands)
        assert 'Maximum resident set size' in (folder/'memory.txt').read_text()
    return {'status':'PASS_N0_2C1_RESOURCE_STRESS','lane':lane,'commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'cases':948,'range_controls':64,'sparse_64bit':sanitized,'asan_ubsan':sanitized,
            'statuses':dict(statuses),'reasons':dict(reasons),'statistics':stats,
            'evidence':info(folder/'stress.jsonl'),'binary':info(folder/'validator'),
            'seed_identities':{k:hashlib.sha256(bytes.fromhex(v['hex'])).hexdigest() for k,v in seeds.items()},
            'scope':'fixed deterministic mutations of 9 qualified fixtures, actual service, not exhaustive codec fuzzing'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--lane',choices=LANES)
    a=p.parse_args()
    if a.mode=='collect':
        r=analyze(a.out,a.lane);(a.out/'report.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8');print(json.dumps(r))
    else:
        reports=[]
        for lane in LANES:
            r=analyze(a.out/lane,lane);assert r==read(a.out/lane/'report.json');reports.append(r)
        assert all(r['seed_identities']==reports[0]['seed_identities'] for r in reports)
        print(json.dumps({'status':'PASS_N0_2C1_CROSS_REPLAY','lanes':reports}))
