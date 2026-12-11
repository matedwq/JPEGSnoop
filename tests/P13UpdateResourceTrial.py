"""P1.3b3: exact deletion of update-only dialogs, resources and definitions."""
import argparse, json, re, struct, traceback
from pathlib import Path
from P13UpdateStubTrial import git, tree, sha, runtime
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import parse_map, read
from P121UiResourceBaseline import pe_resources
from BinarySizeAudit import inspect

BASE='75fca3ce5c80622b90d967364ca35ab30f1a5291'
FROZEN='941dc68b7c2b74b283e867c8e57e04f6bca5258a'
NAMES=('UpdateAvailDlg','ModelessDlg')
DIALOGS=('IDD_UPDATEAVAILDLG','IDD_MODELESSDLG')
IDS=(*DIALOGS,'IDC_VER_CUR','IDC_VER_LATEST','IDC_DATE_LATEST','IDC_UPDATE_AUTO_STILL','ID_OPTIONS_CHECKFORUPDATES')
MACROS=('IA_UPDATES_CHK_PAGE','IA_UPDATES_DL_PAGE')
DELETED={f'source/{name}.{ext}' for name in NAMES for ext in ('cpp','h')}
CHANGED={'source/JPEGsnoop.rc','source/resource.h','source/snoop.h','JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters'}
TARGET=re.compile(r'\b(?:C?UpdateAvailDlg|C?ModelessDlg|'+ '|'.join(IDS+MACROS)+r')\b',re.I)
MAP_TARGET=re.compile(r'UpdateAvailDlg|ModelessDlg|CheckUpdates|OnOptionsCheckforupdates',re.I)

def remove(text,pattern):
    text,n=re.subn(pattern,'',text,flags=re.M)
    assert n==1,(pattern,n)
    return text

