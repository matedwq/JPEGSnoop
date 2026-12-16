#!/usr/bin/env python3
"""Isolated native PSD/PSB archive qualification and raw artifact replay."""
from __future__ import annotations
import argparse
import concurrent.futures
import difflib
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import threading

import P51NativeCodecs as foundation
from P51FoundationEvidence import imports as pe_imports
import P53PsdOracle as oracle
import NativeCodecRevision as codec_revision

ROOT = Path(__file__).resolve().parents[1]
CODECS = ROOT / 'source/native_codecs'
PSD = CODECS / 'psd'
UPSTREAM_TESTS = {'deflate_tests', 'tiff_packbits_tests'}
EXECUTABLES = UPSTREAM_TESTS | {'P53PsdTest', 'P53PsdCli'}
EXPECTED = {f'{version}-{mode}-{depth}-{compression}': ('FULL_DECODE', 'NONE')
    for version in ('PSD', 'PSB') for mode in ('gray', 'RGB') for depth in (8, 16)
    for compression in ('raw', 'RLE', 'ZIP', 'ZIP-prediction')}
for status, reason, names in (
    ('FULL_DECODE', 'NONE', 'PSB-RLE-u32-row-size PackBits-repeat-and-no-op ZIP-fixed-Huffman ZIP-dynamic-Huffman single-pixel-prediction-row known-metadata-real-merged'),
    ('STRUCTURE_ONLY', 'PARTIAL_IMAGE_COVERAGE', 'layers-negative-count-coverage opaque-layer-section extra-merged-channel unvalidated-thumbnail unknown-resource-payload uninterpreted-color-section trailing-data-0 trailing-data-1 trailing-data-2 merged-placeholder-not-real duplicate-version-info'),
    ('STRUCTURE_ONLY', 'STRUCTURE_REQUESTED', 'structure-only-raw structure-only-ZIP'),
    ('CODEC_UNAVAILABLE', 'UNKNOWN_FORMAT', 'not-PSD'),
    ('CODEC_UNAVAILABLE', 'UNSUPPORTED_VARIANT', 'future-version unsupported-depth-32 unsupported-depth-1 unsupported-CMYK unsupported-indexed unsupported-compression zlib-preset-dictionary'),
    ('DECODE_FAILED', 'MALFORMED_STRUCTURE', 'nonzero-reserved zero-channel-count too-few-RGB-channels zero-width PSD-dimension-outside-spec PSB-dimension-outside-spec resource-section-outside-input PSB-layer-u64-overflow truncated-VersionInfo invalid-VersionInfo-boolean empty-RLE-row RLE-extent-outside-input zlib-header-check-bits'),
    ('CODEC_UNAVAILABLE', 'UPSTREAM_REJECTION_UNCLASSIFIED', 'ZIP-checksum-inconclusive RLE-entropy-inconclusive'),
    ('CODEC_UNAVAILABLE', 'LIMIT_EXCEEDED', 'input-budget sample-budget raster-budget row-budget resource-budget huge-admitted-dimension-budget'),
    ('CODEC_UNAVAILABLE', 'INVALID_REQUEST', 'cannot-expand-qualified-cap zero-budget-invalid'),
):
    EXPECTED.update({name: (status, reason) for name in names.split()})
assert len(EXPECTED) == 82


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def adapted_inflater(original: str) -> str:
    helpers = original[:original.index('Bytes stored(View b){')]
    helpers = helpers.replace('#include "deflate.hpp"', '#include "DeflatePrefix.h"')
    start = helpers.index('struct Writer{'); end = helpers.index('struct Tree{')
    helpers = helpers[:start] + helpers[end:]
    start = helpers.index('void fixedCode('); end = helpers.index('std::uint32_t adler(')
    helpers = helpers[:start] + helpers[end:]
    body = original[original.index('Bytes inflate_zlib('):original.index('Bytes encode_zlib(')]
    body = body.replace('Bytes inflate_zlib(View input,std::size_t expected){',
        'InflatedPrefix inflate_zlib_prefix(View input,std::size_t expected){')
    body = body.replace('Reader r{input.subspan(2,input.size()-6)};', 'Reader r{input.subspan(2)};')
    body = body.replace('if((r.p+7)/8!=r.b.size()||out.size()!=expected)bad();',
        'if(out.size()!=expected)bad();\n    const auto tail=std::size_t(2)+(r.p+7)/8;\n    if(tail>input.size()||4>input.size()-tail)bad();')
    body = body.replace('for(auto v:input.last(4))', 'for(auto v:input.subspan(tail,4))')
    body = body.replace('if(adler(out)!=checksum)bad();return out;',
        'if(adler(out)!=checksum)bad();return {std::move(out),tail+4};')
    return helpers + '}\n' + body + '}\n'


