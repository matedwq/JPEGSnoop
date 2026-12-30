"""Independent HEVC reconstruction and rational BT.601 display oracle."""
from functools import lru_cache
from pathlib import Path
from struct import unpack,pack
import json
import subprocess
import sys
from N31IsoFixtures import W,H,STREAMS,b64decode,cases
from N11IndexedBmp import context,save,sha


@lru_cache(None)
def reference(key):
    item=STREAMS[key]
    annex=b''.join(b'\0\0\0\1'+b64decode(n) for n in item['nals'])
    fields=json.loads(subprocess.check_output(['ffprobe','-v','error','-f','hevc','-show_streams','-of','json','-'],
                                              input=annex))['streams'][0]
    assert fields['width']==W and fields['height']==H and fields['pix_fmt']==item['pixel'],fields
    assert fields['profile']=={1:'Main',2:'Main 10',3:'Main Still Picture',4:'Rext'}[item['profile']],fields['profile']
    assert fields['color_range']==('tv' if item['format'] else 'pc')
    raw=subprocess.check_output(['ffmpeg','-v','error','-xerror','-threads','1','-f','hevc','-c:v','hevc',
                                 '-i','-','-frames:v','1','-pix_fmt',item['pixel'],'-f','rawvideo','-'],input=annex)
    samples=raw if item['depth']==8 else unpack('<%dH'%(len(raw)//2),raw)
    layout=item['format']
    dims=[(W,H)]
    if layout:
        dims+=[(W if layout==3 else W//2,H//2 if layout==1 else H)]*2
    assert len(samples)==sum(w*h for w,h in dims)
    data=[]
    for width,height in dims:
        data.append([samples[y*width:(y+1)*width] for y in range(height)])
        samples=samples[width*height:]
    return data,raw if item['depth']>8 else pack('<%dH'%len(raw),*raw)


def stitch(tiles,w,h):
    out=[]
    for c in range(len(tiles[0])):
        dx=W//len(tiles[0][c][0])
        dy=H//len(tiles[0][c])
        target=[]
        for y in range(h//dy):
            half,line=divmod(y,H//dy)
            target.append((tiles[2*half][c][line]+tiles[2*half+1][c][line])[:w//dx])
        out.append(target)
    return out


def taps(pos,n,scale,shift):
    if scale==1:
        return [(pos,4)]
    lower,rem=divmod(2*pos-shift,4)
    return [(max(0,lower),4-rem),(min(n-1,lower+1),rem)]


def render(planes,depth,opacity=None,horizontal=0):
    # H.273 matrix 6, studio range, horizontal co-siting, vertical mid-point.
    # Recover Cb/Cr in sixteenths. The three rational channels are independently
    # reduced and rounded only at the final 8-bit code point.
    h=len(planes[0])
    w=len(planes[0][0])
    if len(planes)==1:
        # The x265 gray input has video_full_range_flag set. The ffprobe
        # assertion above prevents using this rule for a narrow-range source.
        maximum=(1<<depth)-1
        return [[bytes([(v*255+maximum//2)//maximum]*3+[255]) for v in row] for row in planes[0]]
    if len(planes)>1:
        cw,ch=len(planes[1][0]),len(planes[1])
        xs=[taps(x,cw,w//cw,horizontal) for x in range(w)]
        ys=[taps(y,ch,h//ch,1) for y in range(h)]
    scale=1<<(depth-8)
    def code(luma,delta,div):
        den=219*scale*div
        v=255*(luma*div+delta*219)
        return min(255,max(0,(v+den//2)//den))
    pixels=[]
    for y,row in enumerate(planes[0]):
        line=[]
        for x,v in enumerate(row):
            luma=v-16*scale
            cb=cr=0
            if len(planes)>1:
                cb,cr=[sum(p[j][i]*wx*wy for i,wx in xs[x] for j,wy in ys[y])-2048*scale for p in planes[1:]]
            u,v=1772*cb,1402*cr
            unit=1000*16*224
            line.append(bytes([code(luma,u,unit),code(luma,-114*u-299*v,587*unit),
                               code(luma,v,unit),255 if opacity is None else opacity[y][x]]))
        pixels.append(line)
    return pixels


@lru_cache(None)
def image(keys,w,h):
    parts=[reference(k) for k in keys]
    planes=stitch([a for a,b in parts],w,h) if len(keys)==4 else parts[0][0]
    pixels=render(planes,STREAMS[keys[0]]['depth'],parts[1][0][0] if len(keys)==2 else None)
    return pixels,b''.join(b for a,b in parts)


def transformed(pixels,ops):
    for op,value in ops:
        if op=='clap':
            origin=4+value
            pixels=[row[origin:origin+len(row)-8] for row in pixels[origin:origin+len(pixels)-8]]
        elif op=='irot':
            for _ in range(value):
                pixels=list(zip(*pixels,strict=True))[::-1]
        else:
            assert op=='imir'
            pixels=[row[::-1] for row in pixels] if value else pixels[::-1]
    return b''.join(b''.join(row) for row in pixels),len(pixels[0]),len(pixels)


def check(folders):
    totals=dict(images=0,pixels=0,samples=0)
    for key,c in cases().items():
        if c.outcome!='full' or c.family=='avif':
            continue
        canvas,planes=image(c.samples,*c.graph['items'][0][4:6])
        bgra,w,h=transformed(canvas,c.ops)
        for folder in folders:
            observed=(folder/'fixtures'/(key+'.yuv')).read_bytes()
            actual=(folder/'fixtures'/(key+'.bgra')).read_bytes()
            assert observed==planes,(key,'component mismatch',len(observed),len(planes))
            assert actual==bgra,(key,'display mismatch',sum(a!=b for a,b in zip(actual,bgra,strict=True)))
        totals['pixels']+=w*h
        totals['images']+=1
        totals['samples']+=len(planes)//2
    assert totals==dict(images=86,pixels=527216,samples=961920)
    print('FFmpeg exact reconstruction and H.273 display',totals)
    return totals


def replay(root):
    folders=[root/('n11-'+lane)/'iso' for lane in ('portable','x64','ARM64')]
    for folder in folders:
        report=json.loads((folder/'report.json').read_bytes())
        assert report['status']=='PASS' and report['context']==context()
    totals=check(folders)
    save(root/'hevc-reference.json',dict(context=context(),counts=totals,status='PASS',
         bitstreams={k:sha(reference(k)[1]) for k in STREAMS}))


if __name__=='__main__':
    replay(Path(sys.argv[1]))
