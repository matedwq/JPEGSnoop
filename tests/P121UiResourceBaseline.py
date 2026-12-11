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
    """Parse both Win32 layouts, including linked framework resources."""
    pos=0
    def read(fmt):
        nonlocal pos
        n=struct.calcsize('<'+fmt)
        if pos+n>len(data):
            raise ValueError(('truncated dialog field',pos,n,len(data)))
        out=struct.unpack_from('<'+fmt,data,pos)
        pos+=n
        return out
    def var():
        first=read('H')[0]
        if first==0:return ''
        if first==0xffff:return {'ordinal':read('H')[0]}
        chars=[first]
        while True:
            ch=read('H')[0]
            if not ch:break
            chars.append(ch)
        return struct.pack('<'+'H'*len(chars),*chars).decode('utf-16le',errors='replace')
    if len(data)<4:raise ValueError('truncated dialog header')
    version,signature=struct.unpack_from('<HH',data)
    extended=signature==0xffff
    if extended:
        if version!=1:raise ValueError(('unknown extended dialog version',version))
        read('HH')
        helpid,exstyle,style,count,x,y,cx,cy=read('IIIHhhhh')
    else:
        style,exstyle,count,x,y,cx,cy=read('IIHhhhh')
        helpid=None
    out={'format':'DLGTEMPLATEEX' if extended else 'DLGTEMPLATE',
         'help':helpid,'exstyle':exstyle,'style':style,'rect_dlu':[x,y,cx,cy],
         'menu':var(),'class':var(),'title':var(),'controls':[]}
    if style&0x40:
        if extended:
            point,weight,italic,charset=read('HHBB')
        else:
            point=read('H')[0]
            weight=italic=charset=None
        out['font']={'point':point,'weight':weight,'italic':italic,'charset':charset,'face':var()}
    for i in range(count):
        pos=(pos+3)&~3
        if extended:
            helpid,exstyle,style,x,y,cx,cy,cid=read('IIIhhhhI')
        else:
            style,exstyle,x,y,cx,cy,cid=read('IIhhhhH')
            helpid=None
        row={'id':cid,'help':helpid,'style':style,'exstyle':exstyle,'rect_dlu':[x,y,cx,cy],
             'class':var(),'title':var()}
        extra=read('H')[0]
        # Standard size includes the size WORD; extended counts payload.
        if not extended and extra:
            if extra<2:raise ValueError(('invalid standard creation size',extra))
            extra-=2
        if pos+extra>len(data):
            raise ValueError(('truncated creation data',pos,extra,len(data)))
        row['extra_hex']=data[pos:pos+extra].hex()
        pos+=extra
        out['controls'].append(row)
    out['trailing_hex']=data[pos:].hex()
    return out

def dialog_self_test():
    def p(fmt,*values):return struct.pack('<'+fmt,*values)
    def z(value):return (value+'\0').encode('utf-16le')
    def align(buf):return buf+b'\0'*((-len(buf))%4)
    for extended in (False,True):
        if extended:
            header=p('HHIIIHhhhh',1,0xffff,42,0x10,0x80c800c4,2,-2,3,200,100)
            font=p('HHBB',9,400,1,1)+z('Segoe UI')
        else:
            # Exact leading WORDs from the failing production resource.
            header=p('IIHhhhh',0x80c800c4,0x10,2,-2,3,200,100)
            font=p('H',9)+z('Segoe UI')
        data=header+p('HHH',0xffff,128,0)+z('Dialog')+font
        for idx in range(2):
            data=align(data)
            cid=(0x12345678 if extended else 0xffff) if idx==0 else 7
            if extended:
                data+=p('IIIhhhhI',11,0x20,0x50010000,1,2,30,10,cid)
            else:
                data+=p('IIhhhhH',0x50010000,0x20,1,2,30,10,cid)
            data+=p('HH',0xffff,0x80) if idx==0 else z('Custom')
            data+=p('HH',0xffff,5) if idx==0 else z('OK')
            data+=p('H',3 if extended else 5)+b'\x01\x02\x03' if idx==0 else p('H',0)
        actual=dialog(data)
        assert actual['format']==('DLGTEMPLATEEX' if extended else 'DLGTEMPLATE')
        assert actual['rect_dlu']==[-2,3,200,100] and actual['style']==0x80c800c4
        assert actual['menu']=={'ordinal':128} and actual['title']=='Dialog'
        assert actual['font']['face']=='Segoe UI' and actual['font']['point']==9
        assert actual['font']['weight']==(400 if extended else None)
        a,b=actual['controls']
        assert a['id']==(0x12345678 if extended else 0xffff)
        assert a['class']=={'ordinal':0x80} and a['title']=={'ordinal':5}
        assert a['extra_hex']=='010203' and a['exstyle']==0x20
        assert b['id']==7 and b['class']=='Custom' and b['title']=='OK' and b['extra_hex']==''
        assert actual['trailing_hex']==''
        for broken in (data[:3],data[:-1]):
            try:dialog(broken)
            except ValueError:pass
            else:raise AssertionError('truncated fixture accepted')
    for data in (p('IIHhhhh',0,0,0,0,0,1,1)+p('HHH',0,0,0),
                 p('HHIIIHhhhh',1,0xffff,0,0,0,0,0,0,1,1)+p('HHH',0,0,0)):
        result=dialog(data)
        assert not result['controls'] and 'font' not in result
    print('Dialog parser self-test PASS: standard/extended, fonts, ordinals, creation data, alignment, truncation')

