#!/usr/bin/env python3
"""Retain the exact installed MFC shell-path contracts for native application review."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    framework = Path(os.environ['VCToolsInstallDir']) / 'atlmfc/src/mfc'
    assert framework.is_dir()
    functions = ('AfxResolveShortcut', 'AfxFullPath', 'AfxComparePath')
    patterns = {name: re.compile(r'\b(?:BOOL|bool)\s+(?:AFXAPI\s+)?' + name + r'\s*\(')
                for name in functions}
    report = {'status': 'SOURCE_CONTRACT_ONLY_NOT_QUALIFICATION',
              'compiler_tools': os.environ['VCToolsInstallDir'],
              'definitions': {name: [] for name in functions}, 'files': {}}
    for path in framework.rglob('*.cpp'):
        data = path.read_bytes()
        text = data.decode('utf-8-sig', errors='replace')
        found = [name for name, pattern in patterns.items() if pattern.search(text)]
        if not found:
            continue
        name = path.relative_to(framework).as_posix()
        report['files'][name] = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
                                 'lines': [[index + 1, line] for index, line in enumerate(text.splitlines())]}
        for function in found:
            report['definitions'][function].append(name)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    assert report['definitions']['AfxResolveShortcut'], report['definitions']


if __name__ == '__main__':
    main()
