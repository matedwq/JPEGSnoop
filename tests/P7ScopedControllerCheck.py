#!/usr/bin/env python3
"""Check four controller routes against fixed first-final EXEs, never qualify a release."""
from __future__ import annotations
import argparse
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import traceback
import zipfile

import P7OrdinaryProductUi as ordinary
from P44ProductEditing import EXPECTED_QUESTION_ANSWERS, verify_editing

ui, ROOT = ordinary.ui, ordinary.ROOT
SOURCE_RUN = 49750524877
SOURCE_COMMIT = '00829f544efcfe0f548caa05d953dc423b5b84b8'
SCOPE = 'SCOPED_CONTROLLER_CHECK'
PRIMARY_PHASES = ('dirty-new-open', 'dirty-close-save')
PRIMARY_MODES = tuple(mode for phase in PRIMARY_PHASES for mode in ordinary.FINAL_PHASES[phase])
PREPARATION_MODES = ordinary.FINAL_PHASES['startup-shell']
PHASES = ('startup-shell', *PRIMARY_PHASES)
MODES = (*PREPARATION_MODES, *PRIMARY_MODES)
ARTIFACTS = {
    'x64': {
        'selected': (16979406575, 1035650, '985919f60799353e783916517b82707bc36d90308be3ef73375bcb4f52d66750'),
        'controller': (16978926478, 146791, '3a15ea112c52ad2024d0a394a0d20e3ad601598a9c47fd8357e0c0166161e216'),
        'exe': {'bytes': 2446848, 'sha256': '372132dfad92e9b9fecd2aaecf2224d80bfa0399f59991f3ab8b54c849e3f5dd'}},
    'ARM64': {
        'selected': (16977660727, 1037492, '3654700fd274b65e24f4f66515ad310bac1d12aec700636b487c841a3c058fbc'),
        'controller': (16977755415, 130891, '1a501507004dfde7b57dae0d16fe41d042a66bfbd7060a8e9e26ba494ff954bf'),
        'exe': {'bytes': 2532864, 'sha256': 'd0e0b8e7fe77e439f6e41d63c8f812a66af564cbe27c1d62bed8cef9d0fa05b1'}},
}
SUPPORT = (*ordinary.SUPPORT, 'tests/P7ScopedControllerCheck.py')


def load(path): return json.loads(path.read_bytes())
def revision(): return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()


def artifacts(folder, arch, fetch=False):
    """Verify literal ZIP bytes before reading their two fixed members."""
    identities = {}
    for role in ('selected', 'controller'):
        identifier, size, digest = ARTIFACTS[arch][role]
        directory = folder / role
        if fetch:
            directory.mkdir(parents=True)
            endpoint = f'repos/matedwq/JPEGSnoop/actions/artifacts/{identifier}'
            for name, suffix in (('api.json', ''), ('source.zip', '/zip')):
                command = ['gh', 'api', *(['--allow-escape-sequences'] if suffix else []), endpoint + suffix]
                with (directory / name).open('xb') as target, (directory / (name + '.log')).open('xb') as log:
                    result = subprocess.run(command, stdout=target, stderr=log, timeout=120)
                assert result.returncode == 0, ('fixed artifact retrieval', role, name)
        api = load(directory / 'api.json')
        assert api['id'] == identifier and api['name'] == f'final-{role}-{arch}'
        assert api['size_in_bytes'] == size and api['digest'] == 'sha256:' + digest
        assert api['workflow_run']['id'] == SOURCE_RUN and api['workflow_run']['head_sha'] == SOURCE_COMMIT
        assert api['workflow_run']['head_branch'] == 'P7_Final_Candidate' and not api['expired']
        expected_zip = {'bytes': size, 'sha256': digest}
        assert ui.info(directory / 'source.zip') == expected_zip
        names = {f'JPEGsnoop-1.8.6.9-{arch}.exe', 'candidate-selection.json'} if role == 'selected' else \
            {'NativeUiDesktopRunner.exe', 'build.log'}
        with zipfile.ZipFile(directory / 'source.zip') as archive:
            assert len(archive.infolist()) == len(names) and set(archive.namelist()) == names
            assert archive.testzip() is None
            for name in sorted(names):
                raw = archive.read(name)
                if fetch: (directory / name).write_bytes(raw)
                assert (directory / name).read_bytes() == raw
        identities[role] = {'id': identifier, 'zip': expected_zip, 'api': ui.info(directory / 'api.json')}
    selected = load(folder / 'selected/candidate-selection.json')
    assert selected['status'] == 'SELECTED_PENDING_FINAL_QUALIFICATION' and selected['release_ready'] is False
    assert selected['commit'] == SOURCE_COMMIT and selected['arch'] == arch and selected['version'] == '1.8.6.9'
    assert selected['filename'] == f'JPEGsnoop-1.8.6.9-{arch}.exe'
    assert selected['exe'] == ARTIFACTS[arch]['exe'] == ui.info(folder / 'selected' / selected['filename'])
    return identities, selected


