"""Independent PSD/PSB merged, layer, resource and compression fixtures."""
from dataclasses import dataclass,field,replace
import math
import struct
import zlib
from N11IndexedBmp import BAD,FULL,LATER,LIMIT,PARTIAL
from N21TiffFixtures import payloads

UNKNOWN = ('CODEC_UNAVAILABLE','UPSTREAM_REJECTION_UNCLASSIFIED')
W,H = 37,25
BASE={0:1,1:1,2:1,3:3,4:4}


def pk(fmt,*values):
    return struct.pack('>'+fmt,*values)


def length(data,wide=False):
    return pk('Q' if wide else 'I',len(data))+data


def pad(data,align):
    return data+bytes(-len(data)%align)


def resource(code,data):
    return b'8BIM'+pk('H',code)+b'\x02xy\0'+pad(length(data),2)


def encoded(raw,width,depth,code,wide):
    stride=(width*depth+7)//8
    rows=[raw[i:i+stride] for i in range(0,len(raw),stride)]
    if code==0:
        return raw
    if code==1:
        def pack(line):
            if len(set(line))==1 and 1<len(line)<=128:
                return bytes([257-len(line),line[0]])
            return b''.join(bytes([len(line[x:x+128])-1])+line[x:x+128] for x in range(0,len(line),128))
        out=[pack(row) for row in rows]
        return b''.join(pk('I' if wide else 'H',len(row)) for row in out)+b''.join(out)
    if code==3:
        def diff(row):
            if depth==16:
                samples=struct.unpack('>'+str(width)+'H',row)
                return b''.join(pk('H',(a-b)%65536) for a,b in zip(samples,(0,)+samples))
            if depth==32:
                row=b''.join(row[plane::4] for plane in range(4))
            return bytes((a-b)%256 for a,b in zip(row,b'\0'+row))
        raw=b''.join(map(diff,rows))
    assert len(raw)<65536
    return b'\x78\x01\x01'+struct.pack('<HH',len(raw),65535-len(raw))+raw+pk('I',zlib.adler32(raw))


