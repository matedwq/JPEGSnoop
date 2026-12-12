"""P1.4a5a: restore original IDCT arithmetic, measure isolated size options.
All edits are temporary in one product build root. Nothing is promoted.
"""
import argparse,json,re,subprocess
from pathlib import Path
from P14Cpp20Trial import CHANGED,FILE,source_gate,checked_checkout,compiler_evidence
from P14SizeIdctDiagnosis import IMAGE,DOUBLE,patch,probe,table_diff,map_regions
from P13UpdateStubTrial import git
from P13NetworkPEDiagnosis import snapshot,compare,save,sha
from P11DependencyBaseline import PRODUCTION_PATHS
PIN='7a3b46b6cc7c9ec654d1b4cd28907b1d7cacf051'
def project_flags(raw,flags):
    pattern=rb'<ItemDefinitionGroup Condition="[^"]*Release\|x64\x27">[\s\S]*?</ItemDefinitionGroup>'
    def change(m):
        s=m.group()
        anchor=b'<AdditionalOptions>/Gw %(AdditionalOptions)</AdditionalOptions>'
        assert s.count(anchor)==1
        return s.replace(anchor,b'<AdditionalOptions>/Gw '+flags+b' %(AdditionalOptions)</AdditionalOptions>')
    out,n=re.subn(pattern,change,raw)
    assert n==1 and out!=raw
    return out
def main():
    p=argparse.ArgumentParser()
    for k in ('base','out'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True);p.add_argument('--name',required=True)
    a=p.parse_args();root=a.base.resolve();out=a.out.resolve();current=Path(__file__).resolve().parents[1]
    out.mkdir(parents=True,exist_ok=True)
    assert git(current,'ls-tree','-r','-z',PIN,'--',*PRODUCTION_PATHS)==git(current,'ls-tree','-r','-z','HEAD','--',*PRODUCTION_PATHS)
    source_gate(root)
    old={path:(root/path).read_bytes() for path in CHANGED+[IMAGE]}
    new={path:(current/path).read_bytes() for path in CHANGED+[IMAGE]}
    for path in old:
        checked_checkout(path,git(root,'show','HEAD:'+path),old[path])
        checked_checkout(path,git(current,'show','HEAD:'+path),new[path])
    assert old[IMAGE]==new[IMAGE]
    d={**new,IMAGE:patch(new[IMAGE],DOUBLE)}
    variants={'A':old,'C':new,'D':d}
    flags={'F':b'/Os','G':b'/Ob1','H':b'/Os /Ob1'} if a.arch=='x64' else {}
    for label,option in flags.items():variants[label]={**d,FILE:project_flags(d[FILE],option)}
    samples={};tables={};returns={};compiler={};regions={};imports={}
    try:
        for label,files in variants.items():
            for path,data in files.items():(root/path).write_bytes(data)
            std='14' if label=='A' else '20'
            samples[label]=snapshot(root,a.arch,a.name,out,label)
            compiler[label]=compiler_evidence(root,a.arch,std)
            rows=compiler[label]['command_rows']
            if label in flags:
                for opt in flags[label].decode().split():
                    assert any(re.search(r'(?i)(?:^|\s)'+re.escape(opt)+r'(?:\s|$)',row) for row in rows),(label,opt)
                assert any(re.search(r'(?i)(?:^|\s)/O2(?:\s|$)',row) for row in rows),label
            # Probe uses exact formula and same /O2 /MT with variant-specific
            # size options passed separately; never infer actual pixel parity.
            tables[label],returns[label]=probe(root,out/label/'idct-probe',std,
                extra_flags=flags.get(label,b'').decode().split())
            regions[label]=map_regions(out/label,samples[label][0])
            imports[label]=sorted(set(re.findall(r'(?im)^\s+([\w.-]+\.dll)\s*$',(out/label/'imports.txt').read_text(encoding='utf-8',errors='replace'))))
            assert imports[label]
            print('Size trial variant '+json.dumps({'variant':label,'bytes':samples[label][0]['bytes'],'tables_sha256':sha(tables[label]),'overload':returns[label],'flags':flags.get(label,b'').decode()}),flush=True)
    finally:
        for path,data in old.items():(root/path).write_bytes(data)
        source_gate(root)
    result={'status':'DIAGNOSTIC_COMPLETE','qualification':'NOT_PROMOTED','architecture':a.arch,'pin':PIN,'variants':{},'eligible':[],'compiler':compiler,'regions':regions}
    for label in variants:
        delta=compare(samples['A'],samples[label]);t=table_diff(tables['A'],tables[label])
        same_dll=imports[label]==imports['A'];assert delta['exact_resources'] and same_dll
        row={'bytes':samples[label][0]['bytes'],'size_delta':delta['delta_bytes'],'sections':delta['section_deltas'],'table':t,'flags':flags.get(label,b'').decode(),'exact_resources':True,'same_dlls':same_dll,'pe':delta}
        result['variants'][label]=row
        if label not in ('A','C') and t['equal'] and delta['delta_bytes']<=0:result['eligible'].append(label)
        print('Size trial comparison '+json.dumps({'variant':label,**{k:v for k,v in row.items() if k!='pe'}}),flush=True)
    if a.arch=='x64':
        assert result['variants']['D']['table']['equal'],'Explicit double did not restore reference IDCT'
        assert result['variants']['C']['size_delta']==12800 and result['variants']['D']['size_delta']==10240,'Prior exact size reproduction changed'
    save(out/'size-trials.json',result)
    print('Size trial verdict '+json.dumps({'arch':a.arch,'status':result['status'],'eligible':result['eligible']}),flush=True)
if __name__=='__main__':main()
