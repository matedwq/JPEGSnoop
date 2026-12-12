"""P1.3c5a diagnostic only: reproduce cross-path PE mismatch and isolate same-path ABBA controls."""
import argparse, collections, hashlib, json, re, struct, subprocess
from pathlib import Path
from P13NetworkDefinitionTrial import source_gate, expected_header, FILE
from P13UpdateStubTrial import tree, git, resources
from P13ReachabilityCensus import parse_map, read
from BinarySizeAudit import inspect
from P11DependencyBaseline import PRODUCTION_PATHS

CANDIDATE='944ad4541fa40c52508d3d7d320396d9c553b46f'
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=True),encoding='utf-8')

def detailed_pe(path):
    data=path.read_bytes()
    result=inspect(path)
    pe=struct.unpack_from('<I',data,0x3c)[0]
    opt=pe+24
    assert struct.unpack_from('<H',data,opt)[0]==0x20b
    count=struct.unpack_from('<H',data,pe+6)[0]
    size=struct.unpack_from('<H',data,pe+20)[0]
    sections={}
    for i in range(count):
        at=opt+size+40*i
        name=data[at:at+8].rstrip(b'\0').decode('ascii')
        vs,va,raw,offset=struct.unpack_from('<IIII',data,at+8)
        sections[name]={'virtual':vs,'rva':va,'raw':raw,'offset':offset,
                        'sha256':sha(data[offset:offset+raw])}
    def rva_offset(rva,n):
        for s in sections.values():
            d=rva-s['rva']
            if 0<=d and d+n<=s['raw']:return s['offset']+d
        raise AssertionError(('unmapped RVA',rva,n))
    debug=[]
    assert struct.unpack_from('<I',data,opt+108)[0]>=7
    rva,n=struct.unpack_from('<II',data,opt+112+6*8)
    if n:
        assert n%28==0
        at=rva_offset(rva,n)
        for off in range(at,at+n,28):
            _,stamp,major,minor,kind,length,addr,ptr=struct.unpack_from('<IIHHIIII',data,off)
            assert ptr+length<=len(data)
            payload=data[ptr:ptr+length]
            row={'type':kind,'size':length,'rva':addr,'offset':ptr,'timestamp':stamp,'sha256':sha(payload)}
            if kind==2 and payload[:4]==b'RSDS':
                row['pdb_path']=payload[24:].split(b'\0',1)[0].decode('utf-8',errors='replace')
                row['pdb_path_bytes']=len(payload[24:].split(b'\0',1)[0])
            debug.append(row)
    return {**result,'section_details':sections,'debug':debug,'resources':resources(path)}

