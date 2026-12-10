# Portable production-carver tests compiled with the matching MSVC toolchain
# as the MFC application. Run after ilammy/msvc-dev-cmd sets up cl.exe.
param([string]$BaselineBin = '', [string]$BaselineSourceRoot = '',
      [ValidateSet('x64', 'ARM64')][string]$Platform = 'x64')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if ($Platform -eq 'ARM64' -and $env:VSCMD_ARG_TGT_ARCH -ne 'arm64') {
    throw 'ARM64 tests require the ARM64 compiler environment.'
}
if ($Platform -eq 'ARM64' -and $BaselineSourceRoot) {
    throw 'Compile the historical x64 reference separately.'
}
$bin = Join-Path $root '_test_bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null

function Compile-Carver([string] $name, [string[]] $sources,
                        [string[]] $libraries = @(), [string[]] $defines = @(),
                        [string] $SourceRoot = $root, [string] $OutputDirectory = $bin) {
    Write-Host "Compiling $name with MSVC $Platform..."
    $output = Join-Path $OutputDirectory "$name.exe"
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/MT', '/O2', '/W3',
                   "/I$SourceRoot\source", "/Fo$OutputDirectory\", "/Fe$output")
    foreach ($definition in $defines) { $arguments += "/D$definition" }
    foreach ($file in $sources) { $arguments += (Join-Path $SourceRoot $file) }
    if ($libraries.Count -gt 0) {
        $arguments += '/link'
        foreach ($lib in $libraries) { $arguments += $lib }
    }
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "$name failed MSVC compilation ($LASTEXITCODE)" }
}

