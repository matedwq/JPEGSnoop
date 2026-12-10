"""Local-only field-corpus audit. Never upload source media or private manifests."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
import traceback
import WindowsNativeBatchRegression as native

CHUNK=16
LIMIT=2*1024**3
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            h.update(b)
    return h.hexdigest()

def under(a,b):
    return a==b or b in a.parents

def config():
    roots={}
    for label in ('1137','14587'):
        value=os.getenv('R4_CONFIG_'+label) or os.getenv('JPEGSNOOP_R4_ROOT_'+label)
        if value:
            p=Path(value).resolve()
            if p.is_dir():
                roots[label]=p
    return roots

def dump(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8')
    tmp.replace(path)

def manifest(folder):
    result=Counter()
    for p in native.originals(folder):
        rel=p.relative_to(folder)
        assert '.writing' not in p.name
        match=re.search(r'r4[0-9]{8}_',p.name,re.I)
        assert match, 'Output provenance marker missing'
        engine=rel.parts[0].upper()
        if engine=='JPG':
            engine='modern-jpeg' if '.carver.' in p.name else 'legacy-jpeg'
        result[(match[0].lower(),engine,p.stat().st_size,sha(p))]+=1
    return result

def rows(c):
    return [{'record':list(k),'count':n} for k,n in sorted(c.items())]

def shards(files):
    group=[]; size=0
    for item in files:
        n=item[1]
        if group and (len(group)>=CHUNK or size+n>LIMIT):
            yield group
            group=[];size=0
        group.append(item);size+=n
    if group:
        yield group

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preflight',action='store_true')
    p.add_argument('--reference-exe',type=Path)
    p.add_argument('--candidate-exe',type=Path)
    p.add_argument('--summary',type=Path,required=True)
    args=p.parse_args()
    roots=config()
    status={'status':'BLOCKED' if len(roots)!=2 else 'READY','collections':{k:{'configured_and_accessible':k in roots} for k in ('1137','14587')}}
    dump(args.summary,status)
    if args.preflight:
        print('R4 preflight:',status['status'],flush=True)
        return
    if not roots:
        print('R4 BLOCKED: no configured corpus directory',flush=True)
        return
    reference=args.reference_exe.resolve()
    candidate=args.candidate_exe.resolve()
    default=Path(os.getenv('RUNNER_TEMP',tempfile.gettempdir()))/'JPEGSnoop-R4'
    local=Path(os.getenv('JPEGSNOOP_R4_WORK_ROOT') or default).resolve()
    if any(under(local,v) or under(v,local) for v in roots.values()):
        raise SystemExit('R4 work and corpus directories must be disjoint')
    if len(roots)==2 and (under(roots['1137'],roots['14587']) or under(roots['14587'],roots['1137'])):
        raise SystemExit('R4 corpus directories must be disjoint')
    local.mkdir(parents=True,exist_ok=True)
    work=Path(tempfile.mkdtemp(prefix='audit-',dir=local))
    private={'scope':'local only','collections':{}}
    summary={'status':'IN_PROGRESS','collections':{}}
    dump(args.summary,summary)
    try:
        for label,source in roots.items():
            files=sorted((p,p.stat().st_size) for p in source.rglob('*') if p.is_file() and not p.is_symlink())
            if not files:
                summary['collections'][label]={'status':'BLOCKED','reason':'empty collection'}
                continue
            stats={'status':'PASS','inputs':len(files),'input_bytes':sum(n for _,n in files),'shards':0,'originals_and_repairs_reference':0,
                   'originals_and_repairs_candidate_1':0,'originals_and_repairs_candidate_4':0,'lost':0,'added':0}
            summary['collections'][label]=stats
            private['collections'][label]={'root':str(source),'shards':[]}
            details=private['collections'][label]['shards']
            index=0
            for j,items in enumerate(shards(files),1):
                part=work/label/f'shard-{j:06}'
                staged=part/'inputs'
                staged.mkdir(parents=True)
                mapping={}
                for original,n in items:
                    index+=1
                    marker=f'r4{index:08}_'
                    suffix=original.suffix if re.fullmatch(r'\.[A-Za-z0-9]{1,12}',original.suffix) else '.bin'
                    dest=staged/(marker+'input'+suffix)
                    before=sha(original)
                    shutil.copyfile(original,dest)
                    assert dest.stat().st_size==n and sha(dest)==before, 'Staged input differs'
                    mapping[marker]={'source':str(original),'staged':dest.name,'bytes':n,'sha256':before}
                before=manifest(native.invoke(reference,staged,part/'reference',workers=1,auto_repair=True,timeout=3600)[0])
                versions={}
                for workers in (1,4):
                    versions[workers]=manifest(native.invoke(candidate,staged,part/f'candidate-{workers}',workers=workers,auto_repair=True,timeout=3600)[0])
                lost={w:before-c for w,c in versions.items()}
                added={w:c-before for w,c in versions.items()}
                detail={'mapping':mapping,'reference':rows(before),'candidate_1':rows(versions[1]),'candidate_4':rows(versions[4]),
                        'lost':{w:rows(c) for w,c in lost.items()},'added':{w:rows(c) for w,c in added.items()}}
                for info in mapping.values():
                    assert sha(Path(info['source']))==info['sha256'], 'Original input changed'
                    assert sha(staged/info['staged'])==info['sha256'], 'Staged input changed'
                details.append(detail)
                stats['shards']+=1
                stats['originals_and_repairs_reference']+=sum(before.values())
                for w,c in versions.items():
                    stats[f'originals_and_repairs_candidate_{w}']+=sum(c.values())
                stats['lost']+=sum(sum(c.values()) for c in lost.values())
                stats['added']+=sum(sum(c.values()) for c in added.values())
                failed=any(lost.values()) or any(added.values())
                if failed:
                    stats['status']='FAIL'
                dump(work/'private-manifest.json',private)
                dump(args.summary,summary)
                print(label,'shard',j,'inputs',len(items),'reference',sum(before.values()),'candidate',sum(versions[1].values()),sum(versions[4].values()),'FAIL' if failed else 'PASS',flush=True)
                if not failed:
                    shutil.rmtree(part)
        for label in ('1137','14587'):
            summary['collections'].setdefault(label,{'status':'BLOCKED','reason':'not configured or inaccessible'})
        states=[v['status'] for v in summary['collections'].values()]
        summary['status']='FAIL' if 'FAIL' in states else 'BLOCKED' if 'BLOCKED' in states else 'PASS'
    except Exception:
        private['error']=traceback.format_exc()
        summary['status']='ERROR'
        print('R4 infrastructure error; inspect local private manifest',flush=True)
    finally:
        dump(work/'private-manifest.json',private)
        dump(args.summary,summary)
    print('R4',summary['status'],flush=True)
    if summary['status'] in ('FAIL','ERROR'):
        raise SystemExit(1)

if __name__=='__main__':
    main()