def sources(current_codec_revision: bool = False) -> None:
    foundation.verify_provenance(current_codec_revision)
    baseline = json.loads((ROOT / 'tests/P53Baseline.json').read_text(encoding='utf-8'))
    assert baseline['schema'] == 1 and baseline['commit'] == 'ee002543e5672a1790c9c090aea155ae9cc8d294'
    assert len(baseline['files']) == 106
    revision = codec_revision.admitted(ROOT, baseline, current_codec_revision)
    for path, digest in baseline['files'].items():
        assert not Path(path).is_absolute() and '..' not in Path(path).parts
        assert sha((ROOT / path).read_bytes()) == codec_revision.expected_digest(path, digest, revision), (
            'frozen P51 changed', path)
    manifest = json.loads((PSD / 'PROVENANCE.json').read_text(encoding='utf-8'))
    assert manifest['schema'] == 1 and manifest['upstream_commit'] == foundation.PIN
    # PSD keeps its original decoder-only adaptation. Current admission has
    # already verified the exact unmodified snapshot and the local DEFLATE patch.
    original_path = (ROOT / codec_revision.DEFLATE_ORIGINAL if current_codec_revision
                     else CODECS / 'upstream/deflate.cpp')
    raw = original_path.read_bytes()
    adapted = (PSD / 'DeflatePrefix.cpp').read_bytes()
    assert adapted.decode('utf-8') == adapted_inflater(raw.decode('utf-8'))
    assert sha(raw) == manifest['upstream_sha256'] and sha(adapted) == manifest['adapted_sha256']
    assert sha(b'blob ' + str(len(raw)).encode() + b'\0' + raw) == manifest['upstream_git_blob_sha256']
    patch = ''.join(difflib.unified_diff(raw.decode().splitlines(True), adapted.decode().splitlines(True),
        fromfile='a/upstream/deflate.cpp', tofile='b/psd/DeflatePrefix.cpp'))
    assert (PSD / 'deflate-prefix.patch').read_text(encoding='utf-8') == patch
    assert sha(patch.encode()) == manifest['patch_sha256']
    for path, digest in manifest['unchanged_dependencies'].items():
        assert '/' not in path and sha((CODECS / 'upstream' / path).read_bytes()) == digest
    oracle.fixtures() # Includes upstream license, Git blobs and independent sample checks.


def own_manifest() -> dict:
    files = [p for p in PSD.rglob('*') if p.is_file()]
    files += [p for p in (ROOT / 'tests').glob('P53*') if p.is_file()]
    workflow = ROOT / '.github/workflows/native-psd-foundation.yml'
    if workflow.exists():
        files.append(workflow)
    return {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in sorted(files)}


