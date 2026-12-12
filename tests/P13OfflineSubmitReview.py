"""P1.3c1 read-only split of local DB submit, legacy transport and MFC print roots."""
import argparse, hashlib, json, re, sys, traceback
from pathlib import Path
from P13UpdateStubTrial import git, tree
from P11DependencyBaseline import PRODUCTION_PATHS
from P13ReachabilityCensus import read, parse_map, parse_trace, digest, source_evidence, correlate, PATTERNS
from P121UiResourceBaseline import pe_resources
from P122CommandBaseline import menu, accelerator, toolbar, commands
from BinarySizeAudit import inspect

QUALIFIED='ca50c1e2a4a2a03eb1f98ccb378fdb78f009e9c9'
PAT={
 'local_submit':r'PrepareSendSubmit|SendSubmit|DbSubmitDlg|OnToolsAddcameratodb|DatabaseExtra(?:Add|Store|Load)|ID_TOOLS_ADDCAMERATODB',
 'transport':r'WWW_WIN(?:INET|HTTP)|IA_DB_SUBMIT_PAGE|IA_HOST|Internet(?:Open|Connect|ReadFile|CloseHandle)\w*|Http(?:OpenRequest|SendRequest|QueryInfo)\w*|CInternet(?:Session|Exception)|CHttp(?:Connection|File)|DB_SUBMIT_WWW_VER',
 'url':r'CUrlString|UrlString',
 'print':r'On(?:FilePrint|Print|BeginPrinting|EndPrinting|PreparePrinting|PrintPreview)\w*|ID_FILE_PRINT\w*|SetMargins\(',
 'config':r'\bbDbSubmitNet\b|General\\\\DbSubmitNet',
}
RX={k:re.compile(v,re.I) for k,v in PAT.items()}
# Import the Win32 framework IDs by fixed MFC values, not renamed app IDs.
PRINT_IDS={0xe107,0xe108,0xe109}

