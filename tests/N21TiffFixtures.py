"""Deterministic TIFF and BigTIFF fixtures with independent source samples."""
import base64
from dataclasses import dataclass
import json
from pathlib import Path
import struct
import zlib

from PIL import Image
from N11IndexedBmp import FULL, BAD, LATER, LIMIT, PARTIAL, sha

UNKNOWN = ('CODEC_UNAVAILABLE','UPSTREAM_REJECTION_UNCLASSIFIED')
external = Path(__file__).with_name('N21TiffExternal.json').read_bytes()
assert sha(external) == 'bc2e09379499567204f4c87309ce55106b26ed5134da311510e11711280d463f'
payloads = {k:base64.b64decode(v,validate=True) for k,v in json.loads(external).items()}
reverse = bytes(int(f'{x:08b}'[::-1],2) for x in range(256))


def packed(row, bits):
    # TIFF stores sub-byte samples from the high end of the first byte.
    n = len(row)*bits
    return int(''.join(format(x,'0%db'%bits) for x in row).ljust((n+7)//8*8,'0'),2).to_bytes((n+7)//8,'big')


def compress(rows, code, order):
    data = b''.join(rows)
    if code == 32773:
        data = b''.join(bytes([len(r[i:i+128])-1])+r[i:i+128] for r in rows for i in range(0,len(r),128))
    elif code == 5:
        # Explicit CLEAR before a 9-bit code can grow to 10 bits.
        codes = [n for i in range(0,len(data),200) for n in (256,*data[i:i+200])]
        data = packed(codes+[257],9)
    elif code in (8,32946):
        # Stored DEFLATE block with zlib envelope, stable across zlib versions.
        n = len(data)
        data = b'\x78\x01\x01'+struct.pack('<HH',n,65535-n)+data+struct.pack('>I',zlib.adler32(data))
    elif code in (2,3,4):
        data = payloads[str(code)]
    else:
        assert code == 1
    return data.translate(reverse) if order == 2 else data


@dataclass
class Page:
    offset: int
    main: bool
    size: tuple
    image: tuple
    blocks: list
    entries: int


@dataclass
class Case:
    data: bytes
    pages: list
    outcome: tuple = FULL
    batch: bool = False
    edges: int = 0
    shared: int = 0


class Tiff:
    def __init__(self,big,little,n=1):
        self.big = big
        self.order = '<' if little else '>'
        self.field = 8 if big else 4
        self.count = 'Q' if big else 'H'
        self.address = 'Q' if big else 'I'
        self.long = 16 if big else 4
        self.positions = [self.field*2+512*i for i in range(n)]
        self.data = bytearray(max(2048,512*(n+1)))
        header = (b'II' if little else b'MM')+(self.pk('HHHQ',43,8,0,16) if big else self.pk('HI',42,8))
        self.data[:len(header)] = header
        self.pages = []
        self.tags = {}
        self.links = []
        self.edges = 0

    def pk(self,fmt,*args):
        return struct.pack(self.order+fmt,*args)

    def put(self,data):
        self.data.extend(b'\0'*(-len(self.data)%8))
        pos = len(self.data)
        self.data.extend(data)
        return pos

    def directory(self,i,fields,next_ifd=0):
        base = self.positions[i]
        body = bytearray(self.pk(self.count,len(fields)))
        for tag,(kind,values) in sorted(fields.items()):
            fmt = {1:'B',2:'B',3:'H',4:'I',7:'B',13:'I',16:'Q',18:'Q'}[kind]
            payload = self.pk(str(len(values))+fmt,*values)
            body.extend(self.pk('HH'+self.address,tag,kind,len(values)))
            value = base+len(body)
            if len(payload)>self.field:
                value = self.put(payload)
                payload = self.pk(self.address,value)
            self.tags[i,tag] = value
            body.extend(payload.ljust(self.field,b'\0'))
        self.links.append(base+len(body))
        body.extend(self.pk(self.address,next_ifd))
        assert len(body) <= 512
        self.data[base:base+len(body)] = body

    def set_at(self,at,fmt,value):
        struct.pack_into(self.order+fmt,self.data,at,value)

    def page(self,i=0,*,photo=2,depth=8,compression=1,alpha=0,separate=False,tiled=False,
             predictor=1,fill=1,orientation=1,next_page=None,children=(),main=True,private=False,
             pointer=None,width=31,height=27):
        colors = {0:1,1:1,2:3,3:1,5:4}[photo]
        spp = colors+bool(alpha)
        planes = spp if separate else 1
        maximum = (1<<depth)-1
        unit = 1 if separate else spp
        fax = compression in (2,3,4)
        tw,th = (16,16) if tiled else (width,height if fax else 9)
        offsets,counts,decoded = [],[],[]
        palette = [(x*(11977+k*688)+7021*k+456)%65536 for k in range(3) for x in range(maximum+1)] if photo==3 else []
        def pixel(x,y):
            if fax:
                return [(x//3+y*y//5+x*y%7)%2]
            if compression==7:
                return [[0,48,128,224,255][(x//16+2*(y//16))%5]]
            values = [(x*193+y*1573+x*y*1933+(k+1)*10937+i*83)&maximum for k in range(colors)]
            if alpha:
                a = (x*97+y*523)&maximum
                if alpha == 1:
                    values = [(v*a+maximum//2)//maximum for v in values]
                values.append(a)
            return values
        def rowbytes(line,endian):
            if depth < 8:
                return packed(line,depth)
            return bytes(line) if depth == 8 else struct.pack(endian+str(len(line))+'H',*line)
        for p in range(planes):
            for y0 in range(0,height,th):
                for x0 in range(0,width,tw):
                    rows,raw = [],[]
                    for y in range(y0,y0+(th if tiled else min(th,height-y0))):
                        line = [v for x in range(x0,x0+tw) for v in
                                (pixel(x,y)[p:p+1] if separate else pixel(x,y))]
                        raw.append(rowbytes(line,'<'))
                        if predictor==2:
                            line = [(v-line[j-unit])&maximum if j>=unit else v for j,v in enumerate(line)]
                        rows.append(rowbytes(line,self.order))
                    block = (payloads['jpeg-'+str(pixel(x0,y0)[0])] if compression==7 else
                             compress(rows,compression,fill))
                    decoded.append(b''.join(raw))
                    offsets.append(self.put(block))
                    counts.append(len(block))

        def scale(v,m=maximum):
            return (v*255+m//2)//m
        def rgba(v):
            a = v[-1] if alpha else maximum
            if alpha == 1:
                v = [(c*maximum+a//2)//a if a else 0 for c in v]
            if photo == 5:
                rgb = [scale((maximum-c)*(maximum-v[3]),maximum**2) for c in v[:3]]
            elif photo == 3:
                rgb = [scale(palette[k*(maximum+1)+v[0]],65535) for k in range(3)]
            elif photo == 2:
                rgb = list(map(scale,v[:3]))
            else:
                rgb = [scale(v[0] if photo else maximum-v[0])]*3
            return bytes(rgb+[scale(a)])
        source = b''.join(rgba(pixel(x,y)) for y in range(height) for x in range(width))
        image = Image.frombytes('RGBA',(width,height),source)
        trans = Image.Transpose
        if orientation>1:
            image = image.transpose([trans.FLIP_LEFT_RIGHT,trans.ROTATE_180,trans.FLIP_TOP_BOTTOM,
                                     trans.TRANSPOSE,trans.ROTATE_270,trans.TRANSVERSE,trans.ROTATE_90][orientation-2])
        fields = {256:(4,[width]),257:(4,[height]),258:(3,[depth]*spp),259:(3,[compression]),
                  262:(3,[photo]),266:(3,[fill]),274:(3,[orientation]),277:(3,[spp]),
                  284:(3,[2 if separate else 1]),339:(3,[1]*spp),
                  (324 if tiled else 273):(self.long,offsets),(325 if tiled else 279):(self.long,counts)}
        if tiled:
            fields.update({322:(4,[tw]),323:(4,[th])})
        else:
            fields[278] = (4,[th])
        if alpha:
            fields[338] = (3,[alpha])
        if predictor!=1:
            fields[317] = (3,[predictor])
        if palette:
            fields[320] = (3,palette)
        if private:
            fields[37724] = (7,b'opaque')
        if children:
            fields[330] = (pointer or (18 if self.big else 13),[self.positions[k] for k in children])
        self.edges += len(children)+(next_page is not None)
        self.directory(i,fields,self.positions[next_page] if next_page is not None else 0)
        self.pages.append(Page(self.positions[i],main,(width,height),(*image.size,image.tobytes('raw','BGRA')),
                               decoded,len(fields)))

    def case(self,outcome=FULL,batch=False):
        return Case(bytes(self.data),list(self.pages),outcome,batch,self.edges,max(0,self.edges+1-len(self.pages)))


def cases():
    samples = {}
    for big in (False,True):
        for little in (True,False):
            prefix = ('big' if big else 'classic')+('-ii-' if little else '-mm-')
            def add(label, *, batch=False, **opts):
                file = Tiff(big,little)
                file.page(**opts)
                samples[prefix+label] = file.case(batch=batch)
                return file
            base = add('rgb',batch=True)
            for bits in (1,2,4,8,16):
                for photo in (0,1,3):
                    if photo==3 and bits==16:
                        continue
                    add(f'small-{bits}-{photo}',depth=bits,photo=photo,compression=32773,
                        fill=2 if photo==0 else 1,tiled=photo==3,orientation=bits%8+1)
            for bits in (8,16):
                for code in (1,5,8,32946,32773):
                    for planar in (False,True):
                        tiled = (code%2==1) ^ planar
                        add(f'layout-{bits}-{code}-{int(planar)}',depth=bits,compression=code,
                            separate=planar,tiled=tiled,predictor=2 if code in (5,8,32946) else 1,
                            fill=2 if code in (1,5) and planar else 1,
                            orientation=(code+int(planar)*3)%8+1,
                            batch=bits==16 and code in (5,8) and not planar)
                for photo in (1,2):
                    for alpha in (1,2):
                        add(f'alpha-{bits}-{photo}-{alpha}',depth=bits,photo=photo,alpha=alpha,
                            separate=alpha==1,tiled=alpha==2,compression=8,predictor=2)
                for planar in (False,True):
                    add(f'cmyk-{bits}-{int(planar)}',depth=bits,photo=5,
                        separate=planar,tiled=not planar,compression=5,predictor=2)
            for code in (2,3,4):
                for fill in (1,2):
                    add(f'fax-{code}-{fill}',photo=1,compression=code,depth=1,fill=fill)
            add('tiled-jpeg',photo=1,compression=7,tiled=True,width=33)
            for orientation in range(1,9):
                add('rotation-'+str(orientation),orientation=orientation,tiled=True,
                    batch=orientation in (6,8))
            # Current, SubIFD(s) including their successors, main successor.
            for mode in ('tree','shared','private','damaged','unsupported','cycle'):
                graph = Tiff(big,little,5)
                graph.page(0,children=[1,3],next_page=4,orientation=6,
                           pointer=16 if big and mode=='shared' else 4,private=mode=='private')
                graph.page(1,photo=3,depth=4,compression=32773,next_page=2,main=False)
                graph.page(2,compression=5,separate=True,tiled=True,main=False,predictor=2)
                graph.page(3,compression=7,photo=1,tiled=True,main=False,
                           children=[4] if mode=='shared' else [0] if mode=='cycle' else [])
                graph.page(4,compression=8,photo=1,depth=16,predictor=2)
                status = FULL
                if mode=='private':
                    status = PARTIAL
                if mode=='damaged':
                    addr = struct.unpack_from(graph.order+graph.address,graph.data,graph.tags[1,273])[0]
                    graph.data[addr] = 127  # literal larger than the current row
                    status = UNKNOWN
                if mode=='unsupported':
                    graph.set_at(graph.tags[2,259],'H',999)
                    status = LATER
                if mode=='cycle':
                    status = BAD
                samples[prefix+mode] = graph.case(status,batch=mode=='tree')
            samples[prefix+'truncated'] = Case(bytes(base.data[:-1]),[],BAD)
            base.set_at(base.links[0],base.address,base.positions[0])
            samples[prefix+'self'] = base.case(BAD)
            base.set_at(base.links[0],base.address,0)
            base.set_at(base.tags[0,256],'I',0)
            samples[prefix+'zero'] = base.case(BAD)
            base.set_at(base.tags[0,256],'I',0xffffffff)
            samples[prefix+'raster'] = base.case(LIMIT)
            # Individually valid pages, repeated access to a large padded
            # tile or compressed run must count against the aggregate budget.
            for mode in ('padded','encoded','tables'):
                doc = Tiff(big,little,3)
                # All three pages reference the same block.
                if mode=='encoded':
                    shared = b'\x80'*(6*1024**2)+b'\x00\x61'
                elif mode=='tables':
                    shared = payloads['jpeg-128']
                else:
                    shared = b'\0'
                at = doc.put(shared)
                tables = doc.put(b'\0'*(6*1024**2)) if mode=='tables' else 0
                for j in range(3):
                    fields = {256:(4,[1]),257:(4,[1]),258:(3,[8]),262:(3,[1]),
                              259:(3,[7 if tables else 32773])}
                    if mode=='padded':
                        fields.update({322:(4,[2048]),323:(4,[3072]),324:(doc.long,[at]),325:(doc.long,[1])})
                    else:
                        fields.update({273:(doc.long,[at]),279:(doc.long,[len(shared)])})
                    if tables:
                        # Out-of-line UNDEFINED payload, shared by all three IFDs.
                        fields[347] = (7,[0]*12)
                    doc.directory(j,fields,doc.positions[j+1] if j<2 else 0)
                    if tables:
                        field = doc.links[j]-doc.field
                        doc.set_at(field-doc.field,doc.address,6*1024**2)
                        doc.set_at(field,doc.address,tables)
                samples[prefix+'limit-'+mode] = doc.case(LIMIT)
    return samples
