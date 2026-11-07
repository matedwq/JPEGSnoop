param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$bin = Join-Path $root '_test_bin'
foreach ($item in @(@('raw_pointer_memo', $root), @('raw_pointer_memo_baseline', $BaselineSourceRoot))) {
    $name, $source = $item
    $objects = Join-Path $bin ($name + '_objects')
    New-Item -ItemType Directory -Force -Path $objects | Out-Null
    & cl.exe /nologo /EHsc /std:c++17 /O2 /W3 /DRAW_RANGE_BUDGET_CURRENT `
        "/I$source/source" "/Fo$objects/" "/Fe$(Join-Path $bin ($name + '.exe'))" `
        (Join-Path $source 'source/CameraRawRecovery.cpp') `
        (Join-Path $source 'source/UnifiedSignatureScanner.cpp') `
        (Join-Path $root 'tests/RawRangeBudgetCli.cpp')
    if ($LASTEXITCODE -ne 0) { throw "$name compilation failed" }
}
& python (Join-Path $root 'tests/RawPointerMemoRegression.py') `
    --cli (Join-Path $bin 'raw_pointer_memo.exe') `
    --baseline-cli (Join-Path $bin 'raw_pointer_memo_baseline.exe') `
    --report (Join-Path $bin 'raw_pointer_memo.json')
if ($LASTEXITCODE -ne 0) { throw 'RAW pointer memo byte/inspection/repair parity failed' }
