"""Independent JPEG XL boxes, partial codestreams, orientation and timing."""
from base64 import b64decode
from dataclasses import dataclass,replace
from pathlib import Path
from struct import pack
import json
from N11IndexedBmp import sha,BAD,FULL

REJECT=('CODEC_UNAVAILABLE','UPSTREAM_REJECTION_UNCLASSIFIED')
data=Path(__file__).with_name('N42JxlStreams.json').read_bytes()
assert sha(data)=='6a3dc6d25453d09049cf3f7fc03c69480cf6665ddf42068980eed0c84f5c30be'
FILES={k:b64decode(v) for k,v in json.loads(data).items()}
MAGIC=b'\0\0\0\x0cJXL \r\n\x87\n'


def box(name,payload):
    return pack('>I4s',len(payload)+8,name)+payload


PREFIX=MAGIC+box(b'ftyp',b'jxl '+bytes(4)+b'jxl ')


@dataclass
class Case:
    data:bytes
    source:str
    raw:bytes
    ranges:list
    boxes:int
    outcome:tuple=FULL
    extract:bool=True
    family:str='JXL'


def properties(key):
    if key.startswith('animation'):
        idx=int(key[-1])
        return 8,8,idx+1,idx!=3,idx,[50,70,120,20]
    kind,depth,channels=key.split('-')
    modular=kind=='mod'
    channel=int(channels)
    return int(depth),0 if channel%2 else int(depth),2*channel-int(modular),modular,0,[]


def cases():
    result={}
    for key,data in FILES.items():
        offset=data.index(b'jxlc')+4 if data.startswith(MAGIC) else 0
        payload=data[offset:]
        assert payload.startswith(b'\xff\x0a')
        head=data[:offset-8] if offset else PREFIX
        n=3 if offset else 2
        result['raw-'+key]=Case(payload,key,payload,[[0,len(payload)]],0)
        result['box-'+key]=Case(head+box(b'jxlc',payload),key,payload,[[len(head)+8,len(payload)]],n+1)
        long=head+pack('>I4sQ',1,b'jxlc',16+len(payload))+payload
        result['long-'+key]=Case(long,key,payload,[[len(head)+16,len(payload)]],n+1)
        joined=head
        ranges=[]
        middle=len(payload)//2
        for seq,piece in enumerate((payload[:1],payload[1:middle],payload[middle:])):
            ranges.append([len(joined)+12,len(piece)])
            joined+=box(b'jxlp',pack('>I',seq+(0x80000000 if seq==2 else 0))+piece)
            if seq==1:
                joined+=box(b'free',bytes(17))
        result['split-'+key]=Case(joined,key,payload,ranges,n+4)
        if key.startswith('animation') or key in ('mod-16-3','dct-8-4'):
            c=result['split-'+key]
            at=ranges[-1][0]-4
            for label,val in [('no-end',2),('bad-seq',0x80000001),('gap',0x80000003)]:
                value=joined[:at]+pack('>I',val)+joined[at+4:]
                result[f'{label}-{key}']=replace(c,data=value,outcome=BAD,extract=False)
            result['cut-'+key]=replace(c,data=joined[:-1],outcome=BAD,extract=False)
            result['double-'+key]=replace(c,data=joined+box(b'jxlc',payload),outcome=BAD,extract=False)
            if key.startswith('animation'):
                value=payload[:-48]+bytes([255])*24+payload[-24:]
                result['entropy-'+key]=replace(c,data=value,outcome=REJECT,extract=False)
            for label,value in [('late',payload[:-10]),('short',payload[:middle]),('suffix',payload+b'\x01')]:
                result[f'{label}-{key}']=replace(c,data=value,outcome=REJECT,extract=False)
    return result
