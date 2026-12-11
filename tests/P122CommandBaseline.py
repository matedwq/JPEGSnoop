"""Freeze compiled command surfaces from the exact distributed 1.8.6.8 PE files."""
import argparse, hashlib, json, re, struct
from pathlib import Path
from P121UiResourceBaseline import pe_resources

def sha(data):return hashlib.sha256(data).hexdigest()
EXPECTED={'x64':'819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f',
          'ARM64':'11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd'}

def menu(data):
    pos=0
    def word():
        nonlocal pos
        if pos+2>len(data):raise ValueError('truncated menu')
        value=struct.unpack_from('<H',data,pos)[0];pos+=2
        return value
    def string():
        start=pos
        while word():pass
        return data[start:pos-2].decode('utf-16le')
    version=word();offset=word()
    if version!=0:raise ValueError(('unsupported menu format',version))
    pos+=offset
    def items(depth):
        if depth>32:raise ValueError('menu nesting limit')
        rows=[]
        while True:
            flags=word()
            popup=bool(flags&0x10)
            cid=None if popup else word()
            label=string()
            row={'flags':flags,'id':cid,'text':label}
            if popup:row['children']=items(depth+1)
            rows.append(row)
            if flags&0x80:return rows
    rows=items(0)
    if any(data[pos:]):raise ValueError('unexpected nonzero trailing menu data')
    return rows

def accelerator(data):
    if not data or len(data)%8:raise ValueError('invalid accelerator length')
    rows=[]
    for i in range(0,len(data),8):
        flags,key,cid,pad=struct.unpack_from('<HHHH',data,i)
        if bool(flags&0x80)!=(i==len(data)-8):raise ValueError('invalid accelerator end flag')
        rows.append({'flags':flags,'key':key,'id':cid,'padding':pad})
    return rows

def toolbar(data):
    version,width,height,count=struct.unpack_from('<HHHH',data)
    if version!=1 or not width or not height or len(data)!=8+count*2:
        raise ValueError(('invalid toolbar',version,width,height,count,len(data)))
    return {'version':version,'button_width':width,'button_height':height,
            'items':list(struct.unpack_from('<'+'H'*count,data,8))}

def commands(rows):
    for row in rows:
        if row['id'] is not None and row['id']!=0:yield row['id']
        yield from commands(row.get('children',[]))

def self_test():
    w=lambda *v:struct.pack('<'+'H'*len(v),*v)
    z=lambda v:(v+'\0').encode('utf-16le')
    sample=w(0,0,0x90)+z('&File')+w(0,101)+z('Open')+w(0x80,0)+z('')
    tree=menu(sample)
    assert tree[0]['children'][0]['text']=='Open' and list(commands(tree))==[101]
    assert accelerator(w(9,65,101,0,0x81,66,102,0))[1]['id']==102
    assert toolbar(w(1,16,15,3,101,0,102))['items']==[101,0,102]
    for parser,bad in ((menu,sample[:-1]),(accelerator,w(1,65,101,0)),(toolbar,w(1,16,15,2,101))):
        try:parser(bad)
        except (ValueError,struct.error):pass
        else:raise AssertionError('malformed resource accepted')
    print('Command resource parser fixtures PASS',flush=True)

def inventory(exe,arch,source):
    data=exe.read_bytes()
    assert sha(data)==EXPECTED[arch],('wrong published binary',arch)
    head=(source/'source/resource.h').read_text(encoding='utf-8-sig',errors='replace')
    ids={k:int(v) for k,v in re.findall(r'^\s*#define\s+(\w+)\s+(\d+)\s*$',head,re.M)}
    main=ids['IDR_MAINFRAME'];container=ids['IDR_CNTR_INPLACE']
    parsers={4:('menu',menu),9:('accelerator',accelerator),241:('toolbar',toolbar)}
    rows=[]
    for path,payload,cp in pe_resources(data):
        if path[0] not in parsers:continue
        kind,parser=parsers[path[0]]
        rows.append({'type':kind,'id':path[1],'language':path[2],'codepage':cp,
                     'bytes':len(payload),'sha256':sha(payload),'decoded':parser(payload)})
    def select(kind,rid):
        matches=[r for r in rows if r['type']==kind and r['id']==rid]
        assert len(matches)==1,(kind,rid,len(matches))
        return matches[0]['decoded']
    root=select('menu',main)
    assert [r['text'] for r in root]==['&File','&Edit','&View','&Tools','&Options','&Help']
    select('menu',container);select('accelerator',container)
    keys=select('accelerator',main);tools=select('toolbar',main)
    assert len(keys)==33,len(keys)
    assert tools['button_width']==16 and tools['button_height']==15
    assert len(tools['items'])==9 and tools['items'].count(0)==2
    counts={k:sum(r['type']==k for r in rows) for k in ('menu','accelerator','toolbar')}
    assert counts=={'menu':2,'accelerator':3,'toolbar':1},counts
    # Retain every ID, even commands absent from the visible menu or handled by MFC.
    return {'arch':arch,'stable_sha256':sha(data),'counts':counts,'main_menu_ids':list(commands(root)),
            'main_accelerator_ids':[r['id'] for r in keys],
            'main_toolbar_ids':tools['items'],'resources':rows}

def source_handlers(source):
    rows=[]
    rx=re.compile(r'^\s*(ON_COMMAND(?:_RANGE|_EX)?|ON_UPDATE_COMMAND_UI(?:_RANGE)?)\s*\(([^)]*)\)',re.M)
    for f in sorted((source/'source').glob('*.cpp')):
        s=f.read_text(encoding='utf-8-sig',errors='replace')
        for m in rx.finditer(s):
            rows.append({'file':f.name,'line':s.count('\n',0,m.start())+1,
                         'macro':m.group(1),'arguments':m.group(2).strip()})
    assert any(r['file']=='MainFrm.cpp' and 'ID_FILE_STOPBATCHPROCESS' in r['arguments'] for r in rows)
    assert any('ID_APP_ABOUT' in r['arguments'] for r in rows)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('x64','arm64','source','report'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();self_test()
    x=inventory(a.x64,'x64',a.source);arm=inventory(a.arm64,'ARM64',a.source)
    def index(inv):
        return {(r['type'],r['id'],r['language']):r for r in inv['resources']}
    left,right=index(x),index(arm)
    assert len(left)==len(x['resources']) and len(right)==len(arm['resources'])
    assert left.keys()==right.keys(),('resource key mismatch',list(left),list(right))
    equality=[{'type':k[0],'id':k[1],'language':k[2],
               'bytes_exact':left[k]['sha256']==right[k]['sha256'],
               'decoded_exact':left[k]['decoded']==right[k]['decoded']} for k in left]
    handlers=source_handlers(a.source)
    report={'status':'PASS' if all(r['decoded_exact'] for r in equality) else 'FAIL',
            'scope':'compiled command surfaces and static message-map candidates only; no actual window/command execution',
            'x64':x,'ARM64':arm,'cross_arch':equality,'source_handler_candidates':handlers,
            'unqualified':['runtime enabled/checked state','actual window geometry and focus','keyboard dispatch',
                           'MFC inherited handlers and reachability','isolated profile and settings','interactive Windows10 captures','ARM64 Batch Repair pixel repeatability']}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps({'status':report['status'],'counts':x['counts'],'main_menu_commands':len(x['main_menu_ids']),
                      'main_accelerators':len(x['main_accelerator_ids']),'toolbar_slots':len(x['main_toolbar_ids']),
                      'source_handler_candidates':len(handlers),'cross_arch':equality},indent=2))
    assert report['status']=='PASS'

if __name__=='__main__':main()
