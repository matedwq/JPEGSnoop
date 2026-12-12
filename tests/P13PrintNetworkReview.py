"""P1.3c4 read-only remaining network definitions and actual MFC print inventory."""
import argparse,hashlib,json,re,sys,traceback
from pathlib import Path
from P13UpdateStubTrial import git,tree
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import read,parse_map,parse_trace,digest
from P121UiResourceBaseline import pe_resources,dialog,dialog_self_test
from P122CommandBaseline import menu,accelerator,toolbar,commands,self_test
from P13UpdateResourceTrial import string_slots
from BinarySizeAudit import inspect

BASE='b16bcdf6bc59661f07e1507b179fa9cc35b6a555'
CORE={'ID_FILE_PAGE_SETUP':0xe105,'ID_FILE_PRINT_SETUP':0xe106,'ID_FILE_PRINT':0xe107,
      'ID_FILE_PRINT_DIRECT':0xe108,'ID_FILE_PRINT_PREVIEW':0xe109}
NETWORK=('WWW_WININET','WWW_WINHTTP','IA_HOST','IA_DB_SUBMIT_PAGE','BATCH_DO_DBSUBMIT',
         'BATCH_DO_DBSUBMIT_ALL','DEBUG_SIG','BATCH_DO','bDbSubmitNet','CUrlString')
RX={k:re.compile(r'\b'+k+r'\b') for k in NETWORK}
PRINT=re.compile(r'ID_FILE_(?:PAGE_SETUP|PRINT\w*)|AFX_\w*PREVIEW\w*|On(?:FilePrint|Print|BeginPrinting|EndPrinting|PreparePrinting|PrintPreview)\w*|SetMargins|afxprint\.rc',re.I)
LINKNET=re.compile(r'CUrlString|UrlString|Internet(?:Open|Connect|ReadFile|CloseHandle)\w*|Http(?:OpenRequest|SendRequest|QueryInfo)\w*|CInternet(?:Session|Exception)|CHttp(?:Connection|File)',re.I)
SUFFIX={'.cpp','.c','.h','.hpp','.inl','.rc','.rc2','.vcxproj','.filters','.props','.targets','.sln'}