def verify_provenance(out, arch):
    evidence = load(out / 'scoped-provenance.json')
    assert evidence['scope'] == SCOPE and evidence['release_ready'] is False
    assert evidence['candidate_source_commit'] == SOURCE_COMMIT and evidence['controller_commit'] == revision()
    assert evidence['source_run'] == SOURCE_RUN and evidence['arch'] == arch
    assert evidence['support'] == {name: ui.info(ROOT / name) for name in SUPPORT}
    inputs, selected = artifacts(out / 'fixed-inputs', arch)
    assert inputs == evidence['artifacts']
    assert (out / 'candidate-selection.json').read_bytes() == (out / 'fixed-inputs/selected/candidate-selection.json').read_bytes()
    assert ui.info(out / 'candidate-selection.json') == evidence['selection']
    assert selected['exe'] == evidence['native']['exe']
    original = out / 'build/original'
    frozen = subprocess.check_output(['git', 'archive', ui.PIN], cwd=ROOT)
    with tarfile.open(fileobj=io.BytesIO(frozen)) as archive:
        expected = {item.name: archive.extractfile(item).read() for item in archive.getmembers() if item.isfile()}
    assert load(original / 'source-manifest.json') == {name: ui.digest(raw) for name, raw in expected.items()}
    for key, name in (('source_manifest', 'source-manifest.json'), ('source_archive', 'version-only-source.tar')):
        assert ui.info(original / name) == evidence['original'][key]
    with tarfile.open(original / 'version-only-source.tar') as archive:
        actual = {item.name: archive.extractfile(item).read() for item in archive.getmembers() if item.isfile()}
    assert actual.keys() == expected.keys()
    for name, raw in expected.items():
        if name == 'source/snoop.h': raw = raw.replace(b'#define VERSION_STR _T("1.8.6.8")', b'#define VERSION_STR _T("1.8.6.9")')
        elif name == 'source/JPEGsnoop.rc': raw = raw.replace(b'1,8,6,8', b'1,8,6,9').replace(b'1.8.6.8', b'1.8.6.9')
        assert actual[name] == raw, ('oracle changed outside version declaration', name)
    assert evidence['original_source_commit'] == ui.PIN and evidence['version'] == ordinary.version_of_source() == '1.8.6.9'
    for role, image in (('original', original / 'product/JPEGsnoop.exe'), ('native', out / 'build/native/JPEGsnoop.exe')):
        assert ui.info(image) == evidence[role]['exe']
        ordinary.verify_version(image, '1.8.6.9')
        raw = image.read_bytes(); offset = struct.unpack_from('<I', raw, 60)[0]
        assert raw[:2] == b'MZ' and struct.unpack_from('<H', raw, offset + 4)[0] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
        assert evidence[role]['ordinary_executable'] and not evidence[role]['observer_additions']
    runner = out / 'fixed-inputs/controller/NativeUiDesktopRunner.exe'
    assert ui.info(runner) == evidence['desktop_runner'] == ui.info(out / 'build/NativeUiDesktopRunner.exe')
    return evidence


