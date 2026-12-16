#!/usr/bin/env python3
"""Exercise four editing routes in a fresh ordinary EXE, without final qualification."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import traceback

import P7OrdinaryProductUi as ordinary

ui, ROOT = ordinary.ui, ordinary.ROOT
PHASE_NAMES = ('startup-shell', 'dirty-new-open', 'dirty-close-save')
SCOPE = 'SCOPED_FRESH_ORDINARY_PRODUCT_CHECK'
SELECTION_STATUS = 'SCOPED_FRESH_PRODUCT_NOT_FINAL'


def load(path):
    return json.loads(path.read_bytes())


def revision():
    return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def production_inputs():
    paths = subprocess.check_output(
        ['git', 'ls-files', '-z', '--', 'source', 'res', 'third_party', 'Restore_WebP.ps1'],
        cwd=ROOT).decode('utf-8').split('\0')
    return {name: ui.info(ROOT / name) for name in sorted(paths) if name}


def configure():
    # The full entry point still requires its complete eighteen-mode cohort.
    # Only this explicitly named, non-final wrapper selects three phases.
    ordinary.configure()
    ui.PHASES = {name: ordinary.FINAL_PHASES[name] for name in PHASE_NAMES}
    ui.MODES = tuple(mode for modes in ui.PHASES.values() for mode in modes)
    assert len(ui.MODES) == 10
    ordinary.SUPPORT = tuple(sorted(set(ordinary.SUPPORT) | {'tests/P7FreshEditingCheck.py'}))


def build(out, arch):
    from P44NativeProductResources import inspect
    directory = out / 'fresh-build'
    directory.mkdir()
    inputs = production_inputs()
    ui.save(directory / 'production-inputs.json', inputs)
    ui.run(['pwsh', '-NoProfile', '-File', ROOT / 'Restore_WebP.ps1', '-Platform', arch],
           directory / 'restore.log', 1200, ROOT)
    cmake = directory / 'cmake'
    ui.run(['cmake', '-G', 'Ninja', '-S', ROOT / 'source/native_ui', '-B', cmake,
            '-DCMAKE_BUILD_TYPE=Release', '-DJPEGSNOOP_PGO_MODE=OFF'],
           directory / 'configure.log', 180, ROOT)
    ui.run(['cmake', '--build', cmake, '--target', 'JPEGsnoopNativeGUI', '--parallel', '3', '--verbose'],
           directory / 'build.log', 1200, ROOT)
    product = directory / 'JPEGsnoop.exe'
    shutil.copyfile(cmake / 'product/JPEGsnoop.exe', product)
    assert ui.info(product) == ui.info(cmake / 'product/JPEGsnoop.exe')
    ordinary.verify_version(product, '1.8.6.9')
    admission = inspect(product, arch, directory / 'admission.json')
    assert admission['status'] == 'PASS' and admission['exe'] == ui.info(product)
    runner = directory / 'NativeUiDesktopRunner.exe'
    ui.run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX', '/utf-8', '/permissive-',
            ROOT / 'tests/NativeUiDesktopRunner.cpp', 'user32.lib',
            '/Fo' + str(directory / 'desktop.obj'), '/Fe' + str(runner), '/link', '/SUBSYSTEM:CONSOLE'],
           directory / 'desktop-build.log', 180, ROOT)
    assert inputs == production_inputs(), 'fresh build changed tracked production input'
    selection = {'status': SELECTION_STATUS, 'scope': SCOPE,
        'release_ready': False, 'final_qualification': False,
        'commit': revision(), 'arch': arch, 'version': '1.8.6.9',
        'mode': 'ORDINARY_LTCG_SCOPED_BUILD', 'exe': ui.info(product),
        'production_inputs': ui.info(directory / 'production-inputs.json'),
        'admission': ui.info(directory / 'admission.json'),
        'desktop_runner': ui.info(runner),
        'limitations': ['No final clean-source or fresh PGO selection is claimed.',
                        'Only six startup/Shell modes and four editing modes execute.',
                        'The exact final selected product still requires all eighteen modes.']}
    ui.save(out / 'scoped-selection.json', selection)
    return product, runner


def verify(out, arch, compared=None):
    selection = load(out / 'scoped-selection.json')
    assert selection['status'] == SELECTION_STATUS and selection['scope'] == SCOPE
    assert selection['release_ready'] is False and selection['final_qualification'] is False
    assert selection['commit'] == revision() and selection['arch'] == arch
    assert selection['version'] == ordinary.version_of_source() == '1.8.6.9'
    directory = out / 'fresh-build'
    assert load(directory / 'production-inputs.json') == production_inputs()
    assert ui.info(directory / 'production-inputs.json') == selection['production_inputs']
    assert ui.info(directory / 'admission.json') == selection['admission']
    admission = load(directory / 'admission.json')
    assert admission['status'] == 'PASS' and admission['arch'] == arch
    assert admission['exe'] == selection['exe']
    assert ui.info(directory / 'JPEGsnoop.exe') == selection['exe']
    assert ui.info(directory / 'NativeUiDesktopRunner.exe') == selection['desktop_runner']
    folder = out / 'ui'
    assert load(folder / 'candidate-selection.json') == selection
    assert ui.info(folder / 'build/native/JPEGsnoop.exe') == selection['exe']
    assert ui.info(folder / 'build/NativeUiDesktopRunner.exe') == selection['desktop_runner']
    if compared is None:
        compared = ui.compare(folder, arch)
    else:
        assert load(folder / 'comparison.json') == compared
    assert compared['status'] == 'PASS' and compared['actual_dpi'] == 96
    assert compared['counts']['scenarios'] == 10
    assert compared['counts']['states'] == compared['counts']['complete_pixel_pairs'] == 100
    return {'status': SCOPE, 'result': 'PASS', 'release_ready': False, 'final_qualification': False,
            'commit': revision(), 'arch': arch, 'phases': list(PHASE_NAMES),
            'counts': compared['counts'], 'selection': ui.info(out / 'scoped-selection.json'),
            'comparison': ui.info(folder / 'comparison.json'), 'exe': selection['exe']}


def native(out, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    out.mkdir(parents=True, exist_ok=False)
    result = {'status': SCOPE, 'result': 'FAIL', 'release_ready': False,
              'final_qualification': False, 'commit': revision(), 'arch': arch}
    try:
        product, runner = build(out, arch)
        compared = ordinary.native(out / 'ui', arch, product, runner, out / 'scoped-selection.json')
        result = verify(out, arch, compared)
        return result
    except Exception:
        result['error'] = traceback.format_exc()
        raise
    finally:
        ui.save(out / 'scoped-result.json', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', choices=('x64', 'ARM64'))
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--arch', choices=('x64', 'ARM64'))
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    configure()
    if args.verify:
        assert args.arch and not args.native and not args.out
        result = verify(args.verify.resolve(), args.arch)
        ui.save(args.verify / 'scoped-replay.json', result)
    else:
        assert args.native and args.out and not args.arch
        result = native(args.out.resolve(), args.native)
    print(json.dumps(result))
