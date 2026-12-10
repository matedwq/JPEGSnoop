"""Same-source, same-compiler PE size audit for /O1 cold UI only."""
import argparse,json
from pathlib import Path
from BinarySizeAudit import inspect

def main():
    p=argparse.ArgumentParser()
    for k in ('reference','candidate','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    old,new=inspect(a.reference),inspect(a.candidate)
    assert old['machine']==new['machine']
    sections={k:{f:new['sections'].get(k,{}).get(f,0)-old['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in sorted(set(old['sections'])|set(new['sections']))}
    result={'status':'PASS' if new['bytes']<old['bytes'] and sections['.text']['virtual']<0 else 'REVIEW','reference':old,'candidate':new,'delta_bytes':new['bytes']-old['bytes'],'section_deltas':sections}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if result['status']!='PASS':raise SystemExit('Cold UI code size did not improve')
if __name__=='__main__':main()
