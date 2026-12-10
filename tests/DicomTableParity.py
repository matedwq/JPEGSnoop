"""Check all rows, explicitly diagnose Unicode literals, and time native lookups."""
import argparse, hashlib, json, statistics, struct, subprocess
from pathlib import Path

def parse(data):
    p=0
    def number():
        nonlocal p
        v=struct.unpack_from('<I',data,p)[0];p+=4
        return v
    def string():
        nonlocal p
        n=number()*2
        value=data[p:p+n].decode('utf-16-le');p+=n
        return value
    tags=[(number(),number(),number(),string(),number()) for _ in range(number())]
    uids=[(number(),number(),string(),string(),string()) for _ in range(number())]
    assert p==len(data) and len(tags)==3730 and len(uids)==38
    return tags,uids

def execute(exe, mode, dest):
    cp=subprocess.run([str(exe.resolve()),mode,str(dest)],capture_output=True,timeout=180)
    assert cp.returncode==0,(mode,cp.returncode,cp.stderr)

def main():
    p=argparse.ArgumentParser()
    for k in ('reference','candidate','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    a.report=a.report.resolve();a.report.parent.mkdir(parents=True,exist_ok=True)
    original=a.report.parent/'dicom-reference.bin'
    candidate=a.report.parent/'dicom-candidate.bin'
    execute(a.reference,'--dicom-tables',original)
    execute(a.candidate,'--dicom-tables',candidate)
    old,oldu=parse(original.read_bytes());new,newu=parse(candidate.read_bytes())
    assert oldu==newu
    special={(0x0018,0x1153):'Exposure in \u00b5As',(0x0018,0x8150):'Exposure Time in \u00b5S',(0x0018,0x8151):'X-Ray Tube Current in \u00b5A'}
    changes=[]
    for x,y in zip(old,new):
        assert x[:3]==y[:3] and x[4]==y[4]
        if (y[0],y[1]) in special:
            expected=special[(y[0],y[1])]
            assert y[3]==expected
            # UTF-8 interpreted as a Windows ANSI codepage is the known alternative.
            assert x[3] in (expected,expected.replace('\u00b5','\u00c2\u00b5'),expected.replace('\u00b5','\u0412\u00b5')),(repr(x),repr(y))
            if x!=y:changes.append({'group':y[0],'element':y[1],'old':x[3],'new':y[3]})
        else:
            assert x==y,(x,y)
    execute(a.candidate,'--dicom-missing','unused')
    assert hashlib.sha256(candidate.read_bytes()).hexdigest()=='000e8ebace93d54a759c42aa82c5737f79d773129e22ed798c1825f44489934c', 'Cross-architecture DICOM digest mismatch'
    samples={'reference':[],'candidate':[]}
    for block in range(7):
        for name in ('reference','candidate') if block%2==0 else ('candidate','reference'):
            dest=a.report.parent/f'time-{name}-{block}.txt'
            execute(getattr(a,name),'--dicom-time',dest)
            elapsed,checksum=dest.read_text().split()
            assert int(checksum)==100*3730*3729//2
            if block:samples[name].append(float(elapsed))
            dest.unlink()
    med={k:statistics.median(v) for k,v in samples.items()}
    ratio=med['candidate']/med['reference']
    report={'status':'PASS' if ratio<=1.05 else 'REVIEW','tags':3730,'uid_rows_including_sentinel':38,'old_sha256':hashlib.sha256(original.read_bytes()).hexdigest(),'candidate_sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'explicit_unicode_corrections':changes,'bounded_missing':True,'lookups_per_sample':373000,'native_seconds':samples,'medians':med,'candidate_over_reference':ratio}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=True))
    print(json.dumps(report,indent=2,ensure_ascii=True))
    if report['status']!='PASS':raise SystemExit('DICOM timing requires review')

if __name__=='__main__':main()
