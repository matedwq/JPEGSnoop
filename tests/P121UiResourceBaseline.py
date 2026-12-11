"""Freeze production PE UI resource bytes and validate native dialog captures.
No production executable is run here. Native screenshots come from an isolated
harness built from exact reference source, not a claim of full production UI.
"""
import argparse, hashlib, json, struct, re, platform
from pathlib import Path
from PIL import Image

EXPECTED={'x64':'819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f',
          'ARM64':'11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd'}
TYPES={2:'bitmap',3:'icon',4:'menu',5:'dialog',6:'string_table',9:'accelerator',14:'group_icon',16:'version',24:'manifest',241:'toolbar'}
def sha(b):return hashlib.sha256(b).hexdigest()
def pe_resources(data):
    def u16(o):return struct.unpack_from('<H',data,o)[0]
    def u32(o):return struct.unpack_from('<I',data,o)[0]
    assert data[:2]==b'MZ'
    pe=u32(60)
    assert data[pe:pe+4]==b'PE\0\0'
    count=u16(pe+6);opt=pe+24
    assert u16(opt)==0x20b
    table=opt+u16(pe+20)
    sections=[]
    for i in range(count):
        v,va,raw,off=struct.unpack_from('<IIII',data,table+i*40+8)
        sections.append((va,raw,off))
    def locate(rva,length):
        for va,raw,off in sections:
            if va<=rva and rva-va+length<=raw and off+rva-va+length<=len(data):
                return off+rva-va
        raise ValueError(('unmapped resource',rva,length))
    rva,size=struct.unpack_from('<II',data,opt+112+2*8)
    start=locate(rva,size)
    def check(off,length):
        assert 0<=off<=size and off+length<=size,(off,length,size)
        return start+off
    def name(n):
        if not n&0x80000000:return n
        off=n&0x7fffffff
        length=u16(check(off,2))
        p=check(off+2,2*length)
        return data[p:p+2*length].decode('utf-16le')
    result=[]
    def walk(off,keys):
        assert len(keys)<3
        p=check(off,16)
        entries=u16(p+12)+u16(p+14)
        check(off+16,8*entries)
        for i in range(entries):
            n,target=struct.unpack_from('<II',data,p+16+8*i)
            path=keys+[name(n)]
            if target&0x80000000:
                walk(target&0x7fffffff,path)
            else:
                assert len(path)==3
                payload,length,cp,reserved=struct.unpack_from('<IIII',data,check(target,16))
                at=locate(payload,length)
                result.append((path,data[at:at+length],cp))
    walk(0,[])
    return result

def dialog(data):
    # DLGTEMPLATEEX; all current production dialog resources use this form.
    pos=0
    def read(fmt):
        nonlocal pos
        out=struct.unpack_from('<'+fmt,data,pos)
        pos+=struct.calcsize('<'+fmt)
        return out
    def var():
        nonlocal pos
        first=read('H')[0]
        if first==0:return ''
        if first==0xffff:return {'ordinal':read('H')[0]}
        chars=[first]
        while True:
            ch=read('H')[0]
            if not ch:break
            chars.append(ch)
        return struct.pack('<'+'H'*len(chars),*chars).decode('utf-16le',errors='replace')
    version,signature=read('HH')
    assert (version,signature)==(1,0xffff),(version,signature)
    helpid,exstyle,style,count,x,y,cx,cy=read('IIIHhhhh')
    out={'help':helpid,'exstyle':exstyle,'style':style,'rect_dlu':[x,y,cx,cy],
         'menu':var(),'class':var(),'title':var(),'controls':[]}
    if style&0x40:
        point,weight,italic,charset=read('HHBB')
        out['font']={'point':point,'weight':weight,'italic':italic,'charset':charset,'face':var()}
    for i in range(count):
        pos=(pos+3)&~3
        helpid,exstyle,style,x,y,cx,cy,cid=read('IIIhhhhI')
        row={'id':cid,'help':helpid,'style':style,'exstyle':exstyle,'rect_dlu':[x,y,cx,cy],'class':var(),'title':var()}
        extra=read('H')[0]
        assert pos+extra<=len(data)
        row['extra_hex']=data[pos:pos+extra].hex();pos+=extra
        out['controls'].append(row)
    return out

def capture_inventory(folder,arch):
    rows={}
    for name in ('formats','video-range','about','batch','batch-repair'):
        bmp=folder/(name+'.bmp')
        with Image.open(bmp) as im:
            rgb=im.convert('RGB')
            assert rgb.width>100 and rgb.height>60 and len(rgb.getcolors(1<<24))>8,(name,'blank screenshot')
            pixelhash=sha(rgb.tobytes())
            dimensions=list(rgb.size)
        control=folder/(name+'.bmp.controls.tsv')
        lines=control.read_bytes().decode('utf-16le').splitlines()
        assert lines and lines[0].startswith('window\t') and len(lines)>=3,(name,'control inventory')
        rows[name]={'dimensions':dimensions,'pixel_sha256':pixelhash,'bmp_sha256':sha(bmp.read_bytes()),
                    'control_inventory_sha256':sha(control.read_bytes()),'rows':len(lines)-1,'window':lines[0]}
    return {'status':'PASS','scope':'four native dialogs; five states at actual runner DPI, not full UI qualification',
            'arch':arch,'platform':platform.platform(),'captures':rows}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path);p.add_argument('--source',type=Path)
    p.add_argument('--verify-captures',type=Path)
    p.add_argument('--arch',choices=EXPECTED,required=True)
    p.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    if a.verify_captures:
        report=capture_inventory(a.verify_captures,a.arch)
    else:
        assert a.exe and a.source
        data=a.exe.read_bytes()
        assert sha(data)==EXPECTED[a.arch]
        inventory=[]
        dialogs={}
        counts={}
        for path,payload,cp in pe_resources(data):
            if path[0] not in TYPES:continue
            kind=TYPES[path[0]]
            row={'type':kind,'id':path[1],'language':path[2],'codepage':cp,'bytes':len(payload),'sha256':sha(payload)}
            if kind=='dialog':
                row['template']=dialog(payload)
                dialogs[str(path[1])]=row['template']
            inventory.append(row)
            counts[kind]=counts.get(kind,0)+1
        header=(a.source/'source/resource.h').read_bytes().decode('utf-8-sig',errors='replace')
        identifiers={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
        rc=(a.source/'source/JPEGsnoop.rc').read_bytes().decode('utf-8-sig',errors='replace')
        declared=re.findall(r'^\s*(\w+)\s+DIALOG(?:EX)?\b',rc,re.M)
        assert len(declared)==18,declared
        assert all(str(identifiers[k]) in dialogs for k in declared),('missing compiled dialog',declared,dialogs.keys())
        assert counts.get('menu',0)>=2 and counts.get('accelerator',0)>=2 and counts.get('toolbar',0)>=1
        report={'status':'PASS','scope':'compiled resource templates only; not action reachability',
                'arch':a.arch,'stable_sha256':sha(data),'counts':counts,'declared_dialogs':declared,
                'resource_ids':identifiers,'resources':inventory}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=True))
    print(json.dumps({k:v for k,v in report.items() if k not in ('resources','resource_ids')},indent=2))

if __name__=='__main__':main()
