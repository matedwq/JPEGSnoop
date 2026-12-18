#!/usr/bin/env python3
"""Package only the exact qualified artifacts and construct a clean Git root."""
import hashlib,json,os,re,stat,struct,subprocess,zipfile
from pathlib import Path,PurePosixPath
SHA='aefaaf0913e7ae0c322ed316d038287ba2112039'
VERSION='1.8.6.9'
EXES={'x64':{'bytes':2323968,'sha256':'816d3f9f352039e3361ce2d4e2d247b08f03bbad04dbb5036dc1dd5f3674837a'},
'ARM64':{'bytes':2534912,'sha256':'60d078b38364e327c5a8f6c1db71a4136b110b1daa1ee6077c779583caf56bb4'}}
SOURCE={'bytes':1497613,'sha256':'ab2ff4db4035c17b518d146ec080830b641fb7d393166445831aaba40bd8ea19'}
KIT={'CheckOwnerDpi.ps1':{'bytes':11559,'sha256':'01dcaa062a632492b6c922040682b83a9a367faca63e6eb836c2a1809405f084'},
'OWNER_DPI_CHECK_RU.md':{'bytes':6817,'sha256':'0d7839a924fa1caa19e385318854996282baba3644cddb88baeef6e713067b2c'}}
def info(raw): return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
def git(*args,data=None,env=None): return subprocess.check_output(['git',*args],input=data,env=env)
def safe(name):
    assert name and str(PurePosixPath(name))==name and not PurePosixPath(name).is_absolute()
    assert not any(x in ('','.','..','.git') for x in name.split('/'))
    assert not any(c in name for c in ('\\',':','\x00','\n','\r','\t'))
    return name
def save(path,value): path.write_text(json.dumps(value,indent=2,ensure_ascii=True)+'\n',encoding='utf-8')
kit=Path('_publish_candidate'); closure=Path('_publish_closure')
dist=Path('_publish_dist'); proof=Path('_publish_proof')
dist.mkdir(exist_ok=False); proof.mkdir(exist_ok=False)
source_name='JPEGsnoop-1.8.6.9-source.zip'
names={a:f'JPEGsnoop-{VERSION}-{a}.exe' for a in EXES}
expected=set(names.values())|set(KIT)|{source_name,'qualification.json','SHA256SUMS.txt'}
assert {p.name for p in kit.iterdir()}==expected and all(p.is_file() and not p.is_symlink() for p in kit.iterdir())
checks={}
for line in (kit/'SHA256SUMS.txt').read_text(encoding='ascii').splitlines():
    m=re.fullmatch(r'([0-9a-f]{64})  (.+)',line)
    assert m and m[2] not in checks
    checks[safe(m[2])]=m[1]
