"""Keep visible app versions, filenames and CI artifacts consistent."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
header = (root / 'source/snoop.h').read_text(encoding='utf-8-sig')
resource = (root / 'source/JPEGsnoop.rc').read_text(encoding='cp1252')
project = (root / 'JPEGsnoop.vcxproj').read_text(encoding='utf-8-sig')
readme = (root / 'README.md').read_text(encoding='utf-8-sig')
history = (root / 'VERSION.txt').read_text(encoding='utf-8-sig')
workflow = (root / '.github/workflows/windows-ci.yml').read_text(encoding='utf-8-sig')

match = re.search(r'#define VERSION_STR _T\("([^"\r\n]+)"\)', header)
assert match, 'Program version must be declared in snoop.h'
version = match.group(1)
assert re.fullmatch(r'\d+(?:\.\d+){3,4}(?:[a-z]\d*)?', version), version
assert version == '1.8.6.6', version
assert re.search(r'FILEVERSION\s+1,8,6,6\b', resource), 'Windows numeric file version must be 1.8.6.6'
assert re.search(r'PRODUCTVERSION\s+1,8,6,6\b', resource), 'Windows numeric product version must be 1.8.6.6'
assert f'VALUE "FileVersion", "{version}"' in resource
assert f'VALUE "ProductVersion", "{version}"' in resource
assert f'JPEGsnoop Modern {version}' in readme
assert f'{version} x64' in history

assert f'<TargetName>JPEGsnoop-{version}</TargetName>' in project
assert f'"OriginalFilename", "JPEGsnoop-{version}.exe"' in resource
assert f'JPEGsnoop-{version}.exe' in workflow
assert f'JPEGsnoopModern-{version}' in workflow
build_script = root / f'Build_{version}.ps1'
assert build_script.is_file(), build_script
assert f'JPEGsnoop-{version}.exe' in build_script.read_text(encoding='utf-8-sig')
for previous in ('1.8.6.5.9b', '1.8.6.5.9b2', '1.8.6.5.9b3', '1.8.6.5.9b4', '1.8.6.5.9b5', '1.8.6.5.9b6', '1.8.6.5.9b7', '1.8.6.5.9b8', '1.8.6.5.9b9', '1.8.6.5.9b10', '1.8.6.5.9b11', '1.8.6.5.9b12', '1.8.6.5.9b13'):
    assert f'Build_{version}.ps1' in (root / f'Build_{previous}.ps1').read_text(encoding='utf-8-sig')
if re.search(r'[a-z]\d*$', version):
    assert 'FILEFLAGS 0x2L' in resource, 'Test-build Windows resource must be prerelease'
    print(f'PASS: test-build version {version}, filename, resource and CI artifact agree')
else:
    assert 'FILEFLAGS 0x0L' in resource, 'Stable Windows release must not be prerelease'
    print(f'PASS: stable version {version} matches Windows resources')
