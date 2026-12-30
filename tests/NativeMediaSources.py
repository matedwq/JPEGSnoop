"""Verify or import the exact Classic Photo Viewer dependency closure."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]/'source'/'native_media'
REV='dbbd90484e1f384b318659153279ef41dc7875a07f3f3cbb50e0ec5a923f9196'
PROJECT='https://github.com/matedwq/Classic-Photo-Viewer-UI'
SEEDS=['bmff.cpp','heif_*.cpp','hevc_*.cpp','av1_*.cpp','avif_*.cpp','j2k.cpp','jxl.cpp','jxl_*.cpp','arch/amd64/yuv_avx2.cpp']
PINS=ROOT/'PROVENANCE.json'
LIST=ROOT/'Sources.cmake'
PATCHES={
    'src/j2k.cpp':[
        ('// Restrict multiple tiles to aligned origins.',
         '// A single clipped precinct starts at the tile boundary.\n'
         '            // Multiple precincts still require alignment on that axis.'),
        ('if(x%dx||y%dy)bad();',
         'if((x%dx&&w>dx-x%dx)||(y%dy&&h>dy-y%dy))bad();'),
        ('float red=a+1.402f*d,green=a-0.344136f*b-0.714136f*d;',
         '// sYCC maps reconstructed integer samples after IDWT and level shift.\n'
         '                    a=std::nearbyint(a);b=std::nearbyint(b);d=std::nearbyint(d);\n'
         '                    float red=a+1.402f*d,green=a-0.344136f*b-0.714136f*d;')
    ]
}


def closure(root):
    names=set()
    work=[p for pat in SEEDS for p in root.glob(pat)]
    assert work and all(any(root.glob(pat)) for pat in SEEDS)
    while work:
        path=work.pop().resolve()
        name=path.relative_to(root.resolve()).as_posix()
        if name in names:
            continue
        names.add(name)
        for dep in re.findall(r'^\s*#\s*include\s*"([^"]+)"',path.read_text(encoding='utf8'),re.M):
            work.append(path.parent/dep)
    return sorted(names)


def inspect(root,copy=False):
    names=closure(root/'src' if copy else root/'upstream')
    rows=[]
    for name in ['LICENSE']+['src/'+n for n in names]:
        local=name.replace('src/','upstream/',1)
        original=raw=(root/(name if copy else local)).read_bytes()
        if copy:
            for old,new in PATCHES.get(name,[]):
                assert raw.count(old.encode())==1
                raw=raw.replace(old.encode(),new.encode())
        else:
            for old,new in reversed(PATCHES.get(name,[])):
                assert original.count(new.encode())==1
                original=original.replace(new.encode(),old.encode())
        blob=sha256(b'blob %d\0'%len(original)+original).hexdigest()
        if copy:
            assert subprocess.check_output(['git','rev-parse',REV+':'+name],cwd=root,text=True).strip()==blob
            (ROOT/local).parent.mkdir(parents=True,exist_ok=True)
            if not (ROOT/local).is_file() or (ROOT/local).read_bytes()!=raw:
                (ROOT/local).write_bytes(raw)
        rows.append(dict(path=name,local=local,bytes=len(raw),sha256=sha256(raw).hexdigest(),git_blob_sha256=blob))
        if name in PATCHES:
            rows[-1].update(original_bytes=len(original),original_sha256=sha256(original).hexdigest())
    inputs='set(VIEWER_SOURCES\n'+''.join('  upstream/'+n+'\n' for n in names if n.endswith('.cpp') and not n.startswith('arch/'))+')\n'
    pin=json.dumps(dict(repository=PROJECT,commit=REV,patches=PATCHES,files=rows),indent=2)+'\n'
    if copy:
        PINS.write_bytes(pin.encode())
        LIST.write_bytes(inputs.encode())
        print('Manifest for review',sha256(pin.encode()).hexdigest())
    else:
        assert sha256(pin.encode()).hexdigest()=='f56c79f0c643863950f717a95b2a00281d9d2db9ee287e456df261304ac08ac9'
        assert (PINS.read_bytes(),LIST.read_bytes())==(pin.encode(),inputs.encode())
        assert sorted(p.relative_to(ROOT/'upstream').as_posix()
                      for p in (ROOT/'upstream').rglob('*') if p.is_file())==names
        print('Verified viewer sources',len(names),sum(row['bytes'] for row in rows),'bytes including license')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--import-from',type=Path)
    src=parser.parse_args().import_from
    if src:
        inspect(src,True)
    inspect(ROOT)
