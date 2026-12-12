"""Exact isolated IDCT formula parity and full native legacy YCC map parity."""
import argparse,hashlib,json,random,struct,subprocess
from pathlib import Path
from PIL import Image
from P14SizeIdctDiagnosis import probe,table_diff
HASH='efb79ecdbb84fc5be5af9904843bbbe5d34a699a357ff7f98be503a4c5db344f'
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--base',type=Path,required=True);p.add_argument('--current',type=Path,required=True)
    p.add_argument('--work',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    p.add_argument('--reference',type=Path,required=True);p.add_argument('--candidate',type=Path,required=True)
    a=p.parse_args()
    base,cur,work,report,reference,candidate=(x.resolve() for x in (a.base,a.current,a.work,a.report,a.reference,a.candidate))
    work.mkdir(parents=True);report.mkdir(parents=True,exist_ok=True)
    old,_=probe(base,work/'idct-old','14');new,_=probe(cur,work/'idct-new','20',extra_flags=['/Os'] if a.arch=='x64' else [])
    t=table_diff(old,new);data={'status':'PASS' if t['equal'] and sha(old)==HASH else 'FAIL','words':12288,'sha256':sha(new),'table':t}
    (report/'idct-parity.json').write_text(json.dumps(data,indent=2));print('IDCT parity '+json.dumps(data),flush=True)
    assert data['status']=='PASS'
    rng=random.Random(1869056);files={};errors=[]
    for i in range(48):
        # Valid 3-component baseline JPEGs; all supported sampling factors.
        sub=i%3;w,h=(32+16*(i%5),32+16*((i//5)%5))
        image=Image.frombytes('RGB',(w,h),rng.randbytes(w*h*3))
        src=work/f'{i:02}.jpg';image.save(src,'JPEG',quality=45+(i*11)%53,subsampling=sub,progressive=False)
        before=sha(src.read_bytes());outputs=[]
        for name,exe in (('reference',reference),('candidate',candidate)):
            dest=work/f'{i:02}-{name}.bin'
            cp=subprocess.run([str(exe),'--legacy-ycc',str(src),str(dest)],capture_output=True,timeout=90)
            assert cp.returncode==0,(name,i,cp.returncode,cp.stdout,cp.stderr)
            raw=dest.read_bytes();assert struct.unpack_from('<II',raw)==(w,h) and len(raw)==8+6*w*h
            outputs.append(raw)
        assert sha(src.read_bytes())==before
        if outputs[0]!=outputs[1]:errors.append({'case':i,'reference':sha(outputs[0]),'candidate':sha(outputs[1])})
        files[src.name]={'input_sha256':before,'ycc_sha256':sha(outputs[0]),'width':w,'height':h,'sampling':sub}
    data={'status':'FAIL' if errors else 'PASS','cases':len(files),'files':files,'differences':errors}
    (report/'legacy-ycc-parity.json').write_text(json.dumps(data,indent=2));print('Legacy YCC parity '+json.dumps({'status':data['status'],'cases':len(files),'differences':errors}),flush=True)
    assert not errors
if __name__=='__main__':main()
