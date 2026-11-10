param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$bin = Join-Path $root '_test_bin'
foreach ($item in @(@('tiff_traversal', $root), @('tiff_traversal_baseline', $BaselineSourceRoot))) {
    $name, $source = $item
    $objects = Join-Path $bin ($name + '_objects')
    New-Item -ItemType Directory -Force -Path $objects | Out-Null
    $sourceCpp = (Join-Path $source 'source/TiffDngRecovery.cpp').Replace('\', '/')
    & cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/DTIFF_TRAVERSAL_SOURCE=`"$sourceCpp`"" `
        "/I$source/source" "/Fo$objects/" "/Fe$(Join-Path $bin ($name + '.exe'))" `
        (Join-Path $source 'source/UnifiedSignatureScanner.cpp') `
        (Join-Path $root 'tests/TiffTraversalCli.cpp')
    if ($LASTEXITCODE -ne 0) { throw "$name compilation failed" }
}
& python (Join-Path $root 'tests/TiffTraversalRegression.py') `
    --cli (Join-Path $bin 'tiff_traversal.exe') `
    --baseline-cli (Join-Path $bin 'tiff_traversal_baseline.exe') `
    --report (Join-Path $bin 'tiff_traversal.json')
if ($LASTEXITCODE -ne 0) { throw 'TIFF b10 byte/inspection/repair parity failed' }
& cl.exe /nologo /EHsc /std:c++14 /O2 /W4 /WX `
    "/Fe$(Join-Path $bin 'batch_active_stages.exe')" (Join-Path $root 'tests/BatchActiveStagesRegression.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Active worker registry compilation failed' }
& (Join-Path $bin 'batch_active_stages.exe')
if ($LASTEXITCODE -ne 0) { throw 'Active worker registry concurrency test failed' }
