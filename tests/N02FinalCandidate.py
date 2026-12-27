#!/usr/bin/env python3
"""Join the final 1.8.6.9.1 gates for two exact ordinary products. No publishing."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

import NativeApplicationQualification as ownership
import N02FreshRuntime as fresh
import N02ReleasePreparation as pe
import N02RetainedEvidence as evidence
import N02RetainedFunctional as functional
import N02RetainedRuntime as runtime
import N02RetainedUi as ui
import N02ShellNavigation as navigation
import N02VersionPolicy as version
import P7BatchComposite as composite
import P7ShellIconException as shell
import P7ThreeWayProduct as three
from P7ProductBatch import info, manifest, save

ROOT = evidence.ROOT
VERSION = '1.8.6.9.1'
PUBLIC = {'x64': 'AMD64', 'ARM64': 'ARM64'}
PGO = {
    'x64': {'bytes': 2330624, 'sha256': '2a0484f0e4f5827f548c7480ccf41f927e49d7c73ad2067cd036e01b4d016765'},
    'ARM64': {'bytes': 2366976, 'sha256': '74dc9188ea84bb85e0fe5f1a5ffa7214198db673a6b222708429cfc50e145a55'},
}
CLEAN = {'bytes': 63657, 'sha256': '40241c6f441562b4fd8e73093476871e72261205c3f32949811e234e158ba22c'}
SOURCE = {'bytes': 1503268, 'sha256': '373b7cfa8f7cdc8103bc1bc68e4ca5c14eff79356feac912f2221a6504180d8e'}
ARCHIVE = f'JPEGsnoop-{VERSION}-source.zip'
STATUS = 'AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI'
R5_PASS = 'PASS_NATIVE_R5_CROSS_ARCHITECTURE'
FUNCTIONAL_PASS = 'PASS_FINAL_STABLE_AND_HISTORICAL_CROSS'
OWNER_FILES = ('tests/CheckOwnerDpi.ps1', 'docs/OWNER_DPI_CHECK_RU.md')
load = evidence.load


def context():
    run = evidence.run_identity()
    assert run['commit'] == os.environ['GITHUB_SHA']
    assert os.environ['GITHUB_REF'] == 'refs/heads/RC_1_8_6_9_1_Final'
    return run


def exe_name(arch):
    return version.filename(VERSION, arch)


def inspect(image, arch):
    assert info(image) == PGO[arch], ('unexpected executable', arch)
    value = pe.inspect(image, PUBLIC[arch])
    assert value['filename'] == exe_name(arch) and value['text_version'] == VERSION
    assert value['numeric_version'] == list(version.numeric_version(VERSION))
    assert value['identity'] == PGO[arch]
    return value


def write_zip(path, entries):
    with zipfile.ZipFile(path, 'x') as archive:
        for name, payload in sorted(entries.items()):
            item = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            item.external_attr = 0o100644 << 16
            archive.writestr(item, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def check_zip(path, files):
    with zipfile.ZipFile(path) as archive:
        assert archive.namelist() == sorted(files), ('archive inventory', path)
        for item in archive.infolist():
            assert item.external_attr >> 16 == 0o100644
            assert evidence.raw_info(archive.read(item)) == files[item.filename], item.filename


def clean_files(path):
    assert info(path) == CLEAN
    value = load(path)
    assert value['commit'] == evidence.PRODUCER['commit'] and value['source']['parent'] == fresh.PARENT
    assert value['archive'] == SOURCE and value['version'] == VERSION
    fresh.verify_clean_manifest(value, value['source'])
    return {name: {key: row[key] for key in ('bytes', 'sha256')} for name, row in value['files'].items()}


def rebuild_source(folder):
    files = clean_files(folder / 'clean-source-manifest.json')
    assert evidence.git('rev-parse', pe.STABLE + '^{tree}') == fresh.STABLE_TREE
    stable = set(evidence.git('ls-tree', '-r', '--name-only', pe.STABLE).splitlines())
    assert len(stable) == 222 and stable | fresh.EXTRA == set(files)
    entries = {}
    for name in files:
        data = (fresh.clean.readme(VERSION).encode() if name == 'README.md' else
                fresh.git('show', pe.STABLE + ':.gitignore') if name == '.gitignore' else
                (ROOT / name).read_bytes())
        assert evidence.raw_info(data) == files[name], name
        entries[name] = data
    write_zip(folder / ARCHIVE, entries)
    check_zip(folder / ARCHIVE, files)
    assert info(folder / ARCHIVE) == SOURCE, 'clean archive differs from the one bound to both profiles'


def profiles(assets, out):
    run = context()
    out.mkdir(parents=True, exist_ok=False)
    for arch in PUBLIC:
        base = assets / arch
        proof = evidence.verify_assets(base, arch, functional.VERIFIER)
        profile = base / 'profile'
        clean = profile / 'clean-source-manifest.json'
        assert proof['asset_proof']['clean_source_manifest'] == info(clean) == CLEAN
        assert proof['binaries']['pgo'] == PGO[arch]
        assert fresh.resource_admission(profile, 'reference', arch) == fresh.resource_admission(profile, 'optimized', arch)
        if arch == 'x64':
            shutil.copyfile(clean, out / clean.name)
            rebuild_source(out)
        else:
            assert clean.read_bytes() == (out / clean.name).read_bytes()
        image = out / exe_name(arch)
        shutil.copyfile(evidence.asset_paths(base, arch)['pgo'], image)
        save(out / (arch + '.json'), {'run': run, 'inputs': proof, 'pe': inspect(image, arch)})
    return {'status': 'PASS_FINAL_INPUTS', 'run': run, 'source': SOURCE, 'products': PGO}


def cross(root, assets, out):
    """Replay both full functional matrices on Linux, including the LTCG controls."""
    run = context()
    current = root / 'stable'
    for arch in PUBLIC:
        for role in functional.PRODUCTS:
            folder = current / arch / role
            native = load(folder / 'native-replay.json')
            replay = functional.replay(folder, assets / arch, arch, role)
            assert native['replay_platform'] == 'win32' and replay['replay_platform'] == 'linux'
            assert {**native, 'replay_platform': 'linux'} == replay
            save(folder / 'functional-replay.json', replay)
    stable = functional.cross(current, assets)
    assert stable['status'] == 'PASS_RETAINED_LTCG_PGO_FUNCTIONAL_CROSS_ARCHITECTURE'
    legacy = three.cross(root / 'legacy')
    assert legacy['status'] == 'PASS' and legacy['cases'] == stable['cases_per_product'] == 49
    reports = {}
    for arch in PUBLIC:
        old_path = root / 'legacy' / arch / 'report.json'
        old = load(old_path)
        new = load(current / arch / 'pgo/report.json')
        assert old['smoke_only'] is False and old['status'] == 'PASS_FUNCTIONAL_MATRIX'
        assert old['executables']['candidate'] == new['executables']['candidate'] == PGO[arch]
        assert old['commit'] == new['commit'] == run['commit']
        assert set(old['cases']) == set(new['cases'])
        for name, case in old['cases'].items():
            other = new['cases'][name]
            assert case['inputs'] == other['inputs']
            assert case['runs']['candidate']['inventory'] == other['result']['inventories']['candidate']
        reports[arch] = {'report': info(old_path), 'executables': old['executables']}
    save(out, {'status': FUNCTIONAL_PASS, 'run': run, 'stable': stable, 'legacy': legacy, 'reports': reports})
    return {'status': FUNCTIONAL_PASS, 'cases': legacy['cases']}


def check_runtime(verdict, binding, run, arch):
    assert verdict['schema'] == runtime.SCHEMA and verdict['arch'] == arch
    assert verdict['measurement_run'] == run and verdict['commit'] == run['commit']
    assert verdict['producer'] == evidence.PRODUCER and verdict['producer_status_preserved'] == 'PASS_FEASIBILITY'
    assert verdict['prior_observations_reused'] is False and verdict['mode_errors'] == {}
    assert verdict['executables'] == binding['binaries'] and binding['binaries']['pgo'] == PGO[arch]
    proofs = verdict['mode_replays']
    assert set(proofs) == {row[0] for row in runtime.MODES}
    for mode, row in proofs.items():
        assert row['mode'] == mode and row['arch'] == arch and row['commit'] == run['commit']
        assert row['measurement_run'] == run and row['producer'] == evidence.PRODUCER
        assert row['binding'] == binding and row['executables'] == verdict['executables']
        assert row['status'] == runtime.REPLAY_COMPLETE and row['replay_platform'] == 'linux'
        assert row['observations'] == row['planned_observations'] == len(runtime.plan(mode))
        assert row['paired_on_one_native_runner'] is True and row['prior_observations_reused'] is False
        assert not row['unsealed_active_observation'] and not row['failed_observations'] and not row['unattributed_blob_hashes']
        assert row['fixture_manifest'] == verdict['fixture_manifest'] == runtime.arithmetic.CORPUS_IDENTITY
        runtime.no_selection(row)
    decision = runtime.admit({name: row['analysis'] for name, row in proofs.items()}, verdict['executables'], arch)
    assert all(verdict[key] == value for key, value in decision.items())
    assert verdict['runtime_qualified'] is True and decision['decision'] == 'PGO_RUNTIME_ELIGIBLE'
    assert decision['stable_comparison_pass']['pgo'] and decision['same_source_pgo_policy']['decision'] == 'PGO_ELIGIBLE'
    assert verdict['eligible_executables']['pgo'] == PGO[arch]
    return {name: {'observations': row['observations'], 'comparisons': row['analysis']['comparisons']}
            for name, row in proofs.items()}


def runtime_gate(folder, arch):
    value = load(folder / 'runtime-verdict.json')
    binding = value['mode_replays']['jpeg-1']['binding']
    check_runtime(value, binding, context(), arch)
    return {'arch': arch, 'decision': value['decision'], 'identity': PGO[arch]}


def check_ui_input(folder, row, binding, run, arch, role):
    path = folder / 'ui-input.json'
    assert info(path) == row['ui_input'], 'UI input bytes changed after Linux replay'
    ui.verify_input(load(path), binding, arch, role, run['commit'], run)


def check_ui(row, binding, run, arch, role):
    ui.no_selection(row)
    assert row['schema'] == ui.SCHEMA and row['run'] == run and row['commit'] == run['commit']
    assert row['product'] == role and row['arch'] == arch and row['binding'] == binding
    assert row['status'] == ui.REPLAY_COMPLETE and row['replay_platform'] == 'linux' and row['ui_qualified'] is True
    assert row['preserved_failure'] is None and row['replay_scope'] == 'COMPLETE_UNCHANGED_ORDINARY_UI_ORACLE'
    result = row['ui']
    assert result['status'] == 'PASS_EXACT_ORDINARY_UI_FOR_UNSELECTED_PRODUCT'
    assert result['exe'] == binding['binaries'][role] and result['controller'] == binding['controller']
    assert result['actual_dpi'] == 96 and result['counts'] == ui.UI_COUNTS
    accepted = result['owner_shell_differences']
    assert result['owner_shell_policy'] == shell.POLICY and set(accepted) == {'primary', 'preparation'}
    count = shell.verify_records(accepted['primary'], arch, 'primary')
    shell.verify_records(accepted['preparation'], arch, 'preparation')
    assert result['surfaces'] == {
        'policy': composite.POLICY, 'whole_desktop_pairs_retained': 272,
        'cross_process_exact_rgb_pairs': 268 - count, 'dynamic_composite_pairs': 4,
        'dynamic_foreground_pixel_parity_claimed': False, 'all_raw_capture_triples_retained': True,
        'owner_shell_policy': shell.POLICY, 'owner_accepted_shell_icon_pairs': count}
    return result


def gate(root, arch, run, functional_result, scope):
    folder = root / 'profiles'
    profile = load(folder / (arch + '.json'))
    assert profile['run'] == run and profile['pe'] == inspect(folder / exe_name(arch), arch)
    inputs = profile['inputs']
    assert inputs['status'] == 'PASS_RETAINED_PRODUCT_INPUTS' and inputs['producer'] == evidence.PRODUCER
    evidence.validate_bundle(inputs['bundle'], arch)
    assert inputs['asset_proof']['clean_source_manifest'] == CLEAN
    assert inputs['asset_proof']['actual_profile_inventory_rehashed'] is True
    assert inputs['asset_proof']['original_linux_approval_preserved'] is True
    assert inputs['arch'] == arch and inputs['binaries']['pgo'] == PGO[arch]
    assert functional_result['reports'][arch]['executables']['candidate'] == PGO[arch]
    stable = functional_result['stable']
    binding = stable['products'][arch + '/pgo']['binding']
    assert binding['status'] == 'PASS_RETAINED_PRODUCT_BINDING'
    assert binding == {**inputs, 'status': 'PASS_RETAINED_PRODUCT_BINDING', 'binding_files': binding['binding_files']}
    assert binding['binding_files']['pgo.exe'] == PGO[arch]
    ui_products = {}
    for role in functional.PRODUCTS:
        row = stable['products'][arch + '/' + role]
        assert row['arch'] == arch and row['product'] == role and row['commit'] == run['commit']
        assert {**row['measurement_run'], 'commit': row['commit']} == run
        assert row['status'] == 'PASS_RETAINED_ORDINARY_FUNCTIONAL_REPLAY' and row['replay_platform'] == 'linux'
        assert row['cases'] == 49 and row['worker_comparisons'] == 62 and row['binding'] == binding
        assert row['executables'] == functional.images_for(binding, role)
        functional.no_selection(row)
        folder_ui = root / f'retained-ui-replay-{arch}-{role}'
        capture = load(folder_ui / '_ui-replay.json')
        check_ui_input(folder_ui, capture, binding, run, arch, role)
        navigation.verify(load(folder_ui / 'navigation.json'), capture)
        ui_products[role] = check_ui(capture, binding, run, arch, role)
    verdict = load(root / f'retained-runtime-verdict-{arch}/runtime-verdict.json')
    assert verdict['asset_proof'] == inputs and verdict['source'] == scope
    performance = check_runtime(verdict, binding, run, arch)
    return {**profile['pe'], 'optimization': 'PGO', 'profile_receipt': inputs['profile_receipt'],
            'original_linux_approval': inputs['original_linux_approval'], 'ui': ui_products['pgo'],
            'runtime': performance, 'decision': verdict['decision'],
            'same_source_pgo_policy': verdict['same_source_pgo_policy'],
            'stable_comparison_pass': verdict['stable_comparison_pass']}


def frame_check():
    path = ROOT / 'docs/P43_FINAL_FRAME_EVIDENCE.json'
    frame = load(path)
    assert frame['status'] == 'PASS' and set(frame['architectures']) == set(PUBLIC)
    assert frame['complete_pixels'] and frame['no_masks_or_tolerances']
    assert {'source/native_ui/MainFrame.cpp', 'source/native_ui/MainFrame.h'} <= set(frame['production_sources'])
    assert len(frame['production_sources']) == 16
    for name, identity in frame['production_sources'].items():
        assert info(ROOT / name) == identity, name
    return info(path)


def qualification(root):
    assert sys.platform == 'linux'
    run = context()
    scope = evidence.scope()
    profiles = root / 'profiles'
    files = clean_files(profiles / 'clean-source-manifest.json')
    assert info(profiles / ARCHIVE) == SOURCE
    check_zip(profiles / ARCHIVE, files)
    modules = load(root / 'r5/comparison.json')
    assert modules['status'] == R5_PASS and modules['source_revision'] == run['commit']
    application = ownership.verify_bundle(root / 'ownership')
    assert application['status'] == ownership.PASS and application['source_sha'] == run['commit']
    result = load(root / 'functional.json')
    assert result['status'] == FUNCTIONAL_PASS and result['run'] == run
    assert result['stable']['status'] == 'PASS_RETAINED_LTCG_PGO_FUNCTIONAL_CROSS_ARCHITECTURE'
    assert result['stable']['commit'] == run['commit'] and result['legacy']['status'] == 'PASS'
    assert result['legacy']['cases'] == result['stable']['cases_per_product'] == 49
    products = {arch: gate(root, arch, run, result, scope) for arch in PUBLIC}
    return {'schema': 'N02-FINAL-CANDIDATE-1', 'status': STATUS, 'version': VERSION,
            'commit': run['commit'], 'run': run, 'producer': evidence.PRODUCER, 'products': products,
            'source_archive': {'filename': ARCHIVE, **SOURCE, 'files': len(files), 'manifest': CLEAN},
            'navigation': navigation.POLICY, 'r5': modules['status'], 'native_application': application['status'], 'frame_evidence': frame_check(),
            'functional': {'status': result['status'], 'cases_per_matrix': 49,
                           'references': ['1.8.6.6', '1.8.6.8', '1.8.6.9']},
            'receipts': manifest(root), 'release_ready': False, 'published': False,
            'owner_dpi': {'status': 'PENDING_OWNER', 'required_actual_dpi': [120, 144, 192]}}


def checksums(folder):
    return ''.join(f"{row['sha256']}  {name}\n" for name, row in manifest(folder).items()
                   if name != 'SHA256SUMS.txt').encode('ascii')


def verify(folder, record):
    assert load(folder / 'qualification.json') == record
    assert record['status'] == STATUS and record['version'] == VERSION and record['release_ready'] is False
    assert record['published'] is False and set(record['products']) == set(PUBLIC)
    assert record['owner_dpi'] == {'status': 'PENDING_OWNER', 'required_actual_dpi': [120, 144, 192]}
    expected = {'qualification.json', 'SHA256SUMS.txt', ARCHIVE}
    assert info(folder / ARCHIVE) == SOURCE
    for name in OWNER_FILES:
        expected.add(Path(name).name)
        assert info(folder / Path(name).name) == info(ROOT / name)
    for arch in PUBLIC:
        product = record['products'][arch]
        name = exe_name(arch)
        archive = Path(name).with_suffix('.zip').name
        expected.update((name, archive))
        assert product['filename'] == name and product['identity'] == PGO[arch]
        assert product['optimization'] == 'PGO' and product['decision'] == 'PGO_RUNTIME_ELIGIBLE'
        assert all(product[key] == value for key, value in inspect(folder / name, arch).items())
        check_zip(folder / archive, {name: PGO[arch]})
        assert info(folder / archive) == product['archive']['identity'] and product['archive']['filename'] == archive
    assert {path.name for path in folder.iterdir()} == expected == set(manifest(folder))
    assert (folder / 'SHA256SUMS.txt').read_bytes() == checksums(folder)
    return {'status': 'PASS_FINAL_PACKAGE_REPLAY', 'files': manifest(folder), 'release_ready': False}


def package(root, out):
    value = qualification(root)
    out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(root / 'profiles' / ARCHIVE, out / ARCHIVE)
    for name in OWNER_FILES:
        shutil.copyfile(ROOT / name, out / Path(name).name)
    for arch, product in value['products'].items():
        image = out / exe_name(arch)
        shutil.copyfile(root / 'profiles' / image.name, image)
        archive = image.with_suffix('.zip')
        write_zip(archive, {image.name: image.read_bytes()})
        product['archive'] = {'filename': archive.name, 'identity': info(archive)}
    save(out / 'qualification.json', value)
    (out / 'SHA256SUMS.txt').write_bytes(checksums(out))
    return verify(out, value)


def replay(root, folder):
    # A separate runner rebuilds only the deterministic ZIPs and receipts, never the EXEs.
    with tempfile.TemporaryDirectory() as temp:
        expected = Path(temp) / 'expected'
        result = package(root, expected)
        assert manifest(expected) == manifest(folder)
        assert verify(folder, load(expected / 'qualification.json')) == result
        return result


def reject(operation):
    try:
        operation()
    except AssertionError:
        return
    raise AssertionError('negative control accepted')


def preflight():
    frame_check()
    assert set(PUBLIC) == set(evidence.ARCHES) == set(functional.ARCHES) == set(ui.ARCHES)
    assert pe.VERSION == ui.VERSION == fresh.VERSION == VERSION
    assert version.numeric_version(VERSION) == (1, 8, 6, 901)
    script = (ROOT / 'tests/CheckOwnerDpi.ps1').read_text(encoding='utf-8-sig')
    assert all(identity['sha256'] in script for identity in PGO.values())
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        # The replay receipt stores a digest. Its input JSON must be shipped separately.
        run = {'repository': evidence.PRODUCER['repository'], 'run_id': 1, 'run_attempt': 1, 'commit': '5' * 40}
        binding = {'binaries': {'stable': evidence.raw_info(b'stable'), 'pgo': PGO['x64']},
                   'controller': evidence.raw_info(b'controller')}
        path = folder / 'ui-input.json'
        value = ui.input_value(binding, 'x64', 'pgo', run['commit'], run)
        save(path, value)
        receipt = {'ui_input': info(path)}
        check_ui_input(folder, receipt, binding, run, 'x64', 'pgo')
        save(path, {**value, 'selected': True})
        reject(lambda: check_ui_input(folder, receipt, binding, run, 'x64', 'pgo'))
        reject(lambda: check_ui_input(folder, {'ui_input': info(path)}, binding, run, 'x64', 'pgo'))
        image = folder / exe_name('x64')
        image.write_bytes(b'wrong binary')
        reject(lambda: inspect(image, 'x64'))
        one = {image.name: info(image)}
        archive = folder / 'test.zip'
        write_zip(archive, {image.name: image.read_bytes()})
        check_zip(archive, one)
        reject(lambda: check_zip(archive, {image.name: PGO['x64']}))
        reject(lambda: check_zip(archive, {exe_name('ARM64'): info(image)}))
        with zipfile.ZipFile(archive, 'a') as stream:
            stream.writestr('extra.dll', b'extra')
        reject(lambda: check_zip(archive, one))
    return {'status': 'PASS_RC_GUARDS', 'release_ready': False}


def main():
    if not __debug__:
        raise RuntimeError('Python assertions are required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preflight', 'profiles', 'cross', 'runtime', 'package', 'replay'))
    parser.add_argument('--arch', choices=PUBLIC)
    for key in ('assets', 'root', 'out'):
        parser.add_argument('--' + key, type=lambda arg: Path(arg).resolve())
    args = parser.parse_args()
    if args.action == 'preflight':
        result = preflight()
    elif args.action == 'profiles':
        result = profiles(args.assets, args.out)
    elif args.action == 'runtime':
        result = runtime_gate(args.root, args.arch)
    elif args.action == 'cross':
        result = cross(args.root, args.assets, args.out)
    else:
        result = (package if args.action == 'package' else replay)(args.root, args.out)
    print(json.dumps(result, sort_keys=True), flush=True)


if __name__ == '__main__':
    main()
