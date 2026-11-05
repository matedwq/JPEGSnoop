# Portable production-carver tests compiled with the same MSVC x64 toolchain
# as the MFC application. Run after ilammy/msvc-dev-cmd sets up cl.exe.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$bin = Join-Path $root '_test_bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null

function Compile-Carver([string] $name, [string[]] $sources,
                        [string[]] $libraries = @(), [string[]] $defines = @()) {
    Write-Host "Compiling $name with MSVC x64..."
    $output = Join-Path $bin "$name.exe"
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/O2', '/W3',
                   "/I$root\source", "/Fo$bin\", "/Fe$output")
    foreach ($definition in $defines) { $arguments += "/D$definition" }
    foreach ($file in $sources) { $arguments += (Join-Path $root $file) }
    if ($libraries.Count -gt 0) {
        $arguments += '/link'
        foreach ($lib in $libraries) { $arguments += $lib }
    }
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "$name failed MSVC compilation ($LASTEXITCODE)" }
}

Compile-Carver 'safe_export' @('tests\SafeExportSmoke.cpp')
Compile-Carver 'export_size_range' @('tests\ExportSizeRangeSmoke.cpp')
Compile-Carver 'legacy_export_span' @('tests\JpegLegacyExportSpanSmoke.cpp')
Compile-Carver 'legacy_scan_fast' @('tests\JpegLegacyScanFastSmoke.cpp')
Compile-Carver 'legacy_signature_search' @('tests\JpegLegacySignatureSearchSmoke.cpp')
Compile-Carver 'legacy_header_fast' @('tests\JpegLegacyHeaderFastSmoke.cpp')
Compile-Carver 'legacy_dht_bounds' @('tests\JpegLegacyDhtBoundsSmoke.cpp')
# Production compiles its AVX2 scanner separately; the runtime dispatcher in
# JpegCarver never executes it on an unsupported CPU.
$jpegAvx2 = Join-Path $bin 'JpegAvx2.obj'
& cl.exe /nologo /EHsc /std:c++17 /O2 /arch:AVX2 /c "/Fo$jpegAvx2" `
    (Join-Path $root 'source\JpegAvx2.cpp')
if ($LASTEXITCODE -ne 0) { throw 'AVX2 scanner compilation failed' }
Compile-Carver 'jpeg' @('source\JpegCarver.cpp', 'tests\JpegCarverCli.cpp') @($jpegAvx2)
Compile-Carver 'png' @('source\PngRecovery.cpp', 'tests\PngRecoveryCli.cpp')
$webpLibs = @((Join-Path $root 'third_party\libwebp\lib\libwebp.lib'),
              (Join-Path $root 'third_party\libwebp\lib\libwebpdemux.lib'))
Compile-Carver 'webp' @('source\WebpRecovery.cpp', 'tests\WebpRecoveryCli.cpp') $webpLibs @('WEBP_BUNDLED_CODEC')
Compile-Carver 'tiff' @('source\TiffDngRecovery.cpp', 'tests\TiffDngRecoveryCli.cpp')
Compile-Carver 'raw' @('source\CameraRawRecovery.cpp', 'tests\CameraRawRecoveryCli.cpp')
Compile-Carver 'heif' @('source\HeifAvifRecovery.cpp', 'source\HeifBuiltinDecoder.cpp',
                       'tests\HeifAvifRecoveryCli.cpp')
Compile-Carver 'extra' @('source\ExtraImageRecovery.cpp', 'tests\ExtraImageRecoveryCli.cpp')

# Compile both paths from the very same production carver sources: direct
# exhaustive scanning and the optional shared signature index. Compare exact
# output bytes and repaired copies, not just the number of returned images.
$sharedIndex = 'source\UnifiedSignatureScanner.cpp'
Compile-Carver 'index_scanner' @($sharedIndex, 'tests\UnifiedSignatureScannerCli.cpp')
Compile-Carver 'jpeg_indexed' @('source\JpegCarver.cpp', $sharedIndex,
                              'tests\JpegCarverCli.cpp') @($jpegAvx2) @('UNIFIED_SCAN_CLI')
Compile-Carver 'png_indexed' @('source\PngRecovery.cpp', $sharedIndex,
                             'tests\PngRecoveryCli.cpp') @() @('UNIFIED_SCAN_CLI')
Compile-Carver 'webp_indexed' @('source\WebpRecovery.cpp', $sharedIndex,
                              'tests\WebpRecoveryCli.cpp') $webpLibs @('WEBP_BUNDLED_CODEC', 'UNIFIED_SCAN_CLI')
Compile-Carver 'tiff_indexed' @('source\TiffDngRecovery.cpp', $sharedIndex,
                              'tests\TiffDngRecoveryCli.cpp') @() @('UNIFIED_SCAN_CLI')
Compile-Carver 'raw_indexed' @('source\CameraRawRecovery.cpp', $sharedIndex,
                             'tests\CameraRawRecoveryCli.cpp') @() @('UNIFIED_SCAN_CLI')
Compile-Carver 'heif_indexed' @('source\HeifAvifRecovery.cpp',
                              'source\HeifBuiltinDecoder.cpp', $sharedIndex,
                              'tests\HeifAvifRecoveryCli.cpp') @() @('UNIFIED_SCAN_CLI')
Compile-Carver 'extra_indexed' @('source\ExtraImageRecovery.cpp', $sharedIndex,
                               'tests\ExtraImageRecoveryCli.cpp') @() @('UNIFIED_SCAN_CLI')

function Run-Test([string] $command, [string[]] $arguments = @()) {
    Write-Host "Test: $command $($arguments -join ' ')"
    & $command @arguments
    if ($LASTEXITCODE -ne 0) { throw "$command failed with exit code $LASTEXITCODE" }
}

Run-Test (Join-Path $bin 'safe_export.exe')
Run-Test (Join-Path $bin 'export_size_range.exe')
Run-Test (Join-Path $bin 'legacy_export_span.exe')
Run-Test (Join-Path $bin 'legacy_scan_fast.exe')
Run-Test (Join-Path $bin 'legacy_signature_search.exe')
Run-Test (Join-Path $bin 'legacy_header_fast.exe')
Run-Test (Join-Path $bin 'legacy_dht_bounds.exe')
# The older source-level smoke scripts use import-time assertions, not
# unittest.TestCase. Python 3.12 returns exit code 5 for zero discovered
# unittest tests despite those assertions passing; run each script directly.
foreach ($name in @('BatchCompactReportsSmoke.py',
                    'BatchIntegrityTimingSmoke.py',
                    'BatchEmptySignatureIndexSmoke.py',
                    'BuildVersionSmoke.py',
                    'BatchPerformancePhase2Smoke.py',
                    'BatchReliabilityWiringSmoke.py',
                    'BatchStopAndJpegLimitSmoke.py',
                    'BatchWorkerWiringSmoke.py',
                    'CameraRawBatchWiringSmoke.py',
                    'ConfigurationUpdateCleanupSmoke.py',
                    'ExtraImageBatchWiringSmoke.py',
                    'HeifAvifBatchWiringSmoke.py',
                    'HeifBuiltinWiringSmoke.py',
                    'HeifWorkerCacheSmoke.py',
                    'OfflineAndPrintSmoke.py',
                    'PngBatchWiringSmoke.py',
                    'PngExtraPerformanceSmoke.py',
                    'ProductionCsvDisabledSmoke.py',
                    'RepairExtensionWiringSmoke.py',
                    'TiffDngBatchWiringSmoke.py',
                    'UnifiedSignatureBatchWiringSmoke.py',
                    'WebpBatchWiringSmoke.py',
                    'JpegLegacyDhtSourceSmoke.py',
                    'JpegLegacyCachedProbeSmoke.py',
                    'JpegLegacyParseReuseSmoke.py',
                    'JpegLegacySingleParseSmoke.py')) {
    Run-Test 'python' @((Join-Path $root ('tests\' + $name)))
}
Run-Test 'python' @((Join-Path $root 'tests\JpegExportLimitRealSmoke.py'), (Join-Path $bin 'jpeg.exe'))
Run-Test 'python' @((Join-Path $root 'tests\PngWicCacheRealSmoke.py'), (Join-Path $bin 'png.exe'))
Run-Test 'python' @((Join-Path $root 'tests\ExtraWicCacheRealSmoke.py'), (Join-Path $bin 'extra.exe'))
Run-Test 'python' @((Join-Path $root 'tests\HeifWorkerCacheRealSmoke.py'), (Join-Path $bin 'heif.exe'))
foreach ($item in @(@('png', 'PngRecoveryRealSmoke.py'),
                   @('tiff', 'TiffDngRecoveryRealSmoke.py'),
                   @('raw', 'CameraRawRecoveryRealSmoke.py'),
                   @('heif', 'HeifAvifRecoveryRealSmoke.py'),
                   @('extra', 'ExtraImageRecoveryRealSmoke.py'))) {
    Run-Test 'python' @((Join-Path $root ('tests\' + $item[1])), (Join-Path $bin ($item[0] + '.exe')))
}
Run-Test 'python' @((Join-Path $root 'tests\WebpRecoveryRealSmoke.py'),
                    (Join-Path $bin 'webp.exe'), '--bundled-codec')
Run-Test 'python' @((Join-Path $root 'tests\AllFormatsExportLimitRealSmoke.py'),
                    (Join-Path $bin 'png.exe'), (Join-Path $bin 'webp.exe'),
                    (Join-Path $bin 'tiff.exe'), (Join-Path $bin 'raw.exe'),
                    (Join-Path $bin 'heif.exe'), (Join-Path $bin 'extra.exe'))
Run-Test 'python' @((Join-Path $root 'tests\UnifiedSignatureScannerRealSmoke.py'),
                    (Join-Path $bin 'index_scanner.exe'))
Run-Test 'python' @((Join-Path $root 'tests\UnifiedSignatureCarverParitySmoke.py'),
                    (Join-Path $bin 'jpeg.exe'), (Join-Path $bin 'jpeg_indexed.exe'),
                    (Join-Path $bin 'png.exe'), (Join-Path $bin 'png_indexed.exe'),
                    (Join-Path $bin 'webp.exe'), (Join-Path $bin 'webp_indexed.exe'),
                    (Join-Path $bin 'tiff.exe'), (Join-Path $bin 'tiff_indexed.exe'),
                    (Join-Path $bin 'raw.exe'), (Join-Path $bin 'raw_indexed.exe'),
                    (Join-Path $bin 'heif.exe'), (Join-Path $bin 'heif_indexed.exe'),
                    (Join-Path $bin 'extra.exe'), (Join-Path $bin 'extra_indexed.exe'))
Write-Host 'Windows x64 portable-carver regression: PASSED.'
