param([Parameter(Mandatory = $true)][string]$BaselineSourceRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BaselineSourceRoot = (Resolve-Path -LiteralPath $BaselineSourceRoot).Path
$bin = Join-Path $root '_test_bin'
$object = Join-Path $bin 'B8EntropyAvx2.obj'
& cl.exe /nologo /EHsc /std:c++17 /O2 /arch:AVX2 /c "/Fo$object" `
    (Join-Path $BaselineSourceRoot 'source/JpegAvx2.cpp')
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b8 AVX2 compilation failed' }
$baseline = Join-Path $bin 'jpeg_entropy_baseline.exe'
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$BaselineSourceRoot/source" "/Fo$bin/" "/Fe$baseline" `
    (Join-Path $BaselineSourceRoot 'source/JpegCarver.cpp') `
    (Join-Path $BaselineSourceRoot 'tests/JpegCarverCli.cpp') $object
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b8 JPEG CLI compilation failed' }
$baselineBench = Join-Path $bin 'jpeg_parse_baseline.exe'
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$BaselineSourceRoot/source" "/Fo$bin/" "/Fe$baselineBench" `
    (Join-Path $BaselineSourceRoot 'source/JpegCarver.cpp') `
    (Join-Path $root 'tests/JpegParseBenchmarkCli.cpp') $object
if ($LASTEXITCODE -ne 0) { throw 'Frozen-b8 parser benchmark compilation failed' }
$candidateBench = Join-Path $bin 'jpeg_parse_benchmark.exe'
& cl.exe /nologo /EHsc /std:c++17 /O2 /W3 "/I$root/source" "/Fo$bin/" "/Fe$candidateBench" `
    (Join-Path $root 'source/JpegCarver.cpp') `
    (Join-Path $root 'tests/JpegParseBenchmarkCli.cpp') (Join-Path $bin 'JpegAvx2.obj')
if ($LASTEXITCODE -ne 0) { throw 'Candidate parser benchmark compilation failed' }
& python (Join-Path $root 'tests/JpegEntropyMemchrRegression.py') `
    --cli (Join-Path $bin 'jpeg.exe') --indexed-cli (Join-Path $bin 'jpeg_indexed.exe') `
    --baseline-cli $baseline --report (Join-Path $bin 'jpeg_entropy_memchr.json')
if ($LASTEXITCODE -ne 0) { throw 'Exact b8 entropy-boundary comparison failed' }
& python (Join-Path $root 'tests/JpegParseBenchmark.py') `
    --reference-cli $baselineBench --candidate-cli $candidateBench `
    --report (Join-Path $bin 'jpeg_parse_benchmark.json')
if ($LASTEXITCODE -ne 0) { throw 'Parser measurement or benchmark export parity failed' }
