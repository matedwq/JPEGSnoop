"""P1.2.3c2: read-only forensic color analysis of frozen 1.8.6.8 exports."""
import argparse
import hashlib
import io
import json
import struct
from pathlib import Path
from PIL import Image, ImageFile, TiffImagePlugin, features

FROZEN={
    'manual-jpeg-ok.jpg':'19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b',
    'manual-jpeg-cancel-settings.jpg':'19bcaa9c56b61f56caff21f19bb216e3bb0bf09db2459e8449968353f917461b',
    'manual-rgb8.tif':'7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3',
    'manual-rgb16.tif':'a9682a1e1409f13443e226a41ed64556db34f4ec29fac08c5dd325bb6a9d6159',
    'manual-ycbcr8.tif':'07af4c1afd0a7e604bb23c37e0d2f8262d2da5250a91aa0cb4995f89c325da2b',
    'manual-tiff-cancel-format.tif':'7f22c9177a7918ebb6fa6a226cd3f9878af3850eab98a681767b6580f47965f3'}
RGB_HASH='6bdb833fc7e838f6bd73790f2bca502963116a6f3c775df95b2022c00de25491'
YCC_HASH='deb29aa1b3be264fdaa9ef59587a7ae587a3b3472af0941d20e2aa0930a26f56'
WINDOWS_LIBTIFF='a1108e4807e3f87468395c4d7653ebc1f1e4476112a4ce49451b384f23bec93e'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def parse(data):
    # Strict bounded parser for this exact big-endian single-IFD, uncompressed
    # TIFF family, not a general-purpose TIFF parser.
    assert data[:8]==b'MM\x00\x2a\x00\x00\x00\x08'
    count=struct.unpack_from('>H',data,8)[0]
    assert 1<=count<=32 and 10+12*count+4<=len(data)
    end=10+12*count+4
    assert struct.unpack_from('>I',data,end-4)[0]==0
    entries={}
    regions=[]
    sizes={3:2,4:4,5:8}
    for i in range(count):
        pos=10+12*i
        tag,kind,n=struct.unpack_from('>HHI',data,pos)
        assert tag not in entries and kind in sizes and 0<n<=64
        size=n*sizes[kind]
        offset=pos+8 if size<=4 else struct.unpack_from('>I',data,pos+8)[0]
        assert offset+size<=len(data)
        if size>4:
            assert offset>=end
            regions.append((offset,offset+size,tag))
        if kind==5:
            values=[struct.unpack_from('>II',data,offset+8*j) for j in range(n)]
            assert all(v[1]>0 for v in values)
        else:
            values=list(struct.unpack_from('>'+('H' if kind==3 else 'I')*n,data,offset))
        entries[tag]={'kind':kind,'count':n,'offset':offset,'values':values}
    def val(tag):
        return entries[tag]['values']
    assert val(256)==[64] and val(257)==[48]
    assert val(259)==[1] and val(277)==[3] and val(284)==[1]
    assert val(274)==[1] and val(278)==[48]
    bits=val(258)
    assert bits in ([8,8,8],[16,16,16])
    assert val(262) in ([2],[6])
    assert len(val(273))==len(val(279))==1
    offset,length=val(273)[0],val(279)[0]
    assert length==64*48*3*(bits[0]//8) and offset+length==len(data)
    assert offset>=end
    for i,(a,b,tag) in enumerate(regions):
        assert b<=offset
        for c,d,other in regions[i+1:]:
            assert b<=c or d<=a,(tag,other,'overlap')
    return entries,data[offset:offset+length]

def metrics(a,b):
    assert len(a)==len(b)==64*48*3
    ds=[abs(x-y) for x,y in zip(a,b)]
    channels=[]
    for c in range(3):
        v=ds[c::3]
        channels.append({'mae':sum(v)/len(v),'max':max(v),
                         'changed':sum(x!=0 for x in v)})
    return {'mae':sum(ds)/len(ds),'max':max(ds),
            'different_pixels':sum(any(ds[i:i+3]) for i in range(0,len(ds),3)),
            'channels':channels}

def model(payload,reference):
    # TIFF coding ranges: Y -> 0..255; chroma -> 0..127 relative to
    # declared black. JPEG-centered Cb/Cr use reference black 128.
    black,white=reference
    result=bytearray()
    for y,cb,cr in zip(payload[::3],payload[1::3],payload[2::3]):
        cb=(cb-black)*127/(white-black)
        cr=(cr-black)*127/(white-black)
        red=y+1.402*cr
        blue=y+1.772*cb
        green=(y-.299*red-.114*blue)/.587
        result.extend(max(0,min(255,int(v))) for v in (red,green,blue))
    return bytes(result)

def decode(data):
    saved=TiffImagePlugin.READ_LIBTIFF
    try:
        TiffImagePlugin.READ_LIBTIFF=True
        with Image.open(io.BytesIO(data)) as im:
            assert im.use_load_libtiff and im.size==(64,48)
            im.load()
            return im.convert('RGB').tobytes()
    finally:
        TiffImagePlugin.READ_LIBTIFF=saved

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    assert not ImageFile.LOAD_TRUNCATED_IMAGES and features.check('libtiff')
    lanes=('command-x64','keyboard-x64','command-ARM64')
    frozen={}
    decoded={}
    for lane in lanes:
        folder=a.inputs/lane
        frozen[lane]={name:sha((folder/name).read_bytes()) for name in FROZEN}
        assert frozen[lane]==FROZEN,(lane,'frozen artifact mismatch')
        with Image.open(folder/'tiff-ycbcr-libtiff.png') as im:
            assert im.size==(64,48)
            decoded[lane]=im.convert('RGB').tobytes()
        assert sha(decoded[lane])==WINDOWS_LIBTIFF,(lane,'Windows decoded RGB differs')
        evidence=json.loads((folder/'tiff-ycbcr-decode.json').read_text(encoding='utf-8'))
        assert evidence['actual_raw']['status']==evidence['control_raw']['status']=='FAIL'
        assert evidence['actual_raw']['error']==evidence['control_raw']['error']=='image file is truncated (0 bytes not processed)'
        assert evidence['actual_libtiff']['rgb_sha256']==WINDOWS_LIBTIFF
    folder=a.inputs/lanes[0]
    rgb_tags,rgb=parse((folder/'manual-rgb8.tif').read_bytes())
    _,rgb16=parse((folder/'manual-rgb16.tif').read_bytes())
    original=(folder/'manual-ycbcr8.tif').read_bytes()
    tags,ycc=parse(original)
    assert sha(rgb)==RGB_HASH and sha(ycc)==YCC_HASH
    assert rgb16[::2]==rgb and not any(rgb16[1::2])
    assert tags[530]['values']==[1,1] and tags[531]['values']==[1]
    assert tags[529]['values']==[(299,1000),(587,1000),(114,1000)]
    ref=tags[532]
    assert ref['kind']==5 and ref['count']==6
    assert ref['values']==[(0,1),(255,1),(0,1),(255,1),(0,1),(255,1)]
    # Construct a separate diagnostic copy: change only the two chroma black
    # numerators. Do NOT modify or replace the archived product TIFF.
    modified=bytearray(original)
    for index in (2,4):struct.pack_into('>I',modified,ref['offset']+8*index,128)
    modified=bytes(modified)
    mt,mp=parse(modified)
    assert mt[532]['values']==[(0,1),(255,1),(128,1),(255,1),(128,1),(255,1)]
    assert mp==ycc
    changed=[i for i,(x,y) in enumerate(zip(original,modified)) if x!=y]
    assert changed==[ref['offset']+19,ref['offset']+35]
    # Negative fixtures prove the parser rejects real truncation and a strip
    # that points outside its bounds.
    for bad in (original[:-1],original[:4]+b'\xff'*4+original[8:]):
        try:parse(bad)
        except (AssertionError,struct.error):pass
        else:raise AssertionError('invalid TIFF accepted')
    source_model=model(ycc,(128,255))
    declared_model=model(ycc,(0,255))
    original_rgb=decode(original)
    modified_rgb=decode(modified)
    raw_pillow=Image.frombytes('YCbCr',(64,48),ycc).convert('RGB').tobytes()
    images={'rgb8-reference':rgb,'windows-libtiff-original':decoded[lanes[0]],
            'linux-libtiff-original':original_rgb,'linux-libtiff-reference128':modified_rgb,
            'source-centered-model':source_model,'declared-zero-model':declared_model,
            'pillow-raw-ycbcr':raw_pillow}
    for name,data in images.items():
        Image.frombytes('RGB',(64,48),data).save(a.out/(name+'.png'))
    (a.out/'diagnostic-reference128.tif').write_bytes(modified)
    comparisons={name:metrics(rgb,data) for name,data in images.items()}
    result={'status':'DIAGNOSTIC_COMPLETE','source_run':48736426877,'frozen':frozen,
            'libtiff_version':features.version('libtiff'),
            'original_sha256':sha(original),'diagnostic_sha256':sha(modified),
            'changed_byte_offsets':changed,'pixel_payload_unchanged':True,
            'rgb_hashes':{name:sha(data) for name,data in images.items()},
            'vs_rgb8':comparisons,
            'original_vs_declared_model':metrics(original_rgb,declared_model),
            'modified_vs_centered_model':metrics(modified_rgb,source_model),
            'windows_vs_linux_original':metrics(decoded[lanes[0]],original_rgb),
            'source_model_max_error':comparisons['source-centered-model']['max'],
            'metadata_only_improves_mae':comparisons['linux-libtiff-reference128']['mae']<comparisons['linux-libtiff-original']['mae'],
            'default_pillow_compatibility':'KNOWN_FAIL_NOT_WAIVED'}
    (a.out/'tiff-color-diagnostics.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('TIFF color diagnostics '+json.dumps(result),flush=True)
    # A diagnostic outcome can establish or falsify the tag hypothesis;
    # it does not qualify original color accuracy or fix the product.
    for lane in lanes:
        for name,want in FROZEN.items():
            assert sha((a.inputs/lane/name).read_bytes())==want
    print('Archived product files unchanged; diagnostic completed',flush=True)

if __name__=='__main__':main()
