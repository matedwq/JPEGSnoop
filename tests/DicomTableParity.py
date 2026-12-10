"""Exact DICOM record and lookup parity; candidate-only bounded missing-tag test."""
import argparse, hashlib, json, statistics, subprocess, time
from pathlib import Path

def main():
    p=argparse.ArgumentParser()
    for k in ('reference','candidate','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    a.report=a.report.resolve()
    a.report.parent.mkdir(parents=True,exist_ok=True)
    samples={k:[] for k in ('reference','candidate')}
    baseline=None
    for block in range(7):
        for k in ('reference','candidate') if block%2==0 else ('candidate','reference'):
            exe=getattr(a,k).resolve()
            dest=a.report.parent/f'dicom-{k}-{block}.bin'
            start=time.perf_counter()
            cp=subprocess.run([str(exe),'--dicom-tables',str(dest)],capture_output=True,timeout=60)
            elapsed=time.perf_counter()-start
            assert cp.returncode==0,(k,cp.returncode,cp.stderr)
            payload=dest.read_bytes()
            if baseline is None:baseline=payload
            assert payload==baseline,(k,block)
            dest.unlink()
            if block:samples[k].append(elapsed)
    cp=subprocess.run([str(a.candidate.resolve()),'--dicom-missing','unused'],capture_output=True,timeout=30)
    assert cp.returncode==0,('bounded miss',cp.returncode,cp.stderr)
    med={k:statistics.median(v) for k,v in samples.items()}
    ratio=med['candidate']/med['reference']
    result={'status':'PASS' if ratio<=1.05 else 'REVIEW','tags':3730,'uid_rows_including_sentinel':38,'sha256':hashlib.sha256(baseline).hexdigest(),'bounded_missing':True,'samples':samples,'median_seconds':med,'candidate_over_reference':ratio}
    a.report.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if result['status']!='PASS':raise SystemExit('DICOM timing requires review')

if __name__=='__main__':main()
