"""Package only exact R5-qualified executables and verified clean production source."""
import hashlib, json, os, pathlib, struct, subprocess, zipfile
root=pathlib.Path('downloads')
out=pathlib.Path('dist')
out.mkdir(exist_ok=False)
commit=os.environ['CLEAN_SHA']
qualified=os.environ['QUALIFIED_SHA']
expected={
'x64':('819db0673a53a00e5ebc52027e46f62a6c1377e3cfeb3081359b4ded3fa3847f',0x8664,4941312),
'ARM64':('11d3dded6417b17682a2b70fa400a07269d2fb611026b61a9ec4666cbbbb98bd',0xaa64,5464576)}
def sha(b):return hashlib.sha256(b).hexdigest()
def git_tree(ref):
    tree={}
    for row in subprocess.check_output(['git','ls-tree','-r','-z',ref]).split(b'\0'):
        if not row:continue
        meta,path=row.split(b'\t',1)
        mode,kind,oid=meta.split()
        assert kind==b'blob'
        tree[path.decode()]=oid.decode()
    return tree
tree=git_tree(commit)
ref=git_tree(qualified)
allowed_roots={'.gitignore','JPEGsnoop.sln','JPEGsnoop.vcxproj','JPEGsnoop.vcxproj.filters','LICENSE.txt','README-FILES.txt','README.md'}
def allowed(n):return n in allowed_roots or n.startswith(('source/','res/','third_party/libwebp/include/')) or n in ('third_party/libwebp/COPYING','third_party/libwebp/PATENTS')
assert len(tree)==143 and set(tree)=={n for n in ref if allowed(n)}
assert all(tree[n]==ref[n] for n in tree if n!='README.md')
assert not any(n.lower().endswith(('.exe','.pdb','.dll','.lib','.gz','.zip','.map','.ico','.bmp','.ps1','.py','.cmd')) for n in tree)
source=out/'JPEGsnoop-1.8.6.8-source.zip'
subprocess.run(['git','-c','core.autocrlf=false','archive','--format=zip',f'--output={source}',commit],check=True)
with zipfile.ZipFile(source) as z:
    assert z.comment.decode()==commit
    names=[v.filename for v in z.infolist() if not v.is_dir()]
    assert len(names)==len(set(names)) and set(names)==set(tree)
    content={n:z.read(n) for n in names}
    for n,b in content.items():
        assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==tree[n],n
for arch,(digest,machine,size) in expected.items():
    clean=json.loads((pathlib.Path('clean-reports')/arch/f'clean-{arch}.json').read_text())
    assert clean['status']=='PASS' and clean['commit']==commit and clean['architecture']==arch and clean['bytes']==size
    video=json.loads((pathlib.Path('clean-reports')/arch/f'video-{arch}.json').read_text())
    assert video['status']=='PASS' and video['about_license_exact'] and video['native_dialogs']=='PASS'
    name='JPEGsnoop-1.8.6.8-'+arch
    exe=(root/arch/(name+'.exe')).read_bytes()
    assert len(exe)==size and sha(exe)==digest
    pe=struct.unpack_from('<I',exe,0x3c)[0]
    assert exe[:2]==b'MZ' and exe[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',exe,pe+4)[0]==machine
    assert struct.unpack_from('<H',exe,pe+24)[0]==0x20b
    assert '1.8.6.8'.encode('utf-16-le') in exe
    (out/(name+'.exe')).write_bytes(exe)
    with zipfile.ZipFile(out/(name+'.zip'),'w',zipfile.ZIP_DEFLATED,compresslevel=9) as package:
        package.writestr(name+'.exe',exe)
        for n,target in [('LICENSE.txt','LICENSE.txt'),('README.md','README.md'),('README-FILES.txt','README-FILES.txt'),('third_party/libwebp/COPYING','libwebp-COPYING.txt'),('third_party/libwebp/PATENTS','libwebp-PATENTS.txt')]:
            package.writestr(target,content[n])
        package.writestr('Assemble-VideoParts.ps1',subprocess.check_output(['git','show',qualified+':tools/Assemble-VideoParts.ps1']))
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p.read_bytes())}  {p.name}\n' for p in sorted(out.iterdir())),encoding='ascii')
print((out/'SHA256SUMS.txt').read_text())