assert set(checks)==expected-{'SHA256SUMS.txt'}
for name,digest in checks.items(): assert info((kit/name).read_bytes())['sha256']==digest
q=json.loads((kit/'qualification.json').read_bytes())
assert q['status']=='AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI' and q['release_ready'] is False
assert q['commit']==SHA and q['version']==VERSION and q['clean_source']==SOURCE and q['owner_kit']==KIT
assert q['native_ownership']['status']=='PASS_NATIVE_APPLICATION_QUALIFICATION'
assert q['functional']['status']=='PASS_FULL_ORDINARY_FUNCTIONAL_CROSS_REPLAY'
assert q['functional']['cases_per_product']==49 and q['functional']['executables']==EXES
assert set(q['products'])==set(EXES)
for arch,name in names.items():
    raw=(kit/name).read_bytes(); product=q['products'][arch]
    assert info(raw)==EXES[arch]==product['identity'] and product['filename']==name
    assert product['optimization']==('FRESH_PGO' if arch=='x64' else 'LTCG')
    assert raw[:2]==b'MZ'; pe=struct.unpack_from('<I',raw,60)[0]
    assert raw[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',raw,pe+4)[0]=={'x64':0x8664,'ARM64':0xaa64}[arch]
    assert struct.unpack_from('<H',raw,pe+24)[0]==0x20b
    (dist/name).write_bytes(raw); archive=dist/name.replace('.exe','.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        item=zipfile.ZipInfo(name,date_time=(2026,1,1,0,0,0)); item.external_attr=0o100644<<16
        z.writestr(item,raw,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(archive) as z: assert z.namelist()==[name] and z.testzip() is None and z.read(name)==raw
for name,identity in KIT.items(): assert info((kit/name).read_bytes())==identity
raw=(kit/source_name).read_bytes()
assert info(raw)==SOURCE and (closure/source_name).read_bytes()==raw
(dist/source_name).write_bytes(raw)
manifest=json.loads((closure/'manifest.json').read_bytes())
assert manifest['commit']==SHA and manifest['version']==VERSION and manifest['status']=='PREPARED_NOT_QUALIFIED'
assert len(manifest['files'])==222
index=[]; identities={}
with zipfile.ZipFile(dist/source_name) as z:
    assert len(z.infolist())==222 and len({m.filename.casefold() for m in z.infolist()})==222
    assert set(z.namelist())==set(manifest['files']) and z.testzip() is None
    for item in z.infolist():
        name=safe(item.filename)
        assert not item.is_dir() and stat.S_IFMT(item.external_attr>>16)==stat.S_IFREG
        assert not name.startswith(('tests/','docs/','.github/')) and not name.lower().endswith(('.exe','.pdb','.obj'))
        body=z.read(item); row=manifest['files'][name]
        assert info(body)=={k:row[k] for k in ('bytes','sha256')}
        if name not in ('README.md','.gitignore'): assert git('show',SHA+':'+name)==body
        blob=git('hash-object','-w','--stdin',data=body).decode().strip()
        index.append(f'100644 {blob}\t{name}\0'.encode('utf-8')); identities[name]=info(body)
assert {'README.md','LICENSE.txt','BuildNativeProduct.ps1','source/native_ui/CMakeLists.txt'}<=set(identities)
idx=(proof/'temporary-index').resolve(); env=dict(os.environ,GIT_INDEX_FILE=str(idx))
git('read-tree','--empty',env=env); git('update-index','-z','--index-info',data=b''.join(index),env=env)
tree=git('write-tree',env=env).decode().strip(); idx.unlink()
clean=git('commit-tree',tree,'-m','JPEGsnoop 1.8.6.9 Stable: exact qualified clean source').decode().strip()
assert git('rev-list','--parents','-n','1',clean).decode().strip()==clean
tracked={}
for row in git('ls-tree','-rz',clean).split(b'\0'):
    if not row: continue
    header,name=row.decode().split('\t',1); mode,kind,blob=header.split()
    assert mode=='100644' and kind=='blob'; tracked[name]=info(git('cat-file','blob',blob))
assert tracked==identities
(dist/'SHA256SUMS.txt').write_text(''.join(info(p.read_bytes())['sha256']+'  '+p.name+'\n' for p in sorted(dist.iterdir())),encoding='ascii')
(proof/'qualification.json').write_bytes((kit/'qualification.json').read_bytes())
(proof/'clean-manifest.json').write_bytes((closure/'manifest.json').read_bytes())
save(proof/'publication-plan.json',{'status':'VERIFIED_READY_TO_PUBLISH','candidate_commit':SHA,'clean_commit':clean,
'clean_tree':tree,'source_files':len(tracked),'source_zip':SOURCE,'qualified_exes':EXES,
'owner_attestation':{'interface_checked':True,'reported_file_count':500000,'reported_extraction_matches':'1.8.6.6',
'explicit_stable_publication_authorized':True,'raw_dpi_json_received':False,'owner_report_not_independent_ci_measurement':True},
'assets':{p.name:info(p.read_bytes()) for p in sorted(dist.iterdir())}})
(proof/'clean-commit.txt').write_text(clean+'\n',encoding='ascii')
print('Verified exact clean root, qualified EXEs and six stable assets:',clean)
