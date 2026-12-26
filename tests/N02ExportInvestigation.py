#!/usr/bin/env python3
"""Resource-fix investigation: exact functional evidence, never runtime admission.

The old runtime qualification and its failed AMD64 observation remain immutable.
This driver builds a new LTCG product, exercises unchanged public-GUI observers
and replays their evidence. No old PGO decision applies to the rebuilt product.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

import N02QualifiedCandidate as qualified
import N02RuntimeQualification as runtime
import N02StableComparison as direct
import P6NativeProductPgo as p6
import P7HistoricalContracts as contracts
import P7ProductBatch as batch
import P7ThreeWayProduct as three

ROOT = Path(__file__).resolve().parents[1]
PARENT = 'f699eb94926bea73873c94bffeaba0fbd0c8c8e1'
POLICY = 'N02-EXPORT-RESOURCE-INVESTIGATION-1'
PRODUCTION = {'source/JpegCarver.cpp', 'source/SafeExport.h'}
ADDITIONS = {
    'tests/JpegCarverStreamRegression.cpp', 'tests/SafeExportFailureRegression.cpp',
    'tests/N02ExportInvestigation.py',
    '.github/workflows/n02-export-investigation.yml',
    '.github/workflows/n02-arm64-selected-qualification.yml',
}
MODES = p6.MODES
REPEATS = {'jpeg-1': 1, 'jpeg-128': 4, 'jpeg-repair-4': 1, 'mixed-repair-4': 1}
ROLES = ('reference', 'candidate')
BUILD_FILES = ('restore.log', 'OFF-configure.log', 'OFF-build.log', 'OFF-commands.txt',
               'OFF-dependencies.txt', 'OFF-responses.txt', 'OFF-compiler.json',
               'OFF-inputs.json', 'OFF-product.map', 'controller-build.log',
               'resource-admission.json', 'resource-admission.imports.txt')


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def scope():
    changes = {}
    for row in subprocess.check_output(
            ['git', 'diff', '--name-status', PARENT, 'HEAD'], cwd=ROOT, text=True).splitlines():
        status, name = row.split('\t')
        assert name in PRODUCTION | ADDITIONS | {'docs/N0_2_VALIDATION_CONTRACT.md'}, row
        assert status == ('A' if name in ADDITIONS else 'M'), row
        changes[name] = status
    assert set(changes) == PRODUCTION | ADDITIONS | {'docs/N0_2_VALIDATION_CONTRACT.md'}, changes
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--'], cwd=ROOT, check=True)
    return {'parent': PARENT, 'commit': runtime.revision(), 'changes': changes,
            'production': {name: batch.info(ROOT / name) for name in sorted(PRODUCTION)},
            'existing_observers_and_oracles_unchanged': True}


def module_tests(out, arch):
    """Same production harness before/after, with real Windows CRT exhaustion."""
    source = scope()
    if os.name == 'nt':
        assert os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    out.mkdir(parents=True, exist_ok=False)
    before = out / 'before-source'
    before.mkdir()
    archive = out / 'before-source.tar'
    p6.run(['git', 'archive', '--format=tar', '--output=' + str(archive), PARENT, 'source'],
           out / 'archive.log')
    with tarfile.open(archive) as stream:
        stream.extractall(before, filter='data')
    executable_suffix = '.exe' if os.name == 'nt' else ''
    avx_objects = {}

    def compile_tool(name, source_root, files, defines=(), link_options=()):
        directory = out / 'bin' / name
        directory.mkdir(parents=True)
        executable = directory / (name + executable_suffix)
        if os.name == 'nt':
            base = ['cl', '/nologo', '/std:c++17', '/O2', '/EHsc', '/MT',
                    '/W4', '/WX', '/utf-8', '/permissive-', '/D_CRT_SECURE_NO_WARNINGS']
            objects = []
            if arch == 'x64' and any('JpegCarver' in str(path) or 'JpegReader' in str(path) for path in files):
                key = str(source_root)
                if key not in avx_objects:
                    target = directory / 'avx2.obj'
                    p6.run(base + ['/arch:AVX2', '/c', source_root / 'source/JpegAvx2.cpp',
                                   '/Fo' + str(target)], directory / 'avx2-build.log')
                    avx_objects[key] = target
                objects.append(avx_objects[key])
            command = base + ['/I' + str(source_root / 'source'),
                              *('/D' + define for define in defines),
                              '/Fo' + str(directory) + os.sep, '/Fe' + str(executable),
                              *files, *objects, *link_options]
        else:
            command = ['g++', '-std=c++17', '-O2', '-pthread', '-Wall', '-Wextra', '-Werror',
                       '-I', source_root / 'source', *('-D' + define for define in defines),
                       *files, *link_options, '-o', executable]
        p6.run(command, directory / 'build.log')
        return executable

    stream_images = {}
    for name, tree in [('original', before), ('fixed', ROOT)]:
        stream_images[name] = compile_tool('stream-' + name, tree,
            [tree / 'source/JpegCarver.cpp', ROOT / 'tests/JpegCarverStreamRegression.cpp'])
        command = [stream_images[name], '--out', out / name, '--expect', name]
        if os.name == 'nt':
            command.append('--require-windows-pressure')
        if name == 'fixed':
            command += ['--reference', out / 'original']
        p6.run(command, out / (name + '.log'))
    original, fixed = (load(out / role / 'result.json') for role in ('original', 'fixed'))
    for role, result in [('original', original), ('fixed', fixed)]:
        assert result['schema'] == 'JPEG-CARVER-STREAM-REGRESSION-1' and result['status'] == 'PASS'
        assert result['expectation'] == role and result['release_ready'] is False
        assert result['historical_failure_cause_confirmed'] is False
        assert result['fixture_count'] == 9 and result['route_count'] == 27 and result['case_export_count'] == 426
    assert fixed['reference_compared'] and fixed['workers'] == 128
    assert fixed['worker_test'] == 'PASS_128_SYNCHRONIZED_WORKERS'
    assert original['workers'] == 0 and original['worker_test'] == 'NOT_RUN_ORIGINAL_NEGATIVE_CONTROL'
    assert batch.manifest(out / 'original/fixtures') == batch.manifest(out / 'fixed/fixtures')
    assert batch.manifest(out / 'original/cases') == batch.manifest(out / 'fixed/cases')
    if os.name == 'nt':
        assert original['pressure']['status'] == 'PASS_ORIGINAL_FOUR_STREAM_NEGATIVE_CONTROL'
        assert fixed['pressure']['status'] == 'PASS_THREE_FREE_CRT_STREAMS'
        assert fixed['failure_diagnostics']['status'] == 'PASS_TWO_FREE_CRT_STREAMS_REPORT_EMFILE'
        assert original['pressure']['crt_limit'] == fixed['pressure']['crt_limit'] == 512
        assert original['pressure']['free_streams'] == fixed['pressure']['free_streams'] == 3
        assert fixed['failure_diagnostics']['free_streams'] == 2
    else:
        assert original['pressure']['status'] == fixed['pressure']['status'] == 'UNAVAILABLE_NON_WINDOWS'
    for name in ('SafeExportSmoke', 'SafeExportRecoveryRegression', 'SafeExportFailureRegression'):
        executable = compile_tool(name, ROOT, [ROOT / 'tests' / (name + '.cpp')])
        p6.run([executable], out / (name + '.log'))
    reader = compile_tool('JpegReaderMemchrSmoke', ROOT, [ROOT / 'tests/JpegReaderMemchrSmoke.cpp'])
    reader_work = out / 'reader'
    reader_work.mkdir()
    p6.run([reader, reader_work], out / 'reader.log')
    clis = {}
    for name, tree, indexed in [('old', before, False), ('new', ROOT, False), ('indexed', ROOT, True)]:
        files = [tree / 'source/JpegCarver.cpp', ROOT / 'tests/JpegCarverCli.cpp']
        if indexed:
            files.append(tree / 'source/UnifiedSignatureScanner.cpp')
        clis[name] = compile_tool('jpeg-' + name, tree, files, ['UNIFIED_SCAN_CLI'] if indexed else [])
    p6.run([sys.executable, '-B', ROOT / 'tests/JpegEntropyMemchrRegression.py',
            '--cli', clis['new'], '--indexed-cli', clis['indexed'], '--baseline-cli', clis['old'],
            '--report', out / 'entropy.json'], out / 'entropy.log')
    bounded = [sys.executable, '-B', ROOT / 'tests/JpegBoundedPartialRegression.py',
               '--cli', clis['new'], '--indexed-cli', clis['indexed'], '--report', out / 'bounded.json']
    if os.name != 'nt':
        fault = compile_tool('jpeg-fault', ROOT,
            [ROOT / 'source/JpegCarver.cpp', ROOT / 'tests/JpegCarverCli.cpp'],
            ['JPEG_BOUNDED_WRAP_LINK'], ['-Wl,--wrap=link'])
        bounded += ['--fault-cli', fault]
    p6.run(bounded, out / 'bounded.log')
    if os.name != 'nt':
        # The existing driver compiles C++14 and injects real fread/allocation
        # failures; the Windows full product separately covers decoder routes.
        p6.run([sys.executable, '-B', ROOT / 'tests/JpegRecoveryRegressionSmoke.py'],
               out / 'recovery-io-faults.log')
    assert scope() == source
    proof = {'schema': POLICY, 'status': 'PASS_RESOURCE_MODULE_REGRESSIONS',
             'commit': runtime.revision(), 'source': source, 'platform': os.name, 'arch': arch,
             'original': original, 'fixed': fixed,
             'case_files': batch.manifest(out / 'fixed/cases'),
             'entropy': load(out / 'entropy.json'), 'bounded': load(out / 'bounded.json'),
             'windows_crt_pressure_executed': os.name == 'nt',
             'historical_failure_cause_confirmed': False, 'release_ready': False}
    batch.save(out / 'module-replay.json', proof)
    return proof


def build(out, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    source = scope()
    out.mkdir(parents=True, exist_ok=False)
    p6.run(['pwsh', '-NoProfile', '-File', ROOT / 'Restore_WebP.ps1', '-Platform', arch],
           out / 'restore.log')
    exe, _, _ = p6.build_mode(out, 'OFF', out / 'unused.pgd', ROOT, arch)
    shutil.copyfile(exe, out / 'candidate.exe')
    p6.run(['cl', '/nologo', '/std:c++latest', '/EHsc', '/MT', '/W4', '/WX',
            '/utf-8', '/permissive-', ROOT / 'tests/NativeUiDesktopRunner.cpp',
            'user32.lib', '/Fo' + str(out / 'controller.obj'),
            '/Fe' + str(out / 'controller.exe'), '/link', '/SUBSYSTEM:CONSOLE'],
           out / 'controller-build.log')
    from P7OrdinaryProductUi import verify_version
    verify_version(out / 'candidate.exe', '1.8.6.9.1')
    from P44NativeProductResources import inspect
    inspect(out / 'candidate.exe', arch, out / 'resource-admission.json')
    evidence = {name: batch.info(out / name) for name in BUILD_FILES}
    receipt = {'schema': POLICY, 'status': 'BUILT_DIAGNOSTIC_LTCG', 'arch': arch,
               'source': source, 'commit': runtime.revision(), 'mode': 'LTCG',
               'unused_profile_database': str(out / 'unused.pgd'),
               'exe': batch.info(out / 'candidate.exe'),
               'controller': batch.info(out / 'controller.exe'),
               'controller_source': batch.info(ROOT / 'tests/NativeUiDesktopRunner.cpp'),
               'evidence': evidence, 'release_ready': False, 'runtime_qualified': False}
    batch.save(out / 'build-receipt.json', receipt)
    assert scope() == source
    return receipt


def verify_binding(folder, arch):
    receipt = load(folder / 'build-receipt.json')
    assert receipt['schema'] == POLICY and receipt['status'] == 'BUILT_DIAGNOSTIC_LTCG'
    assert receipt['arch'] == arch and receipt['commit'] == runtime.revision()
    assert receipt['source'] == scope() and receipt['mode'] == 'LTCG'
    assert receipt['release_ready'] is False and receipt['runtime_qualified'] is False
    assert receipt['exe'] == batch.info(folder / 'candidate.exe')
    assert receipt['controller'] == batch.info(folder / 'controller.exe')
    assert receipt['controller_source'] == batch.info(ROOT / 'tests/NativeUiDesktopRunner.cpp')
    assert receipt['evidence'] == {name: batch.info(folder / 'build' / name) for name in BUILD_FILES}
    p6.retained_profile_link_options(folder / 'build', 'OFF', arch, receipt['unused_profile_database'])
    assert batch.info(folder / 'reference.exe') == direct.IDENTITIES[arch]['reference']
    from BinarySizeAudit import inspect
    from P7OrdinaryProductUi import verify_version
    for role, version in [('reference', '1.8.6.9'), ('candidate', '1.8.6.9.1')]:
        image = folder / (role + '.exe')
        verify_version(image, version)
        assert inspect(image)['machine'] == {'x64': 0x8664, 'ARM64': 0xaa64}[arch]
    # Recompute embedded resource identity from the actual PE on Linux too.
    from P121UiResourceBaseline import pe_resources
    from P44NativeProductResources import info as raw_info
    resources = pe_resources((folder / 'candidate.exe').read_bytes())
    origins = load(ROOT / 'source/native_ui/ResourceOrigins.json')
    expected = {(row['type'], row['id'], row['language']):
                {'bytes': row['bytes'], 'sha256': row['sha256']} for row in origins['resources']}
    actual = {tuple(keys): raw_info(value) for keys, value, _ in resources if keys[0] not in (16, 24)}
    assert actual == expected
    assert all(codepage == 0 for keys, _, codepage in resources if keys[0] not in (16, 24))
    admission = load(folder / 'build/resource-admission.json')
    assert admission['status'] == 'PASS' and admission['arch'] == arch
    assert admission['scope'] == 'EXECUTABLE_BUILD_ADMISSION_ONLY'
    assert admission['exe'] == receipt['exe'] and admission['preserved_templates'] == len(expected)
    manifests = [value for keys, value, _ in resources if keys[0] == 24]
    assert len(manifests) == 1 and admission['embedded_manifest'] == manifests[0].decode('utf-8-sig')
    import xml.etree.ElementTree as ET
    application_manifest = ET.fromstring(manifests[0])
    for setting in ('dpiAware', 'longPathAware'):
        assert [node.text for node in application_manifest.iter() if node.tag.rsplit('}', 1)[-1] == setting] == ['true']
    imports = (folder / 'build/resource-admission.imports.txt').read_text(encoding='utf-8')
    libraries = sorted(set(re.findall(r'^\s+([\w.\-]+\.dll)\s*$', imports, re.M | re.I)))
    assert libraries and libraries == admission['imports']
    assert not re.search(r'(?:mfc|atl|msvcp|vcruntime|ucrtbase|api-ms-win-crt|libwebp)', '\n'.join(libraries), re.I)
    assert set(batch.manifest(folder)) == {
        'candidate.exe', 'reference.exe', 'controller.exe', 'build-receipt.json',
        *('build/' + name for name in BUILD_FILES)}
    return {role: batch.info(folder / (role + '.exe')) for role in ROLES}


def bind(out, build_folder, reference, arch):
    folder = out / 'binding'
    (folder / 'build').mkdir(parents=True)
    for name in ('candidate.exe', 'controller.exe', 'build-receipt.json'):
        shutil.copyfile(build_folder / name, folder / name)
    for name in BUILD_FILES:
        shutil.copyfile(build_folder / name, folder / 'build' / name)
    shutil.copyfile(reference, folder / 'reference.exe')
    return verify_binding(folder, arch)


def functional(out, arch, images, report):
    blobs = out / 'blobs'
    blobs.mkdir()
    cases = three.fixtures(out / 'inputs', False)
    assert len(cases) == 49
    for case in cases:
        source = case['source']
        state = direct.case_metadata(case)
        state['inputs'] = batch.retain(source, blobs)
        folder = out / 'functional' / case['label']
        folder.mkdir(parents=True)
        for role in ROLES:
            batch.invoke(out / 'binding/controller.exe', out / 'binding' / (role + '.exe'),
                         source, out / 'owned-work', folder / role, blobs,
                         diagnostic_cohort=contracts.diagnostic_cohort(case), **case['options'])
            if case['kind'] == 'repair' and case['mode'] == 'standalone':
                batch.invoke(out / 'binding/controller.exe', out / 'binding' / (role + '.exe'),
                             source, out / 'owned-work', folder / (role + '-repeat'), blobs,
                             preserve_outputs=True, **case['options'])
            assert batch.manifest(source) == state['inputs']
        state['result'] = qualified.verify_case(folder, state, arch, images, blobs)
        report['functional'][case['label']] = state
        batch.save(out / 'report.json', report)
        print('Resource-fix direct Stable', arch, case['label'], 'PASS', flush=True)


def frozen_observation(folder, image, fixture, workers, repair, blobs):
    observed = runtime.frozen.observation(folder, image, fixture, workers, repair)
    text = (folder / 'complete-log.txt').read_text(encoding='utf-8')
    expected = (f"Batch workers: requested {workers}, started {min(workers, fixture['input_count'])}, "
                f"input files {fixture['input_count']}")
    assert [line for line in text.splitlines() if line.startswith('Batch workers:')] == [expected]
    assert 'Batch processing started...' in text and 'Batch processing complete' in text
    assert 'Batch processing failed:' not in text and 'Batch processing stopped:' not in text
    assert observed['exports'] and not any(
        Path(name).name.lower().startswith('.jpegsnoop.writing.')
        for name in list(observed['exports']) + list(observed['logs']))
    for entry in observed['exports'].values():
        three.bytes_for(blobs, entry)
    return observed


def frozen_checks(out, corpus, images, report):
    fixture = runtime.corpus(corpus)
    for mode, kind, workers, repair in MODES:
        rows = []
        report['frozen'][mode] = rows
        expected = None
        for repeat in range(REPEATS[mode]):
            # A fixed four-pair 128-worker stress plan, not a speed experiment.
            order = ROLES if repeat % 2 == 0 else ROLES[::-1]
            for role in order:
                folder = out / 'frozen' / mode / (str(repeat) + '-' + role)
                try:
                    observed = p6.invoke(out / 'binding/controller.exe',
                                         out / 'binding' / (role + '.exe'), corpus / kind,
                                         fixture[kind], out / 'owned-work', folder, workers, repair)
                finally:
                    # Preserve actual partial bytes even if the product fails;
                    # the original exception still fails this fixed trial.
                    if (out / 'owned-work/exports').is_dir():
                        retained = batch.retain(out / 'owned-work/exports', out / 'blobs')
                        batch.save(folder / 'retained-exports.json', retained)
                        if (folder / 'observation.json').is_file():
                            receipt = load(folder / 'observation.json')
                            recorded = receipt.get('exports' if receipt['status'] == 'PASS' else 'partial_exports')
                            if recorded is not None:
                                assert retained == recorded
                assert retained == observed['exports']
                verified = frozen_observation(folder, images[role], fixture[kind], workers, repair, out / 'blobs')
                assert verified == {key: value for key, value in observed.items() if key != 'desktop'}
                comparable = p6.comparable(verified)
                if expected is None:
                    expected = comparable
                assert comparable == expected, ('changed frozen outputs/reports', mode, repeat, role)
                rows.append({'repeat': repeat, 'role': role,
                             'observation': batch.info(folder / 'observation.json')})
                batch.save(out / 'report.json', report)
                print('Resource-fix frozen outputs', mode, repeat, role, 'PASS', flush=True)
    assert runtime.corpus(corpus) == fixture


def collect(out, build_folder, reference, corpus, arch):
    assert os.name == 'nt' and os.environ.get('RUNNER_ARCH', '').upper() == arch.upper()
    source = scope()
    runtime.corpus(corpus)
    out.mkdir(parents=True, exist_ok=False)
    images = bind(out, build_folder, reference, arch)
    report = {'schema': POLICY, 'status': 'RUNNING', 'arch': arch,
              'commit': runtime.revision(), 'source': source,
              'stable_commit': direct.STABLE, 'executables': images,
              'binding': batch.manifest(out / 'binding'),
              'fixture_manifest': runtime.CORPUS_IDENTITY,
              'corpus_origin': runtime.CORPUS_ORIGIN,
              'modes': [list(mode) for mode in MODES], 'repeats': REPEATS,
              'functional': {}, 'frozen': {}, 'release_ready': False,
              'runtime_qualified': False, 'timing_comparison_claimed': False,
              'historical_failure': {'run': 51898830064, 'arch': 'x64',
                  'case': 'jpeg-128/b-1-p2-s0', 'cause_proven_by_this_stage': False}}
    batch.save(out / 'report.json', report)
    functional(out, arch, images, report)
    frozen_checks(out, corpus, images, report)
    report['status'] = 'PASS_RESOURCE_FIX_FUNCTIONAL_AND_FROZEN_OUTPUTS'
    batch.save(out / 'report.json', report)
    return replay(out, corpus, arch)


def replay(out, corpus, arch):
    images = verify_binding(out / 'binding', arch)
    fixture = runtime.corpus(corpus)
    report = load(out / 'report.json')
    assert report['schema'] == POLICY and report['status'] == 'PASS_RESOURCE_FIX_FUNCTIONAL_AND_FROZEN_OUTPUTS'
    assert report['source'] == scope() and report['commit'] == runtime.revision()
    assert report['arch'] == arch and report['stable_commit'] == direct.STABLE
    assert report['executables'] == images and report['binding'] == batch.manifest(out / 'binding')
    assert report['fixture_manifest'] == runtime.CORPUS_IDENTITY
    assert report['corpus_origin'] == runtime.CORPUS_ORIGIN
    assert report['modes'] == [list(mode) for mode in MODES] and report['repeats'] == REPEATS
    for key in ('release_ready', 'runtime_qualified', 'timing_comparison_claimed'):
        assert report[key] is False
    assert report['historical_failure'] == {'run': 51898830064, 'arch': 'x64',
        'case': 'jpeg-128/b-1-p2-s0', 'cause_proven_by_this_stage': False}
    with tempfile.TemporaryDirectory() as temporary:
        cases = three.fixtures(Path(temporary) / 'inputs', False)
        assert len(cases) == 49 and set(report['functional']) == {case['label'] for case in cases}
        for case in cases:
            state = report['functional'][case['label']]
            assert state['inputs'] == batch.manifest(case['source'])
            assert all(state[key] == value for key, value in direct.case_metadata(case).items())
            assert state['result'] == qualified.verify_case(
                out / 'functional' / case['label'], state, arch, images, out / 'blobs')
    worker_comparisons = 0
    for old_role, first, last in three.worker_pairs(report['functional']):
        if old_role != 'candidate':
            continue
        for role in ROLES:
            assert report['functional'][first]['result']['inventories'][role] == report['functional'][last]['result']['inventories'][role]
            worker_comparisons += 1
    assert set(report['frozen']) == {mode[0] for mode in MODES}
    observations = 0
    for mode, kind, workers, repair in MODES:
        expected = None
        plan = [(repeat, role) for repeat in range(REPEATS[mode])
                for role in (ROLES if repeat % 2 == 0 else ROLES[::-1])]
        assert [(row['repeat'], row['role']) for row in report['frozen'][mode]] == plan
        for row in report['frozen'][mode]:
            folder = out / 'frozen' / mode / (str(row['repeat']) + '-' + row['role'])
            assert row['observation'] == batch.info(folder / 'observation.json')
            observed = frozen_observation(folder, images[row['role']], fixture[kind], workers, repair, out / 'blobs')
            assert load(folder / 'retained-exports.json') == observed['exports']
            comparable = p6.comparable(observed)
            if expected is None:
                expected = comparable
            assert comparable == expected, (mode, row['repeat'], row['role'])
            observations += 1
    assert observations == 14
    return {'status': 'PASS_RESOURCE_FIX_FUNCTIONAL_EVIDENCE_REPLAY', 'schema': POLICY,
            'arch': arch, 'commit': runtime.revision(), 'executables': images,
            'functional_cases': 49, 'worker_comparisons': worker_comparisons,
            'frozen_observations': observations, 'frozen_modes': 4,
            'jpeg_128_observations_per_product': 4, 'fixture_manifest': runtime.CORPUS_IDENTITY,
            'report': batch.info(out / 'report.json'), 'release_ready': False,
            'runtime_qualified': False, 'timing_comparison_claimed': False,
            'old_pgo_qualification_applies': False,
            'remaining': ['fresh-profile-and-four-mode-runtime', 'exact-ui-on-new-binary',
                          'original-native-ownership-stop', 'cross-architecture', 'owner-dpi']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['scope', 'module-tests', 'build', 'collect', 'replay'])
    parser.add_argument('--arch', choices=['x64', 'ARM64'], default='x64')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--build', type=Path)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--corpus', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    for key in ('out', 'build', 'reference', 'corpus', 'report'):
        if getattr(args, key) is not None:
            setattr(args, key, getattr(args, key).resolve())
    if args.action == 'scope':
        result = scope()
    elif args.action == 'module-tests':
        assert args.out
        result = module_tests(args.out, args.arch)
    elif args.action == 'build':
        assert args.out
        result = build(args.out, args.arch)
    elif args.action == 'collect':
        assert args.out and args.build and args.reference and args.corpus
        result = collect(args.out, args.build, args.reference, args.corpus, args.arch)
    else:
        assert args.out and args.corpus
        result = replay(args.out, args.corpus, args.arch)
    if args.report:
        batch.save(args.report, result)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
