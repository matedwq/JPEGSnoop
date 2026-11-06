# Production RAW range-proof regression; full sparse case plus frozen b3 parity.
param([string]$BaselineSourceRoot = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$bin = Join-Path $root '_test_bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$hasBaseline = -not [string]::IsNullOrWhiteSpace($BaselineSourceRoot)
if ($hasBaseline) {
    $BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
    $header = Get-Content -LiteralPath (Join-Path $BaselineSourceRoot 'source\snoop.h') -Raw
    if ($header -notmatch 'VERSION_STR\s+_T\("1\.8\.6\.5\.9b3"\)') {
        throw 'RAW range baseline must be the frozen 1.8.6.5.9b3 source (CI uses cddf75b4e78296cc2c9b93acb33dc30df2adc98a).'
    }
}
function Build-Range([string]$Name, [string]$SourceRoot, [bool]$Current) {
    $objects = Join-Path $bin ($Name + '_objects')
    New-Item -ItemType Directory -Force -Path $objects | Out-Null
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/O2', '/W3',
                   "/I$SourceRoot\source", "/Fo$objects\", "/Fe$(Join-Path $bin ($Name + '.exe'))")
    if ($Current) { $arguments += '/DRAW_RANGE_BUDGET_CURRENT=1' }
    $arguments += @((Join-Path $SourceRoot 'source\CameraRawRecovery.cpp'),
                    (Join-Path $SourceRoot 'source\UnifiedSignatureScanner.cpp'),
                    (Join-Path $root 'tests\RawRangeBudgetCli.cpp'))
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "RAW range probe $Name compilation failed" }
}
Build-Range 'raw_range_budget' $root $true
if ($hasBaseline) { Build-Range 'raw_range_budget_baseline' $BaselineSourceRoot $false }
$arguments = @((Join-Path $root 'tests\RawRangeBudgetRegression.py'),
    (Join-Path $bin 'raw_range_budget.exe'),
    '--report', (Join-Path $bin 'raw_range_budget.json'))
if ($hasBaseline) {
    $arguments += @('--baseline-cli', (Join-Path $bin 'raw_range_budget_baseline.exe'))
} else {
    Write-Warning 'Frozen b3 comparison NOT RUN: supply -BaselineSourceRoot for byte/offset/multiplicity parity.'
}
# Deliberately omit --small-only: CI and the normal runner execute the sparse case.
& python @arguments
if ($LASTEXITCODE -ne 0) { throw 'RAW range proof, continued signature search or frozen b3 parity failed' }
Write-Host 'MSVC RAW range proof and synthetic 4.5-GiB continued-search regression: PASS'
