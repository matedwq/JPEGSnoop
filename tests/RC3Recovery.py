"""Synthetic RC3 fixtures. The independent decoder is used by tests only."""
import csv
import io
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from PIL import Image, ImageSequence


def pictures(data):
    with Image.open(io.BytesIO(data)) as im:
        return [(f.size, f.convert('RGBA').tobytes(), f.info.get('duration'))
                for f in ImageSequence.Iterator(im)]


def webp():
    w,h=128,96
    buf=io.BytesIO()
    Image.frombytes('RGB',(w,h),random.Random(1).randbytes(w*h*3)).save(buf,'WEBP',quality=82)
    original=buf.getvalue()
    vp8=original[12:]
    assert vp8[:4]==b'VP8 '
    canvas=(w-1).to_bytes(3,'little')+(h-1).to_bytes(3,'little')

    def wrap(flags,extra,chunks):
        body=b'WEBPVP8X'+pack('<II',10,flags)+canvas+chunks
        return b'RIFF'+pack('<I',len(body)+extra)+body

    anim=b'ANIM'+pack('<IIH',6,0,0)+b'ANMF'+pack('<I',16+len(vp8))+bytes(6)+canvas+pack('<I',60+(2<<24))+vp8
    still=wrap(0,0,vp8)
    motion=wrap(2,0,anim)
    for data in (still,motion):
        assert pictures(data)[0][:2]==pictures(original)[0][:2]
    return {'missing.bin':(wrap(8,64,vp8),still), 'motion.bin':(wrap(26,0,anim),motion),
            'missinganim.bin':(wrap(10,0,vp8),None), 'reserved.bin':(wrap(9,0,vp8),None),
            'badvp8.bin':(wrap(8,0,vp8[:8]+bytes(len(vp8)-8)),None),
            'original.bin':(original,None)}


def gif():
    w,h=76,56
    frames=[]
    for i in range(3):
        frame=Image.frombytes('P',(w,h),random.Random(20+i).randbytes(w*h))
        frame.putpalette(bytes(range(256))*3)
        frames.append(frame)
    buf=io.BytesIO()
    frames[0].save(buf,'GIF',save_all=True,append_images=frames[1:],duration=[50,80,90],loop=3,
                   optimize=False,disposal=2)
    raw=buf.getvalue()

    def table(f):
        return (6<<(f&7)) if f&128 else 0

    p=13+table(raw[10])
    blocks=[]
    while raw[p]!=59:
        image=raw[p]==44
        assert image or raw[p]==33
        p+=11+table(raw[p+9]) if image else 2
        start=p
        while raw[p]:
            p+=1+raw[p]
        if image:
            blocks.append((start,p))
        p+=1
    (a,b),(_,c),(d,e)=blocks
    good=raw[:c+1]+b';'
    bad=raw[:d]+b'\x01\x00'+raw[e:]
    assert pictures(good)==pictures(raw)[:2]
    return {'frames.bin':(bad[:b]+b'\x01\x00'+bad[b:-1],good),
            'first.bin':(raw[:a]+b'\x01\x00'+raw[b:],None),
            'junk.bin':(raw[:b]+b'\x01\x01'+raw[b:],None),
            'intact.bin':(raw,None)}