def verify_adapter(report: dict) -> None:
    assert report['status'] == 'PASS' and report['independent_pixels'] == 71744
    assert report['prefix_fixture_sizes'] == [166, 193, 177, 177, 170, 215, 181, 181]
    assert report['truncated_prefixes'] == 1460 == sum(report['prefix_fixture_sizes'])
    assert report['deflate_prefix_contracts'] == 25
    assert len(report['cases']) == 82 and {x['name'] for x in report['cases']} == EXPECTED.keys()
    pixels = 0
    for row in report['cases']:
        r = row['result']
        assert (r['status'], r['reason']) == EXPECTED[row['name']], row['name']
        if r['merged_decoded']:
            samples = bytes.fromhex(r['planar_samples']); bgra = bytes.fromhex(r['bgra'])
            assert r['planar_samples'] == row['expected_samples'] and r['bgra'] == row['expected_bgra']
            assert r['decoded_sample_bytes'] == r['expected_sample_bytes'] == len(samples)
            assert r['decoded_channels'] == r['channels'] and r['decode_attempted']
            assert len(bgra) == r['width'] * r['height'] * 4
            assert r['sample_digest'] == oracle.fnv(samples) and r['bgra_digest'] == oracle.fnv(bgra)
            pixels += len(bgra) // 4
        else:
            assert not r['planar_samples'] and not r['bgra'] and not r['decoded_sample_bytes'] and not r['decoded_channels']
        if r['container_extent_known']:
            assert r['container_bytes'] + r['trailing_bytes'] == r['supplied_bytes']
        if r['status'] == 'FULL_DECODE':
            assert r['merged_decoded'] and r['all_visual_content_covered'] and r['container_extent_known']
            assert not any(r[k] for k in ('trailing_bytes', 'unvalidated_layer_data', 'extra_channels_uninterpreted',
                'opaque_resources', 'thumbnail_resources', 'color_data_bytes'))
            assert r['real_merged_data']
        if r['reason'] in ('LIMIT_EXCEEDED', 'UNSUPPORTED_VARIANT', 'UPSTREAM_REJECTION_UNCLASSIFIED'):
            assert r['status'] == 'CODEC_UNAVAILABLE'
    assert pixels == 71744
    rows = {x['name']: x['result'] for x in report['cases']}
    assert rows['layers-negative-count-coverage']['declared_layers'] == 2
    assert rows['layers-negative-count-coverage']['merged_alpha_declared']
    assert rows['extra-merged-channel']['decoded_channels'] == 4
    assert rows['unvalidated-thumbnail']['thumbnail_resources'] == 1
    assert not rows['merged-placeholder-not-real']['real_merged_data']
    assert rows['duplicate-version-info']['opaque_resources'] == 1
    assert rows['known-metadata-real-merged']['resource_count'] == 4
    assert rows['known-metadata-real-merged']['icc_profile_present']
    assert not rows['structure-only-ZIP']['container_extent_known']
    for mode in (0, 1, 2):
        assert rows[f'trailing-data-{mode}']['trailing_bytes'] == 6


def verify_oracle(rows: list[dict]) -> None:
    fixtures = {x['name']: x for x in oracle.fixtures()}
    assert len(rows) == 41 and {r['name'] for r in rows} == fixtures.keys()
    assert sum(row['external'] for row in rows) == 5
    pixels = 0
    for row in rows:
        fixture = fixtures[row['name']]
        assert row['input_sha256'] == sha(fixture['raw']) and row['external'] == fixture['external']
        oracle.verify_result(row['result'], fixture)
        pixels += len(fixture['expected']['bgra']) // 4
    assert pixels == 109020


def verify(report: dict, current_codec_revision: bool = False) -> None:
    assert report['schema'] == 1 and report['status'] == codec_revision.status('PASS_PSD_FOUNDATION', current_codec_revision)
    assert report['platform'] in ('Linux', 'Windows') and report['architecture'] in ('x64', 'ARM64')
    assert not report['product_integration']
    codec_revision.verify_report(ROOT, report, current_codec_revision)
    assert report['avx2_objects'] is False and len(report['archives']) == 2
    assert all(x['bytes'] > 0 and len(x['sha256']) == 64 for x in report['archives'])
    assert report['binaries'].keys() == EXECUTABLES
    assert len(report['upstream_tests']) == 2 and {r['test'] for r in report['upstream_tests']} == UPSTREAM_TESTS
    assert all(r['exit'] == 0 for r in report['upstream_tests'])
    verify_adapter(report['adapter']); verify_oracle(report['oracle'])


def binary_manifest(out: Path, arch: str, system: str) -> dict:
    suffix = '.exe' if system == 'Windows' else ''
    result = {}
    assert {p.name for p in (out / 'bin').iterdir()} == {name + suffix for name in EXECUTABLES}
    for name in sorted(EXECUTABLES):
        raw = (out / 'bin' / (name + suffix)).read_bytes()
        row = {'bytes': len(raw), 'sha256': sha(raw)}
        if system == 'Windows':
            row['imports'] = pe_imports(raw, arch)
            assert row['imports'] == ['kernel32.dll']
        else:
            assert raw[:6] == b'\x7fELF\x02\x01'
            assert struct.unpack_from('<H', raw, 18)[0] == {'x64': 62, 'ARM64': 183}[arch]
        result[name] = row
    return result


