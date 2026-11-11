#!/usr/bin/env python3
"""GNU/Linux portable runtime and no-loss regressions; no Windows libs needed.

Usage: python tests/Run_Portable_Regression.py --build-dir /tmp/jpeg-tests
Optional: --baseline-bin /path/to/frozen/reference/clis
RAW range comparison: --raw-range-baseline-source /path/to/frozen/59b3/source
Requires g++/GNU ld, Python and Pillow. This does not build the MFC GUI.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--source-root', type=Path, default=Path(__file__).resolve().parents[1])
parser.add_argument('--build-dir', type=Path, required=True)
parser.add_argument('--baseline-bin', type=Path)
parser.add_argument('--jpeg-baseline-source', type=Path, help='Frozen b7 source for additive bounded-prefix parity')
parser.add_argument('--jpeg-entropy-baseline-source', type=Path, help='Frozen b8 source for exact memchr parity')
parser.add_argument('--raw-baseline-source', type=Path,
                    help='Frozen 59b source used to compile the common RAW runtime probe')
parser.add_argument('--raw-pointer-baseline-source', type=Path, help='Frozen b9 source for pointer memo parity')
parser.add_argument('--raw-range-baseline-source', type=Path,
                    help='Frozen 59b3 source for the RAW export-range probe; separate from --raw-baseline-source')
parser.add_argument('--heif-baseline-source', type=Path, help='Frozen b5 source for HEIF output/repair parity')
parser.add_argument('--tiff-baseline-source', type=Path, help='Frozen b10 source for bounded TIFF traversal parity')
parser.add_argument('--tiff-initial-baseline-source', type=Path, help='Frozen b11 source for first-IFD proof parity')
parser.add_argument('--reuse-builds', action='store_true')
settings = parser.parse_args()
ROOT = settings.source_root.resolve()
BIN = settings.build_dir.resolve()
BIN.mkdir(parents=True, exist_ok=True)
REUSE = settings.reuse_builds
AVX2 = Path('/proc/cpuinfo').is_file() and ' avx2 ' in Path('/proc/cpuinfo').read_text()


def source_fingerprints():
    return {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for folder in ('source', 'tests', 'tools') for path in (ROOT / folder).rglob('*')
            if path.is_file() and path.suffix.lower() in ('.cpp', '.h', '.inl', '.py', '.ps1')}


tested_sources = source_fingerprints()
UNITS = {
    'safe_export': ['tests/SafeExportSmoke.cpp'],
    'video': ['source/VideoRecovery.cpp', 'tests/VideoRecoveryCli.cpp'],
    'video_core': ['source/VideoRecovery.cpp', 'tests/VideoRecoveryCore.cpp'],
    'export_size_range': ['tests/ExportSizeRangeSmoke.cpp'],
    'legacy_export_span': ['tests/JpegLegacyExportSpanSmoke.cpp'],
    'legacy_scan_fast': ['tests/JpegLegacyScanFastSmoke.cpp'],
    'legacy_signature_search': ['tests/JpegLegacySignatureSearchSmoke.cpp'],
    'legacy_header_fast': ['tests/JpegLegacyHeaderFastSmoke.cpp'],
    'legacy_dht_bounds': ['tests/JpegLegacyDhtBoundsSmoke.cpp'],
    'carver_smoke': ['source/JpegCarver.cpp', 'tests/JpegCarverSmoke.cpp'],
    'integrity_smoke': ['source/JpegIntegrity.cpp', 'tests/JpegIntegritySmoke.cpp'],
    'repair_smoke': ['source/JpegIntegrity.cpp', 'source/JpegRepair.cpp', 'tests/JpegRepairSmoke.cpp'],
    'auto_repair_smoke': ['source/JpegCarver.cpp', 'source/JpegIntegrity.cpp', 'source/JpegRepair.cpp', 'tests/JpegAutomaticRepairSmoke.cpp'],
    'avx2': ['source/JpegAvx2.cpp', 'tests/JpegAvx2Smoke.cpp'],
    'idct': ['source/JpegIdctAvx2.cpp', 'tests/JpegLegacyIdctAvx2Smoke.cpp'],
    'jpeg': ['source/JpegCarver.cpp', 'tests/JpegCarverCli.cpp'],
    'png': ['source/PngRecovery.cpp', 'tests/PngRecoveryCli.cpp'],
    'webp': ['source/WebpRecovery.cpp', 'tests/WebpRecoveryCli.cpp'],
    'raw': ['source/CameraRawRecovery.cpp', 'tests/CameraRawRecoveryCli.cpp'],
    'heif': ['source/HeifAvifRecovery.cpp', 'source/HeifBuiltinDecoder.cpp', 'tests/HeifAvifRecoveryCli.cpp'],
    'extra': ['source/ExtraImageRecovery.cpp', 'tests/ExtraImageRecoveryCli.cpp'],
    'tiff': ['source/TiffDngRecovery.cpp', 'tests/TiffDngRecoveryCli.cpp'],
    'index_scanner': ['source/UnifiedSignatureScanner.cpp', 'tests/UnifiedSignatureScannerCli.cpp'],
    'repair': ['source/JpegIntegrity.cpp', 'source/JpegRepair.cpp', 'tests/JpegRepairCli.cpp'],
}
FORMATS = ['jpeg', 'png', 'webp', 'tiff', 'raw', 'heif', 'extra']
for name in FORMATS:
    UNITS[name + '_indexed'] = UNITS[name] + ['source/UnifiedSignatureScanner.cpp']
UNITS['jpeg_recovery_regression'] = [
    'source/JpegCarver.cpp', 'source/JpegIntegrity.cpp', 'source/JpegRepair.cpp',
    'source/UnifiedSignatureScanner.cpp', 'tests/JpegRecoveryRegressionCli.cpp']
UNITS['extra_recovery_regression'] = [
    'source/ExtraImageRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
    'tests/ExtraRecoveryRegressionCli.cpp']
UNITS['extra_recovery_regression_indexed'] = UNITS['extra_recovery_regression']
UNITS['png_recovery_regression'] = [
    'source/PngRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
    'tests/PngRecoveryRegressionCli.cpp']
UNITS['png_recovery_regression_indexed'] = UNITS['png_recovery_regression']
UNITS['batch_active_stages'] = ['tests/BatchActiveStagesRegression.cpp']
UNITS['legacy_large_input'] = ['tests/LegacyLargeInputSmoke.cpp']
UNITS['legacy_thumbnail_bounds'] = ['tests/LegacyThumbnailBoundsSmoke.cpp']
UNITS['safe_export_recovery_regression'] = ['tests/SafeExportRecoveryRegression.cpp']
UNITS['recovery_traversal_store'] = ['tests/RecoveryTraversalStoreRegression.cpp']
UNITS['raw_progress_regression'] = ['source/CameraRawRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
                                    'tests/RawProgressRegression.cpp']
UNITS['raw_bounded'] = ['source/CameraRawRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
                        'tests/RawBoundedTraversalCli.cpp']
UNITS['raw_bounded_tiny'] = UNITS['raw_bounded']
UNITS['raw_bounded_fault'] = UNITS['raw_bounded']
UNITS['raw_range_budget'] = ['source/CameraRawRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
                            'tests/RawRangeBudgetCli.cpp']
UNITS['heif_budget'] = ['source/HeifAvifRecovery.cpp', 'source/HeifBuiltinDecoder.cpp',
    'source/UnifiedSignatureScanner.cpp', 'tests/HeifBudgetCli.cpp']
UNITS['jpeg_bounded_fault'] = ['source/JpegCarver.cpp', 'tests/JpegCarverCli.cpp']
UNITS['jpeg_reader_memchr'] = ['tests/JpegReaderMemchrSmoke.cpp']
if settings.raw_pointer_baseline_source:
    pointer_baseline = settings.raw_pointer_baseline_source.resolve()
    UNITS['raw_pointer_memo'] = ['source/CameraRawRecovery.cpp', 'source/UnifiedSignatureScanner.cpp',
                               'tests/RawRangeBudgetCli.cpp']
    UNITS['raw_pointer_memo_baseline'] = [str(pointer_baseline / 'source/CameraRawRecovery.cpp'),
        str(pointer_baseline / 'source/UnifiedSignatureScanner.cpp'), str(ROOT / 'tests/RawRangeBudgetCli.cpp')]
if settings.jpeg_entropy_baseline_source:
    entropy_baseline = settings.jpeg_entropy_baseline_source.resolve()
    UNITS['jpeg_entropy_baseline'] = [str(entropy_baseline / 'source/JpegCarver.cpp'),
                                    str(entropy_baseline / 'tests/JpegCarverCli.cpp')]
    UNITS['jpeg_parse_baseline'] = [str(entropy_baseline / 'source/JpegCarver.cpp'),
                                  str(ROOT / 'tests/JpegParseBenchmarkCli.cpp')]
    UNITS['jpeg_parse_benchmark'] = ['source/JpegCarver.cpp', 'tests/JpegParseBenchmarkCli.cpp']
if settings.jpeg_baseline_source:
    jpeg_baseline_source = settings.jpeg_baseline_source.resolve()
    UNITS['jpeg_bounded_baseline'] = [str(jpeg_baseline_source / 'source/JpegCarver.cpp'),
                                    str(jpeg_baseline_source / 'tests/JpegCarverCli.cpp')]
if settings.heif_baseline_source:
    heif_baseline_source = settings.heif_baseline_source.resolve()
    UNITS['heif_budget_baseline'] = [str(heif_baseline_source / 'source/HeifAvifRecovery.cpp'),
        str(heif_baseline_source / 'source/HeifBuiltinDecoder.cpp'),
        str(heif_baseline_source / 'source/UnifiedSignatureScanner.cpp'), str(ROOT / 'tests/HeifBudgetCli.cpp')]
if settings.raw_baseline_source:
    baseline_source = settings.raw_baseline_source.resolve()
    UNITS['raw_bounded_baseline'] = [str(baseline_source / 'source/CameraRawRecovery.cpp'),
        str(baseline_source / 'source/UnifiedSignatureScanner.cpp'),
        str(ROOT / 'tests/RawBoundedTraversalCli.cpp')]
if settings.raw_range_baseline_source:
    range_baseline_source = settings.raw_range_baseline_source.resolve()
    UNITS['raw_range_budget_baseline'] = [str(range_baseline_source / 'source/CameraRawRecovery.cpp'),
        str(range_baseline_source / 'source/UnifiedSignatureScanner.cpp'),
        str(ROOT / 'tests/RawRangeBudgetCli.cpp')]


if settings.tiff_baseline_source:
    tiff_baseline = settings.tiff_baseline_source.resolve()
    UNITS['tiff_traversal'] = ['tests/TiffTraversalCli.cpp', 'source/UnifiedSignatureScanner.cpp']
    UNITS['tiff_traversal_baseline'] = ['tests/TiffTraversalCli.cpp', str(tiff_baseline / 'source/UnifiedSignatureScanner.cpp')]


if settings.tiff_initial_baseline_source:
    initial_baseline = settings.tiff_initial_baseline_source.resolve()
    UNITS['tiff_initial'] = ['tests/TiffTraversalCli.cpp', 'source/UnifiedSignatureScanner.cpp']
    UNITS['tiff_initial_baseline'] = ['tests/TiffTraversalCli.cpp', str(initial_baseline / 'source/UnifiedSignatureScanner.cpp')]


def build(item):
    name, files = item
    command = ['g++', '-std=c++17', '-O2', '-Isource']
    if name in ('tiff_initial', 'tiff_initial_baseline'):
        command += ['-DJPEGSNOOP_TRAVERSAL_TESTING']
    if name == 'tiff_initial':
        command += ['-DTIFF_INITIAL_IFD_PROOF']
    if name == 'tiff_initial_baseline':
        command += ['-DTIFF_TRAVERSAL_SOURCE="' + str(initial_baseline / 'source/TiffDngRecovery.cpp') + '"']
    if name == 'tiff_traversal_baseline':
        command += ['-DTIFF_TRAVERSAL_SOURCE="' + str(tiff_baseline / 'source/TiffDngRecovery.cpp') + '"']
    if name == 'raw_pointer_memo_baseline':
        command = ['g++', '-std=c++17', '-O2', '-I' + str(pointer_baseline / 'source')]
    if name in ('raw_pointer_memo', 'raw_pointer_memo_baseline'):
        command += ['-DRAW_RANGE_BUDGET_CURRENT', '-DRAW_POINTER_WRAP_FREAD', '-Wl,--wrap=fread']
    if name == 'jpeg_parse_baseline':
        command = ['g++', '-std=c++17', '-O2', '-I' + str(entropy_baseline / 'source')]
    if name == 'raw_bounded_baseline':
        command = ['g++', '-std=c++17', '-O2', '-I' + str(baseline_source / 'source')]
    if name == 'raw_range_budget_baseline':
        command = ['g++', '-std=c++17', '-O2', '-I' + str(range_baseline_source / 'source')]
    if name == 'heif_budget_baseline':
        command = ['g++', '-std=c++17', '-O2', '-I' + str(heif_baseline_source / 'source')]
    if name == 'heif_budget':
        command += ['-DHEIF_PROGRESS_CURRENT=1']
    if name == 'raw_range_budget':
        command += ['-DRAW_RANGE_BUDGET_CURRENT=1']
    if name in ('raw_bounded_tiny', 'raw_bounded_fault'):
        command += ['-DJPEGSNOOP_TRAVERSAL_RAM_BYTES=256']
    if name == 'raw_bounded_fault':
        command += ['-DJPEGSNOOP_TRAVERSAL_TEST_FAULTS']
    if name.endswith('_indexed'):
        command += ['-DUNIFIED_SCAN_CLI']
    if name in ('avx2', 'idct'):
        command += ['-mavx2']
    if name == 'idct':
        command += ['-ffp-contract=off']
    if name == 'jpeg_recovery_regression':
        command += ['-DJPEG_REGRESSION_WRAP_FREAD', '-Wl,--wrap=fread']
    if name == 'jpeg_bounded_fault':
        command += ['-DJPEG_BOUNDED_WRAP_LINK', '-Wl,--wrap=link']
    if name in ('safe_export_recovery_regression', 'batch_active_stages'):
        command += ['-pthread']
    command += files + ['-o', str(BIN / name)]
    if REUSE and (BIN / name).is_file():
        return {'name': name, 'reused': True, 'command': command}
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    return {'name': name, 'returncode': result.returncode,
            'command': command, 'output': result.stdout + result.stderr}


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
    builds = list(executor.map(build, UNITS.items()))
if any(b.get('returncode', 0) for b in builds):
    print(json.dumps(builds, indent=2))
    raise SystemExit('Build failed')

tasks = []
import tempfile
tasks.append(('VideoRecoveryCore', 'C++ runtime', [str(BIN / 'video_core'), tempfile.mkdtemp(prefix='video_core_')]))
tasks.append(('VideoRecoveryRegression', 'Python runtime',
    [sys.executable, str(ROOT / 'tests/VideoRecoveryRegression.py'), '--cli', str(BIN / 'video'),
     '--report', str(BIN / 'video_regression.json')]))
tasks.append(('RawWindowsMacroCompatibility', 'compile compatibility',
    ['g++', '-std=c++14', '-Dsmall=char', '-I' + str(ROOT / 'source'),
     '-fsyntax-only', str(ROOT / 'source/CameraRawRecovery.cpp')]))
if settings.raw_pointer_baseline_source:
    tasks.append(('RawPointerMemoRegression', 'Python runtime + transient read fault',
        [sys.executable, str(ROOT / 'tests/RawPointerMemoRegression.py'),
         '--cli', str(BIN / 'raw_pointer_memo'), '--baseline-cli', str(BIN / 'raw_pointer_memo_baseline'),
         '--fault-supported', '--report', str(BIN / 'raw_pointer_memo.json')]))
if settings.tiff_baseline_source:
    for test in ('TiffTraversalRegression', 'TiffTraversalMemoryRegression'):
        tasks.append((test, 'Python real parser runtime',
            [sys.executable, str(ROOT / 'tests' / (test + '.py')),
             '--cli', str(BIN / 'tiff_traversal'), '--baseline-cli', str(BIN / 'tiff_traversal_baseline'),
             '--report', str(BIN / (test + '.json'))]))
if settings.tiff_initial_baseline_source:
    tasks.append(('TiffInitialIfdProofRegression', 'Python real parser runtime',
        [sys.executable, str(ROOT / 'tests/TiffInitialIfdProofRegression.py'),
         '--cli', str(BIN / 'tiff_initial'), '--baseline-cli', str(BIN / 'tiff_initial_baseline'),
         '--baseline-faults', '--report', str(BIN / 'tiff_initial_ifd_proof.json')]))
tasks.append(('JpegReaderMemchrSmoke', 'C++ runtime', [str(BIN / 'jpeg_reader_memchr'), str(BIN)]))
if settings.jpeg_entropy_baseline_source:
    tasks.append(('JpegEntropyMemchrRegression', 'Python runtime',
        [sys.executable, str(ROOT / 'tests/JpegEntropyMemchrRegression.py'),
         '--cli', str(BIN / 'jpeg'), '--indexed-cli', str(BIN / 'jpeg_indexed'),
         '--baseline-cli', str(BIN / 'jpeg_entropy_baseline'), '--report', str(BIN / 'jpeg_entropy_memchr.json')]))
    tasks.append(('JpegParseBenchmark', 'Python runtime + measurements',
        [sys.executable, str(ROOT / 'tests/JpegParseBenchmark.py'),
         '--reference-cli', str(BIN / 'jpeg_parse_baseline'),
         '--candidate-cli', str(BIN / 'jpeg_parse_benchmark'), '--report', str(BIN / 'jpeg_parse_benchmark.json')]))
bounded_command = [sys.executable, str(ROOT / 'tests/JpegBoundedPartialRegression.py'),
    '--cli', str(BIN / 'jpeg'), '--indexed-cli', str(BIN / 'jpeg_indexed'),
    '--fault-cli', str(BIN / 'jpeg_bounded_fault'), '--report', str(BIN / 'jpeg_bounded.json')]
if settings.jpeg_baseline_source:
    bounded_command += ['--baseline-cli', str(BIN / 'jpeg_bounded_baseline')]
tasks.append(('JpegBoundedPartialRegression', 'Python runtime', bounded_command))
(BIN / 'carver_case').mkdir(exist_ok=True)
for name in [n for n in UNITS if n not in ('video', 'video_core')][:13]:
    if name in ('avx2', 'idct') and not AVX2:
        continue
    arguments = []
    if name == 'carver_smoke':
        # Fresh output prefix, preserving earlier audit runs.
        import tempfile
        arguments = [tempfile.mkdtemp(prefix='jpeg_carver_smoke_')]
    elif name == 'integrity_smoke':
        arguments = [str(BIN / 'integrity_sample.jpg')]
    tasks.append((name, 'C++ runtime', [str(BIN / name)] + arguments))
tasks.append(('batch_active_stages', 'C++ concurrent runtime', [str(BIN / 'batch_active_stages')]))
tasks.append(('legacy_large_input', 'C++ runtime', [str(BIN / 'legacy_large_input')]))
tasks.append(('legacy_thumbnail_bounds', 'C++ runtime', [str(BIN / 'legacy_thumbnail_bounds')]))
tasks.append(('safe_export_recovery_regression', 'C++ runtime', [str(BIN / 'safe_export_recovery_regression')]))
tasks.append(('recovery_traversal_store', 'C++ runtime', [str(BIN / 'recovery_traversal_store')]))
tasks.append(('raw_progress_regression', 'C++ runtime', [str(BIN / 'raw_progress_regression')]))
raw_bounded_command = [sys.executable, str(ROOT / 'tests/RawBoundedTraversalRegression.py'),
    str(BIN / 'raw_bounded'), '--tiny-cli', str(BIN / 'raw_bounded_tiny'),
    '--fault-cli', str(BIN / 'raw_bounded_fault'), '--report', str(BIN / 'raw_bounded_traversal.json')]
if settings.raw_baseline_source:
    raw_bounded_command += ['--baseline-cli', str(BIN / 'raw_bounded_baseline')]
tasks.append(('RawBoundedTraversalRegression', 'Python runtime', raw_bounded_command))
raw_range_budget_command = [sys.executable, str(ROOT / 'tests/RawRangeBudgetRegression.py'),
    str(BIN / 'raw_range_budget'), '--report', str(BIN / 'raw_range_budget.json')]
if settings.raw_range_baseline_source:
    raw_range_budget_command += ['--baseline-cli', str(BIN / 'raw_range_budget_baseline')]
tasks.append(('RawRangeBudgetRegression', 'Python runtime', raw_range_budget_command))
heif_budget_command = [sys.executable, str(ROOT / 'tests/HeifBudgetRegression.py'), str(BIN / 'heif_budget'),
    '--report', str(BIN / 'heif_budget.json')]
if settings.heif_baseline_source:
    heif_budget_command += ['--baseline-cli', str(BIN / 'heif_budget_baseline')]
tasks.append(('HeifBudgetRegression', 'Python runtime', heif_budget_command))


runtime = [
    ('JpegExportLimitRealSmoke', 'jpeg'), ('PngWicCacheRealSmoke', 'png'),
    ('ExtraWicCacheRealSmoke', 'extra'), ('HeifWorkerCacheRealSmoke', 'heif'),
    ('PngRecoveryRealSmoke', 'png'), ('TiffDngRecoveryRealSmoke', 'tiff'),
    ('CameraRawRecoveryRealSmoke', 'raw'), ('HeifAvifRecoveryRealSmoke', 'heif'),
    ('ExtraImageRecoveryRealSmoke', 'extra'), ('WebpRecoveryRealSmoke', 'webp'),
    ('UnifiedSignatureScannerRealSmoke', 'index_scanner'), ('JpegRepairRealSmoke', 'repair'),
]
for name, binary in runtime:
    tasks.append((name, 'Python runtime', [sys.executable, str(ROOT / 'tests' / (name + '.py')), str(BIN / binary)]))
for name, binaries in [
    ('BatchCompactReportsRealSmoke', FORMATS[1:]),
    ('UnifiedSignatureCarverParitySmoke', [p for f in FORMATS for p in (f, f + '_indexed')]),
    ('AllFormatsExportLimitRealSmoke', FORMATS[1:]),
]:
    tasks.append((name, 'Python runtime', [sys.executable, str(ROOT / 'tests' / (name + '.py'))] + [str(BIN / p) for p in binaries]))
tasks += [
    ('PortableCxx14Compatibility', 'compile compatibility', ['g++', '-std=c++14',
        '-pedantic-errors', '-I' + str(ROOT / 'source'), '-fsyntax-only'] +
        [str(ROOT / 'source' / (name + '.cpp')) for name in
         ('JpegCarver', 'JpegIntegrity', 'JpegRepair', 'PngRecovery', 'WebpRecovery',
          'TiffDngRecovery', 'CameraRawRecovery', 'HeifAvifRecovery',
          'HeifBuiltinDecoder', 'ExtraImageRecovery', 'UnifiedSignatureScanner')]),
    ('LegacyRecoveryRegression', 'Python runtime + UBSan shim', [sys.executable,
        str(ROOT / 'tests/LegacyRecoveryRegression.py')]),
    ('CoreEnumerationRegression', 'Python runtime + UBSan shim', [sys.executable,
        str(ROOT / 'tests/CoreEnumerationRegression.py')]),
    ('BatchBoundaryHelpersRegression', 'Python runtime + UBSan shim', [sys.executable,
        str(ROOT / 'tests/BatchBoundaryHelpersRegression.py')]),
    ('LegacyBoundedViewRegression', 'Python runtime + UBSan shim', [sys.executable,
        str(ROOT / 'tests/LegacyBoundedViewRegression.py')]),
    ('JpegRecoveryRegressionSmoke', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/JpegRecoveryRegressionSmoke.py'), '--source-root', str(ROOT),
        '--probe-cli', str(BIN / 'jpeg_recovery_regression'), '--io-fault-supported']),
    ('ExtraRecoveryRegression', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/ExtraRecoveryRegression.py'), str(BIN / 'extra_recovery_regression'),
        str(BIN / 'extra_recovery_regression_indexed')]),
    ('PngRecoveryRegression', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/PngRecoveryRegression.py'), str(BIN / 'png_recovery_regression'),
        str(BIN / 'png_recovery_regression_indexed')]),
    ('RawTiffRecallRegression', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/RawTiffRecallRegression.py'), str(BIN / 'tiff'), str(BIN / 'raw'),
        '--indexed-tools', str(BIN / 'tiff_indexed'), str(BIN / 'raw_indexed')]),
    ('HeifMetadataRecallRegression', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/HeifMetadataRecallRegression.py'), str(BIN / 'heif'),
        '--indexed-tool', str(BIN / 'heif_indexed')]),
]
if settings.baseline_bin:
    tasks.append(('NoLossBaselineRegression', 'Python runtime', [sys.executable,
        str(ROOT / 'tests/NoLossBaselineRegression.py'), '--reference-bin', str(settings.baseline_bin.resolve()),
        '--candidate-bin', str(BIN), '--report', str(BIN / 'no_loss_comparison.json')]))

source_checks = '''WicRowAdvanceSmoke BatchCompactReportsSmoke BatchIntegrityTimingSmoke BatchEmptySignatureIndexSmoke
BuildVersionSmoke BatchPerformancePhase2Smoke BatchReliabilityWiringSmoke BatchStopAndJpegLimitSmoke
BatchWorkerWiringSmoke CameraRawBatchWiringSmoke ConfigurationUpdateCleanupSmoke ExtraImageBatchWiringSmoke
HeifAvifBatchWiringSmoke HeifBuiltinWiringSmoke HeifWorkerCacheSmoke OfflineAndPrintSmoke PngBatchWiringSmoke
PngExtraPerformanceSmoke ProductionCsvDisabledSmoke RepairExtensionWiringSmoke TiffDngBatchWiringSmoke
UnifiedSignatureBatchWiringSmoke JpegLegacyDhtSourceSmoke JpegLegacyCachedProbeSmoke JpegLegacyParseReuseSmoke
JpegLegacySingleParseSmoke'''.split()
webp_library_ready = (ROOT / 'third_party/libwebp/lib/libwebp.lib').is_file()
if webp_library_ready:
    source_checks.append('WebpBatchWiringSmoke')
for name in source_checks:
    tasks.append((name, 'source-level assertion', [sys.executable, str(ROOT / 'tests' / (name + '.py'))]))


def run(task):
    name, kind, command = task
    try:
        result = subprocess.run(command, cwd=BIN, text=True, capture_output=True, timeout=180)
    except (subprocess.TimeoutExpired, OSError) as error:
        return {'name': name, 'kind': kind, 'returncode': -1, 'status': 'FAIL',
                'command': command, 'output': repr(error)}
    return {'name': name, 'kind': kind, 'returncode': result.returncode,
            'status': 'PASS' if result.returncode == 0 else 'FAIL',
            'command': command, 'output': result.stdout + result.stderr}


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
    tests = list(executor.map(run, [task for task in tasks if task[0] != 'JpegParseBenchmark']))
# Keep measurements away from the suite's concurrent compilers/RAW tests.
tests += [run(task) for task in tasks if task[0] == 'JpegParseBenchmark']
for item in tests:
    print(item['status'], item['name'])
if source_fingerprints() != tested_sources:
    tests.append({'name': 'SourceSnapshotUnchanged', 'kind': 'verification integrity',
                  'status': 'FAIL', 'returncode': -1,
                  'output': 'Sources changed while the suite was running; rebuild and rerun the affected checks.'})
if not webp_library_ready:
    tests.append({
        'name': 'WebpBatchWiringSmoke', 'kind': 'source-level prerequisite',
        'status': 'NOT_RUN_PREREQUISITE',
        'reason': 'Source archive contains libwebp.lib.gz, not restored libwebp.lib. Windows CI runs Restore_WebP.ps1 first.',
    })
if not AVX2:
    for name in ('avx2', 'idct'):
        tests.append({'name': name, 'kind': 'C++ runtime', 'status': 'NOT_RUN_PREREQUISITE',
                      'reason': 'This host did not establish AVX2 CPU support.'})
import PIL
report = {
    'platform': sys.platform, 'python': sys.version, 'pillow': PIL.__version__,
    'source': str(ROOT), 'builds': builds, 'tests': tests,
    'tested_source_sha256': tested_sources,
    'passed': sum(t['status'] == 'PASS' for t in tests),
    'failed': sum(t['status'] == 'FAIL' for t in tests),
    'not_run_prerequisite': sum(t['status'] == 'NOT_RUN_PREREQUISITE' for t in tests),
    'limits': ['No Windows MFC execution', 'No WIC pixel decoding on Linux',
               'No PowerShell comparator runtime', 'WebP compiled without WEBP_BUNDLED_CODEC'],
}
if not settings.baseline_bin:
    report['limits'].append('No frozen reference CLI baseline supplied')
if not settings.raw_range_baseline_source:
    report['limits'].append('No frozen 59b3 source supplied for RAW export-range comparison')
(BIN / 'test_results_final.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
print('FINAL', report['passed'], 'PASS;', report['failed'], 'FAIL;',
      report['not_run_prerequisite'], 'NOT_RUN_PREREQUISITE')
raise SystemExit(bool(report['failed']))
