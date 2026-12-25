#!/usr/bin/env python3
"""Bind independent final gates to the exact selected ordinary product."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from P6NativeProductPgo import ROOT, info, load, save
from P7SelectCandidate import select
import P7OrdinaryProductUi as ordinary
from N02VersionPolicy import filename as public_filename

ARCHES = ('x64', 'ARM64')
CLOSURE_INPUTS = {
    'x64': {
        'report.json': '5c4eb7427b2ca9bf1bcab29e3934dc80ac6095b5831ee64469dd8c61caeb832b',
        'OFF-compiler.json': '2325caa88b72a71899c3f5cca147c5db01fd5af37814efeeb023f5611f4765ab',
        'OFF-dependencies.txt': '528c22ab976609e2ad1493dc167479db3ae8fd6b0158a48e28e4e1ef6437f179',
        'sources.json': 'c029ba0c309630e125870832ba47b0d4745c0b43d1ee44eb4e4ada84ff534485'},
    'ARM64': {
        'report.json': '213256d8b19c4c174ac4e6e06755705e62fd264dba1c1bf67618cb938a336c59',
        'OFF-compiler.json': 'c233541b25c681f2502966e89476c8f2b85130bf4feacd66b76aad81b8609754',
        'OFF-dependencies.txt': '8a16c5e0ab41ca3978844c66d96858e44255ec8389bfffb38d6382d6ba660ba6',
        'sources.json': 'c029ba0c309630e125870832ba47b0d4745c0b43d1ee44eb4e4ada84ff534485'}}


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def chosen(folder, arch):
    value = load(folder / 'candidate-selection.json')
    assert value['status'] == 'SELECTED_PENDING_FINAL_QUALIFICATION' and not value['release_ready']
    assert value['commit'] == revision() and value['arch'] == arch
    assert value['version'] == ordinary.version_of_source()
    assert value['filename'] == public_filename(value['version'], arch)
    assert info(folder / value['filename']) == value['exe']
    ordinary.verify_version(folder / value['filename'], value['version'])
    return value


def closure(root):
    for arch in ARCHES:
        for name, expected in CLOSURE_INPUTS[arch].items():
            assert info(root / arch / name)['sha256'] == expected, (arch, name)
    return {'status': 'PASS_FROZEN_COMPILER_CLOSURE_INPUTS', 'run': 49724606787}


def profile(folder, selected, arch):
    wanted = chosen(selected, arch)
    with tempfile.TemporaryDirectory() as temporary:
        repeated = select(folder, Path(temporary) / 'selected')
        assert repeated == wanted
    return {'status': 'PASS_PROFILE_SELECTION_REPLAY', 'arch': arch, 'commit': revision(),
            'exe': wanted['exe'], 'selection': info(selected / 'candidate-selection.json'),
            'clean_source_manifest': wanted['clean_source_manifest'],
            'profile_report': wanted['profile_report'], 'mode': wanted['mode']}


def ui(folder, selected, arch):
    wanted = chosen(selected, arch)
    assert load(folder / 'candidate-selection.json') == wanted
    ordinary.configure()
    result = ordinary.ui.compare(folder, arch)
    assert result['status'] == 'PASS' and result['actual_dpi'] == 96
    surfaces = ordinary.batch_composite.verify_summary(result)
    assert info(folder / 'build/native/JPEGsnoop.exe') == wanted['exe']
    from P7ShellIconException import verify_records
    primary = result['owner_accepted_shell_icon_differences']
    shell = load(folder / 'shell-environment/verification.json')
    preparation = shell['owner_accepted_shell_icon_differences']
    assert verify_records(primary, arch, 'primary') == surfaces['owner_accepted_shell_icon_pairs']
    assert shell['counts']['second_open_exact_pairs'] + verify_records(preparation, arch, 'preparation') == 12
    return {'status': 'PASS_ORDINARY_UI_REPLAY_WITH_OWNER_SHELL_POLICY', 'arch': arch, 'commit': revision(),
            'owner_shell_differences': {'primary': primary, 'preparation': preparation},
            'exe': wanted['exe'], 'actual_dpi': result['actual_dpi'], 'counts': result['counts'],
            'comparison': info(folder / 'comparison.json'), 'scope': result['scope'], 'surfaces': surfaces}


def functional(root, selected):
    import P7ThreeWayProduct as three
    result = three.cross(root)
    assert result['status'] == 'PASS' and result['cases'] == 49
    images = {}
    for arch in ARCHES:
        report = load(root / arch / 'report.json')
        wanted = chosen(selected / arch, arch)
        assert report['status'] == 'PASS_FUNCTIONAL_MATRIX' and not report['smoke_only']
        assert report['executables']['candidate'] == wanted['exe']
        images[arch] = wanted['exe']
    return {'status': 'PASS_FULL_ORDINARY_FUNCTIONAL_CROSS_REPLAY', 'commit': revision(),
            'cases_per_product': result['cases'], 'executables': images, 'scope': result['scope']}


def aggregate(root, out):
    from P8CleanSource import verify
    import NativeApplicationQualification as ownership
    clean = verify(root / 'clean')
    assert clean['commit'] == revision() and clean['version'] == '1.8.6.9'
    for name, expected in clean['files'].items():
        if 'clean release build documentation' not in expected['reasons']:
            assert info(ROOT / name) == {key: expected[key] for key in ('bytes', 'sha256')}
    modules = load(root / 'r5/comparison.json')
    assert modules['status'] == 'PASS_NATIVE_R5_CROSS_ARCHITECTURE'
    assert modules['source_revision'] == revision()
    ownership_gate = ownership.verify_bundle(root / 'ownership')
    batch = load(root / 'functional.json')
    assert batch['status'] == 'PASS_FULL_ORDINARY_FUNCTIONAL_CROSS_REPLAY'
    assert batch['commit'] == revision() and batch['cases_per_product'] == 49
    frame = load(ROOT / 'docs/P43_FINAL_FRAME_EVIDENCE.json')
    assert frame['status'] == 'PASS' and set(frame['architectures']) == set(ARCHES)
    assert frame['complete_pixels'] and frame['no_masks_or_tolerances']
    assert {'source/native_ui/MainFrame.cpp', 'source/native_ui/MainFrame.h'} <= set(frame['production_sources'])
    for name, identity in frame['production_sources'].items():
        assert info(ROOT / name) == identity
    out.mkdir(parents=True, exist_ok=False)
    products = {}
    for arch in ARCHES:
        selected = root / 'selected' / arch
        value = chosen(selected, arch)
        pgo = load(root / 'profile' / (arch + '.json'))
        gui = load(root / 'ui' / (arch + '.json'))
        assert pgo['status'] == 'PASS_PROFILE_SELECTION_REPLAY'
        assert gui['status'] == 'PASS_ORDINARY_UI_REPLAY_WITH_OWNER_SHELL_POLICY' and gui['actual_dpi'] == 96
        assert gui['counts'] == {'scenarios': 18, 'states': 272,
                                 'complete_pixel_pairs': 268, 'dynamic_composite_pairs': 4}
        from P7ShellIconException import POLICY as SHELL_POLICY, verify_records
        accepted = gui['owner_shell_differences']
        assert set(accepted) == {'primary', 'preparation'}
        count = verify_records(accepted['primary'], arch, 'primary')
        verify_records(accepted['preparation'], arch, 'preparation')
        assert gui['surfaces'] == {'policy': ordinary.batch_composite.POLICY,
            'whole_desktop_pairs_retained': 272, 'cross_process_exact_rgb_pairs': 268 - count,
            'dynamic_composite_pairs': 4, 'dynamic_foreground_pixel_parity_claimed': False,
            'all_raw_capture_triples_retained': True, 'owner_shell_policy': SHELL_POLICY,
            'owner_accepted_shell_icon_pairs': count}
        assert pgo['commit'] == gui['commit'] == revision()
        assert pgo['arch'] == gui['arch'] == arch
        assert pgo['exe'] == gui['exe'] == batch['executables'][arch] == value['exe']
        assert pgo['clean_source_manifest'] == info(root / 'clean/manifest.json')
        assert pgo['selection'] == info(selected / 'candidate-selection.json')
        shutil.copyfile(selected / value['filename'], out / value['filename'])
        products[arch] = {'filename': value['filename'], 'identity': value['exe'],
                          'optimization': value['mode'], 'ui': gui['counts'], 'ui_surfaces': gui['surfaces'],
                          'owner_shell_differences': accepted}
    archive = 'JPEGsnoop-1.8.6.9-source.zip'
    shutil.copyfile(root / 'clean' / archive, out / archive)
    owner_files = {'CheckOwnerDpi.ps1': 'tests/CheckOwnerDpi.ps1',
                   'OWNER_DPI_CHECK_RU.md': 'docs/OWNER_DPI_CHECK_RU.md'}
    for destination, source in owner_files.items():
        shutil.copyfile(ROOT / source, out / destination)
    result = {'status': 'AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI', 'release_ready': False,
        'version': '1.8.6.9', 'commit': revision(), 'products': products,
        'clean_source': info(out / archive), 'native_r5': info(root / 'r5/comparison.json'),
        'native_ownership': {'qualification': info(root / 'ownership/qualification.json'),
                             'context': ownership_gate['context'], 'status': ownership_gate['status'],
                             'lanes': ownership_gate['lanes'], 'cross_reports': ownership_gate['cross_reports']},
        'advanced_frame': frame, 'functional': batch,
        'owner_kit': {name: info(out / name) for name in owner_files},
        'owner_dpi': {'status': 'PENDING_OWNER', 'required_dpi': [120, 144, 192],
                      'required_windows_scale_percent': [125, 150, 200]},
        'publication': 'Main, stable tag and latest release remain unchanged until the owner gate passes.'}
    save(out / 'qualification.json', result)
    checksums = [f"{info(path)['sha256']}  {path.name}" for path in sorted(out.iterdir()) if path.is_file()]
    (out / 'SHA256SUMS.txt').write_text('\n'.join(checksums) + '\n', encoding='ascii')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('closure', 'profile', 'ui', 'functional', 'aggregate'))
    parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--selected', type=Path)
    parser.add_argument('--arch', choices=ARCHES)
    parser.add_argument('--report', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.mode == 'closure': result = closure(args.folder)
    elif args.mode == 'aggregate': result = aggregate(args.folder, args.out)
    elif args.mode == 'functional': result = functional(args.folder, args.selected)
    elif args.mode == 'profile': result = profile(args.folder, args.selected, args.arch)
    else: result = ui(args.folder, args.selected, args.arch)
    if args.report: save(args.report, result)
    print(json.dumps(result))
