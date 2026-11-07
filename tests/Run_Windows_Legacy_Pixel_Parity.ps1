param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot, [switch]$ReferencePixelsOff,
      [switch]$ExactOutputs, [string]$ReferenceName = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$native = Join-Path $root '_native_batch_test'
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$referenceTag = if ($ReferencePixelsOff) { 'b7' } else { 'b6' }
if ($ReferenceName) { $referenceTag = $ReferenceName }
$build = Join-Path $native ($referenceTag + '_reference')
& python (Join-Path $root 'tests/Generate_Windows_Native_Batch.py') `
    --source-root $BaselineSourceRoot --build-dir $build
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b6 native harness generation failed' }
& msbuild (Join-Path $build 'NativeBatchHarness.vcxproj') /m `
    /p:Configuration=Release /p:Platform=x64 /verbosity:minimal
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b6 native harness compilation failed' }
$candidate = Join-Path $native 'candidate/out/NativeBatchHarness.exe'
if (!(Test-Path -LiteralPath $candidate)) { throw 'Run native Batch regression before pixel parity' }
$extraArguments = @('--allow-bounded')
if ($ExactOutputs) { $extraArguments = @('--bounded-fixture') }
if ($ReferencePixelsOff) { $extraArguments += '--reference-pixels-off' }
& python (Join-Path $root 'tests/LegacyBatchPixelParity.py') `
    --reference-exe (Join-Path $build 'out/NativeBatchHarness.exe') `
    --candidate-exe $candidate --report (Join-Path $native ('legacy_pixel_parity_' + $referenceTag + '.json')) `
    --work-dir (Join-Path $native ('pixel_results_' + [guid]::NewGuid().ToString('N'))) @extraArguments
if ($LASTEXITCODE -ne 0) { throw 'Frozen-reference Batch original/repair parity failed' }
