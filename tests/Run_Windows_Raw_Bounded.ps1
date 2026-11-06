# Actual MSVC RAW parser and bounded storage, with a frozen 59b comparison.
param([string]$BaselineSourceRoot = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$bin = Join-Path $root '_test_bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$hasBaseline = -not [string]::IsNullOrWhiteSpace($BaselineSourceRoot)
if ($hasBaseline) {
    $BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
}
function Build-Raw([string]$Name, [string]$SourceRoot, [string[]]$Definitions = @()) {
    $objects = Join-Path $bin ($Name + '_objects')
    New-Item -ItemType Directory -Force -Path $objects | Out-Null
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/O2', '/W3',
                   "/I$SourceRoot\source", "/Fo$objects\", "/Fe$(Join-Path $bin ($Name + '.exe'))")
    foreach ($definition in $Definitions) { $arguments += "/D$definition" }
    $arguments += @((Join-Path $SourceRoot 'source\CameraRawRecovery.cpp'),
                    (Join-Path $SourceRoot 'source\UnifiedSignatureScanner.cpp'),
                    (Join-Path $root 'tests\RawBoundedTraversalCli.cpp'))
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "RAW bounded helper $Name compilation failed" }
}
Build-Raw 'raw_bounded' $root
Build-Raw 'raw_bounded_tiny' $root @('JPEGSNOOP_TRAVERSAL_RAM_BYTES=256')
Build-Raw 'raw_bounded_fault' $root @('JPEGSNOOP_TRAVERSAL_RAM_BYTES=256', 'JPEGSNOOP_TRAVERSAL_TEST_FAULTS')
# New test TU uses only the shared old/new public fields, with frozen headers
# first on the include path. It never links any candidate production source.
if ($hasBaseline) { Build-Raw 'raw_bounded_baseline' $BaselineSourceRoot }
& cl.exe /nologo /EHsc /std:c++14 /O2 /W3 "/I$root\source" "/Fo$bin\" `
    "/Fe$(Join-Path $bin 'recovery_traversal_store.exe')" `
    (Join-Path $root 'tests\RecoveryTraversalStoreRegression.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Exact traversal storage compilation failed' }
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$root\source" "/Fo$bin\" `
    "/Fe$(Join-Path $bin 'raw_progress_regression.exe')" `
    (Join-Path $root 'source\CameraRawRecovery.cpp') `
    (Join-Path $root 'source\UnifiedSignatureScanner.cpp') `
    (Join-Path $root 'tests\RawProgressRegression.cpp')
if ($LASTEXITCODE -ne 0) { throw 'RAW callback regression compilation failed' }
$failures = [System.Collections.Generic.List[string]]::new()
& (Join-Path $bin 'recovery_traversal_store.exe')
if ($LASTEXITCODE -ne 0) { $failures.Add('Exact traversal storage runtime') }
& (Join-Path $bin 'raw_progress_regression.exe')
if ($LASTEXITCODE -ne 0) { $failures.Add('RAW callback null/observe/throw byte and metadata parity') }
$rawArguments = @((Join-Path $root 'tests\RawBoundedTraversalRegression.py'),
    (Join-Path $bin 'raw_bounded.exe'),
    '--tiny-cli', (Join-Path $bin 'raw_bounded_tiny.exe'),
    '--fault-cli', (Join-Path $bin 'raw_bounded_fault.exe'),
    '--report', (Join-Path $bin 'raw_bounded_traversal.json'))
if ($hasBaseline) {
    $rawArguments += @('--baseline-cli', (Join-Path $bin 'raw_bounded_baseline.exe'))
} else {
    Write-Host 'Frozen 59b comparison NOT RUN: supply -BaselineSourceRoot for that additional check.'
}
& python @rawArguments
if ($LASTEXITCODE -ne 0) { $failures.Add('RAW byte/offset/order/metadata/repair comparison') }
if ($failures.Count) { throw ('RAW bounded regression failed: ' + ($failures -join '; ')) }
Write-Host 'MSVC RAW bounded traversal: PASS'
if ($hasBaseline) { Write-Host 'Frozen 59b no-loss comparison: PASS' }
