#!/usr/bin/env python3
"""N0.1: read-only census of published 1.8.6.9, not a new build or decoder qualification."""
import argparse, collections, hashlib, json, re, shutil, struct, subprocess, zipfile
from pathlib import Path, PurePosixPath
from P13ReachabilityCensus import parse_map

STABLE='096c322f3175d8be074957f931da4e60eca3453f'
QUALIFIED='aefaaf0913e7ae0c322ed316d038287ba2112039'
RUN='50254542254'
EXES={
    'AMD64':('x64','optimized','USE',0x8664,2323968,'816d3f9f352039e3361ce2d4e2d247b08f03bbad04dbb5036dc1dd5f3674837a'),
    'ARM64':('ARM64','reference','OFF',0xaa64,2534912,'60d078b38364e327c5a8f6c1db71a4136b110b1daa1ee6077c779583caf56bb4')}
OLD={'x64':(5781504,'f6469922247f9e7a05e7743e59417bbc68f2bb5319f90ef3cf5702639580ff50'),
     'ARM64':(6434816,'6d4d0eb6d7928d7c52fb05a2e95e704eb47cf2989eca93f24046c4f04eaef9b2')}
SOURCE={'bytes':1497613,'sha256':'ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19'}
MANIFEST={'bytes':168647,'sha256':'85333e29a77a68dba957aae4f44e0b40346a8d30b7cdc0c817464b981cbfdace'}
PATTERNS={
    'wic':r'\b(?:IWIC\w*|CLSID_WIC\w*|GUID_WIC\w*|WIC\w*|windowscodecs(?:\.lib)?)\b',
    'dynamic_loading':r'\b(?:LoadLibrary\w*|GetProcAddress|FreeLibrary|GetModuleHandle\w*|dlopen|dlsym|dlclose|CoCreateInstance|CoGetClassObject|CoCreateInstanceEx)\b',
    'external_heif':r'\b(?:libheif(?:\.dll|\.so(?:\.1)?)?|heif_(?:context|decode|image|init|deinit|error|reader|channel|colorspace)\w*)\b',
    'external_webp':r'\b(?:libwebp\w*|libsharpyuv|WEBP_BUNDLED_CODEC|WebP(?:Decode|Get|AnimDecoder|Demux|Init|Free|Config|Picture)\w*)\b',
    'native_validation':r'\b(?:ValidationFamily|FULL_DECODE|STRUCTURE_ONLY|CODEC_UNAVAILABLE|DECODE_FAILED|ImageValidation|VerifyImage|VerifyPng|VerifyJpeg|VerifyFile|DecodePrimary)\w*\b',
    'link_build':r'\b(?:target_link_libraries|find_package|FetchContent|ExternalProject|Invoke-WebRequest|Restore_WebP|#pragma\s+comment\s*\(\s*lib)\b',
    'windows_integration':r'\b(?:SHGetFileInfo\w*|SHBrowseForFolder\w*|ShellExecute\w*|GetOpenFileName\w*|GetSaveFileName\w*|CoInitializeEx|CoUninitialize|CreateDIBSection|StretchDIBits|BitBlt)\b'}
