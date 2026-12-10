"""Stable-to-candidate extraction audit using the real MFC Batch supervisor.

Independent known-object corpus plus differential damaged-input corpus.
Original bytes, exact multiplicity, source identity, engine and video ranges
are compared. Unknown extra spans are reported, not assumed to be valid media.
"""
import argparse
from collections import Counter
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import random
import re
import time

from PIL import Image
import WindowsNativeBatchRegression as native
import LegacyBatchPixelParity as legacy
from WindowsVideoBatchRegression import unescape

def sha(data):
    return hashlib.sha256(data).hexdigest()

def make_corpus(root):
    rng = random.Random(1867003)
    clean = root / 'clean'
    clean.mkdir(parents=True)
    damaged = root / 'damaged'
    legacy.corpus(damaged)
    negative = root / 'negative'
    negative.mkdir()
    fixtures = native.fixture_images()
    pixels = Image.frombytes('RGB',(144,128),rng.randbytes(144*128*3))
    for family, fmt in [('bmp','BMP'),('png_real','PNG'),('apng','PNG'),('tiff_real','TIFF'),('gif_real','GIF'),('webp_real','WEBP'),('jpeg_real','JPEG')]:
        buf = io.BytesIO()
        options = {'quality':93} if fmt=='JPEG' else {'lossless':True} if fmt=='WEBP' else {}
        if family=='apng':
            options.update(save_all=True,append_images=[pixels.transpose(Image.Transpose.FLIP_LEFT_RIGHT)],duration=100,loop=0)
        pixels.save(buf,fmt,**options)
        fixtures[family]=buf.getvalue()
    truth=[]
    for family,payload in fixtures.items():
        assert len(payload)>=2048, family
        for label, offset, copies, suffix in [('start',0,1,'.bin'),('sector',510,2,'.dat'),('block',(1<<20)-2,2,'.raw'),('eof',4093,1,'.unknown')]:
            folder=clean / ('nested' if label in ('sector','eof') else 'top')
            folder.mkdir(exist_ok=True)
            source=folder / f'{family}_{label}_input{suffix}'
            data=bytearray(b'\x97'*offset)
            for i in range(copies):
                if i:
                    data.extend(b'GAP'*11)
                truth.append({'source':source.name,'family':family,'offset':len(data),'bytes':len(payload),'sha256':sha(payload),
                              'engine':'jpeg' if family.startswith('jpeg') else 'any'})
                data.extend(payload)
            if label!='eof':
                data.extend(b'TAIL'*7)
            source.write_bytes(data)
        if len(payload)>4096:
            (damaged / f'{family}_truncated_media.bin').write_bytes(b'PREFIX'+payload[:len(payload)*3//4]+b'\x97'*79)
            broken=bytearray(payload)
            broken[len(broken)//2]^=0x5a
            (damaged / f'{family}_mutated_media.bin').write_bytes(b'PREFIX'+broken+b'TAIL')
    video=Path(__file__).resolve().parent/'fixtures/video'
    for sample in sorted(video.iterdir()):
        if sample.suffix=='.json' or sample.stat().st_size<2048:
            continue
        payload=sample.read_bytes()
        source=clean / f'video_{sample.name}_input.bin'
        source.write_bytes(payload)
        # Exact whole-container truth is asserted only for fixtures already
        # qualified as complete contiguous exports by the native video test.
        if sample.name in ('mjpeg.avi','avc.mp4'):
            truth.append({'source':source.name,'family':'video','offset':0,'bytes':len(payload),'sha256':sha(payload),'engine':'VIDEO'})
    payload=(video/'avc.mp4').read_bytes()
    source=clean/'video_duplicate_input.bin'
    source.write_bytes(b'\x97'*511+payload+b'GAP'*9+payload)
    for offset in (511,511+len(payload)+27):
        truth.append({'source':source.name,'family':'video','offset':offset,'bytes':len(payload),'sha256':sha(payload),'engine':'VIDEO'})
    (negative/'zero_length.bin').write_bytes(b'')
    (negative/'zeros_only.bin').write_bytes(b'\0'*(1<<20))
    (negative/'random_only.bin').write_bytes(rng.randbytes(1<<20))
    (negative/'signature_bait.bin').write_bytes((b'\xff\xd8\xff\xe0\x00\x01'+b'\x89PNG\r\n\x1a\n'+b'RIFF\x00\x00\x00\x00WEBP'+b'\x97'*67)*4096)
    return {'clean':clean,'damaged':damaged,'negative':negative}, truth

def extract(exe, source, dest, repair, workers):
    output, logs, status = native.invoke(exe,source,dest,formats='*',workers=workers,auto_repair=repair,timeout=300)
    paths=[p for p in source.rglob('*') if p.is_file()]
    inputs={p.name:p for p in paths}
    assert len(inputs)==len(paths), 'Audit source names must be unique'
    records=[]
    repaired=[]
    for file in native.originals(output):
        rel=file.relative_to(output)
        assert '.writing' not in file.name
        if rel.parts[0].upper()=='VIDEO':
            continue
        payload=file.read_bytes()
        if any(part.upper()=='RECOVERED' or part.upper().endswith('_RECOVERED') for part in rel.parts[:-1]):
            repaired.append((rel.as_posix(),len(payload),sha(payload)))
            continue
        stem=re.sub(r'^\d{8}_','',file.name,count=1).casefold()
        matches=[name for name in inputs if stem.startswith(name.casefold()+'.')]
        assert len(matches)==1, (str(rel),matches)
        name=matches[0]
        data=inputs[name].read_bytes()
        offsets=[]
        at=data.find(payload)
        while at>=0:
            offsets.append(at)
            at=data.find(payload,at+1)
        assert offsets, ('original not a source byte span',name,str(rel))
        engine=rel.parts[0].upper()
        if engine=='JPG':
            engine='modern-jpeg' if '.carver.' in file.name else 'legacy-jpeg'
        records.append((name,engine,tuple(offsets),len(payload),sha(payload)))
    manifests=list((output/'VIDEO').glob('video_parts*.tsv'))
    for manifest in manifests:
        groups={}
        with manifest.open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f,delimiter='\t'):
                groups.setdefault((unescape(row['source_file']),row['group']),[]).append(row)
        for (source_file,_),parts in groups.items():
            parts.sort(key=lambda r:int(r['part']))
            first=parts[0]
            offset=int(first['source_offset'])
            assert len(parts)==int(first['parts'])
            data=bytearray()
            for i,row in enumerate(parts,1):
                assert int(row['part'])==i and int(row['part_offset'])==len(data)
                part=Path(unescape(row['output_path'])).read_bytes()
                assert len(part)==int(row['bytes'])
                data.extend(part)
            assert len(data)==int(first['stream_bytes'])
            path=Path(source_file)
            assert path.name in inputs
            assert bytes(data)==inputs[path.name].read_bytes()[offset:offset+len(data)]
            records.append((path.name,'VIDEO',(offset,),len(data),sha(data)))
    return Counter(records), Counter(repaired)

def truth_check(records, truth):
    # Duplicate payloads have several possible byte-identical offsets. Require
    # full multiplicity per source/engine and exact offset coverage where a
    # video manifest supplies a definitive position.
    needed=Counter()
    for row in truth:
        engines=('modern-jpeg','legacy-jpeg') if row['engine']=='jpeg' else (row['engine'],)
        for engine in engines:
            offset=row['offset'] if engine=='VIDEO' else None
            needed[(row['source'],engine,row['bytes'],row['sha256'],offset)]+=1
    missing=[]
    for (source,engine,size,digest,offset),count in needed.items():
        observed=sum(n for (s,e,offsets,b,h),n in records.items()
                     if s==source and (engine=='any' or e==engine) and b==size and h==digest
                     and (offset is None or offset in offsets))
        if observed<count:
            missing.append({'source':source,'engine':engine,'bytes':size,'sha256':digest,'offset':offset,'required':count,'found':observed})
    return missing

def rows(counter):
    return [{'record':list(key),'count':n} for key,n in sorted(counter.items())]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference-exe','candidate-exe','root','report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--strict',action='store_true',help='No exemptions relative to published stable')
    args=p.parse_args()
    args.reference_exe=args.reference_exe.resolve()
    args.candidate_exe=args.candidate_exe.resolve()
    root=args.root.resolve()
    root.mkdir(parents=True,exist_ok=False)
    sources,truth=make_corpus(root)
    input_hashes={str(p):sha(p.read_bytes()) for source in sources.values() for p in source.rglob('*') if p.is_file()}
    result={'status':'PENDING','known_objects':truth,'input_files':len(input_hashes),'cases':{}}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    def save():
        args.report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    save()
    failures=False
    review=False
    for name,source,repair in [('clean',sources['clean'],False),('damaged_original',sources['damaged'],False),
                               ('damaged_repair',sources['damaged'],True),('negative',sources['negative'],False)]:
        before, before_rep=extract(args.reference_exe,source,root/(name+'_reference'),repair,1)
        old_truth=truth_check(before,truth) if name=='clean' else []
        for workers in (1,2,4):
            after,after_rep=extract(args.candidate_exe,source,root/f'{name}_candidate_{workers}',repair,workers)
            lost,extra=before-after,after-before
            lost_rep,extra_rep=before_rep-after_rep,after_rep-before_rep
            new_truth=truth_check(after,truth) if name=='clean' else []
            old_missing={(v['source'],v['engine'],v['bytes'],v['sha256'],v['offset']):v['required']-v['found'] for v in old_truth}
            new_misses=[v for v in new_truth if v['required']-v['found']>old_missing.get((v['source'],v['engine'],v['bytes'],v['sha256'],v['offset']),0)]
            case={'workers':workers,'reference_count':sum(before.values()),'candidate_count':sum(after.values()),
                  'reference_repaired':sum(before_rep.values()),'candidate_repaired':sum(after_rep.values()),
                  'reference_truth_misses':old_truth,'candidate_truth_misses':new_truth,
                  'lost_originals':rows(lost),'added_originals':rows(extra),
                  'lost_repairs':rows(lost_rep),'added_repairs':rows(extra_rep),
                  'reference_manifest':rows(before),'candidate_manifest':rows(after),
                  'reference_repair_manifest':rows(before_rep),'candidate_repair_manifest':rows(after_rep)}
            # Intentional R3.1 correction: only three previously identified CR3
            # clean sources, exact old observed spans and exact expected new spans.
            corrected=[]
            if name=='clean' and not args.strict:
                for source_name in ('raw_start_input.bin','raw_sector_input.dat','raw_block_input.raw'):
                    expected=Counter((v['source'],'CR3',tuple(sorted(t['offset'] for t in truth if t['source']==source_name)),v['bytes'],v['sha256']) for v in truth if v['source']==source_name)
                    old=Counter({k:n for k,n in before.items() if k[0]==source_name and k[1]=='CR3'})
                    new=Counter({k:n for k,n in after.items() if k[0]==source_name and k[1]=='CR3'})
                    expected_old_sizes={'raw_start_input.bin':[4180],'raw_sector_input.dat':[4180,8365],'raw_block_input.raw':[4180,8365]}[source_name]
                    if sorted(k[3] for k in old.elements())==expected_old_sizes and new==expected:
                        lost-=old; extra-=new
                        corrected.append(source_name)
            case['intentional_cr3_boundary_corrections']=corrected
            case['unexplained_lost_originals']=rows(lost)
            case['unexplained_added_originals']=rows(extra)
            fail=bool(lost or lost_rep or extra or extra_rep or new_misses)
            needs_review=bool(new_truth or (name=='negative' and (before or after)))
            case['status']='FAIL' if fail else 'REVIEW' if needs_review else 'PASS'
            failures |= fail
            review |= needs_review
            result['cases'][f'{name}_{workers}']=case
            print(name,workers,case['status'],'originals',case['reference_count'],case['candidate_count'],'repairs',case['reference_repaired'],case['candidate_repaired'],'truth misses',len(old_truth),len(new_truth),'lost/added',sum(lost.values()),sum(extra.values()),flush=True)
            save()
    assert input_hashes=={str(p):sha(p.read_bytes()) for source in sources.values() for p in source.rglob('*') if p.is_file()}, 'Input modified'
    result['status']='FAIL' if failures else 'REVIEW' if review else 'PASS'
    save()
    print('EXTRACTION AUDIT',result['status'],flush=True)
    if failures:
        raise SystemExit(1)

if __name__=='__main__':
    main()