Compile-Carver 'video' @('source\VideoRecovery.cpp', 'tests\VideoRecoveryCli.cpp')
Compile-Carver 'video_core' @('source\VideoRecovery.cpp', 'tests\VideoRecoveryCore.cpp')
Compile-Carver 'safe_export' @('tests\SafeExportSmoke.cpp')
Compile-Carver 'safe_export_recovery_regression' @('tests\SafeExportRecoveryRegression.cpp')
Compile-Carver 'export_size_range' @('tests\ExportSizeRangeSmoke.cpp')
Compile-Carver 'legacy_export_span' @('tests\JpegLegacyExportSpanSmoke.cpp')
Compile-Carver 'legacy_scan_fast' @('tests\JpegLegacyScanFastSmoke.cpp')
Compile-Carver 'legacy_signature_search' @('tests\JpegLegacySignatureSearchSmoke.cpp')
Compile-Carver 'legacy_header_fast' @('tests\JpegLegacyHeaderFastSmoke.cpp')
Compile-Carver 'legacy_dht_bounds' @('tests\JpegLegacyDhtBoundsSmoke.cpp')
Compile-Carver 'legacy_thumbnail_bounds' @('tests\LegacyThumbnailBoundsSmoke.cpp')
Compile-Carver 'legacy_large_input' @('tests\LegacyLargeInputSmoke.cpp')
# Production compiles its AVX2 scanner separately; the runtime dispatcher in
# JpegCarver never executes it on an unsupported CPU.
$jpegAvx2 = @()
if ($Platform -eq 'x64') {
    $jpegAvx2Object = Join-Path $bin 'JpegAvx2.obj'
    & cl.exe /nologo /EHsc /std:c++17 /MT /O2 /arch:AVX2 /c "/Fo$jpegAvx2Object" `
        (Join-Path $root 'source\JpegAvx2.cpp')
    if ($LASTEXITCODE -ne 0) { throw 'AVX2 scanner compilation failed' }
    $jpegAvx2 = @($jpegAvx2Object)
}
Compile-Carver 'jpeg' @('source\JpegCarver.cpp', 'tests\JpegCarverCli.cpp') $jpegAvx2
Compile-Carver 'jpeg_carver_smoke' @('source\JpegCarver.cpp', 'tests\JpegCarverSmoke.cpp') $jpegAvx2
Compile-Carver 'jpeg_reader_memchr' @('tests\JpegReaderMemchrSmoke.cpp') $jpegAvx2
Compile-Carver 'jpeg_integrity_smoke' @('source\JpegIntegrity.cpp', 'tests\JpegIntegritySmoke.cpp')
Compile-Carver 'jpeg_repair_smoke' @('source\JpegIntegrity.cpp', 'source\JpegRepair.cpp', 'tests\JpegRepairSmoke.cpp')
Compile-Carver 'jpeg_automatic_repair_smoke' @('source\JpegCarver.cpp', 'source\JpegIntegrity.cpp',
                       'source\JpegRepair.cpp', 'tests\JpegAutomaticRepairSmoke.cpp') $jpegAvx2
Compile-Carver 'jpeg_repair' @('source\JpegIntegrity.cpp', 'source\JpegRepair.cpp', 'tests\JpegRepairCli.cpp')
Compile-Carver 'jpeg_recovery_regression' @('source\JpegCarver.cpp', 'source\JpegIntegrity.cpp',
                       'source\JpegRepair.cpp', 'source\UnifiedSignatureScanner.cpp',
                       'tests\JpegRecoveryRegressionCli.cpp') $jpegAvx2
Compile-Carver 'png' @('source\PngRecovery.cpp', 'tests\PngRecoveryCli.cpp')
$webpLibraryDir = Join-Path $root 'third_party/libwebp/lib'
if ($Platform -eq 'ARM64') { $webpLibraryDir = Join-Path $webpLibraryDir 'ARM64' }
$webpLibs = @((Join-Path $webpLibraryDir 'libwebpdemux.lib'), (Join-Path $webpLibraryDir 'libwebp.lib'))
if ($Platform -eq 'ARM64') { $webpLibs += (Join-Path $webpLibraryDir 'libsharpyuv.lib') }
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
                              'tests\JpegCarverCli.cpp') $jpegAvx2 @('UNIFIED_SCAN_CLI')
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
Compile-Carver 'extra_recovery_regression' @('source\ExtraImageRecovery.cpp',
                               $sharedIndex, 'tests\ExtraRecoveryRegressionCli.cpp')
Compile-Carver 'extra_recovery_regression_indexed' @('source\ExtraImageRecovery.cpp',
                               $sharedIndex, 'tests\ExtraRecoveryRegressionCli.cpp') @() @('UNIFIED_SCAN_CLI')
Compile-Carver 'png_recovery_regression' @('source\PngRecovery.cpp',
                               $sharedIndex, 'tests\PngRecoveryRegressionCli.cpp')
Compile-Carver 'png_recovery_regression_indexed' @('source\PngRecovery.cpp',
                               $sharedIndex, 'tests\PngRecoveryRegressionCli.cpp') @() @('UNIFIED_SCAN_CLI')

# Keep the scalar test translation unit at the baseline CPU target. Only the
# implementations below are compiled with AVX2, matching production dispatch.
if ($Platform -eq 'x64') {
    $jpegIdctAvx2 = Join-Path $bin 'JpegIdctAvx2.obj'
    & cl.exe /nologo /EHsc /std:c++17 /MT /O2 /fp:precise /arch:AVX2 /c "/Fo$jpegIdctAvx2" `
        (Join-Path $root 'source\JpegIdctAvx2.cpp')
    if ($LASTEXITCODE -ne 0) { throw 'AVX2 IDCT compilation failed' }
    Compile-Carver 'legacy_idct_avx2_smoke' @('tests\JpegLegacyIdctAvx2Smoke.cpp') @($jpegIdctAvx2)
    Compile-Carver 'jpeg_avx2_smoke' @('tests\JpegAvx2Smoke.cpp') $jpegAvx2
}

