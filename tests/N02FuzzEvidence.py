#!/usr/bin/env python3
"""Pinned previous stress evidence, frozen seed inputs, coverage-guided results."""
import argparse, hashlib, json, re, shutil, subprocess
from pathlib import Path
RUN=51767460396
PARENT='ef64a59a46be6cb7abd5ffa0411e0b31a614a832'
LANES={
 'linux-asan-ubsan':'7681b7416ebdfa3da5f80d97b95722923288c89d96ff26107fb95d77ac9bd144',
 'x64':'70a1f547211cae94832016e351185c8d3e98a54a3753a1b6c0448caffce82952',
 'ARM64':'70a1f547211cae94832016e351185c8d3e98a54a3753a1b6c0448caffce82952'}
ROUTES={'PNG':('png',),'APNG':('apng',),'BMP':('bmp',),'GIF':('gif',),
        'WEBP':('webp','webp_anim'),'TIFF':('tiff',),'PSD':('psd',),'PSB':('psb',)}
SEEDS={
 'png':'349cebafcdcbb1a764dc273dcc2c9efba4933fb8ce399de508fdf7d83f4fa9d0',
 'apng':'a5e23d48052e30107d146c131acae8f2bba03ad29a87ec0a693835142677af44',
 'bmp':'3d548d367cf8dc57a25bfbd4e6a78355eaf98efa5cb551031ea10570be8b6891',
 'gif':'21e3d81d33fb1cb0fa196bd8f306a589c25a471ed6e0aecb8b327c47b2c2f9d6',
 'webp':'e5496beafd8bd92c625de4a61fe42eefd0046c3bbaff67210671424e4650d2d2',
 'webp_anim':'80a7776bebcbf18fd8b4a1bc393659e2f5330a4370910cf2223393379c5fb604',
 'tiff':'1d7b83375e0f0c5803c18786168ebdf064f49f867b51a6d1c51199831d6b08c6',
 'psd':'e686e65b21c574e97e0851edb862032248e1abc24ff8329b38ad7a82da259d52',
 'psb':'cd7e9a50fc06ecf5a2843e37bfff284c40638d95d468d3151d094cf6a678dece'}
RUNS=8192
def digest(raw):return hashlib.sha256(raw).hexdigest()
def info(path):
    raw=path.read_bytes();return {'bytes':len(raw),'sha256':digest(raw)}
def load(path):return json.loads(path.read_bytes())
def save(path,value):path.write_text(json.dumps(value,sort_keys=True,indent=2)+'\n',encoding='utf-8')
def prior(root):
    canonical=None
    for lane,sha in LANES.items():
        raw=(root/'prior'/lane/'stress.jsonl').read_bytes()
        assert digest(raw)==sha,(lane,'previous raw evidence changed')
        records=[json.loads(s) for s in raw.splitlines()]
        assert len([r for r in records if r['kind']=='case'])==948
        assert len([r for r in records if r['kind']=='range'])==64
        normalized=[r for r in records if r['kind']!='sparse']
        if canonical is None:canonical=normalized
        else:assert normalized==canonical,('per-record stress parity',lane)
    seeds={r['name']:bytes.fromhex(r['hex']) for r in canonical if r['kind']=='seed'}
    assert {k:digest(v) for k,v in seeds.items()}==SEEDS
    return seeds
def prepare(incoming,out):
    out.mkdir(exist_ok=False)
    for lane in LANES:
        folder=out/'prior'/lane;folder.mkdir(parents=True)
        shutil.copyfile(incoming/lane/'_stress_evidence'/'stress.jsonl',folder/'stress.jsonl')
    seeds=prior(out)
    for route,names in ROUTES.items():
        for sub in ('initial','corpus','crashes'):
            (out/route/sub).mkdir(parents=True)
        for name in names:
            (out/route/'initial'/name).write_bytes(seeds[name])
            (out/route/'corpus'/name).write_bytes(seeds[name])
def analyze(root):
    seeds=prior(root)
    commands=load(root/'compile_commands.json')
    assert commands and all('-fsanitize=fuzzer-no-link,address,undefined' in x['command'] and
                            '-fno-sanitize-recover=all' in x['command'] for x in commands)
    for name in ('NativeApplicationFuzz.cpp','ImageValidation.cpp','Validation.cpp','TiffPages.cpp','Psd.cpp'):
        assert any(Path(x['file']).name.casefold()==name.casefold() for x in commands),name
    symbols=(root/'symbols.txt').read_text()
    for name in ('LLVMFuzzerTestOneInput','__asan_init','__ubsan_handle_type_mismatch_v1','__sanitizer_cov_trace_pc_guard'):
        assert name in symbols or (name=='__sanitizer_cov_trace_pc_guard' and '__sanitizer_cov_8bit_counters_init' in symbols),name
    result={}
    for route,names in ROUTES.items():
        folder=root/route
        assert {p.name:p.read_bytes() for p in (folder/'initial').iterdir()}=={n:seeds[n] for n in names}
        assert not list((folder/'crashes').iterdir())
        log=(folder/'fuzz.log').read_text(errors='replace')
        assert not re.search(r'ERROR: (?:AddressSanitizer|libFuzzer|LeakSanitizer)|runtime error:|UndefinedBehaviorSanitizer|N02_FUZZ_CONTRACT_FAILURE|SUMMARY: AddressSanitizer',log)
        done=re.findall(r'^#(\d+)\s+DONE\s+cov:\s*(\d+)\s+ft:\s*(\d+)',log,re.M)
        assert len(done)==1 and int(done[0][0])==RUNS and int(done[0][1])>0 and int(done[0][2])>0,(route,done)
        units=re.findall(r'^stat::number_of_executed_units:\s*(\d+)',log,re.M)
        assert units==[str(RUNS)],(route,units)
        corpus={p.name:info(p) for p in sorted((folder/'corpus').iterdir())}
        assert corpus and all(0<v['bytes']<=16384 for v in corpus.values())
        result[route]={'executed':RUNS,'coverage':int(done[0][1]),'features':int(done[0][2]),
                       'corpus':corpus,'log':info(folder/'fuzz.log')}
    return {'status':'PASS_N0_2C2_COVERAGE_FUZZ','commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),
            'previous_run':RUN,'previous_commit':PARENT,'previous_stress_per_record_parity':True,
            'routes':result,'total_units':RUNS*len(ROUTES),'binary':info(root/'fuzzer'),
            'scope':'Linux Clang libFuzzer + ASan/UBSan; actual file validation service, fixed seed and run budgets; original verifier is a sentinel'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('prepare','collect','replay'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--incoming',type=Path);a=p.parse_args()
    if a.mode=='prepare':prepare(a.incoming,a.out)
    else:
        r=analyze(a.out)
        if a.mode=='collect':save(a.out/'report.json',r)
        else:assert r==load(a.out/'report.json')
        print(json.dumps({k:v for k,v in r.items() if k!='routes'}))
        for route,row in r['routes'].items():
            print(json.dumps({'route':route,'executed':row['executed'],'coverage':row['coverage'],'features':row['features'],'corpus_files':len(row['corpus'])}))