def snapshot(root,arch,name,out,label):
    folder=out/label;folder.mkdir()
    with (folder/'build.log').open('wb') as log:
        rc=subprocess.run(['msbuild','JPEGsnoop.sln','/m','/t:Rebuild','/p:Configuration=Release','/p:Platform='+arch,'/verbosity:minimal'],cwd=root,stdout=log,stderr=subprocess.STDOUT).returncode
    assert rc==0,('build failed',label,rc)
    base=root/arch/'Release'/name
    exe=base.with_suffix('.exe') if '.' not in name else Path(str(base)+'.exe')
    mp=Path(str(base)+'.map')
    assert exe.is_file() and mp.is_file()
    info=detailed_pe(exe)
    assert info['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch] and len(info['resources'])==129
    _,rows=parse_map(read(mp));assert len(rows)>10000
    symbols=collections.Counter((r['symbol'],r['module'],r['code']) for r in rows)
    info['map_rows']=len(rows)
    info['map_sha256']=sha(mp.read_bytes())
    info['map_symbols_sha256']=sha(json.dumps(sorted(symbols.items()),ensure_ascii=True).encode())
    (folder/'product.exe').write_bytes(exe.read_bytes())
    (folder/'product.map').write_bytes(mp.read_bytes())
    for arg,filename in (('/imports','imports.txt'),('/headers','headers.txt')):
        with (folder/filename).open('wb') as log:
            assert subprocess.run(['dumpbin',arg,str(exe)],stdout=log,stderr=subprocess.STDOUT).returncode==0
    save(folder/'pe.json',info)
    print('PE snapshot '+json.dumps({'label':label,'bytes':info['bytes'],'sections':info['sections'],'debug':info['debug'],'map_rows':info['map_rows']}),flush=True)
    return info,symbols

def compare(a,b):
    x,s=a;y,t=b
    keys=sorted(set(x['sections'])|set(y['sections']))
    return {'delta_bytes':y['bytes']-x['bytes'],'section_deltas':{k:{f:y['sections'].get(k,{}).get(f,0)-x['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in keys},
            'exact_sections':x['sections']==y['sections'],'exact_resources':x['resources']==y['resources'],
            'same_raw_section_hashes':{k:x['section_details'].get(k,{}).get('sha256')==y['section_details'].get(k,{}).get('sha256') for k in keys},
            'debug_reference':x['debug'],'debug_candidate':y['debug'],
            'removed_symbols':[[list(k),v] for k,v in sorted((s-t).items())],
            'added_symbols':[[list(k),v] for k,v in sorted((t-s).items())]}

def main():
    p=argparse.ArgumentParser()
    for k in ('base','clean','pinned','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    p.add_argument('--name',required=True)
    a=p.parse_args()
    current=Path(__file__).resolve().parents[1];base=a.base.resolve();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    assert git(a.pinned,'rev-parse','HEAD').decode().strip()==CANDIDATE
    assert tree(current)==tree(a.pinned)
    source=source_gate(base,a.clean)
    header=base/FILE;original=header.read_bytes();candidate=(current/FILE).read_bytes()
    assert expected_header(original)==candidate
    samples={}
    try:
        samples['A1']=snapshot(base,a.arch,a.name,out,'A1')
        header.write_bytes(candidate)
        assert header.read_bytes()==candidate
        samples['B1']=snapshot(base,a.arch,a.name,out,'B1')
        samples['B2']=snapshot(base,a.arch,a.name,out,'B2')
        header.write_bytes(original)
        samples['A2']=snapshot(base,a.arch,a.name,out,'A2')
        samples['B_other']=snapshot(current,a.arch,a.name,out,'B_other')
    finally:
        header.write_bytes(original)
        assert not git(base,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
        assert not git(current,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    pairs={'AA':('A1','A2'),'BB':('B1','B2'),'AB1':('A1','B1'),'AB2':('A2','B2'),'B_path':('B1','B_other'),'original_layout':('A1','B_other')}
    comparisons={k:compare(samples[l],samples[r]) for k,(l,r) in pairs.items()}
    strict=lambda c:c['exact_sections'] and c['delta_bytes']==0 and c['exact_resources'] and not c['added_symbols'] and not c['removed_symbols']
    same_path=all(strict(comparisons[k]) for k in ('AA','BB','AB1','AB2'))
    cross_path=not comparisons['original_layout']['exact_sections'] or comparisons['original_layout']['delta_bytes']!=0
    verdict='SAME_PATH_STRICT_PASS_CROSS_PATH_DIFF' if same_path and cross_path else 'SAME_PATH_STRICT_PASS_NOT_REPRODUCED' if same_path else 'REVIEW_SAME_PATH_DIFFERENCE'
    result={'status':'DIAGNOSTIC_COMPLETE','verdict':verdict,'architecture':a.arch,'source':source,'candidate_commit':CANDIDATE,'comparisons':comparisons}
    save(out/'diagnosis.json',result)
    print('PE diagnostic '+json.dumps({'verdict':verdict,'pairs':{k:{f:v[f] for f in ('delta_bytes','section_deltas','exact_sections','exact_resources')} for k,v in comparisons.items()}}),flush=True)
    assert all(c['exact_resources'] for c in comparisons.values()),'Resource regression'
    assert same_path,'Same-path strict PE gate still fails'
if __name__=='__main__':main()
