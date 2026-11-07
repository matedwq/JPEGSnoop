param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$bin = Join-Path $root '_test_bin'
$object = Join-Path $bin 'B7JpegAvx2.obj'
& cl.exe /nologo /EHsc /std:c++17 /O2 /arch:AVX2 /c "/Fo$object" `
    (Join-Path $BaselineSourceRoot 'source/JpegAvx2.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b7 AVX2 compilation failed' }
$baseline = Join-Path $bin 'jpeg_bounded_baseline.exe'
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$BaselineSourceRoot/source" "/Fo$bin/" "/Fe$baseline" `
    (Join-Path $BaselineSourceRoot 'source/JpegCarver.cpp') `
    (Join-Path $BaselineSourceRoot 'tests/JpegCarverCli.cpp') $object
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b7 JPEG CLI compilation failed' }
& python (Join-Path $root 'tests/JpegBoundedPartialRegression.py') `
    --cli (Join-Path $bin 'jpeg.exe') --indexed-cli (Join-Path $bin 'jpeg_indexed.exe') `
    --baseline-cli $baseline --report (Join-Path $bin 'jpeg_bounded.json')
if ($LASTEXITCODE -ne 0) { throw 'Bounded JPEG regression failed' }
