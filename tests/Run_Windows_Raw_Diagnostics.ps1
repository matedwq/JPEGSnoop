param([string]$BaselineSourceRoot = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$bin = Join-Path $root '_test_bin'
[void][IO.Directory]::CreateDirectory($bin)
function Build-Diagnostic([string]$Name, [string]$SourceRoot, [bool]$Current) {
    $objects = Join-Path $bin ($Name + '_objects')
    [void][IO.Directory]::CreateDirectory($objects)
    $arguments = @('/nologo', '/EHsc', '/std:c++17', '/O2', '/W3',
        "/I$SourceRoot\source", "/Fo$objects\", "/Fe$(Join-Path $bin ($Name + '.exe'))", '/DRAW_RANGE_BUDGET_CURRENT=1')
    if ($Current) { $arguments += '/DRAW_DIAGNOSTIC_CLI=1' }
    $arguments += @((Join-Path $SourceRoot 'source\CameraRawRecovery.cpp'),
        (Join-Path $SourceRoot 'source\UnifiedSignatureScanner.cpp'),
        (Join-Path $root 'tests\RawRangeBudgetCli.cpp'))
    & cl.exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "Diagnostic probe $Name compilation failed" }
}
Build-Diagnostic 'raw_diagnostic' $root $true
$arguments = @((Join-Path $root 'tests\RawDiagnosticRegression.py'),
    (Join-Path $bin 'raw_diagnostic.exe'), (Join-Path $bin 'raw_diagnostic_journal_smoke.exe'),
    '--report', (Join-Path $bin 'raw_diagnostic.json'))
if (-not [string]::IsNullOrWhiteSpace($BaselineSourceRoot)) {
    $BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
    Build-Diagnostic 'raw_diagnostic_baseline' $BaselineSourceRoot $false
    $arguments += @('--baseline-cli', (Join-Path $bin 'raw_diagnostic_baseline.exe'))
}
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$root\source" "/Fo$bin\raw_diagnostic_journal_smoke.obj" `
    (Join-Path $root 'tests\RawDiagnosticJournalSmoke.cpp') "/Fe$bin\raw_diagnostic_journal_smoke.exe"
if ($LASTEXITCODE -ne 0) { throw 'Journal smoke compilation failed' }
& python @arguments
if ($LASTEXITCODE -ne 0) { throw 'RAW diagnostics changed exports or failed persistence/rotation' }
