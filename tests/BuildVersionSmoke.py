"""Keep visible app versions, filenames and CI artifacts consistent."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
header = (root / 'source/snoop.h').read_text(encoding='utf-8-sig')
resource = (root / 'source/JPEGsnoop.rc').read_text(encoding='cp1252')
project = (root / 'JPEGsnoop.vcxproj').read_text(encoding='utf-8-sig')
readme = (root / 'README.md').read_text(encoding='utf-8-sig')
history = (root / 'VERSION.txt').read_text(encoding='utf-8-sig')
workflow = (root / '.github/workflows/binary-size-r1.yml').read_text(encoding='utf-8-sig')

match = re.search(r'#define VERSION_STR _T\("([^"\r\n]+)"\)', header)
assert match, 'Program version must be declared in snoop.h'
version = match.group(1)
assert re.fullmatch(r'\d+(?:\.\d+){3,4}(?:[a-z]\d*)?', version), version
assert version == '1.8.6.8', version
assert re.search(r'FILEVERSION\s+1,8,6,8\b', resource), 'Windows numeric file version must be 1.8.6.8'
assert re.search(r'PRODUCTVERSION\s+1,8,6,8\b', resource), 'Windows numeric product version must be 1.8.6.8'
assert f'VALUE "FileVersion", "{version}"' in resource
assert f'VALUE "ProductVersion", "{version}"' in resource
assert f'JPEGsnoop Modern {version}' in readme
assert f'{version} x64' in history

assert f'<TargetName>JPEGsnoop-{version}</TargetName>' in project
assert f'"OriginalFilename", "JPEGsnoop-{version}.exe"' in resource
assert f'JPEGsnoop-{version}.exe' in workflow
assert 'name: binary-size-x64' in workflow and 'name: binary-size-ARM64' in workflow
build_script = root / f'Build_{version}.ps1'
assert build_script.is_file(), build_script
assert f'JPEGsnoop-{version}.exe' in build_script.read_text(encoding='utf-8-sig')
assert sorted(p.name for p in root.glob('Build_*.ps1')) == [build_script.name]
assert 'FILEFLAGS 0x0L' in resource, 'Stable Windows release must use stable resource flags'
print(f'PASS: stable version {version} matches Windows resources')

# Keep the original MFC checks above. The native Win32 executable has
# its own definition, numeric PE version and two public filenames.
if not __debug__:
    raise RuntimeError('Assertions required')
native = (root / 'source/NativeJPEGsnoop.rc').read_text(encoding='utf-8-sig')
definitions = (root / 'source/native_forensic/Definitions.h').read_text(encoding='utf-8-sig')
current = '1.8.6.9.2'
assert history.splitlines()[0] == f'{current} AMD64 / ARM64'
assert readme.splitlines()[0] == f'# JPEGsnoop Modern {current} development'
assert re.findall(r'^#define VERSION_STR L"([^"]+)"', definitions, re.M) == [current]
for field in ('FileVersion', 'ProductVersion'):
    assert re.findall(rf'^\s*{field.upper()}\s+([\d,]+)', native, re.M) == ['1,8,6,902']
    assert re.findall(rf'VALUE "{field}", "([^"]+)"', native) == [current]
for field in ('InternalName', 'OriginalFilename'):
    assert re.findall(rf'VALUE "{field}", "([^"]+)"', native) == [
        f'JPEGsnoop-{current}-{arch}.exe' for arch in ('ARM64', 'AMD64')]
print(f'PASS native Win32 version {current} and both executable names')