def verify_source(base):
    root=Path(__file__).resolve().parents[1]
    assert git(base,'rev-parse','HEAD').decode().strip()==QUALIFIED
    a,b=tree(base),tree(root)
    assert len(a)==137 and a==b
    for p in (base,root):
        assert not git(p,'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS)
    print('137 qualified production paths/modes/blobs exact PASS',flush=True)

def slice_submit(text):
    lo=text.index('void CjfifDecode::SendSubmit(')
    hi=text.index('// Parse the embedded JPEG thumbnail.',lo)
    body=text[lo:hi]
    local=body.index('#ifndef BATCH_DO')
    split=body.index('// Is automatic internet update enabled?')
    assert local<split
    before,tail=body[:split],body[split:]
    assert before.count('DatabaseExtraAdd(')==1 and 'DatabaseExtraAdd(' not in tail
    assert 'm_bSigExactInDB' in before and 'Compression signature already in database' in before
    assert 'Added Compression signature to database' in before
    assert re.search(r'if\s*\(!theApp\.m_pAppConfig->bDbSubmitNet\)\s*\{\s*return;',tail)
    for macro in ('WWW_WININET','WWW_WINHTTP'):
        assert len(re.findall(r'^#ifdef '+macro+r'\s*$',tail,re.M))==1
    assert 'curls.Encode(' in tail and 'CUrlString curls;' in before
    return {'start_line':text.count('\n',0,lo)+1,'split_line':text.count('\n',0,lo+split)+1,
            'local_prefix':before,'legacy_tail':tail,'end_line':text.count('\n',0,hi)+1}

def source_inventory(root):
    records={k:[] for k in RX}
    paths=sorted(p for p in tree(root) if Path(p).suffix.lower() in ('.cpp','.c','.h','.hpp','.inl','.rc','.rc2','.vcxproj','.filters'))
    for name in paths:
        for i,line in enumerate(read(root/name).splitlines(),1):
            for k,rx in RX.items():
                if rx.search(line):records[k].append({'path':name,'line':i,'text':line.strip()})
    jfif=read(root/'source/JfifDecode.cpp')
    body=slice_submit(jfif)
    doc=read(root/'source/JPEGsnoopDoc.cpp')
    app=read(root/'source/JPEGsnoop.cpp')
    cfg=read(root/'source/SnoopConfig.cpp')
    view=read(root/'source/JPEGsnoopView.cpp')
    header=read(root/'source/JPEGsnoopView.h')
    snoop=read(root/'source/snoop.h')
    project=read(root/'JPEGsnoop.vcxproj')
    assert 'CDbSubmitDlg' in doc and 'J_PrepareSendSubmit(' in doc
    assert 'm_pAppConfig->bDbSubmitNet = false' in app and 'bDbSubmitNet = false' in cfg
    assert 'General\\\\DbSubmitNet' in cfg
    assert not re.search(r'^\s*#\s*define\s+WWW_WIN(?:INET|HTTP)\b',snoop,re.M)
    assert not re.search(r'\bWWW_WIN(?:INET|HTTP)\b',project)
    assert 'virtual BOOL' in header and 'OnPreparePrinting(CPrintInfo* pInfo)' in header
    assert 'DoPreparePrinting(pInfo)' in view and 'SetMargins(CRect(720, 720, 720, 720))' in view
    assert not re.search(r'ON_COMMAND\s*\(\s*ID_FILE_PRINT',app+view)
    assert all(records[k] for k in RX)
    return {'records':records,'submit_boundaries':body,
            'url_uses_outside_jfif_and_implementation':[r for r in records['url'] if Path(r['path']).name.lower() not in ('jfifdecode.cpp','urlstring.cpp','urlstring.h','jpegsnoop.vcxproj','jpegsnoop.vcxproj.filters')],
            'decisions':{'local_submit':'RETAIN','registry':'RETAIN','transport_tail':'TRIAL_CANDIDATE_REQUIRES_LOCAL_DB_PARITY',
                         'url':'REVIEW_ALL_CALLERS','print_virtual':'RETAIN_PENDING_FRAMEWORK_ROUTING_PROOF',
                         'print_margins':'RETAIN','print_strings':'REVIEW_SEPARATELY','deletion_authorized':False}}

def print_resources(exe):
    ids=set();strings=[]
    for path,payload,cp in pe_resources(exe.read_bytes()):
        t=path[0]
        if t==4:ids.update(commands(menu(payload)))
        elif t==9:ids.update(x['id'] for x in accelerator(payload))
        elif t==241:ids.update(toolbar(payload)['items'])
        elif t==6 and isinstance(path[1],int):
            from P13UpdateResourceTrial import string_slots
            for idx,slot in enumerate(string_slots(payload)):
                sid=(path[1]-1)*16+idx
                if sid in PRINT_IDS and slot:strings.append({'id':sid,'path':path,'text':slot.decode('utf-16le')})
    return {'print_command_ids':sorted(ids&PRINT_IDS),'print_string_slots':strings,
            'all_command_ids':sorted(ids),'scope':'compiled menus, accelerators, toolbars; not inherited WM_COMMAND routing'}

def preflight():
    from P13ReachabilityCensus import preflight as parser
    parser()
    text='''void CjfifDecode::SendSubmit(
CUrlString curls;
#ifndef BATCH_DO
if (m_bSigExactInDB) { Compression signature already in database }
else { DatabaseExtraAdd( Added Compression signature to database }
#endif
// Is automatic internet update enabled?
if (!theApp.m_pAppConfig->bDbSubmitNet) { return; }
curls.Encode(
#ifdef WWW_WININET
#endif
#ifdef WWW_WINHTTP
#endif
}
// Parse the embedded JPEG thumbnail.'''
    assert slice_submit(text)['split_line']==7
    for bad in (text.replace('DatabaseExtraAdd(','Other('),text.replace('#ifdef WWW_WINHTTP','#ifdef OTHER'),text.replace('return;','continue;')):
        try:slice_submit(bad)
        except AssertionError:pass
        else:raise AssertionError('Malformed submit boundary accepted')
    print('Offline submit boundary fixtures PASS',flush=True)

def review(a):
    verify_source(a.source)
    result={'status':'FAIL','architecture':a.arch,'errors':{},'deletion_authorized':False}
    try:
        report=json.loads(read(a.census))
        assert report['status']=='PASS' and report['architecture']==a.arch and not report['deletion_authorized']
        assert report['map_sha256']==digest(a.map) and report['trace_sha256']==digest(a.trace)
        seg,rows=parse_map(read(a.map));trace=parse_trace(read(a.trace))
        src=json.loads(json.dumps(source_evidence(a.source)))
        assert rows==report['map_rows'] and trace==report['trace_evidence'] and src==report['source']
        assert {str(k):v for k,v in seg.items()}==report['code_segments']
        assert correlate(src,rows,read(a.trace))==report['candidates']
        assert len(rows)>10000 and not trace['incomplete_icf_groups']
        result['source']=source_inventory(a.source)
        result['resources']=print_resources(a.exe)
        result['pe']=inspect(a.exe)
        assert result['pe']==report['pe']
        result['pe_network_lines']=[l.strip() for l in read(a.pe).splitlines() if re.search(r'wininet|winhttp|InternetOpen|HttpSendRequest',l,re.I)]
        result['groups']={}
        for k,rx in RX.items():
            matches=[r for r in rows if rx.search(r['symbol']) or rx.search(r['module'])]
            refs=[r for r in trace['ref_rows'] if rx.search(r['text'])]
            folds=[g for g in trace['icf_groups'] if any(rx.search(r['text']) for r in g['selected']+g['replaced'])]
            result['groups'][k]={'map_rows':matches,'code_rows':sum(r['code'] for r in matches),
                                 'unique_code_addresses':len({(r['segment'],r['offset']) for r in matches if r['code']}),
                                 'ref_rows':refs,'icf_groups':folds}
        assert result['groups']['local_submit']['code_rows']>0 and result['groups']['print']['code_rows']>0
        result['status']='PASS'
    except Exception:result['errors']['review']=traceback.format_exc()
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Offline review '+json.dumps({'status':result['status'],'architecture':a.arch,'errors':result['errors'],
         'groups':{k:{'code_rows':v['code_rows'],'unique_code_addresses':v['unique_code_addresses'],'ref_rows':len(v['ref_rows']),'icf_groups':len(v['icf_groups'])} for k,v in result.get('groups',{}).items()},
         'source_counts':{k:len(v) for k,v in result.get('source',{}).get('records',{}).items()},
         'url_uses_outside_jfif_and_implementation':result.get('source',{}).get('url_uses_outside_jfif_and_implementation'),
         'resources':result.get('resources'),'pe_network_lines':result.get('pe_network_lines'),'deletion_authorized':False}),flush=True)
    assert result['status']=='PASS'

def cross(root,report):
    a,b=(json.loads(read(root/arch/'offline-review.json')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    assert a['status']==b['status']=='PASS' and not a['deletion_authorized'] and not b['deletion_authorized']
    assert a['source']==b['source'] and a['resources']==b['resources']
    result={'status':'PASS','source_identity':True,'command_resources_identity':True,'deletion_authorized':False,
            'code_rows':{k:{'x64':a['groups'][k]['code_rows'],'ARM64':b['groups'][k]['code_rows']} for k in RX},
            'decisions':a['source']['decisions']}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('Offline review cross '+json.dumps(result),flush=True)

if __name__=='__main__':
    if sys.argv[1:]==['--preflight']:preflight()
    elif len(sys.argv)==3 and sys.argv[1]=='--verify-source':verify_source(Path(sys.argv[2]))
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:
        p=argparse.ArgumentParser()
        for k in ('source','map','trace','pe','exe','census','report'):p.add_argument('--'+k,type=Path,required=True)
        p.add_argument('--arch',choices=('x64','ARM64'),required=True)
        review(p.parse_args())
