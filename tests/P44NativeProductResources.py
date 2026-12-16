#!/usr/bin/env python3
"""Verify the actual native executable's architecture/resources/import closure.

This is a build-admission check. It makes no claim about runtime or UI parity;
those use the independent original/native application observers.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import xml.etree.ElementTree as ET
from P121UiResourceBaseline import pe_resources

ROOT = Path(__file__).resolve().parents[1]


def info(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def inspect(exe, arch, out):
    raw = exe.read_bytes()
    report = {'status': 'FAIL', 'scope': 'EXECUTABLE_BUILD_ADMISSION_ONLY', 'arch': arch,
              'exe': info(raw)}
    try:
        pe = struct.unpack_from('<I', raw, 0x3c)[0]
        machine = struct.unpack_from('<H', raw, pe+4)[0]
        assert machine == {'x64': 0x8664, 'ARM64': 0xaa64}[arch], hex(machine)
        resources = pe_resources(raw)
        origins = json.loads((ROOT/'source/native_ui/ResourceOrigins.json').read_text())
        expected = {(row['type'], row['id'], row['language']):
                    {'bytes': row['bytes'], 'sha256': row['sha256']} for row in origins['resources']}
        actual = {tuple(keys): info(value) for keys, value, codepage in resources if keys[0] not in (16, 24)}
        assert actual == expected, {'missing': sorted(set(expected)-set(actual)),
                                    'extra': sorted(set(actual)-set(expected)),
                                    'changed': [key for key in set(actual)&set(expected) if actual[key] != expected[key]]}
        assert all(codepage == 0 for keys, value, codepage in resources if keys[0] not in (16, 24))
        report['preserved_templates'] = len(actual)
        manifests = [value for keys, value, codepage in resources if keys[0] == 24]
        assert len(manifests) == 1
        manifest = ET.fromstring(manifests[0])
        setting = lambda key: [element.text for element in manifest.iter() if element.tag.rsplit('}', 1)[-1] == key]
        assert setting('dpiAware') == ['true'], setting('dpiAware')
        assert setting('longPathAware') == ['true'], setting('longPathAware')
        identities = [element.attrib for element in manifest.iter() if element.tag.rsplit('}', 1)[-1] == 'assemblyIdentity']
        assert any(row.get('name') == 'Microsoft.Windows.Common-Controls' and row.get('version') == '6.0.0.0' for row in identities)
        report['embedded_manifest'] = manifests[0].decode('utf-8-sig')
        result = subprocess.run(['dumpbin', '/nologo', '/imports', str(exe)], capture_output=True, check=True)
        imports = (result.stdout + result.stderr).decode('utf-8', errors='replace')
        out.with_suffix('.imports.txt').write_text(imports, encoding='utf-8')
        libraries = sorted(set(re.findall(r'^\s+([\w.\-]+\.dll)\s*$', imports, re.M | re.I)))
        assert libraries
        assert not re.search(r'(?:mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt|libwebp)', '\n'.join(libraries), re.I), libraries
        report['imports'] = libraries
        report['status'] = 'PASS'
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=True, indent=2)+'\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--arch', choices=['x64', 'ARM64'], required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(inspect(args.exe, args.arch, args.out), indent=2))


if __name__ == '__main__': main()
