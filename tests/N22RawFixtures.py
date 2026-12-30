"""Known source ranges for DNG, seven TIFF-based cameras, RAF and CR3."""
from dataclasses import dataclass, field
import struct
from N12ProgressiveFixtures import encode
from N21TiffFixtures import Tiff, payloads

LARGE = encode((37,29),varied=True,restart=(2,3))
SMALL = payloads['jpeg-48']
SENSOR = bytes((i*19+7)&255 for i in range(41*37*2))
NOTE = b'Camera private data\0'+SMALL
BAD = ('DECODE_FAILED','MALFORMED_STRUCTURE')
INDEXED = ('STRUCTURE_ONLY','PARTIAL_IMAGE_COVERAGE')
LIMIT = ('CODEC_UNAVAILABLE','LIMIT_EXCEEDED')
LATER = ('CODEC_UNAVAILABLE','UNSUPPORTED_VARIANT')
UNKNOWN = ('CODEC_UNAVAILABLE','UNKNOWN_FORMAT')
VENDORS = {'NEF':'NIKON','PEF':'PENTAX','ARW':'SONY','SRW':'SAMSUNG','ORF':'OLYMPUS',
           'CR2':'Canon','RW2':'Panasonic','DNG':'Generic'}


@dataclass
class Sample:
    data: bytes
    family: str
    outcome: tuple = INDEXED
    ranges: list = field(default_factory=list)
    previews: list = field(default_factory=list)
    orientation: int = 1
    carve: bool = False
    batch: bool = False
    shared: int = 0


def tiff(family,little,big,variant):
    doc = Tiff(big,little,3)
    if family=='CR2':
        doc.positions[0] = 16
        doc.data[4:16] = doc.pk('I',16)+b'CR\x02\0'+doc.pk('I',16)
    if family in ('RW2','ORF'):
        doc.set_at(2,'H',85 if family=='RW2' else 0x5352 if variant=='vendor' else 0x4f52)
    maker = VENDORS[family].encode()+b'\0'
    scalar = doc.long
    ifd,exif,other = doc.positions
    raw = doc.put(SENSOR)
    codec = {'NEF':34713,'ARW':32767,'PEF':65535,'SRW':32770}.get(family,1)
    if variant=='vendor':
        codec = 1
    tag = 280 if family=='RW2' and variant=='vendor' else 273
    orientation = 6 if variant=='vendor' else 1
    tags = {256:(4,[41]),257:(4,[37]),258:(3,[16]),259:(3,[codec]),262:(3,[32803]),
            271:(2,maker),272:(2,b'Model 42\0'),274:(3,[orientation]),tag:(scalar,[raw]),
            279:(scalar,[len(SENSOR)]),34665:(scalar,[exif])}
    if family=='DNG':
        tags[50706]=(1,[1,6,0,0])
    if variant=='shared':
        tags[330]=(scalar,[other,other])
    previews = []
    if variant!='no-preview':
        jpeg = LARGE.data
        if variant=='broken':
            jpeg = jpeg[:-2]
        if variant=='suffix':
            jpeg += b'X'
        if family=='RW2' and variant=='vendor':
            tags[46]=(7,jpeg)
        else:
            start = doc.put(jpeg)
            tags[513],tags[514] = (scalar,[start]), (scalar,[len(jpeg)])
            previews.append((513,start,jpeg))
    have_other = variant in ('standard','broken','shared','strip')
    doc.directory(0,tags,other if have_other else 0)
    if 46 in tags:
        previews.append((46,doc.tags[0,46],jpeg))
    doc.directory(1,{36867:(2,b'2026:12:30 01:02:03\0'),37500:(7,NOTE)})
    if have_other:
        thumb = doc.put(SMALL)
        if variant=='strip':
            doc.directory(2,{259:(3,[7]),262:(3,[2]),273:(scalar,[thumb]),279:(scalar,[len(SMALL)])})
            previews.append((273,thumb,SMALL))
        else:
            doc.directory(2,{513:(scalar,[thumb]),514:(scalar,[len(SMALL)])})
            previews.append((513,thumb,SMALL))
    spans = [(2,tag,raw,SENSOR),(1,271,doc.tags[0,271],maker),(1,37500,doc.tags[1,37500],NOTE)]
    status = INDEXED
    if variant=='overrun':
        doc.set_at(doc.tags[0,tag],doc.address,(1<<(doc.field*8))-1)
        status=BAD
    if variant=='cycle':
        doc.set_at(doc.links[1],doc.address,ifd)
        status=BAD
    if variant=='huge':
        doc.set_at(ifd,doc.count,4097)
        status=LIMIT
    if variant=='bad-orientation':
        doc.set_at(doc.tags[0,274],'H',9)
        status=BAD
    if variant=='half-link':
        doc.set_at(doc.tags[0,514],doc.address,0)
        status=BAD
    if variant=='unknown':
        doc.set_at(doc.tags[0,259],'H',1)
        doc.set_at(doc.tags[0,262],'H',1)
        status=UNKNOWN
    return Sample(bytes(doc.data),family,status,spans,previews,orientation,
                  carve=status==INDEXED and variant!='shared',shared=2 if variant=='shared' else 0)