def resources():
    def dib(w,h,depth,size,compression=0):
        return pack('<IiiHHIIiiII',40,w,h,1,depth,compression,size,0,0,0,0)

    def bmp(data,colors=0):
        return pack('<2sIHHI',b'BM',14+len(data),0,0,54+4*colors)+data

    def ico(data,w,depth):
        return pack('<HHHBBBBHHII',0,1,1,w,w,0,0,1,depth,len(data),22)+data

    w=32
    pixels=bytes([40,120,160,255])*w*w
    mask=bytes(4*w)
    icon=dib(w,w*2,32,len(pixels)+len(mask))+pixels+mask
    rgb=bytes([100,110,120])*w*w
    raw=dib(w,-w,24,len(rgb))+rgb
    palette=b''.join(bytes((i,255-i,3,0)) for i in range(256))
    indexed=dib(w,w*2,8,w*w)+palette+bytes(range(256))*4+mask
    repeats=bytes([107,10,1,0,0,0])*86+b'\x00\x01'
    rle=dib(107,86,8,len(repeats),1)+palette+repeats
    plain=dib(107,86,8,108*86)+palette+(bytes([10])*107+b'\0')*86
    expected=ico(icon,w,32)
    assert pictures(expected)[0][1]==bytes([160,120,40,255])*w*w
    assert pictures(bmp(raw))[0][1]==bytes([120,110,100,255])*w*w
    assert pictures(bmp(plain,256))[0][1]==bytes([3,245,10,255])*107*86
    return {'edge.bin':(b'x'*(2**20-3)+raw,bmp(raw)), 'duplicate.bin':(raw,None),
            'bmp.bin':(bmp(raw),None), 'icon.bin':(b'prefix'+icon,expected),
            'indexed.bin':(indexed,ico(indexed,w,8)), 'short.bin':(icon[:-1],None),
            'shortdib.bin':(raw[:-1],None), 'size.bin':(dib(w,w,24,len(rgb)-1)+rgb,None),
            'palette.bin':(indexed[:43]+b'\1'+indexed[44:],None),
            'aligned.bin':(rle,bmp(plain,256)), 'badpad.bin':(rle[:-5]+b'\1'+rle[-4:],None)}


def admission(root):
    frame=Image.linear_gradient('L').resize((3072,2048)).convert('RGB')
    for name,progressive in [('sequential',False),('progressive',True)]:
        buf=io.BytesIO()
        frame.save(buf,'JPEG',progressive=progressive)
        # A fake SOF inside APP2 must never reduce progressive admission.
        b=buf.getvalue()
        # A large camera APP segment spans the first read. SOF-like
        # payload bytes never determine the admission cost.
        segment=bytes.fromhex("ff e1 40 02 ff c0 00 11")+bytes(16384-4)
        (root/('long-'+name+'.jpg')).write_bytes(b[:2]+segment+b[2:])
        (root/(name+'.jpg')).write_bytes(b[:2]+b'\xff\xe2\0\x06\xff\xc0\0\x11'+b[2:])


def thumbnails(root):
    for n in range(4):
        Image.new('RGB',(93,71),(n*60,100,27)).save(root/f'tile-{n}.jpg',quality=97)


def journal_checks(root,inputs,cases):
    from owner.inventory import journal
    exports=root/'local'
    rows=['source_file\tsource_offset\tsource_bytes\ttype\toutput_path\tdecision']
    targets={}
    for name,start in [('edge.bin',2**20-3),('aligned.bin',0),('icon.bin',6),('indexed.bin',0),('duplicate.bin',0)]:
        data,expected=cases[name]
        if expected:
            kind='BMP' if expected[:2]==b'BM' else 'ICO'
            path=exports/'!repair'/kind/'01_verified'/(name+'.recovered.export.'+kind.lower())
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(expected)
            targets[name]=path
        else:
            kind,path='BMP',targets['edge.bin']
        flag='SAVED' if expected else 'EXACT_DUPLICATE_REUSED'
        rows.append(f'{inputs/name}\t{start}\t{len(data)-start}\t{kind}\t{path}\t{flag}'.replace('\\','\\\\'))
    log=exports/'!repair/dib_occurrences.tsv'
    log.write_text('\n'.join(rows)+'\n',encoding='utf-8')
    journal(log,inputs,exports)

    def reject():
        try:
            journal(log,inputs,exports)
        except AssertionError:
            return
        raise AssertionError('accepted a modified resource journal or payload')

    for name,p in targets.items():
        data=cases[name][1]
        for at in (1,len(data)-1):
            p.write_bytes(data[:at]+bytes([data[at]^1])+data[at+1:])
            reject()
        p.write_bytes(data)
    log.write_text('\n'.join(rows[:-1]+[rows[-1].replace('EXACT_DUPLICATE_REUSED','SAVED')]),encoding='utf-8')
    reject()


