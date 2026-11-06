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
assert re.fullmatch(r'\d+(?:\.\d+){4}[a-z]?', version), version
assert f'VALUE "FileVersion", "{version}"' in resource
assert f'VALUE "ProductVersion", "{version}"' in resource
assert f'JPEGsnoop Modern {version}' in readme
assert f'{version} x64' in history

assert f'<TargetName>JPEGsnoop-{version}</TargetName>' in project
assert f'"OriginalFilename", "JPEGsnoop-{version}.exe"' in resource
assert f'JPEGsnoop-{version}.exe' in workflow
assert f'JPEGsnoopModern-{version}' in workflow
if version[-1].isalpha():
    assert 'FILEFLAGS 0x2L' in resource, 'Test-build Windows resource must be prerelease'
    print(f'PASS: test-build version {version}, filename, resource and CI artifact agree')
else:
    assert 'FILEFLAGS 0x0L' in resource, 'Stable Windows release must not be prerelease'
    print(f'PASS: stable version {version} matches Windows resources')