def raf(variant):
    jpeg = b'' if variant=='empty' else LARGE.data
    meta = b'\0\0\0\1\x01\x00\x00\x04\x00\x25\x00\x29'
    start = 108+len(jpeg)
    head = b'FUJIFILMCCD-RAW '+bytes(68)+struct.pack('>6I',108 if jpeg else 0,len(jpeg),start,
                                             len(meta),start+len(meta),len(SENSOR))
    data = head+jpeg+meta+SENSOR
    if variant=='overrun':
        return Sample(data[:-1],'RAF',BAD)
    if variant=='half-link':
        return Sample(data[:84]+bytes(4)+data[88:],'RAF',BAD)
    return Sample(data,'RAF',INDEXED,[(1,92,start,meta),(2,100,start+len(meta),SENSOR)],
                  [(84,108,jpeg)] if jpeg else [],carve=True)


def box(kind,data,wide=False):
    return (struct.pack('>I4sQ',1,kind,len(data)+16) if wide else struct.pack('>I4s',len(data)+8,kind))+data


def cr3(mode):
    ftyp = box(b'ftyp',b'crx \0\0\0\1crx isom')
    sample = LARGE.data
    meta = box(b'uuid',bytes.fromhex('85c0b687820f11e08111f4ce462b6a48')+box(b'CMT1',NOTE))
    media = SENSOR+sample
    wide = mode=='co64'
    def track(at):
        entry = box(b'CRAW',bytes(82)+box(b'JPEG',bytes(4)))
        stsd = box(b'stsd',struct.pack('>II',0,1)+entry)
        stsz = box(b'stsz',struct.pack('>III',0,len(sample),1))
        offset = (box(b'co64',struct.pack('>IIQ',0,1,at)) if wide else
                  box(b'stco',struct.pack('>III',0,1,at)))
        stbl = box(b'stbl',stsd+stsz+offset)
        return box(b'moov',meta+box(b'trak',box(b'mdia',box(b'minf',stbl))))
    offset = len(ftyp)+len(track(0))+(16 if wide else 8)
    start = offset+len(SENSOR)
    item = (int.from_bytes(b'stsz','big'),start,sample)
    data = ftyp+track(start if mode!='outside' else 4)+box(b'mdat',media,wide)
    if mode=='truncated':
        return Sample(data[:-1],'CR3',BAD)
    if mode=='outside':
        return Sample(data,'CR3',BAD)
    if mode=='open':
        return Sample(data[:offset-8]+bytes(4)+data[offset-4:],'CR3',LATER)
    previews = [item]
    if mode=='uuid':
        prvw = box(b'PRVW',bytes(12)+struct.pack('>I',len(SMALL))+SMALL)
        data += box(b'uuid',bytes.fromhex('eaf42b5e1c984b88b9fbb7dc406e4d16')+bytes(8)+prvw)
        previews.insert(0,(int.from_bytes(b'PRVW','big'),len(data)-len(SMALL),SMALL))
    return Sample(data,'CR3',INDEXED,[(4,int.from_bytes(b'mdat','big'),offset,media)],previews,carve=True)


def cases():
    out={}
    for family in VENDORS:
        variants = ['standard','vendor','strip','broken','suffix','no-preview','shared',
                    'cycle','overrun','bad-orientation','half-link','huge']
        if family in ('ARW','NEF','PEF','SRW'):
            variants+=['unknown']
        for big in ([False,True] if family in ('ARW','NEF','PEF','SRW','DNG') else [False]):
            for little in (False,True):
                for mode in variants:
                    key=f'{family}-{int(big)}-{int(little)}-{mode}'
                    out[key]=tiff(family,little,big,mode)
    for name in ('jpeg','empty','overrun','half-link'):
        out['RAF-'+name]=raf(name)
    for name in ('stco','co64','uuid','truncated','outside','open'):
        out['CR3-'+name]=cr3(name)
    return out