def rejected():
    # Structurally bounded RLE8. The first run crosses the row boundary.
    palette=bytes(range(256))*4
    stream=b'\xff\x01'*1024
    dib=pack('<IiiHHIIiiII',40,32,32,1,8,1,len(stream),0,0,0,0)
    bmp=b'BM'+bytes(8)+pack('<I',54+len(palette))+dib+palette+stream
    web=webp()['missing.bin'][0]
    frames=gif()['frames.bin'][0]
    return {'rle.bin':(bmp,bmp[:2]+pack('<I',len(bmp))+bmp[6:]),
            'missing.bin':(web,web[:4]+pack('<I',len(web)-8)+web[8:]),
            'frames.bin':(frames,frames+b';')}


def retained(exe,root):
    from P0Recovery import fixtures,chunk
    data=rejected()
    for name in ('no-row.png','stored-crc-only.png'):
        broken=fixtures()[name][0]
        fixed=(broken[:-13]+bytes([broken[-13]^1]) if name.startswith('stored') else broken)+chunk(b'IEND')
        data[name]=(broken,fixed)
    inputs=root/'damaged'
    inputs.mkdir()
    for name,(broken,_) in data.items():
        (inputs/name).write_bytes(broken)
    for mode in ('retain-index','retain-direct'):
        folder=root/mode
        for repeat in (1,2):
            output=subprocess.check_output([exe,inputs,folder,'0','0',mode],text=True,timeout=60)
            rows=[row.split('\t') for row in output.splitlines() if '\t' in row]
            assert len(rows)==len(data) and all(r[1]=='UNVERIFIED' for r in rows),output
            copies=[p for p in (folder/'review').rglob('*') if p.is_file()]
            assert all(p.parent.name=='04_unverified' for p in copies)
            assert Counter(p.read_bytes() for p in copies)==Counter({v[1]:repeat for v in data.values()})
        high=min(len(b) for b,_ in data.values())-1
        for low,limit in [(0,high),(max(len(v) for _,v in data.values())+1,0)]:
            out=root/(mode+str(low))
            subprocess.run([exe,inputs,out,str(low),str(limit),mode],check=True,timeout=60)
            assert not any((out/'review').rglob('*'))
    assert {p.name:p.read_bytes() for p in inputs.iterdir()}=={k:v[0] for k,v in data.items()}


