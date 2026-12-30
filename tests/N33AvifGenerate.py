"""Create AV1 still vectors from deterministic planar sources with libaom."""
from base64 import b64encode
from pathlib import Path
import json
import subprocess
from tempfile import TemporaryDirectory
from N32HevcGenerate import source,W,H


def generate():
    vectors={}
    with TemporaryDirectory() as d:
        for n,(fmt,depth) in enumerate([(f,b) for f in range(4) for b in (8,10,12)]+[(1,8)]):
            name=f'{(400,420,422,444)[fmt]}-{depth}' if n<12 else 'alternate'
            layout=('gray','yuv420p','yuv422p','yuv444p')[fmt]
            pixel=layout+('' if depth==8 else str(depth)+'le')
            path=Path(d)/(name+'.avif')
            args=['ffmpeg','-loglevel','error','-f','rawvideo','-s',f'{W}x{H}','-pix_fmt',pixel,
                  '-i','-','-frames:v','1','-an','-c:v','libaom-av1','-pix_fmt',pixel,
                  '-color_range','pc' if fmt==0 else 'tv','-still-picture','1','-threads','1',
                  '-cpu-used','5','-crf','26','-f','avif',str(path)]
            subprocess.run(args,input=source(fmt,depth,n+3),check=True)
            data=path.read_bytes()
            pos=data.index(b'av1C')
            assert int.from_bytes(data[pos-4:pos],'big')==12
            cfg=data[pos+4:pos+8]
            stream=data[data.index(b'mdat')+4:]
            assert cfg[0]==129 and len(stream)>10
            vectors[name]=dict(profile=cfg[1]>>5,format=fmt,depth=depth,pixel=pixel,
                               config=cfg.hex(),stream=b64encode(stream).decode())
    print({k:v['config'] for k,v in vectors.items()})
    Path(__file__).with_name('N33AvifStreams.json').write_bytes((json.dumps(vectors,indent=2)+'\n').encode())


if __name__=='__main__':
    generate()
