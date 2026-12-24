#!/usr/bin/env python3
"""Independent replay of typed route evidence, alongside the unchanged 1.8.6.9 oracle."""
import argparse, collections, json, shutil
from pathlib import Path
from N02ValidationEvidenceReplay import analyze as old_analysis, info, LANES, load

REGISTRY={
 'PNG':(0,'ORIGINAL_PNG','SERVICE'), 'APNG':(0,'ORIGINAL_PNG','SERVICE'),
 'WEBP':(1,'ORIGINAL_WEBP','SERVICE'), 'TIFF':(2,'ORIGINAL_TIFF','SERVICE'),
 'DNG':(7,'ORIGINAL_TIFF','SERVICE'), 'BMP':(3,'ORIGINAL_EXTRA','SERVICE'),
 'GIF':(4,'ORIGINAL_EXTRA','SERVICE'), 'PSD':(5,'ORIGINAL_EXTRA','SERVICE'),
 'PSB':(6,'ORIGINAL_EXTRA','SERVICE'), 'JP2':(7,'ORIGINAL_EXTRA','SERVICE'),
 'J2K':(7,'ORIGINAL_EXTRA','SERVICE'), 'JXL':(7,'ORIGINAL_EXTRA','SERVICE'),
 'JPEG':(7,'ORIGINAL_JPEG','DIRECT_ORIGINAL'), 'CAMERA_RAW':(7,'ORIGINAL_RAW','DIRECT_ORIGINAL'),
 'HEIC':(7,'ORIGINAL_HEIF','DIRECT_ORIGINAL'), 'HEIF':(7,'ORIGINAL_HEIF','DIRECT_ORIGINAL'),
 'AVIF':(7,'ORIGINAL_HEIF','DIRECT_ORIGINAL'), 'EXCLUDED':(7,'ORIGINAL_UNSPECIFIED','SERVICE')
}
LEGACY={'PNG/APNG':'PNG','WEBP':'WEBP','TIFF':'TIFF','BMP':'BMP','GIF':'GIF','PSD':'PSD','PSB':'PSB','EXCLUDED':'EXCLUDED'}
def rows(path):return [json.loads(line) for line in path.read_bytes().splitlines()]
def analyze(folder,lane):
    baseline=old_analysis(folder,lane)
    assert baseline==load(folder/'report.json')
    records=rows(folder/'routes.jsonl')
    registry=[r for r in records if 'registry' in r]
    assert len(registry)==18 and {r['registry']:(r['legacy_family'],r['original'],r['dispatch']) for r in registry}==REGISTRY
    historical=[r for r in records if r.get('group')=='historical']
    explicit=[r for r in records if r.get('group')=='explicit']
    assert len(records)==18+44+5 and len(historical)==44 and len(explicit)==5
    previous=[r for r in rows(folder/'fresh.jsonl') if 'native' in r]
    assert len(previous)==44
    counts=collections.defaultdict(collections.Counter)
    for row,prior in zip(historical,previous):
        n=prior['native']; full=n['status']=='FULL_DECODE'
        route=LEGACY[prior['family']]; family,original,_=REGISTRY[route]
        assert row=={'case':prior['case'],'group':'historical','route':route,'legacy_family':family,
                     'verifier':'NATIVE' if full else original,'native_status':n['status'],'reason':n['reason'],
                     'public_status':'DECODE_OK' if full else 'ORIGINAL_VERIFIER_STATUS',
                     'fallback_calls':prior['fallback_calls'],'admitted':prior['admitted']}
        counts[route][row['verifier']]+=1
    assert [r['route'] for r in explicit]==['DNG','JP2','J2K','JXL','APNG']
    for row in explicit:
        route=row['route']; family,original,_=REGISTRY[route]; complete=route=='APNG'
        assert row=={'case':route,'group':'explicit','route':route,'legacy_family':family,
                     'verifier':'NATIVE' if complete else original,
                     'native_status':'FULL_DECODE' if complete else 'CODEC_UNAVAILABLE',
                     'reason':'NONE' if complete else 'UNSUPPORTED_VARIANT','public_status':'DECODE_OK',
                     'fallback_calls':0 if complete else 1,'admitted':complete}
    return {'status':'PASS_N0_2B1_TYPED_ROUTES','lane':lane,'registry_routes':18,
            'historical_cases':44,'explicit_cases':5,'route_evidence':info(folder/'routes.jsonl'),
            'old_evidence':baseline['exact_original_jsonl'],
            'historical_route_counts':{k:dict(v) for k,v in sorted(counts.items())},
            'scope':'actual service; direct-original routes classified, not yet instrumented'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--lane',choices=LANES);p.add_argument('--root',type=Path)
    a=p.parse_args()
    if a.mode=='collect':
        shutil.copyfile(a.root/'routes.jsonl',a.out/'routes.jsonl')
        r=analyze(a.out,a.lane)
        (a.out/'routes-report.json').write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
        print(json.dumps(r))
    else:
        results={}
        for lane in LANES:
            r=analyze(a.out/lane,lane)
            assert r==load(a.out/lane/'routes-report.json');results[lane]=r
        # Registry, statuses, fallback counts and reasons are architecture neutral.
        # Compare semantic records; the historical file evidence is separately byte-exact per lane.
        reference=rows(a.out/'portable'/'routes.jsonl')
        assert all(rows(a.out/lane/'routes.jsonl')==reference for lane in LANES)
        print(json.dumps({'status':'PASS_N0_2B1_CROSS_REPLAY','lanes':list(LANES),'records':len(reference)}))
