"""Inspect MSVC link map and estimate code ranges attributed to static libraries.

The nearest next public symbol is a range estimate, not an exact contribution.
Unlabelled code, COMDAT aliases, thunks and padding may be attributed to a
neighboring symbol; the PE section size is the authoritative total.
"""
import argparse,collections,json,re
from pathlib import Path
from BinarySizeAudit import inspect

def family(module):
    m=module.lower()
    if ':' not in m:return 'application_objects'
    lib=m.split(':',1)[0]
    if any(x in lib for x in ('webp','sharpyuv')):return 'webp'
    if any(x in lib for x in ('mfc','nafx','uafx','atls','atlthunk')):return 'mfc_atl'
    if any(x in lib for x in ('libcmt','libcpmt','vcruntime','ucrt','msvcrt','msvcprt')):return 'c_cpp_runtime'
    return 'other_library'

def main():
    p=argparse.ArgumentParser()
    for k in ('map','exe','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    text=a.map.read_text(encoding='utf-8-sig',errors='replace')
    segments={}
    for m in re.finditer(r'^\s*([0-9A-Fa-f]{4}):([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]+)H\s+(\S+)\s+CODE\s*$',text,re.M):
        seg,off,length=int(m[1],16),int(m[2],16),int(m[3],16)
        segments[seg]=max(segments.get(seg,0),off+length)
    symbols=collections.defaultdict(list)
    for m in re.finditer(r'^\s*([0-9A-Fa-f]{4}):([0-9A-Fa-f]{8})\s+(\S+)\s+([0-9A-Fa-f]{8,16})\s+([fi ]*)\s+(\S+)\s*$',text,re.M):
        seg,off=int(m[1],16),int(m[2],16)
        if seg not in segments or off>=segments[seg]:continue
        symbols[(seg,off)].append((m[3],m[6]))
    assert len(symbols)>100,('map public code symbols',len(symbols))
    counts=collections.Counter()
    span=collections.Counter()
    by_module=collections.Counter()
    by_library=collections.Counter()
    aliases=0
    for seg,end in segments.items():
        offsets=sorted(o for s,o in symbols if s==seg)
        for i,off in enumerate(offsets):
            names=symbols[(seg,off)]
            aliases+=len(names)-1
            modules=sorted({m for _,m in names})
            families={family(m) for m in modules}
            group=next(iter(families)) if len(families)==1 else 'shared_alias'
            size=(offsets[i+1] if i+1<len(offsets) else end)-off
            counts[group]+=1
            span[group]+=size
            if len(modules)==1:
                by_module[modules[0]]+=size
                by_library[modules[0].split(':',1)[0].lower() if ':' in modules[0] else '(application)']+=size
    product=inspect(a.exe)
    assert product['sections']['.text']['virtual']>0
    report={'status':'PASS','method':'public symbol range estimates, not exact object sizes','pe':product,'code_segment_ends':segments,'unique_public_code_addresses':len(symbols),'alias_count':aliases,'symbol_counts':dict(counts),'estimated_code_ranges':dict(span),'library_estimates':by_library.most_common(),'top_module_estimates':by_module.most_common(100),'webp_public_symbols':[{'symbol':name,'module':module} for names in symbols.values() for name,module in names if family(module)=='webp'][:100]}
    a.report.write_text(json.dumps(report,indent=2))
    print(json.dumps({k:v for k,v in report.items() if k!='webp_public_symbols'},indent=2))
if __name__=='__main__':main()