def plane(w,h,d,seed):
    values=[(x*4787+y*7039+x*y*347+seed*7717)&65535 for y in range(h) for x in range(w)]
    if d==1:
        return b''.join(int(''.join(str(v%2) for v in values[i:i+w]).ljust((w+7)//8*8,'0'),2).to_bytes(
            (w+7)//8,'big') for i in range(0,w*h,w))
    if d==8:
        return bytes(v&255 for v in values)
    if d==16:
        return b''.join(pk('H',v) for v in values)
    return b''.join(pk('f',((v%37)-2)/32) for v in values)


def render(planes,mode,depth,palette,alpha):
    def byte(channel,i):
        p=planes[channel]
        if depth==1:
            y,x=divmod(i,W)
            return 0 if p[y*((W+7)//8)+x//8] & (128>>(x%8)) else 255
        if depth==32:
            s=struct.unpack_from('>f',p,4*i)[0]
            s=min(1,max(0,s))
            if channel<BASE[mode]:
                s=(s*12.92 if s<=0.0031308 else 1.055*math.pow(s,1/2.4)-0.055)
            return int(s*255+0.5)
        return p[i*(depth//8)]
    out=bytearray()
    for i in range(W*H):
        a=byte(BASE[mode],i) if alpha else 255
        colors=[byte(k,i) for k in range(BASE[mode])]
        if mode==2:
            idx=colors[0]
            colors=[palette[k*256+idx] for k in range(3)]
            if idx==7:
                a=0
        if mode in (0,1):
            colors*=3
        if mode==3 and alpha and depth!=32 and 0<a<255:
            colors=[max(0,255-(255-c)*255//a) for c in colors]
        if mode==4:
            colors=[(v*colors[3]+127)//255 for v in colors[:3]]
        out.extend(colors[::-1]+[a])
    return bytes(out)


@dataclass
class Case:
    data:bytes
    outcome:tuple=FULL
    batch:bool=False
    raw:bytes=b''
    pixels:bytes=b''
    layers:list=field(default_factory=list)
    thumbs:list=field(default_factory=list)
    alpha:bool=False


def layer_info(wide,mode,depth,compression,alpha,problem):
    records,payload,expected=[],[],[]
    for layer in range(2):
        box=(-2,1,21,16) if not layer else (4,-5,12,9)
        left,top,w,h=box
        descriptors,channels=[],[]
        ids=[*range(BASE[mode]),-1]+([-2,-3] if not layer else [])
        for j,identity in enumerate(ids):
            cw,ch={-2:(10,6),-3:(9,7)}.get(identity,(w,h))
            raw=plane(cw,ch,depth,layer*10+j)
            if depth==8 and layer and j==1:
                raw=bytes([17])*(cw*ch)
            method=(compression+j+layer)%4
            stream=pk('H',method)+encoded(raw,cw,depth,method,wide)
            if not layer and not j:
                if problem=='duplicate':
                    identity=-1
                elif problem=='method':
                    stream=pk('H',10)+stream[2:]
                elif problem=='tail':
                    stream+=b'X'
                elif problem=='checksum':
                    stream=pk('H',2)+encoded(raw,cw,depth,2,wide)
                    stream=stream[:-1]+bytes([stream[-1]^1])
            descriptors.append(pk('hQ' if wide else 'hI',identity,len(stream)))
            channels.append((identity,cw,ch,method,raw,stream))
            payload.append(stream)
        mask=b'' if layer else pk('iiiiBBBBiiii',2,3,8,13,255,0,0,255,3,4,10,13)
        if problem=='mask' and not layer:
            mask=mask[:11]
        extra=length(mask)+length(b'')+pad(b'\x04name',4)
        extra+=b'8BIMlyid'+length(pk('I',layer+42))
        if problem=='opaque':
            extra+=b'8BIMSoLd'+length(b'private!')
        signature=b'FAIL' if problem=='blend' else b'8BIM'
        record=pk('iiiiH',top,left,top+h,left+w,len(ids))+b''.join(descriptors)
        record+=signature+b'norm'+bytes([173+layer,0,2*layer,0])+length(extra)
        records.append(record)
        expected.append(([*box,173+layer,bool(layer)],channels))
    return pad(pk('h',-2 if alpha else 2)+b''.join(records+payload),2),expected


def make(wide,mode=3,depth=8,code=0,*,layers=False,alpha=False,alt=False,thumbs=False,
         problem='',batch=False):
    palette=bytes((i*37+i//256*97)&255 for i in range(768)) if mode==2 else b''
    count=BASE[mode]+int(alpha or problem=='extra')
    planes=[plane(W,H,depth,i+1) for i in range(count)]
    raw=b''.join(planes)
    pixels=render(planes,mode,depth,palette,alpha)
    resources=resource(1057,pk('IBIII',1,int(problem!='no-real'),0,0,1))
    if mode==2:
        resources+=resource(1047,pk('H',7))
    if problem=='resource':
        resources+=resource(6000,b'opaque')
    images=[]
    if thumbs:
        jpg=payloads['jpeg-128']
        w=15 if problem=='thumbnail' else 16
        resources+=resource(1036,pk('IIIIIIHH',1,w,16,48,768,len(jpg),24,1)+jpg)
        images.append((1036,16,16,b'\x80\x80\x80\xff'*256))
        strip=b'\x11\x22\x33'*3+bytes(3)
        resources+=resource(1033,pk('IIIIIIHH',0,3,2,12,24,24,24,1)+strip*2)
        images.append((1033,3,2,b'\x11\x22\x33\xff'*6))
    info,expected=(layer_info(wide,mode,depth,code,alpha,problem) if layers else (b'',[]))
    if alt:
        key={8:b'Layr',16:b'Lr16',32:b'Lr32'}[depth]
        body=length(b'',wide)+length(b'')+b'8BIM'+key+pad(length(info,wide),4)
    else:
        body=length(info,wide)+length(b'') if layers else b''
    if problem=='limit':
        body=length(pk('H',1025),wide)+length(b'')
    data=b'8BPS'+pk('H6xHIIHH',1+int(wide),count,H,W,depth,mode)
    data+=length(palette)+length(resources)+length(body,wide)+pk('H',code)+encoded(raw,W,depth,code,wide)
    outcome=FULL
    if problem in ('duplicate','blend','tail','mask','thumbnail'):
        outcome=BAD
    if problem=='checksum':
        outcome=UNKNOWN
    if problem=='method':
        outcome=LATER
    if problem in ('opaque','resource','extra','no-real'):
        outcome=PARTIAL
    if problem=='limit':
        outcome=LIMIT
    return Case(data,outcome,batch,raw,pixels,expected,images,alpha)


def cases(wide):
    out={}
    for mode,depths in {0:(1,),1:(8,16,32),2:(8,),3:(8,16,32),4:(8,16)}.items():
        for depth in depths:
            for code in range(3 if depth==1 else 4):
                key=f'{mode}-{depth}-{code}'
                out['flat-'+key]=make(wide,mode,depth,code,batch=code<2 and mode in (3,4))
                if mode in (1,3,4):
                    out['layers-'+key]=make(wide,mode,depth,code,layers=True,thumbs=True,
                                            batch=code<2 and mode==3)
                if mode in (1,3):
                    out['alpha-'+key]=make(wide,mode,depth,code,layers=True,alpha=True)
                    out['tagged-'+key]=make(wide,mode,depth,code,layers=True,alt=True,alpha=True)
    for problem in ('duplicate','blend','tail','mask','thumbnail','checksum','method','opaque',
                    'resource','no-real','limit','extra'):
        out['failure-'+problem]=make(wide,layers=problem!='extra',thumbs=True,problem=problem)
    for code in range(4):
        sample=make(wide,mode=3,depth=16,code=code,layers=True,alpha=True)
        out[f'suffix-{code}']=replace(sample,data=sample.data+b'outside',outcome=PARTIAL)
    return out
