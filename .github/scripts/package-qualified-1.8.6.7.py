import hashlib, io, pathlib, subprocess, zipfile, struct
root=pathlib.Path('downloads')
out=pathlib.Path('dist')
out.mkdir(exist_ok=True)
commit='f5a9e2e2865e85ceb165f030fea8d543be4ed613'
expected={
'x64':('560b948b641502c565a63aa9ca7c55d1261958e3fb0ae44f5ce892bbd19850b0','5744ac14d8a8311bc6a0ab30b61c3329cb22808c4dec6334a3be44e6b359a24f',0x8664,5814784),
'ARM64':('6bcf7433cb5e4fbbb82e5426a5281e95f37c0b1e0da323b4558e34cf5623e9f9','4ad04c7856a3e23fb63d2d392e6521588160ed95fb9597bae91f00cc0abad101',0xaa64,6467072)
}
def sha(b): return hashlib.sha256(b).hexdigest()
tree={}
for row in subprocess.check_output(['git','ls-tree','-r','-z',commit]).split(b'\0'):
    if not row: continue
    meta,path=row.split(b'\t',1)
    mode,kind,oid=meta.split()
    assert kind==b'blob'
    tree[path.decode()]=oid.decode()
sources={}
for arch,(exe_hash,src_hash,machine,size) in expected.items():
    folder=root/('clean-release-'+arch)
    name='JPEGsnoop-1.8.6.7-'+arch
    exe=(folder/(name+'.exe')).read_bytes()
    source=(folder/'JPEGsnoop-1.8.6.7-source.zip').read_bytes()
    assert len(exe)==size and sha(exe)==exe_hash
    assert sha(source)==src_hash
    assert exe[:2]==b'MZ'
    pe=struct.unpack_from('<I',exe,0x3c)[0]
    assert exe[pe:pe+4]==b'PE\0\0' and struct.unpack_from('<H',exe,pe+4)[0]==machine
    sums={line.split()[1]:line.split()[0] for line in (folder/'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines() if line.strip()}
    assert sums=={name+'.exe':exe_hash,'JPEGsnoop-1.8.6.7-source.zip':src_hash}
    with zipfile.ZipFile(io.BytesIO(source)) as z:
        assert z.comment.decode()==commit
        names=[v.filename for v in z.infolist() if not v.is_dir()]
        assert len(names)==len(set(names)) and set(names)==set(tree)
        content={n:z.read(n) for n in names}
        for n,b in content.items():
            assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==tree[n],n
        assert not any(n.startswith(('.github/','tests/','docs/')) or n.lower().endswith(('.exe','.pdb')) for n in content)
        sources[arch]=content
        (out/(name+'.exe')).write_bytes(exe)
        if arch=='x64': (out/'JPEGsnoop-1.8.6.7-source.zip').write_bytes(source)
        with zipfile.ZipFile(out/(name+'.zip'),'w',zipfile.ZIP_DEFLATED,compresslevel=9) as package:
            package.writestr(name+'.exe',exe)
            for n,target in [('LICENSE.txt','LICENSE.txt'),('README.md','README.md'),('README-FILES.txt','README-FILES.txt'),('tools/Assemble-VideoParts.ps1','Assemble-VideoParts.ps1'),('third_party/libwebp/COPYING','libwebp-COPYING.txt'),('third_party/libwebp/PATENTS','libwebp-PATENTS.txt')]:
                package.writestr(target,content[n])
assert sources['x64']==sources['ARM64']
(out/'SHA256SUMS.txt').write_text(''.join(f'{sha(p.read_bytes())}  {p.name}\n' for p in sorted(out.iterdir())),encoding='ascii')
print((out/'SHA256SUMS.txt').read_text())