def verify_source(base):
    current=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==BASE
    a,b=tree(base),tree(current)
    assert len(a)==135 and a==b
    for p in (base,current):
        assert not git(p,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    print('Exact135 production paths/modes/blobs PASS',flush=True)

def inventory(root):
    net={k:[] for k in NETWORK};pr=[]
    paths=[p for p in sorted(tree(root)) if Path(p).suffix.lower() in SUFFIX]
    for p in paths:
        for i,line in enumerate(read(root/p).splitlines(),1):
            for k,rx in RX.items():
                if rx.search(line):net[k].append({'path':p,'line':i,'text':line.strip()})
            if PRINT.search(line):pr.append({'path':p,'line':i,'text':line.strip()})
    assert not net['CUrlString']
    assert net['bDbSubmitNet'] and net['BATCH_DO']
    assert all(net[k] for k in NETWORK[:4])
    assert any('OnPreparePrinting' in r['text'] for r in pr)
    assert any('SetMargins(CRect(720, 720, 720, 720))' in r['text'] for r in pr)
    definitions={}
    for k in NETWORK[:7]:
        rows=net[k]
        sole=bool(rows) and all(r['path']=='source/snoop.h' and re.match(r'(?://\s*)?#\s*define\s+'+k+r'\b',r['text']) for r in rows)
        definitions[k]='ISOLATED_DEFINITION_CANDIDATE' if sole else 'REVIEW_REMAINING_REFERENCES'
    return {'network':net,'print':pr,'definitions':definitions,'scanned_paths':len(paths)}

def framework(root):
    inc=root/'include';src=root/'src'
    assert inc.is_dir(),('MFC include directory unavailable',str(inc))
    ids={};headers={};conflicts=[]
    # Read installed toolset's actual numeric resource definitions, not assumed
    # command IDs; preserve distinct names even when numeric aliases exist.
    for p in sorted(inc.glob('*.h')):
        t=read(p)
        found=[]
        for m in re.finditer(r'(?m)^\s*#\s*define\s+([A-Za-z_]\w*)\s+(0[xX][0-9a-fA-F]+|\d+)\b',t):
            name=m[1]
            if name not in CORE and not (name.startswith('AFX_') and ('PREVIEW' in name or 'PRINT' in name)):continue
            value=int(m[2],0)
            if name in ids and ids[name]!=value:conflicts.append((name,ids[name],value))
            ids[name]=value;found.append(name)
        if found:headers[p.name]={'sha256':digest(p),'names':sorted(set(found))}
    assert not conflicts,conflicts
    assert all(ids.get(k)==v for k,v in CORE.items()),ids
    rows=[];files={};source_files=0
    if src.is_dir():
        for p in sorted(src.rglob('*')):
            if not p.is_file() or p.suffix.lower() not in ('.cpp','.c','.h','.inl'):continue
            source_files+=1
            hits=[]
            for i,line in enumerate(read(p).splitlines(),1):
                names=sorted(set(m.group(0) for m in PRINT.finditer(line)))
                if not names:continue
                if not (re.search(r'ON_(?:COMMAND|UPDATE_COMMAND_UI)|::On(?:FilePrint|Print|PreparePrinting|BeginPrinting|EndPrinting)|\bOnPreparePrinting\s*\(|\bDoPreparePrinting\s*\(|\bSetMargins\s*\(',line)):continue
                hits.append({'line':i,'symbols':names,'kind':'message_map' if re.search(r'ON_(?:COMMAND|UPDATE_COMMAND_UI)',line) else 'method_or_call'})
            if hits:
                rel=p.relative_to(root).as_posix();files[rel]=digest(p)
                rows.extend({'path':rel,**h} for h in hits)
    return {'ids':ids,'headers':headers,'source_files_scanned':source_files,
            'source_matches':rows,'source_hashes':files,
            'source_status':'MATCHES_FOUND' if rows else 'SOURCE_EVIDENCE_UNAVAILABLE_OR_NO_MATCH',
            'runtime_routing_proven':False}

def compiled(exe,ids):
    targets=set(ids.values());surfaces=[];strings=[];dialogs=[];other=[]
    raw=pe_resources(exe.read_bytes());assert len(raw)==129
    for path,payload,cp in raw:
        t,rid,lang=path
        if t in (4,9,241):
            c=list(commands(menu(payload))) if t==4 else [r['id'] for r in accelerator(payload)] if t==9 else toolbar(payload)['items']
            surfaces.append({'path':path,'ids':c,'print_id_hits':sorted(set(c)&targets)})
        elif t==6 and isinstance(rid,int):
            for i,slot in enumerate(string_slots(payload)):
                sid=(rid-1)*16+i
                if not slot:continue
                text=slot.decode('utf-16le')
                if sid in targets or re.search(r'\bprint(?:er|ing|ed)?\b|\bpreview\b',text,re.I):
                    strings.append({'id':sid,'path':path,'text':text,'names':sorted(k for k,v in ids.items() if v==sid)})
        elif t==5:
            decoded=dialog(payload)
            controls=[{'id':c['id'],'title':c['title']} for c in decoded['controls'] if c['id'] in targets]
            if rid in targets or controls:dialogs.append({'path':path,'title':decoded['title'],'controls':controls})
        elif rid in targets:other.append({'path':path,'sha256':hashlib.sha256(payload).hexdigest()})
    core_hits=sorted({v for r in surfaces for v in r['ids'] if v in CORE.values()})
    assert not core_hits,('core print command present in compiled surface',core_hits)
    return {'resource_count':len(raw),'surfaces':surfaces,'core_command_hits':core_hits,'strings':strings,'dialogs':dialogs,'other_numeric_matches':other}

def preflight():
    self_test();dialog_self_test()
    assert len(set(CORE.values()))==5 and min(CORE.values())==0xe105 and max(CORE.values())==0xe109
    assert RX['BATCH_DO_DBSUBMIT'].search('#define BATCH_DO_DBSUBMIT')
    assert not RX['BATCH_DO_DBSUBMIT'].search('#define BATCH_DO_DBSUBMIT_ALL')
    assert PRINT.search('ON_COMMAND(ID_FILE_PAGE_SETUP, OnFilePrintSetup)')
    print('Full print IDs and exact-token network inventory fixtures PASS',flush=True)

def review(a):
    verify_source(a.source)
    result={'status':'FAIL','architecture':a.arch,'errors':{},'deletion_authorized':False}
    try:
        census=json.loads(read(a.census))
        assert census['status']=='PASS' and census['architecture']==a.arch
        assert census['map_sha256']==digest(a.map) and census['trace_sha256']==digest(a.trace)
        _,rows=parse_map(read(a.map));tr=parse_trace(read(a.trace))
        assert rows==census['map_rows'] and tr==census['trace_evidence']
        assert inspect(a.exe)==census['pe']
        result['source']=inventory(a.source)
        result['framework']=framework(a.mfc)
        result['resources']=compiled(a.exe,result['framework']['ids'])
        result['network_import_matches']=[l.strip() for l in read(a.pe).splitlines() if re.search(r'wininet|winhttp|InternetOpen|HttpSendRequest',l,re.I)]
        result['linked_network_rows']=[r for r in rows if r['code'] and (LINKNET.search(r['symbol']) or LINKNET.search(r['module']))]
        result['linked_print_rows']=[r for r in rows if r['code'] and (PRINT.search(r['symbol']) or PRINT.search(r['module']))]
        assert not result['network_import_matches'] and not result['linked_network_rows']
        assert result['linked_print_rows']
        result['decisions']={'network_definitions':result['source']['definitions'],'registry':'RETAIN',
            'local_submit':'RETAIN','print_virtual':'RETAIN_PENDING_ROUTING_PROOF','print_margins':'RETAIN',
            'print_resources':'REVIEW_ACTUAL_RESOURCE_DEPENDENCIES','print_execution':'NOT_PERFORMED'}
        result['status']='PASS'
    except Exception:result['errors']['review']=traceback.format_exc()
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Print/network review '+json.dumps({'status':result['status'],'architecture':a.arch,'errors':result['errors'],
        'definitions':result.get('source',{}).get('definitions'),'network_counts':{k:len(v) for k,v in result.get('source',{}).get('network',{}).items()},
        'framework_ids':result.get('framework',{}).get('ids'),'framework_source_files':result.get('framework',{}).get('source_files_scanned'),
        'framework_source_hits':len(result.get('framework',{}).get('source_matches',[])),
        'framework_message_map_hits':[r for r in result.get('framework',{}).get('source_matches',[]) if r['kind']=='message_map'],
        'resources':{k:v for k,v in result.get('resources',{}).items() if k!='surfaces'},
        'linked_print_rows':len(result.get('linked_print_rows',[])),'linked_network_rows':len(result.get('linked_network_rows',[])),
        'deletion_authorized':False},ensure_ascii=True),flush=True)
    assert result['status']=='PASS'

def cross(root,report):
    a,b=(json.loads(read(root/arch/'print-network-review.json')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    assert a['status']==b['status']=='PASS' and not a['deletion_authorized'] and not b['deletion_authorized']
    assert a['source']==b['source']
    assert a['framework']['ids']==b['framework']['ids']
    assert a['resources']==b['resources']
    result={'status':'PASS','source_identity':True,'command_resource_identity':True,'framework_ids_identity':True,
        'definitions':a['source']['definitions'],'framework_source_status':{x['architecture']:x['framework']['source_status'] for x in (a,b)},
        'print_code_rows':{x['architecture']:len(x['linked_print_rows']) for x in (a,b)},
        'decisions':a['decisions'],'deletion_authorized':False}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Print/network cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==3 and sys.argv[1]=='--verify-source':verify_source(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('source','map','trace','pe','exe','census','report','mfc'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        review(p.parse_args())