def large_jpeg(exe,root,lane,build):
    folder=root/'large-jpeg'
    folder.mkdir()
    im=Image.frombytes('RGB',(2048,1536),random.Random(43817).randbytes(2048*1536*3))

    def encode(quality,progressive=False):
        buf=io.BytesIO()
        im.save(buf,'JPEG',quality=quality,subsampling=2,progressive=progressive)
        return buf.getvalue()

    b=encode(77)
    start=b.index(b'\xff\xda')
    reference=pictures(b)
    cases={}
    for key,delta in [('under',-1),('edge',0),('over',1),('large',6*2**20+1)]:
        # Vary only JPEG comments. Keep every byte of the entropy stream.
        gap=2**21+delta-len(b)
        chunks=(gap+64999)//65000
        assert gap>8192
        parts=bytearray()
        for i in range(chunks):
            amount=(gap-len(parts))//(chunks-i)
            parts+=b'\xff\xfe'+pack('>H',amount-2)+b't'*(amount-4)
        data=b[:start]+parts+b[start:]
        assert len(data)==2**21+delta and pictures(data)==reference
        cases[key]=data
    cases['progressive']=encode(93,True)
    assert 2**21<len(cases['progressive'])<4*2**20
    changed=bytearray(cases['over'])
    assert changed[8192]==ord('t')
    changed[8192]^=1
    assert pictures(changed)==reference
    (folder/'changed.jpg').write_bytes(changed)
    for key,data in cases.items():
        (folder/(key+'.jpg')).write_bytes(data)
    log=subprocess.check_output([exe,folder,'large-jpeg'],timeout=120,text=True)
    assert sorted(log.splitlines())==sorted(
        f'{key} {len(data)} '+('3 2' if key=='over' else f'{int(len(data)>2**21)} 1')
        for key,data in cases.items()),log
    assert all((folder/(key+'.jpg')).read_bytes()==data for key,data in cases.items())
    print('Large JPEG comparison under pressure PASS',log,flush=True)
    if lane=='portable':
        return
    from WindowsNativeBatchRegression import invoke
    mixed=root/'large-mixed'
    mixed.mkdir()
    large=encode(93)
    assert len(large)>2**21 and pictures(large)
    (mixed/'photo.bin').write_bytes(large)
    damaged=rejected()
    for name,(broken,_) in damaged.items():
        (mixed/name).write_bytes(broken)
    for workers in (1,4):
        output,_,status=invoke(build/'NativeApplicationBatchCli.exe',mixed,root/f'large-{workers}',
                              formats='JPG,BMP,GIF,WEBP',workers=workers,auto_repair=True)
        images=[p for p in (output/'JPG').rglob('*') if p.is_file()]
        assert len(images)==2 and all(p.read_bytes()==large for p in images),status
        assert all(any(k in p.name for p in images) for k in ('.carver.export.','.legacy.export.'))
        assert 'JPEG Integrity Analysis: checked 2, decoder OK 2, review 0' in status,status
        assert ('JPEG integrity reuse: above 2 MiB 1, exact bytes '+str(len(large))+
                ', comparison misses 0, full decoder calls 1') in status,status
        copies=[p.read_bytes() for p in (output/'!repair').rglob('*')
                if p.is_file() and p.parent.name=='04_unverified']
        assert Counter(copies)==Counter(fixed for _,fixed in damaged.values())
        print('Large mixed Batch',workers,'workers, both JPG exports and retained bytes PASS')