def check_mode(folder, report, mode, executable, desktop):
    from PIL import Image
    assert report['status'] == 'OBSERVED' and report['schema'] == ordinary.SCHEMA and report['scope'] == ordinary.SCOPE
    assert report['mode'] == mode and report['exe'] == executable
    assert report['exit_code'] == (2 if mode == 'first-run-decline' else 0)
    assert report['actual_dpi_required'] == 96 and report['profile_restored'] and report['default_directory_restored']
    assert not (folder / 'stdout.log').read_bytes() and not (folder / 'stderr.log').read_bytes()
    backend = report['external_capture']
    assert backend['backend'] == ordinary.SCOPE and backend['no_product_observer'] and backend['no_PrintWindow']
    assert backend['desktop'] == desktop['created'] and backend['raw_flags'] == ordinary.FLAGS
    assert backend['static_postpaint_settle_seconds'] == ordinary.STATIC_POSTPAINT_SETTLE_SECONDS
    assert report['external_environment_preparation'] and all(row['phase'] == 'ordinary_initial_focus_only' and row['focus_preserved']
        for row in report['external_environment_preparation'])
    ordinary.verify_scenes(folder, report)
    if mode in PRIMARY_MODES:
        verify_editing(folder, report, None)  # These four modes contain no physical file drop.
    for attempts in report.get('common_dialog_readiness', {}).values():
        assert len(attempts) >= 3
        rows = [(sample['before'], (folder / sample['file']).read_bytes(), sample['after']) for sample in attempts]
        assert rows[-3] == rows[-2] == rows[-1] and rows[-1][0] == rows[-1][2]
    pixels = {}
    for name, record in report['states'].items():
        assert record['state']['desktop_surface'] == backend['surface'] and len(record['samples']) == 3
        raw = []
        for sample in record['samples']:
            value = (folder / sample['file']).read_bytes()
            ordinary.verify_surface(value, record['state'])
            assert ui.digest(value) == sample['raw'] and sample['before'] == sample['after'] == record['state']
            raw.append(value)
        assert raw[0] == raw[1] == raw[2]
        width, height, _ = ordinary.decode(raw[0])
        with Image.open(folder / (name + '.png')) as image:
            assert image.mode == 'RGB' and image.size == (width, height) and image.tobytes() == raw[0][20:]
        pixels[name] = ui.digest(raw[0])
    if (folder / 'outputs').exists():
        assert {p.name for p in (folder / 'outputs').iterdir()} == set(report['outputs'])
    else: assert not report['outputs']
    for name, expected in report['outputs'].items(): assert ui.info(folder / 'outputs' / name) == expected
    return pixels


def compare(out, arch):
    result = {'status': SCOPE, 'result': 'FAIL', 'release_ready': False, 'final_qualification': False,
        'arch': arch, 'candidate_source_commit': SOURCE_COMMIT, 'controller_commit': revision(),
        'phases': list(PHASES), 'primary_editing_modes': list(PRIMARY_MODES),
        'preparation_modes': list(PREPARATION_MODES), 'actual_dpi': 96,
        'comparison': 'EXACT_FULL_RGB_AND_APPLICATION_OBSERVATIONS', 'differences': [],
        'shell_preparatory_diagnostic_differences': [],
        'counts': {'primary_editing_modes': 0, 'preparation_modes': 0, 'strict_states': 0,
                   'shell_preparatory_states': 0, 'question_dismissals': 0}}
    try:
        evidence = verify_provenance(out, arch)
        execution = load(out / 'scoped-execution.json')
        assert execution['status'] == SCOPE and execution['release_ready'] is False and not execution['failures']
        assert len(PRIMARY_MODES) == 4 and len(PREPARATION_MODES) == 6
        assert sum(len(EXPECTED_QUESTION_ANSWERS[mode]) for mode in PRIMARY_MODES) == 10
        fixtures = None
        for phase in PHASES:
            desktop = ui.verify_desktop(out / ('desktop-' + phase + '.jsonl'))
            environment = load(out / ('environment-' + phase + '.json'))
            assert environment['arch'] == arch and environment['phase'] == phase and environment['expected_dpi'] == 96
            assert environment['modes'] == list(ordinary.FINAL_PHASES[phase]) and not environment['failures']
            assert environment['caret_restored'] and environment['cursor_restored'] and environment['caret_set_succeeded']
            assert environment['caret_requested'] == environment['caret_during'] == ui.CARET_INTERVAL
            if fixtures is None: fixtures = environment['fixtures']
            assert environment['fixtures'] == fixtures
            for mode in ordinary.FINAL_PHASES[phase]:
                reports = [load(out / role / mode / 'report.json') for role in ('original', 'native')]
                images = [check_mode(out / role / mode, report, mode, evidence[role]['exe'], desktop)
                          for role, report in zip(('original', 'native'), reports)]
                left, right = reports
                assert left['inputs'] == right['inputs'] == fixtures and set(left['states']) == set(right['states'])
                for key in ('exit_code', 'inputs', 'actual_dpi_required', 'profile_before', 'profile_after', 'outputs',
                            'database_before', 'database_after', 'application_results'):
                    if left[key] != right[key]: result['differences'].append({'mode': mode, 'property': key})
                for name in left['states']:
                    # This is the existing final-gate classification, limited
                    # to actual Shell surfaces in its two preparatory modes.
                    # Every editing state and every hot A/B pair stays exact.
                    cold_shell = mode in ui.SHELL_PREPARATIONS and \
                        ui.is_shell_dialog(left['states'][name]['state']) and ui.is_shell_dialog(right['states'][name]['state'])
                    differences = result['shell_preparatory_diagnostic_differences'] if cold_shell else result['differences']
                    if ui.contract(left['states'][name]['state'], True) != ui.contract(right['states'][name]['state'], False):
                        differences.append({'mode': mode, 'state': name, 'property': 'complete-control-state'})
                    first, second = (out / role / mode / report['states'][name]['samples'][0]['file']
                                     for role, report in zip(('original', 'native'), reports))
                    if first.read_bytes() != second.read_bytes(): differences.append({
                        'mode': mode, 'state': name, 'property': 'complete-RGB', 'original': images[0][name], 'native': images[1][name]})
                    result['counts']['shell_preparatory_states' if cold_shell else 'strict_states'] += 1
                for name in left['outputs']:
                    if (out / 'original' / mode / 'outputs' / name).read_bytes() != (out / 'native' / mode / 'outputs' / name).read_bytes():
                        result['differences'].append({'mode': mode, 'property': 'exact-output', 'file': name})
                result['counts']['primary_editing_modes' if mode in PRIMARY_MODES else 'preparation_modes'] += 1
                result['counts']['question_dismissals'] += sum(len(report.get('question_dismissals', {})) for report in reports)
        # Reuse the unchanged full-gate original A/A and native B/B literal
        # checks. The loop above separately requires both hot A/B pairs.
        result['shell_fixed_controls'] = ui.shell_controls(out)
        assert result['counts']['primary_editing_modes'] == 4 and result['counts']['preparation_modes'] == 6
        assert result['counts']['question_dismissals'] == 20
        assert not result['differences'], result['differences']
        result['result'] = 'PASS'
    except Exception:
        result['error'] = traceback.format_exc()
        raise
    finally: ui.save(out / 'scoped-comparison.json', result)
    return result


