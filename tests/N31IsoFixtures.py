"""Construct ISO image layouts independently, including exact ownership ranges."""
from base64 import b64decode
from dataclasses import dataclass,replace
from pathlib import Path
from hashlib import sha256
import json
import struct

W,H=80,72
S=Path(__file__).with_name('N32HevcStreams.json').read_bytes()
assert sha256(S).hexdigest()=='75161a727e195fbf136ec83ad107c3d3715bc11121076c1356d3d58452664d53'
STREAMS=json.loads(S)
AV=Path(__file__).with_name('N31AvifGraph.json').read_bytes()
assert sha256(AV).hexdigest()=='531635f69ebcf1a67d5cb71bc9bdf9c53bbcd4c921cbf4f49eabe97ad56e3511'
AV=json.loads(AV)
AV.update(config=bytes.fromhex(AV['config']),stream=b64decode(AV['stream']))


def pack(fmt,*values):
    return struct.pack('>'+fmt,*values)


def box(name,data):
    return pack('I4s',len(data)+8,name.encode())+data


def tag(name):
    return int.from_bytes(name.encode(),'big')


def hevc(sample):
    depth,fmt=sample['depth'],sample['format']
    nals=list(map(b64decode,sample['nals']))
    config=b'\1'+bytes.fromhex(sample['ptl'])+b'\xf0\0\xfc'+bytes([252+fmt,240+depth,240+depth])+b'\0\0\x0f\3'
    for nal in nals[:-1]:
        config+=pack('BHH',128+(nal[0]>>1),1,len(nal))+nal
    return config,pack('I',len(nals[-1]))+nals[-1]


@dataclass
class Case:
    data:bytes
    graph:dict
    samples:tuple
    ops:tuple
    outcome:str
    extract:bool
    family:str


