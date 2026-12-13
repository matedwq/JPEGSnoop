"""Native integrity comparison: exact semantic fields, buffer/EOF/marker edge cases."""
import argparse,hashlib,json,subprocess,statistics
from pathlib import Path
from JpegRecoveryRegressionSmoke import TINY
def sha(x):return hashlib.sha256(x).hexdigest()
def build(root,work,driver,standard):
    work.mkdir(parents=True)
    exe=work/'probe.exe'
    subprocess.run(['cl','/nologo','/O2','/MT','/EHsc','/std:c++'+standard,
        '/I'+str(root/'source'),str(driver),str(root/'source/JpegIntegrity.cpp'),'/Fe:'+str(exe)],
        cwd=work,check=True)
    return exe
def main():
    p=argparse.ArgumentParser()
    for k in ('base','current','work','report'):p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--candidate-standard',choices=('23','23preview'),required=True)
    a=p.parse_args()
    base,cur,work,report=(x.resolve() for x in (a.base,a.current,a.work,a.report))
    work.mkdir(parents=True)
    fixture=work/'fixtures';fixture.mkdir()
    files=[]
    def add(data):
        f=fixture/f'{len(files):03}.jpg';f.write_bytes(data);files.append(f)
    sos=TINY.index(b'\xff\xda')
    start=sos+2+int.from_bytes(TINY[sos+2:sos+4],'big')
    header=TINY[:start]
    for data in (TINY,TINY[:-2],TINY[:-1],b'',b'\xff\xd8',TINY+b'extra'):add(data)
    tails=(b'\xff\xd9',b'\xff',b'',b'\xff\x00\x11\xff\xd9',b'\xff\xff\xd9',
           b'\xff\xd0\x11\xff\xd1\xff\xd9',b'\xff\xd1\xff\xd9',
           b'\xff\xd8',b'\xff\x01\xff\xd9',b'\xff\xc4\x00\x01')
    for boundary in (65536,131072):
        for delta in (-3,-2,-1,0,1,2):
            prefix=header+b'\x11'*(boundary+delta-len(header))
            for tail in tails:add(prefix+tail)
    assert len(files)==126
    hashes=[sha(f.read_bytes()) for f in files]
    driver=cur/'tests/P14IntegrityProbe.cpp'
    exes=[build(base,work/'old',driver,'20'),build(cur,work/'new',driver,a.candidate_standard)]
    result=[]
    for exe in exes:
        rows=[]
        for i in range(0,len(files),16):
            cp=subprocess.run([str(exe),*map(str,files[i:i+16])],capture_output=True,text=True,check=True,timeout=180)
            rows.extend(line.split('\t') for line in cp.stdout.splitlines())
        assert len(rows)==len(files) and all(len(x)==4 for x in rows)
        result.append(rows)
    assert [sha(f.read_bytes()) for f in files]==hashes
    left,right=result
    diffs=[{'case':i,'old':x[0],'new':y[0]} for i,(x,y) in enumerate(zip(left,right)) if x[0]!=y[0]]
    data={'status':'FAIL' if diffs else 'PASS','cases':len(files),'differences':diffs,
          'semantic_sha256':sha('\n'.join(x[0] for x in left).encode()),
          'timing_ms_diagnostic_only':{k:{name:sum(float(row[i]) for row in rows) for i,name in enumerate(('structure','decoder','total'),1)} for k,rows in zip(('reference','candidate'),result)}}
    report.parent.mkdir(parents=True,exist_ok=True);report.write_text(json.dumps(data,indent=2))
    print('Integrity native parity '+json.dumps(data),flush=True)
    assert not diffs
if __name__=='__main__':main()
