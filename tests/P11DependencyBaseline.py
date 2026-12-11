"""Read-only P1.1 source and PE baseline inventory; no dead-code verdict by grep."""
import argparse, collections, hashlib, json, re, subprocess, xml.etree.ElementTree as ET
from pathlib import Path
from BinarySizeAudit import inspect

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

FROZEN='941dc68b7c2b74b283e867c8e57e04f6bca5258a'
PRODUCTION_PATHS=('source','res','JPEGsnoop.sln','JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters',
                  'third_party/libwebp/include','third_party/libwebp/COPYING',
                  'third_party/libwebp/PATENTS','LICENSE.txt','README-FILES.txt')

def verify_source(source):
    root=Path(__file__).resolve().parents[1]
    revision=subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip()
    assert revision==FROZEN,revision
    def tree(folder):
        rows=subprocess.check_output(['git','-C',str(folder),'ls-tree','-r','-z','HEAD','--',*PRODUCTION_PATHS])
        return sorted(row for row in rows.split(b'\0') if row)
    baseline,working=tree(source),tree(root)
    assert baseline and baseline==working,('production blob mismatch',set(baseline)-set(working),set(working)-set(baseline))
    for folder in (source,root):
        status=subprocess.check_output(['git','-C',str(folder),'status','--porcelain','--untracked-files=no','--',*PRODUCTION_PATHS])
        assert not status,('modified production files',folder,status)
    print(f'PASS: {len(baseline)} exact production blobs/modes/paths in independent shallow checkouts')
    return len(baseline)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--verify-source-only',action='store_true')
    p.add_argument('--source',type=Path,required=True)
    for k in ('stable','rebuilt','census','report'):p.add_argument('--'+k,type=Path)
    p.add_argument('--arch',choices=['x64','ARM64'])
    a=p.parse_args()
    verified=verify_source(a.source)
    if a.verify_source_only:return
    if not all(getattr(a,k) is not None for k in ('stable','rebuilt','census','report','arch')):
        p.error('full inventory requires --stable --rebuilt --census --report --arch')
    expected={'x64':(0x8664,4941312,'819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f'),'ARM64':(0xaa64,5464576,'11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd')}
    machine,size,sha=expected[a.arch]
    old,new=inspect(a.stable),inspect(a.rebuilt)
    assert (old['machine'],old['bytes'],old['sha256'])==(machine,size,sha)
    assert new['machine']==machine
    assert new['bytes']==size,('unexpected baseline rebuild size',old,new)
    linked=json.loads(a.census.read_text())
    assert linked['status']=='PASS' and linked['pe']==new
    ns={'m':'http://schemas.microsoft.com/developer/msbuild/2003'}
    project=ET.parse(a.source/'JPEGsnoop.vcxproj')
    compiled=[n.get('Include') for n in project.findall('.//m:ClCompile[@Include]',ns)]
    declarations={k:[n.text for n in project.findall('.//m:'+k,ns)] for k in ('UseOfMfc','RuntimeLibrary','AdditionalDependencies','LanguageStandard','Optimization','FunctionLevelLinking','EnableCOMDATFolding','OptimizeReferences','AdditionalLibraryDirectories')}
    files=sorted(p for p in (a.source/'source').rglob('*') if p.is_file())
    dependencies=[]
    indicators=collections.defaultdict(list)
    pattern=re.compile(r'\b(?:LoadLibrary(?:Ex)?[AW]?|GetProcAddress|dlopen|dlsym|CoCreateInstance|AfxOleInit|InternetOpen[AW]?|InternetConnect[AW]?|SHBrowseForFolder[AW]?|RegOpenKeyEx[AW]?|RegQueryValueEx[AW]?|RegSetValueEx[AW]?|MD5Init|MD5Update|MD5Final|WebPGetFeatures|WebPDecodeRGBAInto|WebPAnimDecoder\w*|heif_\w+|IWIC\w+)\b')
    for file in files:
        rel=file.relative_to(a.source).as_posix()
        text=file.read_bytes().decode('utf-8-sig',errors='replace')
        for i,line in enumerate(text.splitlines(),1):
            if re.match(r'\s*#\s*(?:include|pragma\s+comment)\b',line):
                dependencies.append({'file':rel,'line':i,'text':line.strip()})
            for symbol in set(pattern.findall(line)):
                indicators[symbol].append({'file':rel,'line':i})
            if re.match(r'\s*#\s*if\s+0(?:\s|$)',line):
                indicators['literal_if_zero'].append({'file':rel,'line':i})
    rc=a.source/'source/JPEGsnoop.rc'
    rh=a.source/'source/resource.h'
    resource_text=rc.read_bytes().decode('utf-8-sig',errors='replace')
    # Preserve raw resource hashes plus declaration lines for the later UI
    # semantic/geometry comparison; this is not a complete RC parser.
    resources=[{'line':i,'text':line.strip()} for i,line in enumerate(resource_text.splitlines(),1)
               if re.match(r'\s*\w+\s+(?:DIALOG(?:EX)?|MENU(?:EX)?|ACCELERATORS|TOOLBAR|ICON|BITMAP)\b',line)]
    assert resources and compiled and indicators['WebPGetFeatures'] and indicators['IWICImagingFactory']
    tracked=subprocess.check_output(['git','-C',str(a.source),'ls-files','-z']).decode().split('\0')
    tracked=[n for n in tracked if n]
    assert len(tracked)==143
    report={'status':'PASS','scope':'inventory only; no proof of reachability or dead code','arch':a.arch,
            'source_commit':subprocess.check_output(['git','-C',str(a.source),'rev-parse','HEAD'],text=True).strip(),
            'stable':old,'rebuilt':new,'source_files':len(files),'tracked_files':len(tracked),'verified_production_blobs':verified,
            'compiled_translation_units':compiled,'project_settings':declarations,
            'include_and_pragma_lines':dependencies,'dependency_indicators':dict(indicators),
            'source_file_sha256':{n:digest(a.source/n) for n in tracked},
            'ui_resources':resources,'resource_header_sha256':digest(rh),'resource_script_sha256':digest(rc),
            'link_census_method':linked['method'],'library_estimates':linked['library_estimates'],
            'estimated_code_ranges':linked['estimated_code_ranges']}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('status','arch','source_commit','stable','rebuilt','estimated_code_ranges','library_estimates')},indent=2))

if __name__=='__main__':main()