def run(out: Path, arch: str, sanitize: bool, jobs: int, current_codec_revision: bool = False) -> dict:
    sources(current_codec_revision); source_before = own_manifest()
    revision_before = codec_revision.current(ROOT) if current_codec_revision else None
    tracked = subprocess.check_output(['git', 'ls-files', '-z', '--', 'source'], cwd=ROOT).decode().split('\0')
    protected = [p for p in tracked if p and not p.startswith('source/native_codecs/psd/')]
    before = {p: sha((ROOT / p).read_bytes()) for p in protected}
    out = out.resolve()
    assert not out.exists() and out != ROOT and not ROOT.is_relative_to(out)
    assert not out.is_relative_to(ROOT / 'source') and not out.is_relative_to(ROOT / 'tests')
    assert 1 <= jobs <= 16
    out.mkdir(parents=True)
    for name in ('obj', 'bin', 'logs', 'fixtures'):
        (out / name).mkdir()
    windows = os.name == 'nt'
    if windows:
        target = os.environ.get('VSCMD_ARG_TGT_ARCH', '').lower()
        if target == 'amd64': target = 'x64'
        assert target == arch.lower() and not sanitize
    else:
        assert (arch == 'x64' and platform.machine().lower() in ('amd64', 'x86_64')) or (
            arch == 'ARM64' and platform.machine().lower() in ('aarch64', 'arm64'))
    compiler = shutil.which('cl' if windows else 'g++'); librarian = shutil.which('lib' if windows else 'ar')
    assert compiler and librarian
    version = subprocess.run([compiler] if windows else [compiler, '--version'], text=True, errors='replace',
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30).stdout
    (out / 'compiler.txt').write_text(version, encoding='utf-8')
    if windows:
        common = ['/nologo', '/std:c++20', '/O2', '/EHsc', '/MT', '/W4', '/utf-8', '/fp:strict', '/I' + str(CODECS / 'upstream')]
    else:
        common = ['-std=c++20', '-O2', '-Wall', '-Wextra', '-Wpedantic', '-ffp-contract=off', '-I' + str(CODECS / 'upstream')]
        if sanitize: common += ['-fsanitize=undefined', '-fno-sanitize-recover=all', '-fno-omit-frame-pointer']
    commands = []; lock = threading.Lock()

    def execute(args, label, timeout=180):
        command = [str(x) for x in args]
        result = subprocess.run(command, cwd=out, text=True, errors='replace',
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        (out / 'logs' / (label + '.log')).write_text(result.stdout, encoding='utf-8')
        with lock:
            commands.append({'label': label, 'args': command, 'exit': result.returncode,
                'stdout_sha256': sha(result.stdout.encode())})
            (out / 'commands.json').write_text(json.dumps(commands, indent=2) + '\n', encoding='utf-8')
        if result.returncode:
            raise AssertionError(f'{label}: exit {result.returncode}\n{result.stdout[-5000:]}')
        return result.stdout

    def compile_one(pair):
        path, vendor = pair; path = Path(path)
        label = path.stem
        obj = out / 'obj' / (label + ('.obj' if windows else '.o'))
        flags = list(common) + ([] if vendor else ['/WX' if windows else '-Werror'])
        execute([compiler, *flags, *(['/c', path, '/Fo' + str(obj)] if windows else ['-c', path, '-o', obj])], 'compile-' + label)
        return obj

    units = [(PSD / 'Psd.cpp', False), (PSD / 'DeflatePrefix.cpp', True),
        (CODECS / 'upstream/tiff_packbits.cpp', True), (CODECS / 'upstream/deflate.cpp', True)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        objects = list(pool.map(compile_one, units))
    archives = []
    for name, members in (('JpegsnoopNativePsd', objects[:3]), ('P53StrictInflaterOracle', objects[3:])):
        path = out / (name + '.lib' if windows else 'lib' + name + '.a')
        execute([librarian, '/nologo', '/OUT:' + str(path), *members] if windows else [librarian, 'rcs', path, *members], 'archive-' + name)
        archives.append(path)

    def executable(path, vendor=False):
        obj = compile_one((path, vendor))
        exe = out / 'bin' / (path.stem + ('.exe' if windows else ''))
        files = [obj, *archives]
        execute([compiler, '/nologo', '/EHsc', '/MT', *files, '/Fe:' + str(exe), '/link', '/INCREMENTAL:NO'] if windows else
            [compiler, *files, *(['-fsanitize=undefined'] if sanitize else []), '-o', exe], 'link-' + path.stem)
        return exe

    test = executable(ROOT / 'tests/P53PsdTest.cpp')
    cli = executable(ROOT / 'tests/P53PsdCli.cpp')
    adapter = json.loads(execute([test], 'run-P53PsdTest')); verify_adapter(adapter)
    (out / 'adapter.json').write_text(json.dumps(adapter, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    suite_rows = []
    for name in sorted(UPSTREAM_TESTS):
        exe = executable(ROOT / 'tests/P51Upstream' / (name + '.cpp'), True)
        text = execute([exe], 'run-' + name)
        assert 'PASS' in text
        suite_rows.append({'test': name, 'exit': 0, 'stdout_sha256': sha(text.encode())})
    oracle_rows = []
    for i, fixture in enumerate(oracle.fixtures()):
        filename = f'{i:02d}-образец {fixture["name"]}.psd'
        path = out / 'fixtures' / filename; path.write_bytes(fixture['raw'])
        observation = json.loads(execute([cli, path], f'oracle-{i:02d}', timeout=60))
        oracle.verify_result(observation, fixture)
        assert path.read_bytes() == fixture['raw']
        oracle_rows.append({'name': fixture['name'], 'input_sha256': sha(fixture['raw']),
            'filename': filename, 'external': fixture['external'], 'result': observation})
    verify_oracle(oracle_rows)
    (out / 'oracle.json').write_text(json.dumps(oracle_rows, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    assert source_before == own_manifest() and before == {p: sha((ROOT / p).read_bytes()) for p in protected}
    sources(current_codec_revision)
    assert revision_before == (codec_revision.current(ROOT) if current_codec_revision else None)
    report = {'schema': 1, 'status': codec_revision.status('PASS_PSD_FOUNDATION', current_codec_revision), 'source_revision': subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(), 'platform': platform.system(), 'architecture': arch,
        'sanitizers': 'undefined (non-recovering)' if sanitize else 'none', 'avx2_objects': False,
        'product_integration': False, **codec_revision.report_fields(ROOT, current_codec_revision), 'source_files': source_before,
        'protected_source_sha256': sha(json.dumps(before, sort_keys=True).encode()),
        'baseline_sha256': sha((ROOT / 'tests/P53Baseline.json').read_bytes()),
        'archives': [{'name': p.name, 'bytes': p.stat().st_size, 'sha256': sha(p.read_bytes())} for p in archives],
        'binaries': binary_manifest(out, arch, platform.system()), 'adapter': adapter,
        'oracle': oracle_rows, 'upstream_tests': suite_rows}
    verify(report, current_codec_revision)
    (out / 'report.json').write_text(json.dumps(report, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    replay(out, current_codec_revision)
    return report


def replay(folder: Path, current_codec_revision: bool = False) -> dict:
    sources(current_codec_revision)
    report = json.loads((folder / 'report.json').read_text(encoding='utf-8')); verify(report, current_codec_revision)
    assert report['source_files'] == own_manifest()
    assert report['baseline_sha256'] == sha((ROOT / 'tests/P53Baseline.json').read_bytes())
    assert json.loads((folder / 'adapter.json').read_text(encoding='utf-8')) == report['adapter']
    assert json.loads((folder / 'logs/run-P53PsdTest.log').read_text(encoding='utf-8')) == report['adapter']
    assert json.loads((folder / 'oracle.json').read_text(encoding='utf-8')) == report['oracle']
    fixtures = {x['name']: x for x in oracle.fixtures()}
    for i, row in enumerate(report['oracle']):
        assert Path(row['filename']).name == row['filename']
        assert (folder / 'fixtures' / row['filename']).read_bytes() == fixtures[row['name']]['raw']
        assert json.loads((folder / 'logs' / f'oracle-{i:02d}.log').read_text(encoding='utf-8')) == row['result']
    for row in report['archives']:
        path = folder / row['name']
        assert path.parent == folder and path.stat().st_size == row['bytes'] and sha(path.read_bytes()) == row['sha256']
    assert binary_manifest(folder, report['architecture'], report['platform']) == report['binaries']
    commands = json.loads((folder / 'commands.json').read_text(encoding='utf-8'))
    assert commands and all(c['exit'] == 0 for c in commands)
    assert len({c['label'] for c in commands}) == len(commands)
    for c in commands:
        assert Path(c['label']).name == c['label']
        text = (folder / 'logs' / (c['label'] + '.log')).read_text(encoding='utf-8')
        assert sha(text.encode()) == c['stdout_sha256'] and 'runtime error:' not in text
        assert not any('avx2' in str(a).lower() for a in c['args'])
    for row in report['upstream_tests']:
        text = (folder / 'logs' / ('run-' + row['test'] + '.log')).read_text(encoding='utf-8')
        assert sha(text.encode()) == row['stdout_sha256'] and 'PASS' in text
    return report


def compare(folders: list[Path], out: Path, current_codec_revision: bool = False) -> dict:
    assert len(folders) >= 2
    reports = [replay(p, current_codec_revision) for p in folders]
    first = reports[0]
    for report in reports[1:]:
        for key in ('source_revision', 'source_files', 'protected_source_sha256', 'baseline_sha256', 'adapter', 'oracle'):
            assert report[key] == first[key], (key, report['architecture'])
    result = {'status': codec_revision.status('PASS_EXACT_PSD_PARITY', current_codec_revision), 'source_revision': first['source_revision'],
        'configurations': [{k: r[k] for k in ('platform', 'architecture', 'sanitizers', 'avx2_objects')} for r in reports],
        'contract_cases': 82, 'contract_pixels': 71744, 'oracle_files': 41, 'external_files': 5,
        'oracle_pixels': 109020, 'truncated_prefixes': 1460, 'deflate_prefix_contracts': 25,
        'upstream_suites_per_configuration': 2, 'product_integration': False,
        'native_arm64_present': any(r['platform'] == 'Windows' and r['architecture'] == 'ARM64' for r in reports)}
    if current_codec_revision:
        result.update(codec_revision.report_fields(ROOT, True))
    out.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    run_parser = sub.add_parser('run'); run_parser.add_argument('--out', type=Path, required=True)
    run_parser.add_argument('--arch', choices=('x64', 'ARM64'), required=True)
    run_parser.add_argument('--sanitize', action='store_true'); run_parser.add_argument('--jobs', type=int, default=4)
    replay_parser = sub.add_parser('replay'); replay_parser.add_argument('folder', type=Path)
    compare_parser = sub.add_parser('compare'); compare_parser.add_argument('folders', nargs='+', type=Path)
    compare_parser.add_argument('--out', type=Path, required=True)
    for command in (run_parser, replay_parser, compare_parser):
        command.add_argument('--current-codec-revision', action='store_true',
            help='Require the exact current R5 codec revision and fresh component evidence')
    sub.add_parser('sources')
    args = parser.parse_args()
    if args.action == 'run': result = run(args.out, args.arch, args.sanitize, args.jobs, args.current_codec_revision)
    elif args.action == 'replay': result = replay(args.folder.resolve(), args.current_codec_revision)
    elif args.action == 'compare': result = compare([p.resolve() for p in args.folders], args.out.resolve(), args.current_codec_revision)
    else:
        sources(); result = {'status': 'PASS_EXACT_P53_SOURCES', 'files': len(own_manifest())}
    print(json.dumps({k: v for k, v in result.items() if k in {'status', 'configurations', 'platform', 'architecture', 'contract_cases', 'native_arm64_present', 'files'}}))


if __name__ == '__main__':
    main()
