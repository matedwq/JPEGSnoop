"""P1.3a: read-only source/project/resource and actual linked-symbol evidence.

Not a reachability proof: public maps omit inline/private symbols, ICF
can share addresses, macros and dynamic dispatch can hide callers.
No deletion is authorized by this report.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from BinarySizeAudit import inspect
from StaticLinkCensus import family

GROUPS={
    'update':r'CUpdateAvailDlg|UpdateAvailDlg|CheckForUpdates|CheckUpdate|ID_\w*UPDATE|IDD_\w*UPDATE',
    'http_submit':r'CDbSubmitDlg|DbSubmitDlg|SendSubmit|bDbSubmitNet|Internet(?:Open|Connect|ReadFile|CloseHandle)\w*|Http(?:OpenRequest|SendRequest|QueryInfo)\w*|ID_\w*SUBMIT|IDD_\w*SUBMIT',
    'print':r'On(?:FilePrint|Print|BeginPrinting|EndPrinting|PreparePrinting|PrintPreview)\w*|ID_FILE_PRINT\w*',
    'url':r'CUrlString|UrlString',
    'hyperlink':r'CHyperlinkStatic|HyperlinkStatic|ShellExecute\w*',
    'folder':r'CFolderDlg|FolderDlg|SHBrowseForFolder\w*',
    'registry':r'CReg(?:istry|Key)\w*|Registry\.(?:cpp|h)|Reg(?:OpenKey|CreateKey|QueryValue|SetValue|DeleteKey)\w*',
    'dynamic':r'LoadLibrary\w*|GetProcAddress|CoCreateInstance|AfxBeginThread|PostMessage\w*|SendMessage\w*',
}
PATTERNS={k:re.compile(v,re.I) for k,v in GROUPS.items()}
MAP_ROW=re.compile(r'^\s*([0-9A-Fa-f]{4}):([0-9A-Fa-f]{8})\s+(\S+)\s+([0-9A-Fa-f]{8,16})(?:\s+([fi](?:[ \t]+[fi])*))?\s+(\S+)\s*$')
SEGMENT=re.compile(r'^\s*([0-9A-Fa-f]{4}):([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]+)H\s+(\S+)\s+CODE\s*$')
ROOT=re.compile(r'\b(?:BEGIN_MESSAGE_MAP|END_MESSAGE_MAP|ON_[A-Z0-9_]+|IMPLEMENT_DYNCREATE|IMPLEMENT_DYNAMIC|DECLARE_DYNCREATE|BEGIN_DISPATCH_MAP|BEGIN_INTERFACE_MAP|BEGIN_EVENT_MAP|AFX_MSG_MAP|AFX_MSGMAP|GetProcAddress|LoadLibrary\w*|CoCreateInstance|AfxBeginThread)\b')


def read(p):
    b=p.read_bytes()
    if b.startswith((b'\xff\xfe',b'\xfe\xff')):return b.decode('utf-16',errors='replace')
    return b.decode('utf-8-sig',errors='replace')


def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def parse_map(text):
    segments={};symbols=[];ranges=collections.defaultdict(list)
    for line in text.splitlines():
        s=SEGMENT.match(line)
        if s:
            seg,off,size=(int(s[i],16) for i in (1,2,3))
            segments[seg]=max(segments.get(seg,0),off+size)
            ranges[seg].append((off,off+size))
        m=MAP_ROW.match(line)
        if m:
            symbols.append({'segment':int(m[1],16),'offset':int(m[2],16),
                            'symbol':m[3],'address':m[4],'flags':(m[5] or '').strip(),
                            'module':m[6],'family':family(m[6])})
    for row in symbols:row['code']=any(lo<=row['offset']<hi for lo,hi in ranges[row['segment']])
    return segments,symbols


def project_items(path):
    root=ET.parse(path).getroot()
    ns={'m':'http://schemas.microsoft.com/developer/msbuild/2003'}
    return [{'kind':node.tag.split('}')[-1],'path':node.get('Include'),
             'condition':node.get('Condition'),'metadata':[(c.tag.split('}')[-1],c.text,c.get('Condition')) for c in node]}
            for group in root.findall('m:ItemGroup',ns) for node in group if node.get('Include') and node.tag.split('}')[-1]!='ProjectConfiguration']


def source_evidence(root):
    items=project_items(root/'JPEGsnoop.vcxproj')
    files=sorted(p for folder in ('source','res') for p in (root/folder).rglob('*')
                 if p.is_file() and p.suffix.lower() in ('.cpp','.c','.h','.hpp','.inl','.rc','.rc2'))
    candidates={k:[] for k in GROUPS}
    roots=[];conditional=[];manifest={}
    for path in files:
        name=path.relative_to(root).as_posix();manifest[name]=digest(path)
        for i,line in enumerate(read(path).splitlines(),1):
            row={'path':name,'line':i,'text':line.strip()}
            for k,p in PATTERNS.items():
                if p.search(line):candidates[k].append(row)
            if ROOT.search(line):roots.append(row)
            if re.match(r'\s*#\s*(?:if|ifdef|ifndef|elif|else|endif)\b',line):conditional.append(row)
    return {'source_manifest':manifest,'project_items':items,'roots':roots,
            'conditional_directives':conditional,'candidate_source_mentions':candidates}


def correlate(source,symbols,trace):
    out={}
    lines=trace.splitlines()
    for k,p in PATTERNS.items():
        mentions=source['candidate_source_mentions'][k]
        linked=[r for r in symbols if p.search(r['symbol']) or p.search(r['module'])]
        trace_hits=[{'line':i,'text':line.strip()} for i,line in enumerate(lines,1) if p.search(line)]
        items=[r for r in source['project_items'] if p.search(r['path'])]
        code=sum(r['code'] for r in linked)
        out[k]={'source_mentions':mentions,'project_items':items,'map_rows':linked,
                'code_rows':code,'link_trace_mentions':trace_hits,
                'classification':'LINKED_EVIDENCE_RETAIN' if code else 'NEEDS_MANUAL_REACHABILITY_PROOF',
                'deletion_authorized':False}
    return out


def parse_trace(trace):
    """MSVC 14.44/14.52 emit Selected/Replaced blocks, not 'Folded'.
    Remove only the MSBuild diagnostic task suffix, keep original evidence.
    """
    refs=[];groups=[];savings=[];searches=[]
    group=None;phase=None
    for index,original in enumerate(trace.splitlines(),1):
        line=re.sub(r'(?:^|\s+)\(TaskId:\d+\)\s*,'',original.strip())
        row={'line':index,'text':line}
        if re.match(r'^Searching (?:libraries|.+\.lib:)$',line,re.I):
            searches.append(row)
        if re.match(r'^Discarded .+ from .+$',line):
            refs.append(row)
        if line=='Selected symbol:':
            if group is not None:groups.append(group)
            group={'selected_header':index,'selected':[],'replaced':[]}
            phase='selected'
        elif line=='Replaced symbol(s):' and group is not None:
            group['replaced_header']=index
            phase='replaced'
        elif group is not None and phase and re.search(r' from \S.*$',line):
            group[phase].append(row)
        elif line.startswith('ICF total savings:'):
            if group is not None:groups.append(group)
            group=None;phase=None
            m=re.fullmatch(r'ICF total savings:\s*([\d,]+)\s+bytes',line)
            if m:savings.append(int(m[1].replace(',','')))
        elif line and group is not None:
            # End a group on the first unrelated nonblank line, retaining
            # incomplete groups explicitly rather than accepting them.
            groups.append(group);group=None;phase=None
    if group is not None:groups.append(group)
    complete=[g for g in groups if len(g['selected'])==1 and g['replaced'] and 'replaced_header' in g]
    incomplete=[g for g in groups if not (len(g['selected'])==1 and g['replaced'] and 'replaced_header' in g)]
    return {'library_searches':searches,'ref_rows':refs,'icf_groups':complete,
            'incomplete_icf_groups':incomplete,'icf_savings_bytes':savings}


def preflight():
    sample=''' 0001:00000000 00000100H .text CODE
 0001:00000020 ?Encode@CUrlString@@QEAA 0000000140001020 f UrlString.obj
 0001:00000020 ?Alias@@YAXXZ 0000000140001020 f i Other.obj
 0002:00000010 ?Data@@3HA 0000000140002010 Other.obj
 0001:00000200 00000010H .text$late CODE
 0001:00000100 ?Gap@@3HA 0000000140001100 Other.obj
 0001:00000200 ?Late@@YAXXZ 0000000140001200 i Other.obj
 0001:00000210 ?End@@3HA 0000000140001210 Other.obj
'''
    seg,rows=parse_map(sample)
    assert seg=={1:528} and len(rows)==6 and sum(r['code'] for r in rows)==3,(seg,rows)
    assert [r['flags'] for r in rows]==['f','f i','','','i','']
    assert rows[0]['offset']==rows[1]['offset'] and rows[0]['segment']==rows[1]['segment']
    assert [r['code'] for r in rows]==[True,True,False,False,True,False]
    # No whitespace padding is required for data rows, and both CRLF
    # and native MSVC padded columns must parse identically.
    assert parse_map(sample.replace('\n','\r\n'))==(seg,rows)
    padded=sample.replace('2010 Other.obj','2010       Other.obj')
    assert parse_map(padded)==(seg,rows)
    source={'candidate_source_mentions':{k:[] for k in GROUPS},'project_items':[]}
    result=correlate(source,rows,'Discarded ?UpdateAvailDlg@@YAXXZ')
    assert result['url']['classification']=='LINKED_EVIDENCE_RETAIN'
    assert result['update']['classification']=='NEEDS_MANUAL_REACHABILITY_PROOF'
    assert result['update']['link_trace_mentions']
    assert all(not r['deletion_authorized'] for r in result.values())
    trace=r'''Searching libraries (TaskId:42)
Searching C:\lib\foo.lib: (TaskId:42)
Discarded "unused" (?Unused@@YAXXZ) from foo.obj (TaskId:42)
Selected symbol: (TaskId:42)
    "kept" (?Kept@@YAXXZ) from foo.obj (TaskId:42)
Replaced symbol(s): (TaskId:42)
    "alias" (?Alias@@YAXXZ) from bar.obj (TaskId:42)

Selected symbol:
    "other" (?Other@@YAXXZ) from baz.obj
Replaced symbol(s):
    "copy" (?Copy@@YAXXZ) from qux.obj
ICF total savings: 1,024 bytes
'''
    parsed=parse_trace(trace)
    assert len(parsed['library_searches'])==2 and len(parsed['ref_rows'])==1
    assert len(parsed['icf_groups'])==2 and not parsed['incomplete_icf_groups']
    assert parsed['icf_savings_bytes']==[1024]
    assert parsed['icf_groups'][0]['selected'][0]['text'].endswith('from foo.obj')
    bad=parse_trace('link.exe /VERBOSE:LIB /VERBOSE:REF /VERBOSE:ICF\nSelected symbol:\n')
    assert not bad['ref_rows'] and not bad['icf_groups'] and not bad['icf_savings_bytes']
    assert len(bad['incomplete_icf_groups'])==1
    print('P1.3a2 map and actual MSVC selected/replaced/REF trace fixtures PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','map','exe','trace','report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    source=source_evidence(a.source)
    seg,symbols=parse_map(read(a.map))
    code=[r for r in symbols if r['code']]
    assert len(code)>100 and source['roots'] and source['project_items'] and source['source_manifest']
    trace=read(a.trace)
    # Keep full trace as artifact; require actual linker library-search and
    # discard/fold output, not simply switches in an echoed command.
    evidence=parse_trace(trace)
    ref_lines=evidence['ref_rows']
    groups=evidence['icf_groups']
    errors=[]
    if not evidence['library_searches']:errors.append('missing library search rows')
    if not ref_lines:errors.append('missing Discarded rows')
    if not groups:errors.append('missing complete Selected/Replaced groups')
    if evidence['incomplete_icf_groups']:errors.append('incomplete Selected/Replaced groups')
    if not evidence['icf_savings_bytes'] or sum(evidence['icf_savings_bytes'])<=0:errors.append('missing positive ICF savings summary')
    pe=inspect(a.exe)
    assert pe['machine']=={'x64':0x8664,'ARM64':0xaa64}[a.arch]
    assert pe['sections']['.text']['virtual']>0
    aliases=collections.defaultdict(list)
    for r in code:aliases[(r['segment'],r['offset'])].append(r)
    result={'status':'REVIEW' if errors else 'PASS','errors':errors,'architecture':a.arch,'scope':'inventory only; no proof of dead code',
            'pe':pe,'map_sha256':digest(a.map),'trace_sha256':digest(a.trace),'source':source,
            'map_rows':symbols,'code_segments':seg,'unique_code_addresses':len(aliases),
            'alias_groups':[v for v in aliases.values() if len(v)>1],
            'linked_families':dict(collections.Counter(r['family'] for r in code)),
            'trace_evidence':evidence,
            'candidates':correlate(source,symbols,trace),'deletion_authorized':False}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Reachability census '+json.dumps({'arch':a.arch,'status':result['status'],'errors':errors,'source_files':len(source['source_manifest']),
        'project_items':len(source['project_items']),'dispatch_roots':len(source['roots']),
        'map_rows':len(symbols),'code_addresses':len(aliases),'alias_groups':len(result['alias_groups']),
        'ref_lines':len(ref_lines),'icf_groups':len(groups),
        'icf_incomplete_groups':len(evidence['incomplete_icf_groups']),
        'icf_savings_bytes':evidence['icf_savings_bytes'],
        'candidates':{k:{'source':len(v['source_mentions']),'map_code':v['code_rows'],
        'trace':len(v['link_trace_mentions']),'classification':v['classification']} for k,v in result['candidates'].items()}},ensure_ascii=True),flush=True)


    assert not errors,errors


def cross(root,report):
    a,b=(json.loads((root/arch/'reachability.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    assert a['status']==b['status']=='PASS'
    assert a['source']==b['source'],'Source/project/resource evidence differs'
    assert not a['deletion_authorized'] and not b['deletion_authorized']
    candidates={}
    for k in GROUPS:
        x,y=a['candidates'][k],b['candidates'][k]
        candidates[k]={'AMD64_code_rows':x['code_rows'],'ARM64_code_rows':y['code_rows'],
                       'classification':'RETAIN_PENDING_REVIEW','deletion_authorized':False}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps({'status':'PASS','source_identity':True,'candidates':candidates,
                                  'deletion_authorized':False},indent=2),encoding='utf-8')
    print('Reachability cross architecture '+json.dumps(candidates),flush=True)


if __name__=='__main__':
    import sys
    if len(sys.argv)==2 and sys.argv[1]=='--preflight':preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
,'',original.strip())
        row={'line':index,'text':line}
        if re.match(r'^Searching (?:libraries|.+\.lib:)$',line,re.I):
            searches.append(row)
        if re.match(r'^Discarded .+ from .+$',line):
            refs.append(row)
        if line=='Selected symbol:':
            if group is not None:groups.append(group)
            group={'selected_header':index,'selected':[],'replaced':[]}
            phase='selected'
        elif line=='Replaced symbol(s):' and group is not None:
            group['replaced_header']=index
            phase='replaced'
        elif group is not None and phase and re.search(r' from \S.*$',line):
            group[phase].append(row)
        elif line.startswith('ICF total savings:'):
            if group is not None:groups.append(group)
            group=None;phase=None
            m=re.fullmatch(r'ICF total savings:\s*([\d,]+)\s+bytes',line)
            if m:savings.append(int(m[1].replace(',','')))
        elif line and group is not None:
            # End a group on the first unrelated nonblank line, retaining
            # incomplete groups explicitly rather than accepting them.
            groups.append(group);group=None;phase=None
    if group is not None:groups.append(group)
    complete=[g for g in groups if len(g['selected'])==1 and g['replaced'] and 'replaced_header' in g]
    incomplete=[g for g in groups if not (len(g['selected'])==1 and g['replaced'] and 'replaced_header' in g)]
    return {'library_searches':searches,'ref_rows':refs,'icf_groups':complete,
            'incomplete_icf_groups':incomplete,'icf_savings_bytes':savings}


def preflight():
    sample=''' 0001:00000000 00000100H .text CODE
 0001:00000020 ?Encode@CUrlString@@QEAA 0000000140001020 f UrlString.obj
 0001:00000020 ?Alias@@YAXXZ 0000000140001020 f i Other.obj
 0002:00000010 ?Data@@3HA 0000000140002010 Other.obj
 0001:00000200 00000010H .text$late CODE
 0001:00000100 ?Gap@@3HA 0000000140001100 Other.obj
 0001:00000200 ?Late@@YAXXZ 0000000140001200 i Other.obj
 0001:00000210 ?End@@3HA 0000000140001210 Other.obj
'''
    seg,rows=parse_map(sample)
    assert seg=={1:528} and len(rows)==6 and sum(r['code'] for r in rows)==3,(seg,rows)
    assert [r['flags'] for r in rows]==['f','f i','','','i','']
    assert rows[0]['offset']==rows[1]['offset'] and rows[0]['segment']==rows[1]['segment']
    assert [r['code'] for r in rows]==[True,True,False,False,True,False]
    # No whitespace padding is required for data rows, and both CRLF
    # and native MSVC padded columns must parse identically.
    assert parse_map(sample.replace('\n','\r\n'))==(seg,rows)
    padded=sample.replace('2010 Other.obj','2010       Other.obj')
    assert parse_map(padded)==(seg,rows)
    source={'candidate_source_mentions':{k:[] for k in GROUPS},'project_items':[]}
    result=correlate(source,rows,'Discarded ?UpdateAvailDlg@@YAXXZ')
    assert result['url']['classification']=='LINKED_EVIDENCE_RETAIN'
    assert result['update']['classification']=='NEEDS_MANUAL_REACHABILITY_PROOF'
    assert result['update']['link_trace_mentions']
    assert all(not r['deletion_authorized'] for r in result.values())
    trace=r'''Searching libraries (TaskId:42)
Searching C:\lib\foo.lib: (TaskId:42)
Discarded "unused" (?Unused@@YAXXZ) from foo.obj (TaskId:42)
Selected symbol: (TaskId:42)
    "kept" (?Kept@@YAXXZ) from foo.obj (TaskId:42)
Replaced symbol(s): (TaskId:42)
    "alias" (?Alias@@YAXXZ) from bar.obj (TaskId:42)

Selected symbol:
    "other" (?Other@@YAXXZ) from baz.obj
Replaced symbol(s):
    "copy" (?Copy@@YAXXZ) from qux.obj
ICF total savings: 1,024 bytes
'''
    parsed=parse_trace(trace)
    assert len(parsed['library_searches'])==2 and len(parsed['ref_rows'])==1
    assert len(parsed['icf_groups'])==2 and not parsed['incomplete_icf_groups']
    assert parsed['icf_savings_bytes']==[1024]
    assert parsed['icf_groups'][0]['selected'][0]['text'].endswith('from foo.obj')
    bad=parse_trace('link.exe /VERBOSE:LIB /VERBOSE:REF /VERBOSE:ICF\nSelected symbol:\n')
    assert not bad['ref_rows'] and not bad['icf_groups'] and not bad['icf_savings_bytes']
    assert len(bad['incomplete_icf_groups'])==1
    print('P1.3a2 map and actual MSVC selected/replaced/REF trace fixtures PASS')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('source','map','exe','trace','report'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--arch',choices=('x64','ARM64'),required=True)
    a=p.parse_args()
    source=source_evidence(a.source)
    seg,symbols=parse_map(read(a.map))
    code=[r for r in symbols if r['code']]
    assert len(code)>100 and source['roots'] and source['project_items'] and source['source_manifest']
    trace=read(a.trace)
    # Keep full trace as artifact; require actual linker library-search and
    # discard/fold output, not simply switches in an echoed command.
    evidence=parse_trace(trace)
    ref_lines=evidence['ref_rows']
    groups=evidence['icf_groups']
    errors=[]
    if not evidence['library_searches']:errors.append('missing library search rows')
    if not ref_lines:errors.append('missing Discarded rows')
    if not groups:errors.append('missing complete Selected/Replaced groups')
    if evidence['incomplete_icf_groups']:errors.append('incomplete Selected/Replaced groups')
    if not evidence['icf_savings_bytes'] or sum(evidence['icf_savings_bytes'])<=0:errors.append('missing positive ICF savings summary')
    pe=inspect(a.exe)
    assert pe['machine']=={'x64':0x8664,'ARM64':0xaa64}[a.arch]
    assert pe['sections']['.text']['virtual']>0
    aliases=collections.defaultdict(list)
    for r in code:aliases[(r['segment'],r['offset'])].append(r)
    result={'status':'REVIEW' if errors else 'PASS','errors':errors,'architecture':a.arch,'scope':'inventory only; no proof of dead code',
            'pe':pe,'map_sha256':digest(a.map),'trace_sha256':digest(a.trace),'source':source,
            'map_rows':symbols,'code_segments':seg,'unique_code_addresses':len(aliases),
            'alias_groups':[v for v in aliases.values() if len(v)>1],
            'linked_families':dict(collections.Counter(r['family'] for r in code)),
            'trace_evidence':evidence,
            'candidates':correlate(source,symbols,trace),'deletion_authorized':False}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2,ensure_ascii=True),encoding='utf-8')
    print('Reachability census '+json.dumps({'arch':a.arch,'status':result['status'],'errors':errors,'source_files':len(source['source_manifest']),
        'project_items':len(source['project_items']),'dispatch_roots':len(source['roots']),
        'map_rows':len(symbols),'code_addresses':len(aliases),'alias_groups':len(result['alias_groups']),
        'ref_lines':len(ref_lines),'icf_groups':len(groups),
        'icf_incomplete_groups':len(evidence['incomplete_icf_groups']),
        'icf_savings_bytes':evidence['icf_savings_bytes'],
        'candidates':{k:{'source':len(v['source_mentions']),'map_code':v['code_rows'],
        'trace':len(v['link_trace_mentions']),'classification':v['classification']} for k,v in result['candidates'].items()}},ensure_ascii=True),flush=True)


    assert not errors,errors


def cross(root,report):
    a,b=(json.loads((root/arch/'reachability.json').read_text(encoding='utf-8-sig')) for arch in ('x64','ARM64'))
    assert (a['architecture'],b['architecture'])==('x64','ARM64')
    assert a['status']==b['status']=='PASS'
    assert a['source']==b['source'],'Source/project/resource evidence differs'
    assert not a['deletion_authorized'] and not b['deletion_authorized']
    candidates={}
    for k in GROUPS:
        x,y=a['candidates'][k],b['candidates'][k]
        candidates[k]={'AMD64_code_rows':x['code_rows'],'ARM64_code_rows':y['code_rows'],
                       'classification':'RETAIN_PENDING_REVIEW','deletion_authorized':False}
    report.parent.mkdir(parents=True,exist_ok=True)
    report.write_text(json.dumps({'status':'PASS','source_identity':True,'candidates':candidates,
                                  'deletion_authorized':False},indent=2),encoding='utf-8')
    print('Reachability cross architecture '+json.dumps(candidates),flush=True)


if __name__=='__main__':
    import sys
    if len(sys.argv)==2 and sys.argv[1]=='--preflight':preflight()
    elif len(sys.argv)==4 and sys.argv[1]=='--cross-arch':cross(Path(sys.argv[2]),Path(sys.argv[3]))
    else:main()
