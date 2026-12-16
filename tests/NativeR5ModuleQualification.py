"""Fresh R5 module evidence for the actual native libraries.

The original runtime tests and table/codec oracles are executed unchanged.
Historical MFC source-wiring assertions are reported separately and never
count as native application integration. Product GUI three-way comparison,
final PGO, and unavailable external user datasets remain separate gates.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import struct
import subprocess
import sys
import time
import NativeCodecRevision as codec_revision

ROOT = Path(__file__).resolve().parents[1]
PIN = 'a3b71686340c479512bf4e1a47ba5fc873fcc6d7'
TABLE_DIGESTS = {
    'signature': 'ff186d28ce58a866f087265e20f1ad7bf3adffbedccb698dd0f8d4e41d3bab7b',
    'dicom': '000e8ebace93d54a759c42aa82c5737f79d773129e22ed798c1825f44489934c'}
FORMATS = ('jpeg', 'png', 'webp', 'tiff', 'raw', 'heif', 'extra')
HISTORICAL_SOURCE_CHECKS = '''BatchCompactReportsSmoke BatchIntegrityTimingSmoke
BatchEmptySignatureIndexSmoke BuildVersionSmoke EmbeddedArtworkSmoke BatchPerformancePhase2Smoke
BatchReliabilityWiringSmoke BatchStopAndJpegLimitSmoke BatchWorkerWiringSmoke CameraRawBatchWiringSmoke
ConfigurationUpdateCleanupSmoke ExtraImageBatchWiringSmoke HeifAvifBatchWiringSmoke HeifBuiltinWiringSmoke
HeifWorkerCacheSmoke OfflineAndPrintSmoke PngBatchWiringSmoke PngExtraPerformanceSmoke
ProductionCsvDisabledSmoke RepairExtensionWiringSmoke TiffDngBatchWiringSmoke
UnifiedSignatureBatchWiringSmoke WebpBatchWiringSmoke WicRowAdvanceSmoke JpegLegacyDhtSourceSmoke
JpegLegacyCachedProbeSmoke JpegLegacyParseReuseSmoke JpegLegacySingleParseSmoke'''.split()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def snapshot():
    return {p.relative_to(ROOT).as_posix(): sha(p) for folder in ('source', 'tests')
            for p in sorted((ROOT / folder).rglob('*')) if p.is_file() and
            '__pycache__' not in p.parts and (p.suffix in ('.cpp', '.h', '.hpp', '.inl', '.py', '.ps1', '.cmake')
                                            or p.name == 'CMakeLists.txt')}


def executable(build, name):
    p = build / 'bin' / (name + ('.exe' if os.name == 'nt' else ''))
    assert p.is_file(), p
    return p


def execute(command, directory, log, timeout=300):
    directory.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    try:
        cp = subprocess.run([str(x) for x in command], cwd=directory,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        log.write_bytes(cp.stdout)
        return {'status': 'PASS' if cp.returncode == 0 else 'FAIL',
            'returncode': cp.returncode, 'command': [str(x) for x in command],
            'seconds': time.perf_counter() - started, 'log': str(log), 'log_sha256': sha(log)}
    except (subprocess.TimeoutExpired, OSError) as error:
        output = getattr(error, 'stdout', b'') or b''
        log.write_bytes(output if isinstance(output, bytes) else output.encode('utf-8'))
        return {'status': 'FAIL', 'command': [str(x) for x in command],
            'seconds': time.perf_counter() - started, 'log': str(log),
            'log_sha256': sha(log), 'error': repr(error)}


def begin(args, phase):
    args.out = args.out.resolve()
    args.out.mkdir(parents=True, exist_ok=False)
    return {'schema': 1, 'phase': phase, 'status': 'RUNNING',
        'architecture': args.arch, 'platform': platform.system(),
        'source_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        'tested_sources': snapshot(), 'cases': {},
        'scope': 'Actual production modules with unchanged independent runtime oracles; no GUI/product release claim'}


def save(args, report):
    (args.out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


def run_modules(args):
    report = begin(args, 'runtime-modules')
    build = args.build.resolve()
    binary = lambda name: executable(build, name)
    py = lambda name, *argv: [sys.executable, ROOT / 'tests' / (name + '.py'), *argv]
    tasks = []
    for name in ('safe_export', 'safe_export_recovery_regression', 'export_size_range',
            'legacy_export_span', 'legacy_scan_fast', 'legacy_signature_search',
            'legacy_header_fast', 'legacy_dht_bounds', 'legacy_thumbnail_bounds',
            'legacy_large_input', 'jpeg_repair_smoke', 'jpeg_automatic_repair_smoke',
            'batch_active_stages', 'recovery_traversal_store', 'raw_progress_regression'):
        tasks.append((name, 'production C++ runtime', [binary(name)]))
    tasks += [
        ('jpeg_reader_memchr', 'production C++ runtime', [binary('jpeg_reader_memchr'), args.out / 'reader']),
        ('jpeg_carver_smoke', 'production C++ runtime', [binary('jpeg_carver_smoke'), args.out / 'carver']),
        ('jpeg_integrity_smoke', 'production C++ runtime', [binary('jpeg_integrity_smoke'), args.out / 'integrity.jpg']),
        ('video_core', 'production C++ runtime', [binary('video_core'), args.out / 'video-core']),
        ('VideoRecoveryRegression', 'unchanged independent runtime', py('VideoRecoveryRegression',
            '--cli', binary('video'), '--report', args.out / 'video.json')),
        ('JpegRecoveryRegressionSmoke', 'unchanged independent runtime', py('JpegRecoveryRegressionSmoke',
            '--source-root', ROOT, '--probe-cli', binary('jpeg_recovery_regression'),
            *(['--io-fault-supported'] if sys.platform.startswith('linux') else []))),
        ('JpegBoundedPartialRegression', 'unchanged independent runtime', py('JpegBoundedPartialRegression',
            '--cli', binary('jpeg'), '--indexed-cli', binary('jpeg_indexed'),
            *(['--fault-cli', binary('jpeg_bounded_fault')] if sys.platform.startswith('linux') else []),
            '--report', args.out / 'jpeg-bounded.json')),
        ('RawBoundedTraversalRegression', 'unchanged production fault variants', py('RawBoundedTraversalRegression',
            binary('raw_bounded'), '--tiny-cli', binary('raw_bounded_tiny'), '--fault-cli', binary('raw_bounded_fault'),
            '--report', args.out / 'raw-bounded.json')),
        ('RawRangeBudgetRegression', 'unchanged independent runtime', py('RawRangeBudgetRegression',
            binary('raw_range_budget'), '--report', args.out / 'raw-ranges.json')),
        ('HeifBudgetRegression', 'unchanged independent runtime', py('HeifBudgetRegression',
            binary('heif_budget'), '--report', args.out / 'heif-budget.json'))]
    for name, target in (
            ('JpegRepairRealSmoke', 'jpeg_repair'), ('JpegExportLimitRealSmoke', 'jpeg'),
            ('PngWicCacheRealSmoke', 'png'), ('ExtraWicCacheRealSmoke', 'extra'),
            ('HeifWorkerCacheRealSmoke', 'heif'), ('PngRecoveryRealSmoke', 'png'),
            ('TiffDngRecoveryRealSmoke', 'tiff'), ('CameraRawRecoveryRealSmoke', 'raw'),
            ('HeifAvifRecoveryRealSmoke', 'heif'), ('ExtraImageRecoveryRealSmoke', 'extra'),
            ('UnifiedSignatureScannerRealSmoke', 'index_scanner')):
        tasks.append((name, 'unchanged independent runtime', py(name, binary(target))))
    tasks.append(('WebpRecoveryRealSmoke', 'unchanged independent runtime', py('WebpRecoveryRealSmoke',
        binary('webp'), *(['--bundled-codec'] if os.name == 'nt' else []))))
    for name, targets in (
            ('AllFormatsExportLimitRealSmoke', FORMATS[1:]),
            ('BatchCompactReportsRealSmoke', FORMATS[1:]),
            ('UnifiedSignatureCarverParitySmoke', [x for family in FORMATS for x in (family, family + '_indexed')]),
            ('ExtraRecoveryRegression', ['extra_recovery_regression', 'extra_recovery_regression_indexed']),
            ('PngRecoveryRegression', ['png_recovery_regression', 'png_recovery_regression_indexed'])):
        tasks.append((name, 'unchanged independent runtime', py(name, *map(binary, targets))))
    tasks += [
        ('RawTiffRecallRegression', 'unchanged independent runtime', py('RawTiffRecallRegression',
            binary('tiff'), binary('raw'), '--indexed-tools', binary('tiff_indexed'), binary('raw_indexed'))),
        ('HeifMetadataRecallRegression', 'unchanged independent runtime', py('HeifMetadataRecallRegression',
            binary('heif'), '--indexed-tool', binary('heif_indexed')))]
    capabilities = subprocess.check_output([binary('NativeR5TablesCli'), '--capabilities', 'unused'], text=True)
    avx = read_capabilities = json.loads(capabilities)['avx2']
    if sys.platform.startswith('linux'):
        avx = ' avx2 ' in Path('/proc/cpuinfo').read_text()
    report['runtime_capabilities'] = {'production_native_avx2_dispatch': read_capabilities,
                                      'direct_avx2_execution_admitted': avx}
    if args.arch == 'x64' and avx:
        for name in ('jpeg_avx2_smoke', 'legacy_idct_avx2_smoke'):
            tasks.append((name, 'actual SIMD implementation runtime', [binary(name)]))
    else:
        report['direct_avx2_scope'] = 'NOT_APPLICABLE_ARCHITECTURE' if args.arch == 'ARM64' else 'BLOCKED_CPU_CAPABILITY'
    (args.out / 'reader').mkdir(); (args.out / 'carver').mkdir()
    if args.baseline_bin:
        assert args.reference_source, 'The frozen baseline binaries require their source identity'
        reference_source = args.reference_source.resolve()
        pin = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=reference_source, text=True).strip()
        assert pin == PIN
        subprocess.run(['git', 'diff', '--exit-code', '--', 'source', 'tests'], cwd=reference_source, check=True)
        report['baseline_source'] = {'pin': pin, 'tree': subprocess.check_output(
            ['git', 'rev-parse', 'HEAD^{tree}'], cwd=reference_source, text=True).strip()}
        report['baseline_binary_sha256'] = {p.name: sha(p) for p in sorted(args.baseline_bin.resolve().iterdir()) if p.is_file()}
        tasks.append(('NoLossBaselineRegression', 'frozen module output comparison', py('NoLossBaselineRegression',
            '--reference-bin', args.baseline_bin.resolve(), '--candidate-bin', build / 'bin',
            '--report', args.out / 'no-loss.json')))
    else:
        report['baseline_status'] = 'BLOCKED_REFERENCE_NOT_SUPPLIED'
    report['binary_sha256'] = {p.name: sha(p) for p in sorted((build / 'bin').iterdir()) if p.is_file()}
    report['historical_only'] = {name: {'status': 'NOT_RUN_HISTORICAL_ONLY',
        'reason': 'Asserts old MFC source wiring; cannot prove native application ownership or routing'}
        for name in HISTORICAL_SOURCE_CHECKS}
    save(args, report)
    for name, kind, command in tasks:
        row = execute(command, args.out / 'cases' / name, args.out / 'logs' / (name + '.log'))
        row['kind'] = kind; report['cases'][name] = row; save(args, report)
        print(row['status'], name, flush=True)
    report['source_unchanged'] = snapshot() == report['tested_sources']
    report['status'] = 'PASS_RUNTIME_MODULES' if report['source_unchanged'] and all(
        row['status'] == 'PASS' for row in report['cases'].values()) else 'FAIL'
    if args.baseline_bin:
        report['baseline_status'] = report['cases']['NoLossBaselineRegression']['status']
    report['limitations'] = ['Native GUI three-way, final PGO executable and real external datasets are separate',
        'Historical source-wiring scripts remain historical-only',
        'Fresh signature/DICOM, independent codecs and bounded fuzz have separate reports']
    if os.name != 'nt': report['limitations'] += ['No Windows/WIC runtime or bundled Windows WebP decoder was executed']
    save(args, report)
    assert report['status'] == 'PASS_RUNTIME_MODULES'


def table_build_evidence(candidate, architecture):
    """Bind Windows table timing to the built caller and library IPO flags.

    This also runs during Linux artifact replay; it reads the retained actual
    verbose build commands and never executes a Windows binary.
    """
    candidate = candidate.resolve()
    assert architecture in ('x64', 'ARM64'), 'Unknown Windows table architecture'
    build = candidate.parent.parent
    command_file = build / 'compile_commands.json'
    build_log = build.parent / 'build.log'
    commands = read(command_file)
    lines = build_log.read_text(encoding='utf-8-sig').splitlines()
    def has_flag(command, flag):
        return re.search(r'(?<!\S)' + re.escape(flag) + r'(?=\s|$)', command, re.I) is not None
    compiled = {}
    for relative in ('tests/NativeR5TablesCli.cpp', 'source/native_forensic/DicomDecoder.cpp',
                     'source/native_forensic/SignatureDatabase.cpp'):
        suffix = '/' + relative
        rows = [row for row in commands if row['file'].replace('\\', '/').endswith(suffix)]
        assert len(rows) == 1, ('Expected one table compiler command', relative)
        command = rows[0]['command']
        assert has_flag(command, '/GL') and not has_flag(command, '/GL-'), ('Missing caller/library /GL', relative)
        assert has_flag(command, '/O2') and not has_flag(command, '/Od'), ('Not a Release table compile', relative)
        actual = [line for line in lines if re.search(r'[/\\]cl\.exe(?:"|\s)', line, re.I) and
                  re.search(re.escape(suffix) + r'(?:"|\s|$)', line.replace('\\', '/'))]
        assert len(actual) == 1, ('Missing or ambiguous executed compiler command', relative)
        assert has_flag(actual[0], '/GL') and not has_flag(actual[0], '/GL-'), ('Actual compiler lacks /GL', relative)
        assert has_flag(actual[0], '/O2') and not has_flag(actual[0], '/Od'), ('Actual compiler is not Release', relative)
        for recorded in (command, actual[0]):
            assert has_flag(recorded, '/Gy') and has_flag(recorded, '/Gw'), ('Missing Release section policy', relative)
            assert has_flag(recorded, '/Os') == (architecture == 'x64'), ('Wrong architecture size policy', relative)
            assert not has_flag(recorded, '/Ot'), ('Explicit speed override changes Release policy', relative)
        if relative.startswith('tests/'):
            assert has_flag(command, '/UNDEBUG') and has_flag(actual[0], '/UNDEBUG'), 'Table adapter assertions disabled'
        compiled[relative] = {'command': command, 'executed_command': actual[0]}
    links = [line for line in lines if re.search(r'[/\\]link\.exe(?:"|\s)', line, re.I) and
             re.search(r'/out:"?[^\r\n]*?[/\\]NativeR5TablesCli\.exe(?:"|\s|$)', line, re.I)]
    assert len(links) == 1, 'Missing or ambiguous executed table linker command'
    assert has_flag(links[0], '/LTCG') and not has_flag(links[0], '/LTCG:OFF'), 'Table link lacks explicit LTCG'
    assert has_flag(links[0], '/machine:' + architecture), 'Wrong table link architecture'
    return {'status': 'PASS_RELEASE_IPO_BINDING', 'architecture': architecture, 'candidate_sha256': sha(candidate),
        'compile_commands_sha256': sha(command_file), 'build_log_sha256': sha(build_log),
        'compiled': compiled, 'link_command': links[0]}


def run_tables(args):
    report = begin(args, 'signature-dicom')
    candidate = args.exe.resolve()
    assert (args.reference_exe is None) == (args.reference_ownership is None)
    assert os.name != 'nt' or args.reference_exe, 'Native Windows table timing requires the frozen reference'
    if args.reference_exe:
        reference = args.reference_exe.resolve()
        ownership = read(args.reference_ownership)['native_windows']
        assert ownership['reference']['pin'] == PIN
        assert sha(reference) == ownership['reference']['exe']['sha256']
        report['reference'] = {'pin': PIN, 'sha256': sha(reference)}
    report['candidate'] = {'sha256': sha(candidate), 'bytes': candidate.stat().st_size}
    save(args, report)
    if os.name == 'nt':
        report['build_evidence'] = table_build_evidence(candidate, args.arch)
        save(args, report)
    for name, script in (('signature', 'SignatureTableParity.py'), ('dicom', 'DicomTableParity.py')) if args.reference_exe else []:
        folder = args.out / name
        row = execute([sys.executable, ROOT / 'tests' / script, '--reference', reference,
            '--candidate', candidate, '--report', folder / 'comparison.json'],
            folder, args.out / (name + '.log'), timeout=1800)
        if (folder / 'comparison.json').is_file(): row['comparison'] = read(folder / 'comparison.json')
        report['cases'][name] = row; save(args, report)
    for name, mode in (('signature', '--signature-db'), ('dicom', '--dicom-tables')):
        target = args.out / (name + '-native.bin')
        row = execute([candidate, mode, target], args.out, args.out / (name + '-wire.log'))
        assert row['status'] == 'PASS'
        assert sha(target) == TABLE_DIGESTS[name]
        report[name + '_wire'] = {'bytes': target.stat().st_size, 'sha256': sha(target)}
    report['source_unchanged'] = snapshot() == report['tested_sources']
    report['bounded_missing'] = execute([candidate, '--dicom-missing', 'unused'], args.out,
                                       args.out / 'dicom-missing.log')
    assert report['bounded_missing']['status'] == 'PASS'
    report['signature_boundaries'] = execute([candidate, '--signature-boundaries', 'unused'], args.out,
                                            args.out / 'signature-boundaries.log')
    save(args, report)
    assert report['signature_boundaries']['status'] == 'PASS'
    report['signature_boundary_vectors'] = read(args.out / 'signature-boundaries.log')
    save(args, report)
    assert report['signature_boundary_vectors'] == {'status': 'PASS_SIGNATURE_BOUNDARIES', 'cases': 22}
    report['status'] = 'PASS_SIGNATURE_DICOM' if report['source_unchanged'] and all(
        row['status'] == 'PASS' and row['comparison']['status'] == 'PASS'
        for row in report['cases'].values()) else 'REVIEW'
    report['scope'] = '3347 native signature rows and 6694 exact lookups,22 bounded signature vectors; all3730 DICOM tags,38 UID rows, misses and original unchanged timing gates'
    if not args.reference_exe:
        report['status'] = 'PASS_EXACT_TABLE_WIRE' if report['source_unchanged'] else 'FAIL'
        report['timing'] = 'NOT_RUN_WINDOWS_REFERENCE'
        report['scope'] = 'Exact cross-platform native table wire, both signature lookups,22 bounded signature vectors and bounded DICOM misses; no Windows performance claim'
    save(args, report)
    assert report['status'] in ('PASS_SIGNATURE_DICOM', 'PASS_EXACT_TABLE_WIRE')


def run_bounds(args):
    report = begin(args, 'codec-bounds')
    binary = executable(args.build.resolve(), 'NativeR5CodecBounds')
    evidence = args.out / 'evidence'; evidence.mkdir()
    command = [str(binary), str(evidence)]
    report['binary_sha256'] = sha(binary)
    report['memory_ceiling_bytes'] = 512 * 1024**2
    report['memory'] = {}; save(args, report)
    if os.name == 'nt':
        from WindowsNativeBatchRegression import run_with_windows_memory
        cp = run_with_windows_memory(command, 300, report['memory'], report['memory_ceiling_bytes'])
    else:
        import resource
        def limit(): resource.setrlimit(resource.RLIMIT_AS, (report['memory_ceiling_bytes'], report['memory_ceiling_bytes']))
        cp = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300, preexec_fn=limit)
        report['memory'] = {'peak_resident_bytes': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss * 1024,
                            'address_space_limit_bytes': report['memory_ceiling_bytes']}
    (args.out / 'process.log').write_bytes(cp.stdout + cp.stderr)
    assert cp.returncode == 0, (cp.returncode, cp.stderr)
    summary = read(evidence / 'summary.json')
    assert summary['status'] == 'PASS_BOUNDED_CODEC_PROBES'
    assert summary['seeds'] == 16 and summary['mutations'] == 8192 and summary['dimension_bounds'] == 8
    assert summary['allocation_failure_positions'] > 0 and summary['seed'] == 0x1869c0de
    events = [json.loads(line) for line in (evidence / 'events.jsonl').read_text().splitlines()]
    assert len(events) == summary['complete_calls'] == 16 + 2 * 8192 + 8 + summary['allocation_failure_positions']
    packed = (evidence / 'inputs.bin').read_bytes(); offset = 0
    immutable = hashlib.sha256(); semantics = hashlib.sha256(); selected = 0
    fields = ('seed', 'kind', 'index', 'bytes', 'input_fnv1a', 'status', 'reason',
              'width', 'height', 'attempted', 'complete', 'pixel_bytes', 'pixel_digest')
    for event in events:
        size = struct.unpack_from('<Q', packed, offset)[0]; offset += 8
        data = packed[offset:offset + size]; offset += size
        assert len(data) == size == event['bytes'] and size <= 1024**2
        fnv = 14695981039346656037
        for byte in data: fnv = ((fnv ^ byte) * 1099511628211) & 0xffffffffffffffff
        assert fnv == event['input_fnv1a']
        assert not event['ceiling_exceeded'] and event['allocation_live_after'] == 0
        assert event['allocation_peak'] <= summary['allocation_ceiling_bytes']
        if event['kind'] == 'allocation-failure':
            assert event['allocation_failures'] == 1
        else:
            assert event['allocation_failures'] == 0
            identity = json.dumps([event[k] for k in ('seed', 'kind', 'index')], separators=(',', ':')).encode()
            immutable.update(struct.pack('<I', len(identity)) + identity + struct.pack('<Q', size) + data)
            semantics.update(json.dumps({k: event[k] for k in fields}, sort_keys=True, separators=(',', ':')).encode() + b'\n')
            selected += 1
        if event['kind'] == 'dimension-bound': assert not event['complete'] and not event['attempted']
    assert offset == len(packed) and selected == 16 + 2 * 8192 + 8
    report['summary'] = summary
    report['evidence_sha256'] = {p.name: sha(p) for p in evidence.iterdir() if p.is_file()}
    report['cross_architecture_corpus_sha256'] = immutable.hexdigest()
    report['cross_architecture_semantic_sha256'] = semantics.hexdigest()
    report['source_unchanged'] = snapshot() == report['tested_sources']
    report['status'] = 'PASS_CODEC_BOUNDS' if report['source_unchanged'] else 'FAIL'
    report['scope'] = '8192 fixed bounded mutations plus exact determinism repeats; every observed positive-seed new-allocation position failed once; eight declared30k headers rejected before entropy; all inputs retained. Mutation properties do not prove arbitrary-file pixel correctness.'
    save(args, report)
    assert report['status'] == 'PASS_CODEC_BOUNDS'


def collect(args):
    phases = {name: read(args.folder / name / 'report.json') for name in ('modules', 'tables', 'codecs', 'bounds')}
    first = phases['modules']
    wanted = {'modules': 'PASS_RUNTIME_MODULES', 'tables': 'PASS_SIGNATURE_DICOM' if first['platform'] == 'Windows'
              else 'PASS_EXACT_TABLE_WIRE', 'codecs': 'PASS_INDEPENDENT_CODECS', 'bounds': 'PASS_CODEC_BOUNDS'}
    checks = {name: report['status'] == wanted[name] for name, report in phases.items()}
    checks['signature_boundaries'] = phases['tables'].get('signature_boundaries', {}).get('status') == 'PASS' and \
        phases['tables'].get('signature_boundary_vectors') == {'status': 'PASS_SIGNATURE_BOUNDARIES', 'cases': 22}
    if first['platform'] == 'Windows':
        tables = phases['tables']
        checks['table_release_ipo'] = tables.get('build_evidence', {}).get('status') == 'PASS_RELEASE_IPO_BINDING' and \
            tables['build_evidence']['architecture'] == first['architecture'] and \
            tables['build_evidence']['candidate_sha256'] == tables['candidate']['sha256']
    checks['baseline'] = first.get('baseline_status') == 'PASS'
    revision = codec_revision.current(ROOT)
    codecs = phases['codecs']
    checks['current_codec_revision'] = codecs.get('current_codec_revision') == revision and all(
        codecs.get('cases', {}).get(name, {}).get('component_report', {}).get('current_codec_revision') == revision
        and codecs.get('cases', {}).get(name, {}).get('component_report', {}).get('frozen_P51_changed') is True
        and codecs.get('cases', {}).get(name, {}).get('component_report', {}).get('source_revision') == first['source_revision']
        for name in ('P51', 'P52', 'P53'))
    checks['same_source'] = all(r['source_revision'] == first['source_revision'] and
        r['tested_sources'] == first['tested_sources'] and r['source_unchanged'] for r in phases.values())
    checks['same_architecture'] = all(r['architecture'] == first['architecture'] and
        r['platform'] == first['platform'] for r in phases.values())
    result = {'status': 'PASS_NATIVE_R5_MODULES' if all(checks.values()) else 'BLOCKED',
        'architecture': first['architecture'], 'platform': first['platform'], 'checks': checks,
        'phase_report_sha256': {name: sha(args.folder / name / 'report.json') for name in phases},
        'current_codec_revision': revision,
        'scope': 'Native module qualification only; actual published-product three-way GUI, PGO, final size and external datasets remain separate'}
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    assert result['status'] == 'PASS_NATIVE_R5_MODULES'


def run_codecs(args):
    report = begin(args, 'independent-codecs')
    revision = codec_revision.current(ROOT)
    report['current_codec_revision'] = revision
    common = ['--arch', args.arch, '--jobs', '3']
    if args.sanitize: common += ['--sanitize']
    tasks = [('P51', 'P51NativeCodecs.py', ['--current-codec-revision']),
             ('P52', 'P52TiffPages.py', ['run', '--current-codec-revision']),
             ('P53', 'P53NativePsd.py', ['run', '--current-codec-revision'])]
    for name, script, prefix in tasks:
        folder = args.out / name
        row = execute([sys.executable, ROOT / 'tests' / script, *prefix, '--out', folder, *common],
            args.out, args.out / (name + '.log'), timeout=2400)
        if (folder / 'report.json').is_file(): row['component_report'] = read(folder / 'report.json')
        component = row.get('component_report', {})
        row['current_codec_revision_bound'] = component.get('current_codec_revision') == revision and \
            component.get('frozen_P51_changed') is True and component.get('source_revision') == report['source_revision']
        if not row['current_codec_revision_bound']: row['status'] = 'FAIL'
        if name == 'P51' and row['status'] == 'PASS':
            evidence = execute([sys.executable, ROOT / 'tests/P51FoundationEvidence.py', folder,
                '--current-codec-revision',
                *(['--require-avx2'] if args.arch == 'x64' else [])], args.out,
                args.out / 'P51-evidence.log', timeout=300)
            row['exact_evidence'] = evidence
            if evidence['status'] != 'PASS': row['status'] = 'FAIL'
        report['cases'][name] = row; save(args, report)
        print(row['status'], name, flush=True)
    expected = {'P51': codec_revision.status('PASS_FOUNDATION', True),
                'P52': codec_revision.status('PASS_TIFF_PAGES', True),
                'P53': codec_revision.status('PASS_PSD_FOUNDATION', True)}
    report['source_unchanged'] = snapshot() == report['tested_sources'] and codec_revision.current(ROOT) == revision
    report['status'] = 'PASS_INDEPENDENT_CODECS' if report['source_unchanged'] and report['cases'].keys() == expected.keys() and all(
        row['status'] == 'PASS' and row.get('component_report', {}).get('status') == expected[name]
        for name, row in report['cases'].items()) else 'FAIL'
    report['scope'] = 'Fresh current-source P51/P52/P53 unit, truncation, independent pixel and external oracle cases; all vectors remain unchanged. All three components explicitly bind the exact adapter, PNG, provenance and qualification-driver revisions with frozen_P51_changed=True; no historical foundation qualification is extended.'
    save(args, report)
    assert report['status'] == 'PASS_INDEPENDENT_CODECS'


def cross(args):
    from collections import Counter
    import NoLossBaselineRegression as no_loss
    import P51FoundationEvidence as p51
    import P52TiffPages as p52
    import P53NativePsd as p53
    folders = [args.folder / name for name in ('x64', 'ARM64', 'portable')]
    args.report.parent.mkdir(parents=True, exist_ok=True)
    checks = {}
    reports = [read(path / 'qualification.json') for path in folders]
    checks['qualified_architectures'] = [(r['platform'], r['architecture']) for r in reports] == [
        ('Windows', 'x64'), ('Windows', 'ARM64'), ('Linux', 'x64')]
    checks['every_module_gate'] = all(r['status'] == 'PASS_NATIVE_R5_MODULES' for r in reports)
    modules = [read(path / 'modules/report.json') for path in folders]
    checks['same_source'] = all(r['tested_sources'] == modules[0]['tested_sources'] and
        r['source_revision'] == modules[0]['source_revision'] for r in modules)
    revision = codec_revision.current(ROOT)
    codec_reports = [read(path / 'codecs/report.json') for path in folders]
    checks['current_codec_revision'] = all(
        report.get('current_codec_revision') == revision and
        report['source_revision'] == modules[0]['source_revision'] for report in codec_reports)
    tables = [read(path / 'tables/report.json') for path in folders]
    checks['signature_boundaries'] = all(table.get('signature_boundaries', {}).get('status') == 'PASS' and
        table.get('signature_boundary_vectors') == {'status': 'PASS_SIGNATURE_BOUNDARIES', 'cases': 22} and
        sha(path / 'tables/signature-boundaries.log') == table['signature_boundaries']['log_sha256'] and
        read(path / 'tables/signature-boundaries.log') == table['signature_boundary_vectors']
        for path, table in zip(folders, tables))
    checks['windows_table_release_ipo'] = all(table_build_evidence(path / 'build/bin/NativeR5TablesCli.exe', arch) ==
        table['build_evidence'] for arch, path, table in zip(('x64', 'ARM64'), folders[:2], tables[:2]))
    for name in TABLE_DIGESTS:
        checks[name + '_all_rows'] = all(r[name + '_wire']['sha256'] == TABLE_DIGESTS[name] for r in tables)
    manifests = [read(path / 'modules/no-loss.json') for path in folders]
    expected = Counter(no_loss.record_key(r) for r in manifests[0]['manifests']['candidate'])
    checks['every_original_export'] = all(Counter(no_loss.record_key(r) for r in m['manifests']['candidate']) == expected
                                         for m in manifests[1:])
    checks['no_new_allowances'] = all(m['allowances'] == manifests[0]['allowances'] == [] for m in manifests)
    bounds = [read(path / 'bounds/report.json') for path in folders]
    for key in ('cross_architecture_corpus_sha256', 'cross_architecture_semantic_sha256'):
        checks[key] = len({r[key] for r in bounds}) == 1
    component_results = {}
    parity_status = {'P51': 'PASS_EXACT_FOUNDATION_PARITY',
                     'P52': 'PASS_EXACT_TIFF_PAGES_PARITY', 'P53': 'PASS_EXACT_PSD_PARITY'}
    for name, function in (('P51', p51.compare), ('P52', p52.compare), ('P53', p53.compare)):
        component_results[name] = function([p / 'codecs' / name for p in folders],
            args.report.parent / (name + '-cross.json'), current_codec_revision=True)
        checks[name + '_independent_parity'] = component_results[name]['status'] == codec_revision.status(parity_status[name], True)
        checks[name + '_current_codec_revision'] = component_results[name].get('current_codec_revision') == revision \
            and component_results[name].get('frozen_P51_changed') is True \
            and component_results[name].get('source_revision') == modules[0]['source_revision']
    result = {'status': 'PASS_NATIVE_R5_CROSS_ARCHITECTURE' if all(checks.values()) else 'FAIL',
        'checks': checks, 'components': component_results,
        'source_revision': modules[0]['source_revision'],
        'current_codec_revision': revision,
        'scope': 'Exact native modules, retained originals, databases, independent codec pixels and fixed mutation semantics; allocation-call counts remain architecture-specific; actual product GUI/release gates are separate'}
    args.report.write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    assert result['status'] == 'PASS_NATIVE_R5_CROSS_ARCHITECTURE'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='phase', required=True)
    modules = sub.add_parser('modules'); modules.add_argument('--build', type=Path, required=True)
    modules.add_argument('--baseline-bin', type=Path)
    modules.add_argument('--reference-source', type=Path)
    tables = sub.add_parser('tables')
    tables.add_argument('--exe', type=Path, required=True)
    for key in ('reference-exe', 'reference-ownership'): tables.add_argument('--' + key, type=Path)
    codecs = sub.add_parser('codecs'); codecs.add_argument('--sanitize', action='store_true')
    bounds = sub.add_parser('bounds'); bounds.add_argument('--build', type=Path, required=True)
    for command in (modules, tables, codecs, bounds):
        command.add_argument('--out', type=Path, required=True)
        command.add_argument('--arch', choices=('x64', 'ARM64'), required=True)
    combined = sub.add_parser('collect'); combined.add_argument('--folder', type=Path, required=True)
    combined.add_argument('--report', type=Path, required=True)
    comparison = sub.add_parser('cross'); comparison.add_argument('--folder', type=Path, required=True)
    comparison.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    try:
        {'modules': run_modules, 'tables': run_tables, 'codecs': run_codecs,
         'bounds': run_bounds, 'collect': collect, 'cross': cross}[args.phase](args)
    except BaseException as error:
        if hasattr(args, 'out') and (args.out / 'report.json').is_file():
            report = read(args.out / 'report.json')
            if report['status'] == 'RUNNING': report['status'] = 'FAIL'
            report['failure'] = repr(error); save(args, report)
        raise


if __name__ == '__main__': main()
