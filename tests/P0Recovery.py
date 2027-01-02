"""Synthetic P0 checks. No private images or filenames are test inputs."""
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import random
import struct
import subprocess
import sys
import zlib

from N62Damage import profiles
from RepairLayout import historical_path

if not __debug__:
    raise RuntimeError('Assertions required')


def chunk(tag, body=b''):
    return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))


def fixtures():
    cases = {}
    width, height = 128, 64
    row = b'\0' + bytes(range(width))
    raw = row*height

    def add(name, stream, samples, *, color=0, animation=0, before=b'', tail=b'', split=False, crc=False):
        head = struct.pack('>IIBBBBB', width,height,8,color,0,0,animation)
        start = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',head)+before+chunk(b'tEXt',b'padding\0'+b'x'*2300)
        payload = (chunk(b'IDAT',stream[:1])+chunk(b'IDAT',stream[1:])) if split else chunk(b'IDAT',stream)
        body = start+payload+tail
        fixed = body+chunk(b'IEND')
        broken = body if not crc else body[:-1]+bytes([body[-1]^1])+chunk(b'IEND')
        status = 'REPAIRED' if samples is None else 'SALVAGED' if samples else 'UNVERIFIED'
        cases[name+'.png'] = (broken, fixed if status!='UNVERIFIED' else None, status, samples or 0)

    add('whole',zlib.compress(raw),None,split=True)
    add('stored',zlib.compress(17*row+b'\0abc',0),width*17)
    add('truncated',zlib.compress(raw,0)[:7+4*len(row)+8],width*4)
    add('overshoot',zlib.compress(raw+row),width*height)
    add('short',zlib.compress(row*32),width*32,split=True)
    add('bad-filter',zlib.compress(row*9+b'\5'+raw[9*len(row)+1:]),width*9)
    add('first-filter',zlib.compress(b'\5'+raw[1:]),0)
    add('no-row',zlib.compress(row[:-1]),0)
    add('constant',zlib.compress(bytes(len(raw)//2)),0)
    add('invisible',zlib.compress((b'\0'+b''.join(bytes([x,4,3,0]) for x in range(width)))*4),0,color=6)
    palette=chunk(b'PLTE',b'\0\0\0\xff\xff\xff')
    indices=b'\0'+b'\1\0'*(width//2)
    add('index',zlib.compress(indices*2+row),width*2,color=3,before=palette)
    add('bad-index',zlib.compress(row),0,color=3,before=palette)
    add('opaque',zlib.compress(6*row),width*6,tail=chunk(b'XABC',b'damaged'))
    add('reserved',zlib.compress(7*row),width*7,tail=chunk(b'XabC',b'damaged'))
    add('adler',zlib.compress(raw)[:-1]+bytes([zlib.compress(raw)[-1]^1]),width*height)
    # Adam7 first pass is 16 x 8, followed by a partial second pass.
    add('passes',zlib.compress((b'\0'+bytes(range(16)))*11+b'\0abc'),16*11,animation=1)
    fixed=zlib.compressobj(strategy=zlib.Z_FIXED)
    add('fixed',fixed.compress(row*10)+fixed.flush(),width*10)
    rng=random.Random(187)
    stream=zlib.compress(b''.join(b'\0'+bytes(rng.choices(range(20),k=width)) for _ in range(50)))
    assert (stream[2]>>1)&3 == 2
    add('dynamic',stream,width*50,crc=True)
    add('valid-crc',zlib.compress(raw),None,crc=True)
    add('bad-header',b'\0\0'+zlib.compress(raw)[2:],0)
    add('stored-crc-only',zlib.compress(row*4,0),0,crc=True)
    return cases


def jpegs():
    values=profiles()
    result={}
    for k,state,samples in [('whole','REPAIRED',0),('short','UNVERIFIED',0),('half','SALVAGED',32)]:
        data=values[k]
        data=data[:2]+b'\xff\xfe'+(3002).to_bytes(2,'big')+b'x'*3000+data[2:]
        result[k+'.jpg']=(data[:-2],data,state,samples)
    return result


def damage(exe,root,cases):
    for path in ('raw','inputs','copies'):
        (root/path).mkdir()
    for k,data in profiles().items():
        (root/(k+'.jpeg')).write_bytes(data)
    for name,(broken,*_) in cases.items():
        (root/'inputs'/name).write_bytes(broken)
    (root/'cases.txt').write_bytes(''.join(n+'\n' for n in cases).encode())
    subprocess.run([exe,root,'damage'],check=True,timeout=120)
    rows=(root/'outcomes.tsv').read_text().splitlines()
    assert len(rows)==len(cases)
    copies={}
    for key,line in zip(cases,rows,strict=True):
        name,status,samples,leaf=line.split('\t')
        broken,fixed,state,count=cases[key]
        assert name==key and (root/'inputs'/key).read_bytes()==broken
        assert (status,int(samples))==(state,count),(key,line,state,count)
        if fixed is None:
            assert leaf=='-'
        else:
            assert leaf not in copies
            copies[leaf]=fixed
    assert {p.name:p.read_bytes() for p in (root/'copies').iterdir()}==copies
    print('P0 exact copies and negative controls',Counter(c[2] for c in cases.values()),flush=True)


def batch(exe,root,kind,cases):
    from WindowsNativeBatchRegression import invoke
    inputs=root/kind
    inputs.mkdir()
    expected={}
    for name,(broken,fixed,status,count) in cases.items():
        (inputs/name).write_bytes(broken)
        if fixed is None:
            # Standalone diagnostics above must still reject these inputs.
            # Batch keeps only the structurally rechecked bytes in quarantine.
            assert kind=='PNG' and status=='UNVERIFIED' and not count
            if name=='stored-crc-only.png':
                fixed=broken[:-13]+bytes([broken[-13]^1])+chunk(b'IEND')
            else:
                fixed=broken+chunk(b'IEND')
        group={'REPAIRED':'01_verified','UNVERIFIED':'04_unverified'}.get(status)
        if status=='SALVAGED':
            total=64 if kind=='JPEG' else 128*64
            group='02_partial/'+('50-100pct' if 2*count>=total else 'under-50pct')
        expected[name]=(group,fixed)
    destination=root/(kind+'-out')
    initial={}
    # Also force one worker to switch between full, partial and rejected
    # inputs in a single batch. All earlier publications remain immutable.
    for workers in ((4,4,1) if kind=='PNG' else (4,4)):
        files,logs,text=invoke(exe,inputs,destination,formats=kind,workers=workers,
                               auto_repair=kind=='PNG',repair_existing=kind=='JPEG')
        assert 'Decoder queue:' in text and 'Repair by format (worker seconds):' in text,text
        if kind=='PNG':
            assert 'Integrity by format (worker seconds):' in text,text
            assert 'repaired copies 2, partial copies retained 12, unverified copies retained 7, total PNG/APNG copies saved 21' in text,text
            assert 'Unverified copies retained: PNG 7, WebP 0, GIF 0, BMP 0.' in text,text
        if kind=='JPEG':
            line='JPEG Repair: inspected 3, verified recovered copies 1, discarded candidates 0'
            assert line+', partial copies retained 1, unverified copies retained 1, total JPEG copies saved 3' in text,text
            assert 'unverified repair copies retained:' not in text
        all_files={p.relative_to(files).as_posix():p.read_bytes() for p in files.rglob('*') if p.is_file()}
        assert initial.items()<=all_files.items()
        added={}
        for rel,payload in all_files.items():
            if rel in initial:
                continue
            historical_path(rel)
            if rel.startswith('!repair/'):
                key,=[k for k in expected if '_'+k+'.' in Path(rel).name]
                group,wanted=expected[key]
                assert key not in added and payload==wanted and Path(rel).parent.as_posix()==f'!repair/{kind}/{group}',rel
                added[key]=payload
            else:
                assert kind=='PNG' and rel.startswith('PNG/'),rel
        assert set(added)==set(expected),(set(added),set(expected),text)
        assert {p.name:p.read_bytes() for p in inputs.iterdir()}=={k:v[0] for k,v in cases.items()}
        initial=all_files
    print('P0 Windows batch',kind,len(expected),'copies, no replacement on repeat',flush=True)


if __name__=='__main__':
    build,lane=Path(sys.argv[1]).resolve(),sys.argv[2]
    png=fixtures()
    jpg=jpegs()
    with TemporaryDirectory() as temp:
        root=Path(temp)
        damage(build/('N43MediaTest'+('' if lane=='portable' else '.exe')),root,{**png,**jpg})
        if lane!='portable':
            subprocess.run([build/'N43MediaTest.exe',root,'stage'],check=True,timeout=30)
            assert not any('.jpegsnoop.writing.' in p.name for p in root.rglob('*'))
            for kind,cases in [('JPEG',jpg),('PNG',png)]:
                batch(build/'NativeApplicationBatchCli.exe',root,kind,cases)