def source_gate(base,clean):
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    assert git(clean,'rev-parse','HEAD').decode().strip()==FROZEN
    current=Path(__file__).resolve().parents[1]
    a,b,c=tree(base),tree(current),tree(clean)
    assert len(a)==141 and len(b)==137 and a.keys()==c.keys()
    assert {k for k in a if a[k]!=c[k]}=={'source/JPEGsnoop.cpp','source/JPEGsnoop.h'}
    assert set(a)-set(b)==DELETED and not set(b)-set(a)
    assert {k for k in b if a[k]!=b[k]}==CHANGED
    for root in (base,current,clean):
        assert not git(root,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    for p in CHANGED:
        # Work from actual Git blob bytes; only specified lines/blocks may vanish.
        text=git(base,'show','HEAD:'+p).decode('utf-8')
        if p.endswith('.rc'):
            for name in DIALOGS:
                text=remove(text,r'^'+name+r' DIALOGEX[^\r\n]*\r?\n[\s\S]*?^END\r?\n\r?\n')
                text=remove(text,r'^    '+name+r', DIALOG\r?\n[\s\S]*?^    END\r?\n\r?\n')
            text=remove(text,r'^    ID_OPTIONS_CHECKFORUPDATES[^\r\n]*\r?\n')
        elif p.endswith('resource.h'):
            for name in IDS:text=remove(text,r'^#define '+name+r'[ \t]+\d+\r?\n')
        elif p.endswith('snoop.h'):
            for name in MACROS:text=remove(text,r'^#define '+name+r'[ \t][^\r\n]*\r?\n')
        else:
            for name in NAMES:
                for tag,ext,folder in (('ClCompile','cpp','Source Files'),('ClInclude','h','Header Files')):
                    stem='    <'+tag+' Include="source\\'+name+'.'+ext+'"'
                    if p.endswith('.filters'):
                        pat=re.escape(stem+'>')+r'\r?\n'+re.escape('      <Filter>'+folder+'</Filter>')+r'\r?\n'+re.escape('    </'+tag+'>')+r'\r?\n'
                    else:pat=re.escape(stem+' />')+r'\r?\n'
                    text=remove(text,pat)
        assert text.encode('utf-8')==git(current,'show','HEAD:'+p),p
    # No remaining references in any retained production source/resource/project file.
    for p in b:
        if Path(p).suffix.lower() in ('.cpp','.c','.h','.hpp','.inl','.rc','.rc2','.vcxproj','.filters'):
            assert not TARGET.search(read(current/p)),('remaining reference',p)
    print('Exact four-file removal, five narrow production edits, 132 unchanged blobs PASS',flush=True)

def string_slots(data):
    pos=0;out=[]
    for _ in range(16):
        if pos+2>len(data):raise ValueError('truncated string length')
        count=struct.unpack_from('<H',data,pos)[0];pos+=2
        end=pos+2*count
        if end>len(data):raise ValueError('truncated string data')
        out.append(data[pos:end]);pos=end
    if pos!=len(data):raise ValueError('unexpected trailing bytes')
    return out

def encode_slots(slots):
    assert len(slots)==16
    return b''.join(struct.pack('<H',len(s)//2)+s for s in slots)

def index_resources(rows):
    out={tuple(path):(payload,cp) for path,payload,cp in rows}
    assert len(out)==len(rows) and out
    return out

def allowed_resource_diff(old,new):
    expected=dict(old)
    removed=[]
    for rid in (105,106):
        keys=[k for k in old if k[0]==5 and k[1]==rid]
        assert len(keys)==1,(rid,keys)
        key=keys[0];removed.append(list(key));del expected[key]
    sid=32799
    keys=[k for k in old if k[0]==6 and k[1]==sid//16+1]
    assert len(keys)==1,keys
    key=keys[0]
    payload,cp=old[key]
    slots=string_slots(payload)
    assert slots[sid%16].decode('utf-16le')=='Check internet for updates\nUpdates'
    slots[sid%16]=b''
    if any(slots):expected[key]=(encode_slots(slots),cp)
    else:del expected[key]
    assert expected==new,{'missing':[list(k) for k in expected.keys()-new.keys()],
                         'added':[list(k) for k in new.keys()-expected.keys()],
                         'changed':[list(k) for k in expected.keys()&new.keys() if expected[k]!=new[k]]}
    return {'removed_dialogs':removed,'removed_string_id':sid,'string_block':list(key),
            'old_resource_count':len(old),'new_resource_count':len(new),
            'all_other_payloads_exact':True}

def preflight():
    slots=[b'']*16;slots[0]='Keep'.encode('utf-16le');slots[15]='Check internet for updates\nUpdates'.encode('utf-16le')
    old={(5,105,1033):(b'd1',0),(5,106,1033):(b'd2',0),(6,2050,1033):(encode_slots(slots),0),(4,128,1033):(b'menu',0)}
    slots[15]=b''
    new={(6,2050,1033):(encode_slots(slots),0),(4,128,1033):(b'menu',0)}
    assert allowed_resource_diff(old,new)['new_resource_count']==2
    for bad in ({**new,(5,105,1033):(b'd1',0)}, {**new,(4,128,1033):(b'changed',0)}, {**new,(6,2050,1033):(encode_slots([b'']*16),0)}):
        try:allowed_resource_diff(old,bad)
        except AssertionError:pass
        else:raise AssertionError('Unexpected resource diff accepted')
    print('Resource deletion positive and negative fixtures PASS',flush=True)

def pe_gate(old,new,oldmap,newmap,arch):
    a,b=inspect(old),inspect(new)
    assert a['machine']==b['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    r1=index_resources(pe_resources(old.read_bytes()))
    r2=index_resources(pe_resources(new.read_bytes()))
    assert len(r1)==131
    diff=allowed_resource_diff(r1,r2)
    for p in (oldmap,newmap):
        _,rows=parse_map(read(p));assert len(rows)>10000
        assert not any(MAP_TARGET.search(r['symbol']) or MAP_TARGET.search(r['module']) for r in rows)
    return {'old':a,'new':b,'resource_diff':diff,
            'size_delta':new.stat().st_size-old.stat().st_size,
            'resource_count':len(r2),
            'old_resources':{json.dumps(k):{'sha256':sha(v[0]),'bytes':len(v[0]),'codepage':v[1]} for k,v in r1.items()},
            'new_resources':{json.dumps(k):{'sha256':sha(v[0]),'bytes':len(v[0]),'codepage':v[1]} for k,v in r2.items()}}

def main():
    p=argparse.ArgumentParser()
    for k in ('base','clean','old','new','oldmap','newmap','out'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    report={'status':'FAIL','architecture':a.arch,'errors':{}}
    for label,fn in (('source',lambda:source_gate(a.base,a.clean)),('pe',lambda:pe_gate(a.old,a.new,a.oldmap,a.newmap,a.arch)),
                     ('runtime',lambda:{'reference':runtime(a.old,a.base,a.out/'old-profile'),'candidate':runtime(a.new,a.base,a.out/'new-profile')})):
        try:
            report[label]=fn()
            if label=='runtime':assert report[label]['reference']==report[label]['candidate']
        except Exception:report['errors'][label]=traceback.format_exc()
    report['status']='PASS' if not report['errors'] else 'FAIL'
    (a.out/'trial.json').write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Update resource trial '+json.dumps({'status':report['status'],'errors':report['errors'],
         'resource_diff':report.get('pe',{}).get('resource_diff'),'size_delta':report.get('pe',{}).get('size_delta'),
         'registry':report.get('runtime',{}).get('candidate',{}).get('registry')}),flush=True)
    assert report['status']=='PASS'

if __name__=='__main__':
    import sys
    if sys.argv[1:]==['--preflight']:preflight()
    else:main()