def native(out, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
    out.mkdir(parents=True, exist_ok=False)
    inputs, selected = artifacts(out / 'fixed-inputs', arch, fetch=True)
    original, provenance = ordinary.build_original(out, arch)
    directory = out / 'build/native'; directory.mkdir()
    candidate = directory / 'JPEGsnoop.exe'
    shutil.copyfile(out / 'fixed-inputs/selected' / selected['filename'], candidate)
    shutil.copyfile(out / 'fixed-inputs/selected/candidate-selection.json', out / 'candidate-selection.json')
    runner = out / 'build/NativeUiDesktopRunner.exe'
    shutil.copyfile(out / 'fixed-inputs/controller/NativeUiDesktopRunner.exe', runner)
    ui.save(out / 'scoped-provenance.json', {'scope': SCOPE, 'release_ready': False, 'source_run': SOURCE_RUN,
        'candidate_source_commit': SOURCE_COMMIT, 'controller_commit': revision(), 'arch': arch, 'version': '1.8.6.9',
        'original_source_commit': ui.PIN, 'original': provenance, 'artifacts': inputs,
        'native': {'exe': ui.info(candidate), 'ordinary_executable': True, 'observer_additions': False},
        'selection': ui.info(out / 'candidate-selection.json'), 'desktop_runner': ui.info(runner),
        'support': {name: ui.info(ROOT / name) for name in SUPPORT}})
    verify_provenance(out, arch)
    failures = []
    for phase in PHASES:
        try:
            ui.run([runner, out / ('desktop-' + phase + '.jsonl'), '600', '--', sys.executable,
                    ROOT / 'tests/P7OrdinaryProductUi.py', '--observe-pair', original, candidate,
                    '--out', out, '--arch', arch, '--phase', phase], out / ('observe-' + phase + '.log'), 630)
        except Exception: failures.append({'phase': phase, 'error': traceback.format_exc()})
    ui.save(out / 'scoped-execution.json', {'status': SCOPE, 'release_ready': False, 'failures': failures})
    result = compare(out, arch)
    assert not failures, failures
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', choices=ARTIFACTS)
    parser.add_argument('--verify', type=Path)
    parser.add_argument('--arch', choices=ARTIFACTS)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args(); ordinary.configure()
    if args.verify:
        assert args.arch
        result = compare(args.verify.resolve(), args.arch)
    else:
        assert args.native and args.out
        result = native(args.out.resolve(), args.native)
    print(json.dumps(result))
