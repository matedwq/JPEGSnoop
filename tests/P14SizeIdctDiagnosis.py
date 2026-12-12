"""Size diagnostic only: exact production builds and isolated IDCT formula probe."""
import argparse,collections,json,re,struct,subprocess
from pathlib import Path
from P14Cpp20Trial import CHANGED,source_gate,checked_checkout,compiler_evidence
from P13UpdateStubTrial import git
from P13NetworkPEDiagnosis import snapshot,compare,save,sha
from P13ReachabilityCensus import parse_map,read
from P11DependencyBaseline import PRODUCTION_PATHS
PIN='4554100de2631ae1f1521ab1c39b63e35e815a0a'
IMAGE='source/ImgDecode.cpp'
ORIGINAL=b'cos((2*nX+1)*nU*fPi/16) * cos((2*nY+1)*nV*fPi/16)'
DOUBLE=b'::cos(static_cast<double>((2*nX+1)*nU*fPi/16)) * ::cos(static_cast<double>((2*nY+1)*nV*fPi/16))'
ROUNDED=b'static_cast<float>(::cos(static_cast<double>((2*nX+1)*nU*fPi/16))) * static_cast<float>(::cos(static_cast<double>((2*nY+1)*nV*fPi/16)))'
def patch(raw,replacement):
    assert raw.count(ORIGINAL)==1
    return raw.replace(ORIGINAL,replacement)

def probe(root,folder,standard,extra_flags=()):
    # Extract the actual complete function and its production include context.
    # Only the owning class name changes. This is a formula/table oracle,
    # not a substitute for testing the full native decoder.
    text=(root/IMAGE).read_bytes()
    text=text.decode('latin1')
    start=text.index('void CimgDecode::PrecalcIdct()')
    brace=text.index('{',start);depth=0
    for end in range(brace,len(text)):
        if text[end]=='{':depth+=1
        elif text[end]=='}':
            depth-=1
            if not depth:break
    assert depth==0
    prefix=text[:text.index('// ------------------------------------------------------',text.index('#include "JPEGsnoop.h"'))]
    body=text[start:end+1].replace('CimgDecode::','IdctProbe::',1)
    source=prefix+'''
#include <cstdio>
#include <type_traits>
struct IdctProbe {
    float m_afIdctLookup[DCT_SZ_ALL][DCT_SZ_ALL];
    float m_afIdctLookupByCoef[DCT_SZ_ALL][DCT_SZ_ALL];
    int m_anIdctLookup[DCT_SZ_ALL][DCT_SZ_ALL];
    void PrecalcIdct();
};
'''+body+'''
int main() {
    static IdctProbe data;
    static_assert(DCT_SZ_ALL==64 && sizeof(float)==4 && sizeof(int)==4,"IDCT table layout");
    data.PrecalcIdct();
    FILE* f=nullptr;
    if(fopen_s(&f,"tables.bin","wb") || !f)return 1;
    bool ok=fwrite(data.m_afIdctLookup,1,sizeof(data.m_afIdctLookup),f)==sizeof(data.m_afIdctLookup)
        && fwrite(data.m_afIdctLookupByCoef,1,sizeof(data.m_afIdctLookupByCoef),f)==sizeof(data.m_afIdctLookupByCoef)
        && fwrite(data.m_anIdctLookup,1,sizeof(data.m_anIdctLookup),f)==sizeof(data.m_anIdctLookup);
    if(fclose(f))ok=false;
    printf("cos_float_return_bytes=%zu\\n",sizeof(decltype(cos(float{}))));
    return ok?0:2;
}
'''
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/'probe.cpp';file.write_bytes(source.encode('latin1'))
    with (folder/'probe-build.log').open('wb') as log:
        subprocess.run(['cl','/nologo','/O2','/MT','/EHsc','/Gy','/Gw','/std:c++'+standard,
            *extra_flags,'/DWIN32','/D_WINDOWS','/DNDEBUG','/DUNICODE','/D_UNICODE','/DWEBP_BUNDLED_CODEC',
            '/I'+str(root/'source'),'/I'+str(root),str(file),'/Fe:probe.exe','/link','/SUBSYSTEM:CONSOLE','/OPT:REF','/OPT:ICF'],
            cwd=folder,stdout=log,stderr=subprocess.STDOUT,check=True)
    cp=subprocess.run([str(folder/'probe.exe')],cwd=folder,capture_output=True,text=True,check=True,timeout=30)
    raw=(folder/'tables.bin').read_bytes();assert len(raw)==49152
    return raw,cp.stdout.strip()
