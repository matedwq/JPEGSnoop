"""Compare exact qualified 1.8.6.7 executable and 1.8.6.8 PE section sizes."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

def inspect(path):
    data=path.read_bytes()
    assert data[:2]==b'MZ'
    pe=struct.unpack_from('<I',data,0x3c)[0]
    assert data[pe:pe+4]==b'PE\0\0'
    machine,count=struct.unpack_from('<HH',data,pe+4)
    optional=struct.unpack_from('<H',data,pe+20)[0]
    sections={}
    for i in range(count):
        at=pe+24+optional+40*i
        name=data[at:at+8].rstrip(b'\0').decode('ascii')
        virtual,address,raw,offset=struct.unpack_from('<IIII',data,at+8)
        assert offset+raw<=len(data)
        sections[name]={'raw':raw,'virtual':virtual}
    return {'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'machine':machine,'sections':sections}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('reference','candidate','report'):
        p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    old,new=inspect(a.reference),inspect(a.candidate)
    assert old['machine']==new['machine']
    expected={0x8664:'560b948b641502c565a63aa9ca7c55d1261958e3fb0ae44f5ce892bbd19850b0',0xaa64:'6bcf7433cb5e4fbbb82e5426a5281e95f37c0b1e0da323b4558e34cf5623e9f9'}
    assert old['sha256']==expected[old['machine']]
    license=Path('LICENSE.txt').read_text()
    assert license.encode('utf-16-le') in a.reference.read_bytes()
    assert license.encode('utf-16-le') not in a.candidate.read_bytes()
    sections={k:{f:new['sections'].get(k,{}).get(f,0)-old['sections'].get(k,{}).get(f,0) for f in ('raw','virtual')} for k in sorted(set(old['sections'])|set(new['sections']))}
    r1={0x8664:5788672,0xaa64:6440960}[old['machine']]
    r2={0x8664:5780480,0xaa64:6432768}[old['machine']]
    r32={0x8664:5110272,0xaa64:5633024}[old['machine']]
    result={'delta_vs_r32':new['bytes']-r32,'r1_bytes':r1,'delta_vs_r1':new['bytes']-r1,'delta_vs_r2':new['bytes']-r2,'status':'PASS' if new['bytes']<r32 and sections['.rsrc']['raw']<0 else 'REVIEW','reference':old,'candidate':new,'delta_bytes':new['bytes']-old['bytes'],'section_deltas':sections}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    if result['status']!='PASS': raise SystemExit('Size did not decrease')

if __name__=='__main__':
    main()