def batch(exe,root,inputs,expected):
    from WindowsNativeBatchRegression import invoke
    from owner.inventory import comparison_name, journal as verify_journal
    previous={}
    for workers in (4,1):
        files,_,status=invoke(exe,inputs,root/'batch',formats='BMP,GIF,WEBP',workers=workers,auto_repair=True)
        assert 'Decoder reservations:' in status,status
        assert 'Decoder waits by format (worker seconds):' in status and 'Exact JPEG reuses' in status
        assert 'Review copies: WebP 2, GIF 1. Verified Windows resources: DIB 2, ICO 2, exact duplicates reused 1' in status,status
        tree={p.relative_to(files):p.read_bytes() for p in files.rglob('*') if p.is_file()}
        assert previous.items()<=tree.items()
        added=[p for p in tree.keys()-previous.keys() if p.parts[0]=='!repair']
        journal,=[p for p in added if p.suffix=='.tsv']
        verify_journal(files/journal,inputs,files)
        entries=list(csv.DictReader(io.StringIO(tree[journal].decode('utf-8-sig')),delimiter='\t'))
        assert Counter(x['decision'] for x in entries)=={'SAVED':4,'EXACT_DUPLICATE_REUSED':1}
        assert sorted(int(x['source_offset']) for x in entries)==[0,0,0,6,2**20-3]
        outputs=[p for p in added if p!=journal]
        assert 'Unverified copies retained: PNG 0, WebP 1, GIF 1, BMP 1.' in status,status
        quarantined=[p for p in outputs if p.parent.name=='04_unverified']
        assert Counter(tree[p] for p in quarantined)==Counter(value[1] for value in rejected().values())
        for p in quarantined:
            assert comparison_name(p.as_posix()) and p.parent.parent.name==p.suffix[1:].upper()
        outputs=[p for p in outputs if p not in quarantined]
        assert Counter(tree[p] for p in outputs)==Counter(expected),outputs
        for p in outputs:
            assert comparison_name(p.as_posix())
            kind=p.suffix[1:].upper()
            group='02_partial/unknown' if kind in ('GIF','WEBP') else '01_verified'
            assert p.parent.as_posix()==f'!repair/{kind}/{group}',p
        previous=tree
    files,_,_=invoke(exe,inputs,root/'off',formats='BMP,GIF,WEBP',workers=2,auto_repair=False)
    assert not any((files/'!repair').rglob('*'))

    # Multiple workers race on the same two resources. Exercise two
    # complete 32-row groups and a partial group at the final join.
    shared=root/'shared'
    shared.mkdir()
    cases=resources()
    for i in range(35):
        (shared/f'{i}.bin').write_bytes(cases['duplicate.bin'][0]+cases['icon.bin'][0])
    files,_,status=invoke(exe,shared,root/'racing',formats='BMP',workers=8,auto_repair=True)
    assert 'DIB 1, ICO 1, exact duplicates reused 68' in status,status
    journal,=(files/'!repair').glob('*.tsv')
    verify_journal(journal,shared,files)
    with journal.open(encoding='utf-8-sig',newline='') as handle:
        records=list(csv.DictReader(handle,delimiter='\t'))
    assert Counter(x['decision'] for x in records)=={'SAVED':2,'EXACT_DUPLICATE_REUSED':68}
    assert Counter(x['type'] for x in records)=={'BMP':35,'ICO':35}
    assert Counter(f.read_bytes() for f in (files/'!repair').rglob('*') if f.is_file() and f!=journal)==Counter(
        (cases['edge.bin'][1],cases['icon.bin'][1]))


def run(build,lane,root):
    inputs=root/'inputs'
    inputs.mkdir()
    cases={**gif(),**webp(),**resources()}
    for name,(data,_) in cases.items():
        (inputs/name).write_bytes(data)
    expected=[v for _,v in cases.values() if v]
    assert len(expected)==7 and min(map(len,expected))>=2048
    for data in expected:
        assert pictures(data)
    journal_checks(root,inputs,cases)
    admission(inputs)
    thumbnails(inputs)
    exe=build/('RC3RecoveryTest'+('' if lane=='portable' else '.exe'))
    for mode,low,high in [('index',0,0),('direct',0,0),('index',4096,8400)]:
        out=root/f'{mode}-{low}'
        text=subprocess.check_output([exe,inputs,out,str(low),str(high),mode],timeout=120,text=True)
        counts=list(map(int,text.split()))
        wanted=[v for v in expected if low<=len(v) and (not high or len(v)<=high)]
        saved={p.name:p.read_bytes() for p in (out/'review').rglob('*') if p.is_file()}
        assert Counter(saved.values())==Counter(wanted),(list(saved),list(map(len,wanted)),counts)
        assert counts[:2]==[len(wanted),int(low==0)] and (counts[2]>0)==bool(low),counts
    retained(exe,root)
    large_jpeg(exe,root,lane,build)
    if lane!='portable':
        (inputs/'rle.bin').write_bytes(rejected()['rle.bin'][0])
        batch(build/'NativeApplicationBatchCli.exe',root,inputs,expected)
    assert all((inputs/k).read_bytes()==v for k,(v,_) in cases.items())
    assert not any('.jpegsnoop.writing.' in p.name for p in root.rglob('*'))
    print('RC5',lane,len(cases),'cases, exact bytes, independent pixels, limits, JPEG pressure OK')


if __name__=='__main__':
    with TemporaryDirectory() as temp:
        run(Path(sys.argv[1]).resolve(),sys.argv[2],Path(temp))
