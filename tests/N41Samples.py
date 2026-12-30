"""Reproduce original synthetic JPEG 2000 vectors with OpenJPEG 2.5.3."""
from base64 import b64encode,b64decode
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

ORDERS=('LRCP','RLCP','RPCL','PCRL','CPRL')
W,H=65,49


def profile(i):
    depth=(8,8,8,8,8,8,8,8,8,8,10,12,16,12,8,8,8,8,8,8)[i]
    channels=(1,3,3,4,2,3,3,3,3,1,1,1,1,3,3,3,3,3,3,3)[i]
    return dict(depth=depth,channels=channels,signed=i in (9,11,13),lossy=i in (14,15,16,17),
                levels=(i%4) if i<10 else 3,tiled=i in (2,5,8,12,15,19),
                layers=3 if i in (7,16) else 1,mct=i in (1,5,8,13,16,17,19))


def planes(i,seed):
    cfg=profile(i)
    top=1<<cfg['depth']
    colors=[]
    for chan in range(cfg['channels']):
        colors.append([((x*41+y*71+(x*y>>1)+(((x//5)^y)*13)+seed*17+chan*73+
                         (x*x*chan+y*seed)*3)*(top//256)+x*y+chan)%top
                       for y in range(H) for x in range(W)])
    return colors


def generate(exe):
    result={}
    with TemporaryDirectory() as folder:
        scratch=Path(folder)
        for i in range(20):
            cfg=profile(i)
            for order,name in enumerate(ORDERS):
                raw=scratch/'sample.raw'
                depth,ch=cfg['depth'],cfg['channels']
                base=(1<<(depth-1)) if cfg['signed'] else 0
                raw.write_bytes(b''.join((v-base).to_bytes(1 if depth==8 else 2,'big',signed=cfg['signed'])
                                          for p in planes(i,order) for v in p))
                path=scratch/'sample.jp2'
                args=[exe,'-i',raw,'-o',path,'-F',f'{W},{H},{ch},{depth},'+('s' if cfg['signed'] else 'u'),
                      '-p',name,'-n',str(cfg['levels']+1),'-mct',str(int(cfg['mct'])),'-b','16,16',
                      '-C','JPEGsnoop N4.1 generated test','-threads','1']
                if cfg['tiled']:
                    args+=['-t','32,32']
                if cfg['layers']==3:
                    args+=['-r','8,4,1']
                if cfg['lossy']:
                    args+=['-I']
                if i in (6,8):
                    args+=['-SOP','-EPH','-PLT','-TLM']
                if i==18:
                    args+=['-M','2']
                if i==19 and order==0:
                    args+=['-TP','R']
                op=subprocess.run(args,capture_output=True)
                assert op.returncode==0,(args,op.stderr[:300])
                data=path.read_bytes()
                assert data.endswith(b'\xff\xd9')
                result[f'c{i:02}-{order}']=b64encode(data).decode()
    Path(__file__).with_name('N41OpenJpeg.json').write_bytes((json.dumps(result,indent=2)+'\n').encode())


if __name__=='__main__':
    generate(sys.argv[1])
