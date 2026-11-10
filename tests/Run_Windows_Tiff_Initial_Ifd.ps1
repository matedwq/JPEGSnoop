param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$bin = Join-Path $root '_test_bin'
foreach ($item in @(@('tiff_initial', $root), @('tiff_initial_baseline', $BaselineSourceRoot))) {
    $name, $source = $item
    $objects = Join-Path $bin ($name + '_objects')
    New-Item -ItemType Directory -Force -Path $objects | Out-Null
    $sourceCpp = (Join-Path $source 'source/TiffDngRecovery.cpp').Replace('\', '/')
    $flags = @('/DJPEGSNOOP_TRAVERSAL_TESTING')
    if ($name -eq 'tiff_initial') { $flags += '/DTIFF_INITIAL_IFD_PROOF' }
    & cl.exe /nologo /EHsc /std:c++17 /O2 /W3 @flags "/DTIFF_TRAVERSAL_SOURCE=`"$sourceCpp`"" `
        "/I$source/source" "/Fo$objects/" "/Fe$(Join-Path $bin ($name + '.exe'))" `
        (Join-Path $source 'source/UnifiedSignatureScanner.cpp') `
        (Join-Path $root 'tests/TiffTraversalCli.cpp')
    if ($LASTEXITCODE -ne 0) { throw "$name compilation failed" }
}
& python (Join-Path $root 'tests/TiffInitialIfdProofRegression.py') `
    --cli (Join-Path $bin 'tiff_initial.exe') `
    --baseline-cli (Join-Path $bin 'tiff_initial_baseline.exe') --baseline-faults `
    --report (Join-Path $bin 'tiff_initial_ifd_proof.json')
if ($LASTEXITCODE -ne 0) { throw 'Initial-IFD proof recall or sparse continuation failed' }