PATTERNS={k:re.compile(v,re.I) for k,v in PATTERNS.items()}
SUFFIXES={'.cpp','.c','.h','.hpp','.inl','.rc','.ps1','.vcxproj','.manifest','.cmake'}
def info(raw):return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def ident(p):return info(p.read_bytes())
def load(p):return json.loads(p.read_bytes())
def git(*args):return subprocess.check_output(['git',*args])
def save(p,v):p.write_text(json.dumps(v,sort_keys=True,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
def require_identity(p,expected):assert ident(p)==expected,(str(p),ident(p),expected)

def pe_imports(raw,machine):
    """Read only PE32+ import and delay-import descriptors; no executable is run."""
    def u(fmt,at):
        assert 0<=at<=len(raw)-struct.calcsize(fmt)
        return struct.unpack_from(fmt,raw,at)
    assert raw[:2]==b'MZ'; pe,=u('<I',60)
    assert raw[pe:pe+4]==b'PE\0\0'
    m,n=u('<HH',pe+4); assert m==machine and 0<n<=96
    optsize,=u('<H',pe+20); opt=pe+24
    assert u('<H',opt)[0]==0x20b and optsize>=112
    imagebase,=u('<Q',opt+24); header_size,=u('<I',opt+60)
    count,=u('<I',opt+108); assert count<=16 and 112+8*count<=optsize
    sections=[]
    for i in range(n):
        pos=opt+optsize+40*i
        vs,va,sz,off=u('<IIII',pos+8)
        assert off+sz<=len(raw)
        sections.append((va,sz,off))
    def at(rva,length=1):
        if rva<header_size and rva+length<=min(header_size,len(raw)):return rva
        hits=[off+rva-va for va,sz,off in sections if va<=rva and rva+length<=va+sz]
        assert len(hits)==1,('invalid RVA',rva,length)
        return hits[0]
    def string(rva):
        pos=at(rva); end=raw.find(b'\0',pos,min(pos+512,len(raw)))
        assert pos<end and at(rva,end-pos+1)==pos
        return raw[pos:end].decode('ascii')
    def directory(i):
        return u('<II',opt+112+8*i) if i<count else (0,0)
    def descriptors(i,words,name_index):
        rva,size=directory(i)
        if not rva or not size:
            assert rva==size==0
            return []
        stride=words*4
        assert size>=stride and size<=1024*1024
        rows=[]
        for delta in range(0,size-stride+1,stride):
            d=u('<'+'I'*words,at(rva+delta,stride))
            if not any(d):return rows
            nrva=d[name_index]
            if i==13 and not d[0]&1:
                assert nrva>=imagebase
                nrva-=imagebase
            name=string(nrva)
            assert name.lower().endswith('.dll')
            rows.append(name)
        raise AssertionError(('missing terminator',i))
    return {'machine':hex(m),'normal_import_dlls':sorted(set(descriptors(1,5,3)),key=str.lower),
            'delay_import_dlls':sorted(set(descriptors(13,8,1)),key=str.lower),
            'scope':'Literal PE import descriptors only; optional runtime loads need separate evidence'}

def source_census(root):
    archive=root/'JPEGsnoop-1.8.6.9-source.zip'
    require_identity(archive,SOURCE)
    manifest=root/'clean-source-manifest.json'
    require_identity(manifest,MANIFEST)
    m=load(manifest); assert m['commit']==QUALIFIED and len(m['files'])==222
    tracked=git('ls-tree','-rz','--name-only',STABLE).decode().split('\0')[:-1]
    entries={}; hits={k:[] for k in PATTERNS}
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None and len(z.namelist())==222 and set(z.namelist())==set(tracked)==set(m['files'])
        for name in sorted(z.namelist()):
            assert not PurePosixPath(name).is_absolute() and '..' not in PurePosixPath(name).parts
            raw=z.read(name); expected=m['files'][name]
            assert info(raw)=={k:expected[k] for k in ('bytes','sha256')}
            assert git('show',STABLE+':'+name)==raw
            if name not in ('README.md','.gitignore'):assert git('show',QUALIFIED+':'+name)==raw
            entries[name]=info(raw)
            path=PurePosixPath(name)
            if path.suffix.lower() not in SUFFIXES and path.name!='CMakeLists.txt':continue
            if raw.startswith((b'\xff\xfe',b'\xfe\xff')):text=raw.decode('utf-16')
            else:
                try:text=raw.decode('utf-8-sig')
                except UnicodeDecodeError:text=raw.decode('cp1252',errors='replace')
            scope=('retained_provenance_not_current_implementation' if '/patches/originals/' in name
                   else 'external_headers' if name.startswith('third_party/') else 'production_or_build_input')
            for no,line in enumerate(text.splitlines(),1):
                for group,pattern in PATTERNS.items():
                    if pattern.search(line):
                        hits[group].append({'path':name,'line':no,'scope':scope,'text':line.strip()})
    return {'source_files':entries,'lexical_hits':hits,
            'scope':'All source-archive identities checked; lexical matches include comments and conditional branches, not reachability proof'}

def architecture(root,public):
    arch,role,mode,machine,size,sha=EXES[public]
    folder=root/public
    exe=folder/'published.exe'; require_identity(exe,{'bytes':size,'sha256':sha})
    oldsize,oldsha=OLD[arch]; require_identity(folder/'historical-1.8.6.6.exe',{'bytes':oldsize,'sha256':oldsha})
    p=load(folder/'profile-report.json')
    assert p['status']=='PASS_EXPERIMENT' and p['commit']==QUALIFIED and p['arch']==arch and p['clean_source_build']
    assert p['clean_source_manifest']==MANIFEST and p['executables'][role]==ident(exe)
    assert p['decision']==('PGO_ELIGIBLE' if role=='optimized' else 'RETAIN_LTCG_OR_REVIEW')
    dep=load(folder/'dependencies.json')
    assert dep==p['dependencies'][role] and dep['exe']==ident(exe)
    require_identity(folder/'product.map',dep['map']);require_identity(folder/'build.log',dep['link_log'])
    segments,symbols=parse_map((folder/'product.map').read_text(encoding='utf-8-sig',errors='replace'))
    modules=sorted({r['module'] for r in symbols})
    assert segments and len(symbols)==dep['public_symbols'] and modules==dep['modules']
    assert not any(r['family']=='mfc_atl' for r in symbols)
    imports=pe_imports(exe.read_bytes(),machine)
    admission=load(folder/'admission.json')
    assert admission['status']=='PASS' and admission['exe']==ident(exe)
    assert {x.lower() for x in imports['normal_import_dlls']+imports['delay_import_dlls']}=={x.lower() for x in admission['imports']}
    assert not any(re.search(r'mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt|libwebp',x,re.I)
                   for x in imports['normal_import_dlls']+imports['delay_import_dlls'])
    before=load(folder/'ownership-before.json'); after=load(folder/'ownership-after.json')
    assert before['context']==after['context'] and before['context']['source_sha']==QUALIFIED
    assert before['context']['run_id']==RUN and before['lane']==after['lane']==arch
    assert after['before']==ident(folder/'ownership-before.json') and not after['errors'] and after['previous_job_status']=='success'
    assert before['sources']==after['sources']
    validation_path='evidence/product-validation/report.json'
    require_identity(folder/'validation.json',after['files'][validation_path])
    v=load(folder/'validation.json'); assert v['status']=='PASS' and len(v['cases'])==14
    cases={}
    for name,case in sorted(v['cases'].items()):
        assert case['status']=='PASS'
        native=case['candidate']; stats=native['statistics']; events=native['events']
        assert len(events)==stats['requests']==2 and stats['fallbacks']==stats['requests']-stats['complete']
        cases[name]={'statistics':stats,'events':[{'family':e['family'],'native':e['native']} for e in events]}
    w=v['workers128']['candidate']['statistics']
    assert v['workers128']['status']=='PASS' and w['requests']==128 and w['maximum_native']==1
    assert v['extraction_only']['status']=='PASS' and v['extraction_only']['statistics']['requests']==0
    return {'published':ident(exe),'reference_1.8.6.6':ident(folder/'historical-1.8.6.6.exe'),
        'selected_link_mode':mode,'imports':imports,'map_identity':dep['map'],
        'linked_modules':modules,'public_symbol_count':len(symbols),
        'public_symbol_families':dict(collections.Counter(r['family'] for r in symbols)),
        'webp_linked_modules':dep['webp_modules'],'sharpyuv_linked_modules':dep['sharpyuv_modules'],
        'build_closure':p['clean_source_closure'],
        'retained_harness_validation':{'scope':'Instrumented native application Batch harness, not published EXE dynamic-load trace',
            'cases':cases,'workers128':w,'extraction_only':v['extraction_only']['statistics']},
        'limitations':['Public maps omit inlined/private symbols; absence is not non-reachability.',
                       'Optional libheif and installed WIC codec availability not measured on the owner machine.']}

def collect(incoming,out):
    assert not out.exists();out.mkdir()
    root=out/'inputs';root.mkdir()
    for name in ('JPEGsnoop-1.8.6.9-source.zip',):
        shutil.copyfile(incoming/'stable'/name,root/name)
    for public,(arch,role,mode,*_) in EXES.items():
        folder=root/public;folder.mkdir()
        profile=incoming/('profile-'+arch);own=incoming/('ownership-'+arch)
        files={
            incoming/'stable'/f'JPEGsnoop-1.8.6.9-{arch}.exe':'published.exe',
            incoming/'old'/f'JPEGsnoop-1.8.6.6-{arch}.exe':'historical-1.8.6.6.exe',
            profile/'report.json':'profile-report.json',profile/(role+'-dependencies.json'):'dependencies.json',
            profile/(role+'-admission.json'):'admission.json',profile/(mode+'-product.map'):'product.map',
            profile/(mode+'-build.log'):'build.log',
            own/'qualification/before.json':'ownership-before.json',own/'qualification/after.json':'ownership-after.json',
            own/'evidence/product-validation/report.json':'validation.json'}
        assert ident(profile/role/'JPEGsnoop.exe')==ident(incoming/'stable'/f'JPEGsnoop-1.8.6.9-{arch}.exe')
        for src,name in files.items():shutil.copyfile(src,folder/name)
        manifest=profile/'clean-source-manifest.json'
        require_identity(manifest,MANIFEST)
        if not (root/'clean-source-manifest.json').exists():shutil.copyfile(manifest,root/'clean-source-manifest.json')
    result=analyze(root);save(out/'census.json',result)
    save(out/'retained-manifest.json',{p.relative_to(root).as_posix():ident(p) for p in sorted(root.rglob('*')) if p.is_file()})
    print(json.dumps(summary(result),indent=2))

def analyze(root):
    return {'status':'PASS_STATIC_AND_RETAINED_DISPATCH_CENSUS','stage':'N0.1a',
            'stable_commit':STABLE,'qualified_commit':QUALIFIED,'qualified_run':RUN,
            'public_version':'1.8.6.9','next_milestone':'1.8.6.9.1','final_version':'1.8.7',
            'source':source_census(root),
            'architectures':{a:architecture(root,a) for a in EXES},
            'remaining_N0_1_work':['Review lexical call sites into per-family route matrix.',
                'Distinguish compiled conditional paths from actual runtime hits.',
                'Bounded dynamic module/codec observation on ordinary Windows products where evidence remains missing.'],
            'production_changes':0,'new_builds':0,'product_executions':0,'release_ready':False}

def summary(r):
    return {'status':r['status'],'source_files':len(r['source']['source_files']),
            'lexical_hits':{k:len(v) for k,v in r['source']['lexical_hits'].items()},
            'architectures':{a:{k:v[k] for k in ('published','imports','public_symbol_count','webp_linked_modules','sharpyuv_linked_modules')}
                for a,v in r['architectures'].items()},
            'remaining_N0_1_work':r['remaining_N0_1_work']}

def replay(out):
    root=out/'inputs'
    assert load(out/'retained-manifest.json')=={p.relative_to(root).as_posix():ident(p) for p in sorted(root.rglob('*')) if p.is_file()}
    result=analyze(root);assert result==load(out/'census.json')
    print(json.dumps({'status':'PASS_INDEPENDENT_N0_1A_REPLAY','summary':summary(result)},indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=('collect','replay'))
    p.add_argument('--incoming',type=Path);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if a.mode=='collect':
        assert a.incoming is not None
        collect(a.incoming,a.out)
    else:replay(a.out)