# Build the reference from a separate, frozen checkout; never use candidate
# sources or headers for these seven executables.
if (-not [string]::IsNullOrWhiteSpace($BaselineSourceRoot)) {
    if (-not [string]::IsNullOrWhiteSpace($BaselineBin)) {
        throw 'Supply either -BaselineSourceRoot or -BaselineBin, not both.'
    }
    $BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
    $BaselineBin = Join-Path $bin 'baseline'
    New-Item -ItemType Directory -Force -Path $BaselineBin | Out-Null
    $baselineAvx2 = Join-Path $BaselineBin 'JpegAvx2.obj'
    & cl.exe /nologo /EHsc /std:c++17 /MT /O2 /arch:AVX2 /c "/Fo$baselineAvx2" `
        (Join-Path $BaselineSourceRoot 'source\JpegAvx2.cpp')
    if ($LASTEXITCODE -ne 0) { throw 'Baseline AVX2 scanner compilation failed' }
    $baselineWebp = @((Join-Path $BaselineSourceRoot 'third_party\libwebp\lib\libwebp.lib'),
                      (Join-Path $BaselineSourceRoot 'third_party\libwebp\lib\libwebpdemux.lib'))
    foreach ($item in @(
        @('jpeg', @('source\JpegCarver.cpp', 'tests\JpegCarverCli.cpp'), @($baselineAvx2), @()),
        @('png', @('source\PngRecovery.cpp', 'tests\PngRecoveryCli.cpp'), @(), @()),
        @('webp', @('source\WebpRecovery.cpp', 'tests\WebpRecoveryCli.cpp'), $baselineWebp, @('WEBP_BUNDLED_CODEC')),
        @('tiff', @('source\TiffDngRecovery.cpp', 'tests\TiffDngRecoveryCli.cpp'), @(), @()),
        @('raw', @('source\CameraRawRecovery.cpp', 'tests\CameraRawRecoveryCli.cpp'), @(), @()),
        @('heif', @('source\HeifAvifRecovery.cpp', 'source\HeifBuiltinDecoder.cpp', 'tests\HeifAvifRecoveryCli.cpp'), @(), @()),
        @('extra', @('source\ExtraImageRecovery.cpp', 'tests\ExtraImageRecoveryCli.cpp'), @(), @())
    )) {
        Compile-Carver -name $item[0] -sources $item[1] -libraries $item[2] -defines $item[3] `
            -SourceRoot $BaselineSourceRoot -OutputDirectory $BaselineBin
    }
}

$script:runtimeFailures = [System.Collections.Generic.List[string]]::new()
$script:runtimePassed = 0
function Run-Test([string] $command, [string[]] $arguments = @()) {
    Write-Host "Test: $command $($arguments -join ' ')"
    try {
        & $command @arguments
        if ($LASTEXITCODE -ne 0) { throw "$command failed with exit code $LASTEXITCODE" }
        $script:runtimePassed++
    } catch {
        # The runtime cases use separate fixtures. Preserve every failure and
        # continue so one Windows-specific defect cannot hide the other cases.
        # Compilation still stops immediately when required binaries are absent.
        $failure = "$command $($arguments -join ' '): $($_.Exception.Message)"
        $script:runtimeFailures.Add($failure)
        Write-Warning "FAILED: $failure"
    }
}

