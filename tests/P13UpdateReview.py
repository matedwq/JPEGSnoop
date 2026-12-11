"""P1.3b1: pinned evidence replay and focused legacy update audit; no deletion."""
import argparse
import json
import re
from pathlib import Path
from P13ReachabilityCensus import read, digest, parse_map, parse_trace, source_evidence, correlate

TARGET = re.compile(r'CheckUpdates(?:Www)?|OnOptionsCheckforupdates|UpdateAvailDlg|ID_OPTIONS_CHECKFORUPDATES|IDD_UPDATEAVAILDLG|IA_UPDATES_(?:CHK|DL)_PAGE|CModelessDlg|IDD_MODELESSDLG|bUpdateAuto|nUpdateAutoDays|strUpdateLastChk|IDC_UPDATE_(?:AUTO(?:_STILL)?|CHK(?:_DAYS)?)', re.I)
EXCLUSIVE = re.compile(r'CheckUpdates(?:Www)?|OnOptionsCheckforupdates|UpdateAvailDlg', re.I)

def matches(text):
    return [{'line':i,'text':line.strip()} for i,line in enumerate(text.splitlines(),1) if TARGET.search(line)]

def verify_lane(root, arch, source):
    p = root / arch
    report = json.loads(read(p/'reachability.json'))
    assert report['architecture']==arch and report['status']=='PASS'
    assert not report['deletion_authorized'] and not report['errors']
    assert digest(p/'product.map')==report['map_sha256']
    assert digest(p/'link-trace.txt')==report['trace_sha256']
    assert report['source']==source
    seg, rows = parse_map(read(p/'product.map'))
    assert rows==report['map_rows']
    assert {str(k):v for k,v in seg.items()}==report['code_segments']
    trace=read(p/'link-trace.txt')
    ev=parse_trace(trace)
    assert ev==report['trace_evidence']
    assert ev['ref_rows'] and ev['icf_groups'] and not ev['incomplete_icf_groups']
    assert ev['library_searches'] and sum(ev['icf_savings_bytes'])>0
    assert correlate(source,rows,trace)==report['candidates']
    expected={'x64':(59714,41003,2447,278819),'ARM64':(65772,41585,2938,360104)}[arch]
    assert (len(rows),len(ev['ref_rows']),len(ev['icf_groups']),sum(ev['icf_savings_bytes']))==expected
    assert report['pe']['machine']=={'x64':0x8664,'ARM64':0xaa64}[arch]
    assert not report['candidates']['update']['code_rows']
    linked=[r for r in rows if TARGET.search(r['symbol']) or TARGET.search(r['module'])]
    refs=[r for r in ev['ref_rows'] if TARGET.search(r['text'])]
    groups=[g for g in ev['icf_groups'] if any(TARGET.search(r['text']) for r in g['selected']+g['replaced'])]
    return {'report_sha256':digest(p/'reachability.json'),'map_sha256':report['map_sha256'],
            'trace_sha256':report['trace_sha256'],'linked_rows':linked,
            'exclusive_code_rows':[r for r in linked if r['code'] and EXCLUSIVE.search(r['symbol']+' '+r['module'])],
            'ref_rows':refs,'icf_groups':groups,'pe':report['pe']}

def audit_source(root):
    paths=sorted(p for folder in ('source','res') for p in (root/folder).rglob('*')
                 if p.is_file() and p.suffix.lower() in ('.cpp','.c','.h','.hpp','.inl','.rc','.rc2'))
    paths.extend(root/n for n in ('JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters'))
    inventory={}
    for p in paths:
        hits=matches(read(p))
        if hits:inventory[p.relative_to(root).as_posix()]=hits
    app=read(root/'source/JPEGsnoop.cpp')
    resource=read(root/'source/JPEGsnoop.rc')
    cfg=read(root/'source/SnoopConfig.cpp')
    assert re.search(r'void\s+CJPEGsnoopApp::CheckUpdates\([^)]*\)\s*\{\s*\(void\)bForceNow;\s*return;[^\n]*\n\s*#if 0\b',app)
    assert re.search(r'bool\s+CJPEGsnoopApp::CheckUpdatesWww\(\)\s*\{\s*return false;[^\n]*\n\s*#if 0\b',app)
    assert not re.search(r'^\s*ON_\w+\([^\n]*(?:ID_OPTIONS_CHECKFORUPDATES|OnOptionsCheckforupdates)',app,re.M)
    assert not re.search(r'^\s*MENUITEM[^\n]*ID_OPTIONS_CHECKFORUPDATES',resource,re.M)
    assert 'IDD_UPDATEAVAILDLG DIALOGEX' in resource
    assert 'IDD_MODELESSDLG DIALOGEX' in resource
    for key in ('UpdateAuto','UpdateAutoDays','UpdateLastChk'):
        assert 'General\\\\'+key in cfg
    return inventory

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--artifacts',type=Path,required=True)
    p.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    source=json.loads(json.dumps(source_evidence(a.source)))
    lanes={arch:verify_lane(a.artifacts,arch,source) for arch in ('x64','ARM64')}
    cross=json.loads(read(a.artifacts/'cross'/'reachability-comparison.json'))
    assert cross['status']=='PASS' and cross['source_identity'] and not cross['deletion_authorized']
    assert all(not x['deletion_authorized'] for x in cross['candidates'].values())
    assert cross['candidates']['update']['AMD64_code_rows']==cross['candidates']['update']['ARM64_code_rows']==0
    inv=audit_source(a.source)
    result={'status':'PASS','scope':'pinned evidence replay and source reference inventory only',
            'prior_run':48811976203,'source_reference_inventory':inv,'lanes':lanes,
            'cross_report_sha256':digest(a.artifacts/'cross'/'reachability-comparison.json'),
            'retain':['registry update migration and persisted values','shared URL and HTTP helpers','offline DB submission','generic dynamic dispatch'],
            'review':['legacy update stubs and excluded code','UpdateAvailDlg source/project entries','update dialog and string resources','ModelessDlg shared-use check'],
            'deletion_authorized':False}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,ensure_ascii=True,indent=2),encoding='utf-8')
    print('P1.3b1 '+json.dumps({'status':'PASS','source_files_with_mentions':len(inv),
           'architectures':{k:{'linked_rows':len(v['linked_rows']),'exclusive_code_rows':len(v['exclusive_code_rows']),
           'ref_rows':len(v['ref_rows']),'icf_groups':len(v['icf_groups'])} for k,v in lanes.items()},
           'deletion_authorized':False}),flush=True)

if __name__=='__main__':
    main()
