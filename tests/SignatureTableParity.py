"""Compare every native built-in DB row, ordering and both exact signature searches."""
import argparse, hashlib, json, statistics, struct, subprocess, time
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    for k in ('reference','candidate','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    a.report=a.report.resolve()
    a.report.parent.mkdir(parents=True,exist_ok=True)
    times={'reference':[],'candidate':[]}
    expected=None
    for block in range(7):
        for name in ('reference','candidate') if block%2==0 else ('candidate','reference'):
            exe=getattr(a,name).resolve()
            dest=a.report.parent/f'sig-{name}-{block}.bin'
            start=time.perf_counter()
            cp=subprocess.run([str(exe),'--signature-db',str(dest)],capture_output=True,timeout=300)
            elapsed=time.perf_counter()-start
            assert cp.returncode==0,(name,cp.returncode,cp.stderr)
            data=dest.read_bytes()
            assert struct.unpack_from('<I',data)[0]==3347
            if expected is None:expected=data
            assert data==expected,(name,block)
            dest.unlink()
            if block:times[name].append(elapsed)
    med={k:statistics.median(v) for k,v in times.items()}
    ratio=med['candidate']/med['reference']
    report={'status':'PASS' if ratio<=1.05 else 'REVIEW','rows':3347,'exact_lookups_per_run':6694,'sha256':hashlib.sha256(expected).hexdigest(),'samples':times,'medians':med,'candidate_over_reference':ratio}
    a.report.write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if report['status']!='PASS':raise SystemExit('Database performance requires review')

if __name__=='__main__':main()
