"""Regenerate the deterministic, synthetic test-only x265 elementary streams."""
from base64 import b64encode
import json
from pathlib import Path
import re
import subprocess

W,H=80,72


def source(fmt,depth,seed):
    out=bytearray()
    for c in range(1 if fmt==0 else 3):
        for y in range(H//(2 if c and fmt==1 else 1)):
            for x in range(W//(2 if c and fmt in (1,2) else 1)):
                v=16+((x*(5+c)+y*(9-c*3)+seed*41+((x//7*y//9)^(c*71)))%219)
                out.extend(((v<<(depth-8))+(x*y+seed)% (1<<(depth-8))).to_bytes(1 if depth==8 else 2,'little'))
    return out


def encode(fmt,depth,seed,still=False):
    if still:
        return signal_still(encode(fmt,depth,seed))
    layout=('gray','yuv420p','yuv422p','yuv444p')[fmt]
    pixel=layout+('' if depth==8 else str(depth)+'le')
    args=['ffmpeg','-loglevel','error','-f','rawvideo','-s',f'{W}x{H}','-pix_fmt',pixel,'-i','-',
          '-frames:v','1','-an','-c:v','libx265','-pix_fmt',pixel,'-preset','medium','-crf','21',
          '-x265-params','repeat-headers=1:info=0:pools=none:frame-threads=1:wpp=0:asm=0:log-level=error']
    stream=subprocess.check_output(args+['-f','hevc','-'],input=source(fmt,depth,seed))
    nals=re.split(b'\0\0\0?\x01',stream)[1:]
    assert [n[0]>>1 for n in nals]==[32,33,34,20]
    vps=nals[0][2:].replace(b'\0\0\3',b'\0\0')
    ptl=vps[4:16]
    assert ptl[0] in (1,2,3,4)
    return dict(format=fmt,depth=depth,pixel=pixel,profile=ptl[0],ptl=ptl.hex(),
                nals=[b64encode(n).decode() for n in nals])


def signal_still(main):
    # x265 emits Main Intra (RExt) for keyint=1. For the one-picture
    # Main Still Picture test, signal the subset explicitly on a one-IDR
    # Main stream. Keep slices and coding tools unchanged.
    from base64 import b64decode
    assert main['profile']==1
    ptl=bytes.fromhex(main['ptl'])
    for j,offset in enumerate((4,1)):
        nal=b64decode(main['nals'][j])
        raw=bytearray(nal[2:].replace(b'\0\0\3',b'\0\0'))
        assert raw[offset:offset+12]==ptl
        raw[offset:offset+2]=b'\x03\x70'
        escaped=bytearray(nal[:2])
        for b in raw:
            if b<=3 and escaped.endswith(b'\0\0'):
                escaped.append(3)
            escaped.append(b)
        main['nals'][j]=b64encode(escaped).decode()
    return dict(main,profile=3,ptl='0370'+main['ptl'][4:])


def generate():
    samples={}
    for fmt,code in enumerate(('400','420','422','444')):
        for depth in (8,10,12):
            key=f'{code}-{depth}'
            samples[key]=encode(fmt,depth,len(samples))
    samples['still']=encode(1,8,26,True)
    samples['alternate']=encode(1,8,143)
    print({k:v['profile'] for k,v in samples.items()})
    assert {s['profile'] for s in samples.values()}=={1,2,3,4}
    Path(__file__).with_name('N32HevcStreams.json').write_bytes((json.dumps(samples,indent=2)+'\n').encode())


if __name__=='__main__':
    generate()
