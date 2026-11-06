#requires -Version 5.1
# Exercise the real read-only metadata capture tool on a tiny, protected source.
param([string]$ToolPath = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if ([string]::IsNullOrWhiteSpace($ToolPath)) { $ToolPath = Join-Path $root 'tools\Extract_RAW_Metadata.ps1' }
$ToolPath = (Resolve-Path -LiteralPath $ToolPath).Path

function Require([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Hash-Bytes([byte[]]$Bytes) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($algorithm.ComputeHash($Bytes))).Replace('-', '').ToLowerInvariant() }
    finally { $algorithm.Dispose() }
}
function Require-Bytes([byte[]]$Actual, [byte[]]$Expected, [string]$Message) {
    Require ($Actual.Length -eq $Expected.Length) ($Message + ': length')
    for ($i = 0; $i -lt $Actual.Length; ++$i) {
        if ($Actual[$i] -ne $Expected[$i]) { throw ($Message + ': byte ' + $i) }
    }
}

$scratch = Join-Path ([IO.Path]::GetTempPath()) ('jpegsnoop_metadata_smoke_' + [Guid]::NewGuid().ToString('N'))
$source = Join-Path $scratch 'tiny_raw_source.bin'
$protectedSources = New-Object 'System.Collections.Generic.List[string]'
try {
    [void][IO.Directory]::CreateDirectory($scratch)
    $output = Join-Path $scratch 'captures'
    [void][IO.Directory]::CreateDirectory($output)
    [byte[]]$bytes = New-Object byte[] 4096
    for ($i = 0; $i -lt $bytes.Length; ++$i) { $bytes[$i] = [byte](($i * 17 + 3) % 251) }
    # TIFF-based RAW candidate at 128; first IFD = candidate + 32 = 160.
    [byte[]]$header = @(73, 73, 42, 0, 32, 0, 0, 0)
    [Array]::Copy($header, 0, $bytes, 128, $header.Length)
    for ($i = 160; $i -lt 166; ++$i) { $bytes[$i] = 0 }
    [IO.File]::WriteAllBytes($source, $bytes)
    $before = Get-Item -LiteralPath $source
    $before.IsReadOnly = $true
    $protectedSources.Add($source)
    $before.Refresh()
    $lastWrite = $before.LastWriteTimeUtc.Ticks
    $sourceHash = Hash-Bytes $bytes

    # One witness duplicates first IFD; the other is clamped to six bytes at EOF.
    & $ToolPath -SourceFile $source -OutputDirectory $output -CandidateOffset 128 -IfdOffsets @([long]160, [long]4090)
    $archives = @(Get-ChildItem -LiteralPath $output -Filter '*.zip' -File)
    Require ($archives.Count -eq 1) 'Capture did not create exactly one diagnostic ZIP'
    Require ($archives[0].Length -lt 16384) 'Tiny capture unexpectedly contains large data'
    $firstZip = $archives[0].FullName
    $firstZipHash = (Get-FileHash -LiteralPath $firstZip -Algorithm SHA256).Hash
    $bundles = @(Get-ChildItem -LiteralPath $output -Directory)
    Require ($bundles.Count -eq 1) 'Capture did not retain exactly one metadata bundle'
    $manifest = Get-Content -LiteralPath (Join-Path $bundles[0].FullName 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    Require ($manifest.format -eq 'JPEGsnoop RAW metadata sample v1') 'Unexpected diagnostic manifest format'
    Require ([long]$manifest.sourceLogicalLengthBytes -eq 4096) 'Manifest source length changed'
    Require ([long]$manifest.sourceLogicalLengthBytesAfterCapture -eq 4096) 'Capture changed source length'
    Require (-not $manifest.sourceChangedDuringCapture) 'Stable source was reported as changed'
    Require ([long]$manifest.candidateAbsoluteOffset -eq 128) 'Candidate source offset was lost'
    Require ([long]$manifest.candidateHeader.firstIfdRelativeOffset -eq 32) 'Relative first IFD was decoded incorrectly'
    Require ([long]$manifest.candidateHeader.firstIfdAbsoluteOffset -eq 160) 'Absolute first IFD was decoded incorrectly'
    $parts = @($manifest.parts)
    Require ($parts.Count -eq 3) 'Duplicate witness/first-IFD windows were not merged'
    [long]$sampled = 0
    foreach ($part in $parts) {
        $partPath = Join-Path $bundles[0].FullName $part.file
        [byte[]]$actual = [IO.File]::ReadAllBytes($partPath)
        [byte[]]$expected = New-Object byte[] ([int]$part.capturedBytes)
        [Array]::Copy($bytes, [int]$part.absoluteOffset, $expected, 0, $expected.Length)
        Require-Bytes $actual $expected 'Sample does not match source bytes at its absolute offset'
        Require ((Hash-Bytes $actual) -eq $part.sha256) 'Sample hash differs from manifest'
        $sampled += $actual.Length
    }
    Require ($sampled -eq (64 + (4096 - 160) + 6)) 'Capture read an unexpected amount of source data'
    $firstIfd = @($parts | Where-Object { [long]$_.absoluteOffset -eq 160 })
    Require ($firstIfd.Count -eq 1) 'First-IFD sample missing'
    Require ((@($firstIfd[0].roles) -contains 'witness-ifd') -and
             (@($firstIfd[0].roles) -contains 'header-first-ifd')) 'Merged sample roles were lost'
    $tail = @($parts | Where-Object { [long]$_.absoluteOffset -eq 4090 })
    Require ($tail.Count -eq 1 -and $tail[0].capturedBytes -eq 6 -and $tail[0].clampedAtEndOfSource) 'EOF window was not clamped exactly'

    $unpacked = Join-Path $scratch 'unpacked'
    Expand-Archive -LiteralPath $firstZip -DestinationPath $unpacked
    $expectedNames = @('manifest.json') + @($parts | ForEach-Object { $_.file })
    $unpackedFiles = @(Get-ChildItem -LiteralPath $unpacked -File)
    Require ($unpackedFiles.Count -eq $expectedNames.Count) 'ZIP contains missing or unexpected files'
    foreach ($name in $expectedNames) {
        Require-Bytes ([IO.File]::ReadAllBytes((Join-Path $unpacked $name))) `
            ([IO.File]::ReadAllBytes((Join-Path $bundles[0].FullName $name))) 'ZIP bytes differ from bundle'
    }

    & $ToolPath -SourceFile $source -OutputDirectory $output -CandidateOffset 128 -IfdOffsets @([long]160, [long]4090)
    Require (@(Get-ChildItem -LiteralPath $output -Filter '*.zip' -File).Count -eq 2) 'Second capture overwrote its predecessor'
    Require ((Get-FileHash -LiteralPath $firstZip -Algorithm SHA256).Hash -eq $firstZipHash) 'Existing ZIP changed on repeated capture'
    Require-Bytes ([IO.File]::ReadAllBytes($source)) $bytes 'Metadata tool changed source bytes'
    $after = Get-Item -LiteralPath $source
    Require ($after.IsReadOnly -and $after.LastWriteTimeUtc.Ticks -eq $lastWrite) 'Source protection or modification time changed'
    Require ((Hash-Bytes ([IO.File]::ReadAllBytes($source))) -eq $sourceHash) 'Source digest changed'
    # UInt64.MaxValue is an untrusted BigTIFF pointer, not a signed offset.
    # It must survive JSON losslessly without overflow or an invented IFD read.
    foreach ($hugePointer in @($true, $false)) {
        $caseName = if ($hugePointer) { 'uint64_max' } else { 'valid_big_endian' }
        $bigSource = Join-Path $scratch ($caseName + '.bin')
        $bigOutput = Join-Path $scratch ($caseName + '_capture')
        [byte[]]$bigBytes = New-Object byte[] 128
        for ($i = 0; $i -lt $bigBytes.Length; ++$i) { $bigBytes[$i] = [byte](($i * 13 + 7) % 251) }
        [byte[]]$bigHeader = @(77, 77, 0, 43, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 16)
        if ($hugePointer) { for ($i = 8; $i -lt 16; ++$i) { $bigHeader[$i] = 255 } }
        [Array]::Copy($bigHeader, 0, $bigBytes, 32, $bigHeader.Length)
        if (-not $hugePointer) { for ($i = 48; $i -lt 64; ++$i) { $bigBytes[$i] = 0 } }
        [IO.File]::WriteAllBytes($bigSource, $bigBytes)
        (Get-Item -LiteralPath $bigSource).IsReadOnly = $true
        $protectedSources.Add($bigSource)
        [long[]]$witnesses = if ($hugePointer) { @(128) } else { @(48, 126) }
        & $ToolPath -SourceFile $bigSource -OutputDirectory $bigOutput -CandidateOffset 32 -IfdOffsets $witnesses
        $bigBundles = @(Get-ChildItem -LiteralPath $bigOutput -Directory)
        $bigZips = @(Get-ChildItem -LiteralPath $bigOutput -Filter '*.zip' -File)
        Require ($bigBundles.Count -eq 1 -and $bigZips.Count -eq 1 -and $bigZips[0].Length -lt 16384) 'BigTIFF capture was not tiny and unique'
        $bigManifest = Get-Content -LiteralPath (Join-Path $bigBundles[0].FullName 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
        Require ($bigManifest.candidateHeader.byteOrder -eq 'big-endian (MM)' -and
                 [long]$bigManifest.candidateHeader.magic -eq 43) 'BigTIFF byte order or magic was decoded incorrectly'
        Require (-not $bigManifest.sourceChangedDuringCapture) 'Protected BigTIFF fixture changed during capture'
        if ($hugePointer) {
            Require ($bigManifest.candidateHeader.firstIfdRelativeOffset -ceq '18446744073709551615') 'BigTIFF UInt64.MaxValue pointer lost precision'
            Require ($null -eq $bigManifest.candidateHeader.firstIfdAbsoluteOffset) 'Out-of-source UInt64 pointer became a readable signed offset'
            Require ($bigManifest.candidateHeader.note -match 'outside') 'Invalid BigTIFF pointer was not explained'
            Require (@($bigManifest.parts).Count -eq 1) 'Invalid BigTIFF pointer caused an IFD sample'
            Require (@($bigManifest.skippedWindows).Count -eq 1) 'Outside witness window was not recorded'
            Require (-not (@($bigManifest.parts[0].roles) -contains 'header-first-ifd')) 'Invalid BigTIFF pointer was labelled as a captured IFD'
        } else {
            Require ($bigManifest.candidateHeader.firstIfdRelativeOffset -eq '16' -and
                     [long]$bigManifest.candidateHeader.firstIfdAbsoluteOffset -eq 48) 'Valid 64-bit big-endian pointer was decoded incorrectly'
            Require (@($bigManifest.parts).Count -eq 3) 'BigTIFF duplicate IFD or EOF windows changed'
            $bigIfd = @($bigManifest.parts | Where-Object { [long]$_.absoluteOffset -eq 48 })
            Require ($bigIfd.Count -eq 1 -and (@($bigIfd[0].roles) -contains 'header-first-ifd') -and
                     (@($bigIfd[0].roles) -contains 'witness-ifd')) 'BigTIFF duplicate window roles were not merged'
            $bigTail = @($bigManifest.parts | Where-Object { [long]$_.absoluteOffset -eq 126 })
            Require ($bigTail.Count -eq 1 -and $bigTail[0].capturedBytes -eq 2 -and $bigTail[0].clampedAtEndOfSource) 'BigTIFF EOF sample was not clamped'
        }
        foreach ($part in @($bigManifest.parts)) {
            [byte[]]$actual = [IO.File]::ReadAllBytes((Join-Path $bigBundles[0].FullName $part.file))
            [byte[]]$expected = New-Object byte[] ([int]$part.capturedBytes)
            [Array]::Copy($bigBytes, [int]$part.absoluteOffset, $expected, 0, $expected.Length)
            Require-Bytes $actual $expected 'BigTIFF sample changed source bytes or offsets'
            Require ((Hash-Bytes $actual) -eq $part.sha256) 'BigTIFF sample digest changed'
        }
        Require-Bytes ([IO.File]::ReadAllBytes($bigSource)) $bigBytes 'BigTIFF metadata capture changed its protected source'
        Require ((Get-Item -LiteralPath $bigSource).IsReadOnly) 'BigTIFF source protection changed'
    }
    Write-Host 'RAW metadata capture: PASS (read-only exact samples/ZIP, EOF clamp, merged windows, no overwrite, big-endian BigTIFF and lossless UInt64.MaxValue)'
}
finally {
    foreach ($path in $protectedSources) {
        if (Test-Path -LiteralPath $path) { (Get-Item -LiteralPath $path -Force).IsReadOnly = $false }
    }
    if (Test-Path -LiteralPath $scratch) { Remove-Item -LiteralPath $scratch -Recurse -Force }
}
