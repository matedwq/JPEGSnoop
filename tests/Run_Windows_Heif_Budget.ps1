param([string]$BaselineSourceRoot = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$bin = Join-Path $root '_test_bin'
[void][IO.Directory]::CreateDirectory($bin)
function Build-HeifBudget([string]$Name, [string]$SourceRoot, [bool]$Current) {
    $objects = Join-Path $bin ($Name + '_objects')
    [void][IO.Directory]::CreateDirectory($objects)
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/O2', '/W3',
        "/I$SourceRoot\source", "/Fo$objects\", "/Fe$(Join-Path $bin ($Name + '.exe'))")
    if ($Current) { $arguments += '/DHEIF_PROGRESS_CURRENT=1' }
    $arguments += @((Join-Path $SourceRoot 'source\HeifAvifRecovery.cpp'),
        (Join-Path $SourceRoot 'source\HeifBuiltinDecoder.cpp'),
        (Join-Path $SourceRoot 'source\UnifiedSignatureScanner.cpp'),
        (Join-Path $root 'tests\HeifBudgetCli.cpp'))
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "HEIF probe $Name compilation failed" }
}
Build-HeifBudget 'heif_budget' $root $true
$arguments = @((Join-Path $root 'tests\HeifBudgetRegression.py'),
    (Join-Path $bin 'heif_budget.exe'), '--report', (Join-Path $bin 'heif_budget.json'))
if (-not [string]::IsNullOrWhiteSpace($BaselineSourceRoot)) {
    $BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
    Build-HeifBudget 'heif_budget_baseline' $BaselineSourceRoot $false
    $arguments += @('--baseline-cli', (Join-Path $bin 'heif_budget_baseline.exe'))
}
& python @arguments
if ($LASTEXITCODE -ne 0) { throw 'HEIF size proof, zero-width processing or frozen-b5 output parity failed' }
