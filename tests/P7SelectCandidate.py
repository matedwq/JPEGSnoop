#!/usr/bin/env python3
"""Select one exact ordinary EXE; qualification and owner DPI checks follow."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import subprocess

from P6NativeProductPgo import ROOT, info, load, save, replay, optimization_verdict
from P7OrdinaryProductUi import version_of_source, verify_version
from N02VersionPolicy import filename as public_filename


def select(profile, out):
    report = load(profile / 'report.json')
    assert report['status'] == 'PASS_EXPERIMENT' and not report['feasibility_only']
    assert report['clean_source_build'], 'the final EXE must be built from the prepared clean tree'
    replayed = replay(profile)
    assert replayed['status'] == 'PASS'
    expected = optimization_verdict(report)
    assert all(report[key] == value for key, value in expected.items())
    if report['decision'] == 'PGO_ELIGIBLE':
        assert report['performance_pass'] and report['size_pass'] and replayed['pgo_eligible']
        role, mode = 'optimized', 'FRESH_PGO'
    else:
        assert report['decision'] == 'RETAIN_LTCG_OR_REVIEW' and not replayed['pgo_eligible']
        assert report['arch']=='ARM64', 'AMD64 LTCG is a measurement control only'
        role, mode = 'reference', 'LTCG'
    exe = profile / role / 'JPEGsnoop.exe'
    identity = info(exe)
    assert identity == report['executables'][role]
    assert identity['bytes'] <= {'x64': 5065984, 'ARM64': 5993574}[report['arch']]
    assert report['commit'] == subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    version = version_of_source(); verify_version(exe, version)
    out.mkdir(parents=True, exist_ok=False)
    filename = public_filename(version, report['arch'])
    shutil.copyfile(exe, out / filename)
    assert info(out / filename) == identity
    selection = {'status': 'SELECTED_PENDING_FINAL_QUALIFICATION', 'release_ready': False,
        'arch': report['arch'], 'version': version, 'commit': report['commit'],
        'mode': mode, 'profile_role': role, 'profile_decision': report['decision'],
        'exe': identity, 'filename': filename, 'profile_report': info(profile / 'report.json'),
        'clean_source_manifest': report['clean_source_manifest'],
        'required_gates': ['ordinary-published-three-way-full', 'ordinary-exact-ui',
                           'native-r5-modules', 'owner-120-144-192-dpi']}
    save(out / 'candidate-selection.json', selection)
    return selection


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(select(args.profile.resolve(), args.out.resolve())))
