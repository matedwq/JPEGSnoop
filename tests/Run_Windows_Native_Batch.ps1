# Real MFC Batch supervisor/child threads/filesystem/codecs, with GUI startup
# replaced only in an isolated generated project. Production EXE is untouched.
param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$native = Join-Path $root '_native_batch_test'
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
foreach ($target in @(@('reference', $BaselineSourceRoot), @('candidate', $root))) {
    $build = Join-Path $native $target[0]
    & python (Join-Path $root 'tests\Generate_Windows_Native_Batch.py') `
        --source-root $target[1] --build-dir $build
    if ($LASTEXITCODE -ne 0) { throw "Native Batch $($target[0]) project generation failed" }
    & msbuild (Join-Path $build 'NativeBatchHarness.vcxproj') /m `
        /p:Configuration=Release /p:Platform=x64 /verbosity:minimal
    if ($LASTEXITCODE -ne 0) { throw "Native Batch $($target[0]) MSVC build failed" }
}
& python (Join-Path $root 'tests\WindowsNativeBatchRegression.py') `
    --reference-exe (Join-Path $native 'reference\out\NativeBatchHarness.exe') `
    --candidate-exe (Join-Path $native 'candidate\out\NativeBatchHarness.exe') `
    --report (Join-Path $native 'native_batch_comparison.json') `
    --work-dir (Join-Path $native ('results_' + [guid]::NewGuid().ToString('N')))
if ($LASTEXITCODE -ne 0) { throw 'Real MFC Batch regression failed' }
Write-Host 'Real Windows MFC Batch regression: PASSED.'
