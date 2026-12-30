"""Exact JPEG 2000 framing, samples, palette, progression and malformed vectors."""
from dataclasses import dataclass,replace
from struct import pack
from N41Samples import ORDERS,W,H,Path,json,b64decode,profile,planes
from N11IndexedBmp import FULL,BAD,LIMIT,PARTIAL,LATER,sha

REJECT=('CODEC_UNAVAILABLE','UPSTREAM_REJECTION_UNCLASSIFIED')
RAW=Path(__file__).with_name('N41OpenJpeg.json').read_bytes()
assert sha(RAW)=='8e155f993b9455f2ec7ec8fc1112eb36c59ca692f27b4f622830dea28d4cec98'
ORIGINALS={k:b64decode(v) for k,v in json.loads(RAW).items()}
assert len(ORIGINALS)==100


@dataclass
class Case:
    data:bytes
    family:str
    source:str
    offset:int
    stream:bytes
    color:str='direct'
    outcome:tuple=FULL
    extract:bool=True


def box(name,content):
    return pack('>I4s',len(content)+8,name)+content


def cases():
    result={}
    for key,data in ORIGINALS.items():
        pos=data.index(b'jp2c')+4
        stream=data[pos:]
        assert stream[:4]==b'\xffO\xffQ' and stream.endswith(b'\xff\xd9')
        raw=Case(stream,'J2K',key,0,stream)
        result['j2k-'+key]=raw
        jp2=Case(data,'JP2',key,pos,stream)
        at=data.index(b'colr')+7
        color=int.from_bytes(data[at:at+4],'big')
        if color==18:
            result['ycc-'+key]=replace(jp2,color='ycc')
        if color==0:
            result['unspecified-'+key]=replace(jp2,outcome=REJECT)
        # opj_compress labels planar .raw input without MCT as sYCC or
        # unspecified. Add an explicit RGB / grayscale interpretation as well.
        tagged=data[:at]+pack('>I',17 if profile(int(key[1:3]))['channels']<=2 else 16)+data[at+4:]
        result['jp2-'+key]=replace(jp2,data=tagged)
    base=result['jp2-c00-0']
    triplets=bytes(z for i in range(256) for z in (i,255-i,i^171))
    table=box(b'pclr',pack('>HBBBB',256,3,7,7,7)+triplets)
    mapping=box(b'cmap',b''.join(pack('>HBB',0,1,i) for i in range(3)))
    at=base.data.index(b'jp2h')-4
    kids=base.data[at+8:base.offset-8].replace(pack('>I',17),pack('>I',16))
    head=base.data[:at]+box(b'jp2h',kids+table+mapping)
    palette=head+box(b'jp2c',base.stream)
    result['indexed']=replace(base,data=palette,color='palette',offset=len(head)+8)
    for key in ('jp2-c01-0','jp2-c08-2','jp2-c13-3','jp2-c16-4'):
        c=result[key]
        prefix=c.data[:c.offset-8]
        extended=prefix+pack('>I4sQ',1,b'jp2c',len(c.stream)+16)+c.stream
        result['wide-'+key]=replace(c,data=extended,offset=c.offset+8)
        result['to-end-'+key]=replace(c,data=prefix+bytes(4)+b'jp2c'+c.stream)
        result['double-'+key]=replace(c,data=c.data+box(b'jp2c',c.stream),extract=False,outcome=PARTIAL)
        result['bad-size-'+key]=replace(c,data=c.data[:at+19]+bytes([0])+c.data[at+20:],extract=False,outcome=BAD)
    for key in ('j2k-c01-0','j2k-c08-2','j2k-c13-3','j2k-c16-4'):
        c=result[key]
        first=c.stream.index(b'\xff\x90')
        cod=c.stream.index(b'\xff\x52')
        def damaged(label,value,verdict=BAD):
            result[label+'-'+key]=replace(c,data=value,outcome=verdict,extract=False)
        damaged('missing-eoc',c.stream[:-2])
        damaged('tail',c.stream+b'unread',PARTIAL)
        damaged('short',c.stream[:first+11])
        damaged('packet',c.stream[:first+6]+pack('>I',0xffffffff)+c.stream[first+10:])
        damaged('wrong-tile',c.stream[:first+4]+b'\xff\xff'+c.stream[first+6:])
        damaged('order',c.stream[:cod+5]+b'\5'+c.stream[cod+6:])
        damaged('zero-layers',c.stream[:cod+6]+bytes(2)+c.stream[cod+8:])
        damaged('limit',c.stream[:8]+pack('>I',32769)+c.stream[12:],LIMIT)
        damaged('damaged-sod',c.stream[:first+12]+b'\xff\x00'+c.stream[first+14:],REJECT)
    return result