Run-Test (Join-Path $bin 'safe_export.exe')
Run-Test (Join-Path $bin 'jpeg_reader_memchr.exe') @($bin)
Run-Test (Join-Path $bin 'safe_export_recovery_regression.exe')
Run-Test (Join-Path $bin 'export_size_range.exe')
Run-Test (Join-Path $bin 'legacy_export_span.exe')
Run-Test (Join-Path $bin 'legacy_scan_fast.exe')
Run-Test (Join-Path $bin 'legacy_signature_search.exe')
Run-Test (Join-Path $bin 'legacy_header_fast.exe')
Run-Test (Join-Path $bin 'legacy_dht_bounds.exe')
Run-Test (Join-Path $bin 'legacy_thumbnail_bounds.exe')
Run-Test (Join-Path $bin 'legacy_large_input.exe')
$carverSmokeDir = Join-Path $bin ('carver_smoke_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $carverSmokeDir | Out-Null
try {
    Run-Test (Join-Path $bin 'jpeg_carver_smoke.exe') @($carverSmokeDir)
    Run-Test (Join-Path $bin 'jpeg_integrity_smoke.exe') @((Join-Path $carverSmokeDir 'integrity.jpg'))
} finally {
    Remove-Item -LiteralPath $carverSmokeDir -Recurse -Force
}
Run-Test (Join-Path $bin 'jpeg_repair_smoke.exe')
Run-Test (Join-Path $bin 'jpeg_automatic_repair_smoke.exe')
$avx2Type = 'System.Runtime.Intrinsics.X86.Avx2' -as [type]
if ($Platform -eq 'x64' -and $null -ne $avx2Type -and $avx2Type::IsSupported) {
    Run-Test (Join-Path $bin 'legacy_idct_avx2_smoke.exe')
    Run-Test (Join-Path $bin 'jpeg_avx2_smoke.exe')
} else {
    Write-Host 'SKIP direct AVX2 unit execution: CPU support was not established by this PowerShell runtime.'
}
Run-Test 'python' @((Join-Path $root 'tests\JpegRepairRealSmoke.py'), (Join-Path $bin 'jpeg_repair.exe'))
Run-Test 'python' @((Join-Path $root 'tests\JpegRecoveryRegressionSmoke.py'),
                    '--source-root', $root, '--probe-cli', (Join-Path $bin 'jpeg_recovery_regression.exe'))
# The older source-level smoke scripts use import-time assertions, not
# unittest.TestCase. Python 3.12 returns exit code 5 for zero discovered
# unittest tests despite those assertions passing; run each script directly.
foreach ($name in @('BatchCompactReportsSmoke.py',
                    'BatchIntegrityTimingSmoke.py',
                    'BatchEmptySignatureIndexSmoke.py',
                    'BuildVersionSmoke.py',
                    'EmbeddedArtworkSmoke.py',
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
                    'WicRowAdvanceSmoke.py',
                    'JpegLegacyDhtSourceSmoke.py',
                    'JpegLegacyCachedProbeSmoke.py',
                    'JpegLegacyParseReuseSmoke.py',
                    'JpegLegacySingleParseSmoke.py')) {
    Run-Test 'python' @((Join-Path $root ('tests\' + $name)))
}
Run-Test (Join-Path $bin 'video_core.exe') @((Join-Path $bin ('video_core_' + [guid]::NewGuid().ToString('N'))))
Run-Test 'python' @((Join-Path $root 'tests\VideoRecoveryRegression.py'), '--cli', (Join-Path $bin 'video.exe'), '--report', (Join-Path $bin 'video_regression.json'))
Run-Test 'python' @((Join-Path $root 'tests\JpegExportLimitRealSmoke.py'), (Join-Path $bin 'jpeg.exe'))
Run-Test 'python' @((Join-Path $root 'tests\JpegBoundedPartialRegression.py'),
                    '--cli', (Join-Path $bin 'jpeg.exe'), '--indexed-cli', (Join-Path $bin 'jpeg_indexed.exe'),
                    '--report', (Join-Path $bin 'jpeg_bounded_current.json'))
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
Run-Test 'python' @((Join-Path $root 'tests\BatchCompactReportsRealSmoke.py'),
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
Run-Test 'python' @((Join-Path $root 'tests\ExtraRecoveryRegression.py'),
                    (Join-Path $bin 'extra_recovery_regression.exe'),
                    (Join-Path $bin 'extra_recovery_regression_indexed.exe'))
Run-Test 'python' @((Join-Path $root 'tests\PngRecoveryRegression.py'),
                    (Join-Path $bin 'png_recovery_regression.exe'),
                    (Join-Path $bin 'png_recovery_regression_indexed.exe'))
Run-Test 'python' @((Join-Path $root 'tests\RawTiffRecallRegression.py'),
                    (Join-Path $bin 'tiff.exe'), (Join-Path $bin 'raw.exe'),
                    '--indexed-tools', (Join-Path $bin 'tiff_indexed.exe'), (Join-Path $bin 'raw_indexed.exe'))
Run-Test 'python' @((Join-Path $root 'tests\HeifMetadataRecallRegression.py'),
                    (Join-Path $bin 'heif.exe'), '--indexed-tool', (Join-Path $bin 'heif_indexed.exe'))
if (-not [string]::IsNullOrWhiteSpace($BaselineBin)) {
    Run-Test 'python' @((Join-Path $root 'tests\NoLossBaselineRegression.py'),
                        '--reference-bin', $BaselineBin, '--candidate-bin', $bin,
                        '--report', (Join-Path $bin 'no_loss_comparison.json'))
} else {
    Write-Host 'Historical baseline comparison was not run: supply -BaselineBin with frozen reference CLIs.'
}
if ($script:runtimeFailures.Count -gt 0) {
    throw ("Windows $Platform regression: $($script:runtimePassed) passed, " +
        "$($script:runtimeFailures.Count) failed:`n" + ($script:runtimeFailures -join "`n"))
}
Write-Host "Windows $Platform portable-carver regression: PASSED ($($script:runtimePassed) executed cases)."