def table_diff(a,b):
    assert len(a)==len(b)==49152
    groups={}
    for i,name in enumerate(('float','transpose','fixed')):
        x=a[i*16384:(i+1)*16384];y=b[i*16384:(i+1)*16384]
        groups[name]={'different_words':sum(x[j:j+4]!=y[j:j+4] for j in range(0,16384,4)),
                      'reference_sha256':sha(x),'candidate_sha256':sha(y)}
    return {'equal':a==b,'tables':groups}

def map_regions(folder,pe):
    _,rows=parse_map(read(folder/'product.map'))
    # Public-symbol address spans are proxies, not object/section ownership.
    # Aliases with multiple owners are left in a distinct bucket.
    sections=pe['section_details'];base=min(int(r['address'],16)-r['offset'] for r in rows if r['segment']==1)
    # Segment 1 begins at the first section RVA (normally .text).
    image_base=base-sections['.text']['rva']
    result={}
    for name in ('.text','.rdata','.data'):
        section=sections[name];lo=image_base+section['rva'];hi=lo+section['virtual']
        at=collections.defaultdict(set)
        for r in rows:
            address=int(r['address'],16)
            if lo<=address<hi:at[address].add(r['module'])
        keys=sorted(at);counts=collections.Counter()
        for x,y in zip(keys,keys[1:]):
            owners=at[x];counts[next(iter(owners)) if len(owners)==1 else '<alias>']+=y-x
        result[name]={'public_addresses':len(keys),'unattributed_edges':section['virtual']-sum(counts.values()),'span_proxy':dict(counts)}
    return result

def main():
    p=argparse.ArgumentParser()
    for key in ('base','out'):p.add_argument('--'+key,type=Path,required=True)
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
    variants={'A':old,'C':new,'D':{**new,IMAGE:patch(new[IMAGE],DOUBLE)},'E':{**new,IMAGE:patch(new[IMAGE],ROUNDED)}}
    samples={};tables={};returns={};regions={};compiler={}
    try:
        for label,files in variants.items():
            for path,data in files.items():(root/path).write_bytes(data)
            std='14' if label=='A' else '20'
            # Four real product builds, regardless of probe outcome; no
            # selection/acceptance before all measurements are preserved.
            samples[label]=snapshot(root,'x64','JPEGsnoop-1.8.6.8',out,label)
            compiler[label]=compiler_evidence(root,'x64',std)
            obj=list((root/'x64'/'Release').rglob('ImgDecode.obj'));assert len(obj)==1
            for option,name in (('/symbols','imgdecode-symbols.txt'),('/disasm','imgdecode-disassembly.txt')):
                with (out/label/name).open('wb') as log:
                    subprocess.run(['dumpbin',option,str(obj[0])],stdout=log,stderr=subprocess.STDOUT,check=True)
            tables[label],returns[label]=probe(root,out/label/'idct-probe',std)
            regions[label]=map_regions(out/label,samples[label][0])
            print('IDCT probe '+json.dumps({'variant':label,'sha256':sha(tables[label]),'return_type':returns[label]}),flush=True)
    finally:
        for path,data in old.items():(root/path).write_bytes(data)
        source_gate(root)
    pairs={}
    for x,y in (('A','C'),('A','D'),('A','E'),('C','D'),('C','E')):
        d=compare(samples[x],samples[y]);assert d['exact_resources']
        t=table_diff(tables[x],tables[y])
        changes={}
        for name in regions[x]:
            left=regions[x][name]['span_proxy'];right=regions[y][name]['span_proxy']
            changes[name]=sorted([(k,right.get(k,0)-left.get(k,0)) for k in set(left)|set(right)],key=lambda k:abs(k[1]),reverse=True)[:20]
        pairs[x+y]={'pe':d,'table':t,'public_symbol_span_delta_proxy':changes}
        print('Size IDCT pair '+json.dumps({'pair':x+y,'size_delta':d['delta_bytes'],'sections':d['section_deltas'],'tables':t,'public_symbol_span_delta_proxy':changes,
             'math_added':[k for k in d['added_symbols'] if re.search(r'cos|piby|sincos',str(k),re.I)][:30],
             'math_removed':[k for k in d['removed_symbols'] if re.search(r'cos|piby|sincos',str(k),re.I)][:30]}),flush=True)
    result={'status':'DIAGNOSTIC_COMPLETE','qualification':'NOT_PROMOTED','pin':PIN,'pairs':pairs,'regions':regions,'compiler':compiler,'return_types':returns,
            'eligible_size_and_table_candidates':[k for k in ('D','E') if samples[k][0]['bytes']<=samples['A'][0]['bytes'] and tables[k]==tables['A'] and tables[k]==tables['C']]}
    save(out/'size-idct-diagnosis.json',result)
    print('Size IDCT verdict '+json.dumps({'status':result['status'],'eligible_size_and_table_candidates':result['eligible_size_and_table_candidates']}),flush=True)
if __name__=='__main__':main()