def capture_inventory(folder,arch):
    rows={}
    failures=[]
    for name in ('formats','video-range','about','batch','batch-repair'):
        bmp=folder/(name+'.bmp')
        try:
            with Image.open(bmp) as im:
                rgb=im.convert('RGB')
                colors=rgb.getcolors(8)
                enough_colors=colors is None
                pixelhash=sha(rgb.tobytes())
                dimensions=list(rgb.size)
            control=folder/(name+'.bmp.controls.tsv')
            lines=control.read_bytes().decode('utf-16le').splitlines()
            render=(folder/(name+'.bmp.render.tsv')).read_bytes().decode('utf-16le').strip().split('\t')
            assert len(render)==5,(name,'render metadata',render)
            method=render[0]
            attempts,*color_counts=map(int,render[1:])
            methods=['PrintWindow','PrintWindowFullContent','WM_PRINT']
            assert 1<=attempts<=3 and all(0<=n<=9 for n in color_counts),(name,render)
            valid_method=method in methods and methods.index(method)==attempts-1 and color_counts[attempts-1]==9
            valid_controls=bool(lines and lines[0].startswith('window\t') and len(lines)>=3)
            passed=valid_method and enough_colors and dimensions[0]>100 and dimensions[1]>60 and valid_controls
            rows[name]={'status':'PASS' if passed else 'FAIL','dimensions':dimensions,
                        'more_than_eight_colors':enough_colors,'render_method':method,
                        'render_attempts':attempts,'attempt_colors_capped_at_nine':color_counts,
                        'pixel_sha256':pixelhash,'bmp_sha256':sha(bmp.read_bytes()),
                        'control_inventory_sha256':sha(control.read_bytes()),
                        'rows':len(lines)-1,'window':lines[0] if lines else ''}
            if not passed:failures.append(name)
        except (OSError,ValueError,AssertionError) as exc:
            failures.append(name)
            rows[name]={'status':'FAIL','error':str(exc)}
    return {'status':'FAIL' if failures else 'PASS',
            'scope':'four native dialogs; five states rendered at actual runner DPI, not full UI qualification or desktop screenshots',
            'arch':arch,'platform':platform.platform(),'captures':rows,'failed_captures':failures}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--exe',type=Path);p.add_argument('--source',type=Path)
    p.add_argument('--verify-captures',type=Path)
    p.add_argument('--arch',choices=EXPECTED,required=True)
    p.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    dialog_self_test()
    if a.verify_captures:
        report=capture_inventory(a.verify_captures,a.arch)
    else:
        assert a.exe and a.source
        data=a.exe.read_bytes()
        assert sha(data)==EXPECTED[a.arch]
        inventory=[]
        dialogs={}
        dialog_formats={}
        counts={}
        for path,payload,cp in pe_resources(data):
            if path[0] not in TYPES:continue
            kind=TYPES[path[0]]
            row={'type':kind,'id':path[1],'language':path[2],'codepage':cp,'bytes':len(payload),'sha256':sha(payload)}
            if kind=='dialog':
                try:
                    row['template']=dialog(payload)
                except (ValueError,struct.error) as exc:
                    raise ValueError(f'Cannot parse dialog resource {path!r}: {exc}') from exc
                dialogs.setdefault(str(path[1]),[]).append(row['template'])
                fmt=row['template']['format']
                dialog_formats[fmt]=dialog_formats.get(fmt,0)+1
            inventory.append(row)
            counts[kind]=counts.get(kind,0)+1
        header=(a.source/'source/resource.h').read_bytes().decode('utf-8-sig',errors='replace')
        identifiers={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',header,re.M)}
        rc=(a.source/'source/JPEGsnoop.rc').read_bytes().decode('utf-8-sig',errors='replace')
        declared=re.findall(r'^\s*(\w+)\s+DIALOG(?:EX)?\b',rc,re.M)
        assert len(declared)==18,declared
        assert all(str(identifiers[k]) in dialogs for k in declared),('missing compiled dialog',declared,dialogs.keys())
        for k in declared:
            assert all(t['format']=='DLGTEMPLATEEX' for t in dialogs[str(identifiers[k])]),('application dialog format changed',k)
        assert sum(dialog_formats.values())==counts.get('dialog',0)
        assert counts.get('menu',0)>=2 and counts.get('accelerator',0)>=2 and counts.get('toolbar',0)>=1
        report={'status':'PASS','scope':'compiled resource templates only; not action reachability',
                'arch':a.arch,'stable_sha256':sha(data),'counts':counts,'declared_dialogs':declared,
                'dialog_formats':dialog_formats,'parser_self_test':'PASS',
                'resource_ids':identifiers,'resources':inventory}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=True))
    print(json.dumps({k:v for k,v in report.items() if k not in ('resources','resource_ids')},indent=2))
    if report['status']!='PASS':raise SystemExit('UI capture qualification failed; see report')

if __name__=='__main__':main()