def make(sample='420-8',*,wide=False,method=0,split=False,generic=False,ops=(),alpha=False,
         tiled=False,problem='',av1=None):
    major='avif' if av1 else 'mif1' if generic else 'heic'
    ftyp=box('ftyp',major.encode()+b'\0'*4+b'mif1'+major.encode())
    base=70000 if wide else 1
    idfmt='I' if wide else 'H'
    u=lambda val:pack(idfmt,val)
    primary=base
    hdlr=box('hdlr',bytes(8)+b'pict'+bytes(13))
    pitm=box('pitm',pack('I',int(wide)<<24)+u(primary))
    items,types,values,association,relations,details,streams=[],[],[],[],[],[],[]
    samples=[sample]
    if tiled:
        samples=[None,sample,'alternate','alternate',sample]
    if alpha:
        samples+=[alpha if isinstance(alpha,str) else '400-8']
    for n,key in enumerate(samples):
        props=[]
        item_id=base+n
        kind='grid' if key is None else 'av01' if av1 else 'hvc1'
        w,h=(W,H) if key else (W*2-6,H*2-10)
        if key is None:
            profile=fmt=depth=0
            data=pack('4BII' if wide else '4BHH',0,int(wide),1,1,w,h)
            target=list(range(base+1,base+5))
            if problem=='cycle':
                target[-1]=base
            if problem=='count':
                target.pop()
            relations.append(('dimg',base,target))
        else:
            streams.append(key)
            src=av1[key] if av1 else STREAMS[key]
            depth,fmt,profile=src['depth'],src['format'],src['profile']
            config,data=(src['config'],src['stream']) if av1 else hevc(src)
            if problem=='short-frame':
                data=data[:-23]
            if problem=='length':
                data=b'\xff'*4+data[4:]
            if problem=='reserved':
                config=(b'\0'+config[1:]) if av1 else (config[:13]+b'\0'+config[14:])
            props.append(('av1C' if av1 else 'hvcC',config,True))
        size=pack('III',0,w,h)
        props.append(('ispe',size,False))
        if problem=='duplicate':
            props.append(('ispe',size,False))
        if problem=='unknown':
            props.append(('xPvt',b'extension',True))
        if key:
            count=3 if fmt else 1
            props.append(('pixi',bytes(4)+bytes([count])+bytes([depth])*count,False))
        if n==0:
            for op,num in ops:
                if op=='clap':
                    props.append((op,pack('4IiIiI',w-8,1,h-8,1,num,1,num,1),True))
                else:
                    props.append((op,bytes([num]),True))
        if alpha and n==len(samples)-1:
            role=b'urn:mpeg:mpegB:cicp:systems:auxiliary:alpha' if av1 else b'urn:mpeg:hevc:2015:auxid:1'
            props.append(('auxC',bytes(4)+role+b'\0',True))
            relations.append(('auxl',item_id,[primary]))
        for k,value,essential in props:
            types.append(k)
            values.append(box(k,value))
            association.append([item_id,len(values),essential])
        if split:
            cut=len(data)//2
            chunks=[data[:cut],data[cut:]]
        else:
            chunks=[data]
        items.append((item_id,kind,chunks))
        details.append([item_id,tag(kind),method,bool(n),w,h,2 if not key else 0,2 if not key else 0,profile,fmt,depth])
    infos=b''.join(box('infe',pack('I',((3 if wide else 2)<<24)+int(i!=primary))+u(i)+bytes(2)+t.encode()+b'\0')
                   for i,t,_ in items)
    iinf=box('iinf',pack('II' if wide else 'IH',int(wide)<<24,len(items))+infos)
    property_index=box('ipco',b''.join(values))
    indexes=pack('II',((1<<24)+1) if wide else 0,len(items))
    for i,_,_ in items:
        attached=[(p,essential) for item_id,p,essential in association if item_id==i]
        indexes+=u(i)+bytes([len(attached)])
        for idx,essential in attached:
            indexes+=pack('H' if wide else 'B',idx+((32768 if wide else 128) if essential else 0))
    iprp=box('iprp',property_index+box('ipma',indexes))
    ref=b''.join(box(t,u(src)+pack('H',len(targets))+b''.join(map(u,targets))) for t,src,targets in relations)
    iref=box('iref',pack('I',int(wide)<<24)+ref) if ref else b''
    payload=bytearray()
    extents=[]
    for i,_,chunks in items:
        relative=[]
        for chunk in chunks:
            if split:
                payload+=b'\xfb\xde\xec'
            relative.append((len(payload),len(chunk)))
            payload+=chunk
        extents.append((i,relative))
    def loc(start):
        header=pack('I2B',0x02000000 if wide else 0x01000000,0x88 if wide else 0x44,0)+u(len(items))
        for i,spans in extents:
            header+=u(i)+pack('HHH',method,0,len(spans))
            for off,count in spans:
                header+=pack('QQ' if wide else 'II',2 if problem=='external' else start+off,count)
        return box('iloc',header)
    # Padding keeps all originals above the extraction default.
    front=bytes(4)+hdlr+pitm+iinf+iprp+iref
    padding=box('free',bytes(1800))
    if method:
        start=len(ftyp)+8+len(front)+len(loc(0))+8
        data=ftyp+box('meta',front+loc(0)+box('idat',payload))+padding
    else:
        start=len(ftyp)+8+len(front)+len(loc(0))+len(padding)+8
        data=ftyp+box('meta',front+loc(start))+padding+box('mdat',payload)
    offset=len(ftyp)+8+4+len(hdlr+pitm+iinf)+16
    properties=[]
    for kind,b in zip(types,values,strict=True):
        assert data[offset:offset+len(b)]==b
        properties.append([tag(kind),offset,len(b)])
        offset+=len(b)
    for detail,(_,ranges),(_,_,parts) in zip(details,extents,items,strict=True):
        detail.append([[start+o,s] for o,s in ranges])
        for (o,s),part in zip(detail[-1],parts,strict=True):
            assert data[o:o+s]==part
    graph=dict(brand=tag(major),primary=primary,alpha=items[-1][0] if alpha else 0,timed=False,
               items=details,properties=properties,associations=association,
               references=[[tag(t),src,dst] for t,src,dst in relations])
    outcome={'unknown':'partial','cycle':'bad','count':'bad','external':'bad','duplicate':'bad'}.get(
        problem,'reject' if problem else 'full')
    return Case(data,graph,tuple(streams),tuple(ops),outcome,not problem,major)


def cases():
    result={}
    for key in STREAMS:
        for idx,(wide,method,split) in enumerate(((0,0,False),(0,1,True),(1,0,True),(1,1,False))):
            result[f'profile-{key}-{idx}']=make(key,wide=wide,method=method,split=split,generic=idx==2)
    for wide in (False,True):
        for angle in range(4):
            for mirror in (None,0,1):
                operations=[('clap',0),('irot',angle)]
                if mirror is not None:
                    operations.append(('imir',mirror))
                result[f'transform-{int(wide)}-{angle}-{mirror}']=make('420-10',wide=wide,ops=operations,split=True)
        result[f'alpha-{int(wide)}']=make(wide=wide,alpha=True,split=True)
        result[f'grid-{int(wide)}']=make(wide=wide,tiled=True,method=int(wide),split=True)
        result[f'rotated-grid-{int(wide)}']=make(wide=wide,tiled=True,ops=[('irot',1)])
    for error in ('unknown','duplicate','external','cycle','count','length','short-frame','reserved'):
        result['error-'+error]=make(tiled=error in ('cycle','count'),problem=error)
    for key in ('profile-420-8-0','alpha-0','grid-0'):
        valid=result[key]
        for trim in (1,19,len(valid.data)//2):
            result[f'cut-{key}-{trim}']=replace(valid,data=valid.data[:-trim],outcome='reject',extract=False)
    for wide in (False,True):
        for method in (0,1):
            for tiled in (False,True):
                case=make(wide=wide,method=method,tiled=tiled,split=True,ops=[('irot',1),('imir',0)],
                          av1={'420-8':AV,'alternate':AV})
                result[f'avif-{int(wide)}-{method}-{int(tiled)}']=case
    return result
