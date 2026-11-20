"""Verify exact tested artifacts before publication; never alter source bytes."""
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import zipfile

VERSION = '1.8.6.6'
package = Path('package')
destination = Path('release-assets')
destination.mkdir(exist_ok=True)
commit = os.environ['GITHUB_SHA']

for line in (package / 'SHA256SUMS.txt').read_text(encoding='utf-8-sig').splitlines():
    digest, name = line.split(None, 1)
    assert Path(name).name == name, name
    assert hashlib.sha256((package / name).read_bytes()).hexdigest() == digest, name
assert commit in (package / 'BUILD_INFO.txt').read_text()

exe = package / f'JPEGsnoop-{VERSION}.exe'
data = exe.read_bytes()
pe = struct.unpack_from('<I', data, 0x3c)[0]
assert data[pe:pe + 4] == b'PE\0\0'
assert struct.unpack_from('<H', data, pe + 4)[0] == 0x8664
assert VERSION.encode('utf-16le') in data
assert 'Modern x64 build - 2026 by matedwq'.encode('utf-16le') in data
fixed = [struct.unpack_from('<13I', data, i) for i in range(len(data) - 52)
         if data[i:i + 4] == b'\xbd\x04\xef\xfe']
assert any(info[2:6] == (65544, 393222, 65544, 393222) and info[7] == 0 for info in fixed)

tracked = set(subprocess.check_output(['git', 'ls-files', '-z']).decode().split('\0')) - {''}
source = package / f'JPEGsnoop-{VERSION}-source.zip'
with zipfile.ZipFile(source) as archive:
    names = {name for name in archive.namelist() if not name.endswith('/')}
    assert names == tracked, 'Source archive differs from the published commit file set'
    for name in names:
        expected = subprocess.check_output(['git', 'show', commit + ':' + name])
        assert archive.read(name) == expected, name

pdb_paths = list(Path('symbols').rglob('*.pdb'))
assert len(pdb_paths) == 1
pdb = pdb_paths[0].read_bytes()
assert pdb.startswith(b'Microsoft C/C++ MSF 7.00')
block_size, _, _, directory_size, _, block_map = struct.unpack_from('<6I', pdb, 32)
page_ids = struct.unpack_from('<' + 'I' * math.ceil(directory_size / block_size), pdb, block_map * block_size)
directory = b''.join(pdb[p * block_size:(p + 1) * block_size] for p in page_ids)[:directory_size]
count, = struct.unpack_from('<I', directory)
sizes = struct.unpack_from('<' + 'I' * count, directory, 4)
position = 4 + count * 4
streams = []
for size in sizes:
    pages = 0 if size == 0xffffffff else math.ceil(size / block_size)
    ids = struct.unpack_from('<' + 'I' * pages, directory, position)
    position += pages * 4
    streams.append(b''.join(pdb[p * block_size:(p + 1) * block_size] for p in ids)[:size] if pages else b'')
info = streams[1]
age = struct.unpack_from('<I', info, 8)[0]
guid = info[12:28]
rsds = data.index(b'RSDS')
assert data[rsds + 4:rsds + 20] == guid
assert struct.unpack_from('<I', data, rsds + 20)[0] == age

with zipfile.ZipFile(destination / f'JPEGsnoop-{VERSION}-x64.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
    for file in sorted(package.iterdir()):
        assert file.is_file()
        archive.write(file, file.name)
with zipfile.ZipFile(destination / f'JPEGsnoop-{VERSION}-symbols-x64.zip', 'w', zipfile.ZIP_DEFLATED) as archive:
    archive.write(pdb_paths[0], pdb_paths[0].name)
    archive.write(package / 'BUILD_INFO.txt', 'BUILD_INFO.txt')
for file in (exe, source, package / 'BUILD_INFO.txt'):
    (destination / file.name).write_bytes(file.read_bytes())

assets = [{'name': file.name, 'bytes': file.stat().st_size,
           'sha256': hashlib.sha256(file.read_bytes()).hexdigest()}
          for file in sorted(destination.iterdir())]
checksums = destination / 'RELEASE_SHA256SUMS.txt'
checksums.write_text(''.join(f"{a['sha256']}  {a['name']}\n" for a in assets))
assets.append({'name': checksums.name, 'bytes': checksums.stat().st_size,
               'sha256': hashlib.sha256(checksums.read_bytes()).hexdigest()})
proof = {'version': VERSION, 'commit': commit, 'validation_run': int(os.environ['VALIDATION_RUN']),
         'source_entries': len(tracked), 'pdb_guid': guid.hex(), 'pdb_age': age, 'assets': assets}
Path('release-proof.json').write_text(json.dumps(proof, indent=2) + '\n')
print(f'Verified stable x64 binary, {len(tracked)} source files, matching PDB and asset checksums.')
