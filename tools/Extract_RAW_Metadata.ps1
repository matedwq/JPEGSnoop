#requires -Version 5.1
<#
.SYNOPSIS
Read a few RAW metadata windows into a small diagnostic ZIP.
.EXAMPLE
.\Extract_RAW_Metadata.ps1 -SourceFile 'D:\images\00322290.sys'
.DESCRIPTION
The source is opened read-only. No source hash, full source copy, network access,
or JPEGsnoop installation is needed. Defaults target the reported 4.5-GiB case.
At most three 1-MiB windows and a 64-byte header are read from the source.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$SourceFile,
    [string]$OutputDirectory = '',
    [long]$CandidateOffset = 454807548,
    [ValidateCount(0, 2)]
    [long[]]$IfdOffsets = @(481308940, 685903943)
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Read-Unsigned {
    param([byte[]]$Bytes, [int]$Offset, [int]$Width, [bool]$LittleEndian)
    if ($Offset -lt 0 -or $Width -notin @(2, 4, 8) -or
        $Offset -gt $Bytes.Length - $Width) { throw 'Incomplete metadata header.' }
    [byte[]]$number = New-Object byte[] $Width
    [Array]::Copy($Bytes, $Offset, $number, 0, $Width)
    if ($LittleEndian -ne [BitConverter]::IsLittleEndian) { [Array]::Reverse($number) }
    switch ($Width) {
        2 { return [uint64][BitConverter]::ToUInt16($number, 0) }
        4 { return [uint64][BitConverter]::ToUInt32($number, 0) }
        8 { return [uint64][BitConverter]::ToUInt64($number, 0) }
    }
}

function Read-Span {
    param([System.IO.FileStream]$Stream, [long]$Offset, [int]$Count)
    [byte[]]$bytes = New-Object byte[] $Count
    if ($Stream.Seek($Offset, [System.IO.SeekOrigin]::Begin) -ne $Offset) {
        throw ('Cannot seek to source offset {0}.' -f $Offset)
    }
    [int]$done = 0
    while ($done -lt $Count) {
        [int]$read = $Stream.Read($bytes, $done, $Count - $done)
        if ($read -le 0) {
            throw ('Source ended early at offset {0}; it may have changed.' -f ($Offset + $done))
        }
        $done += $read
    }
    # Suppress PowerShell's per-byte pipeline enumeration.
    return ,$bytes
}

function Write-Part {
    param([byte[]]$Bytes, [string]$Name, [long]$Offset, [int]$Requested,
        [string[]]$Roles, [string]$Directory)
    $partPath = Join-Path $Directory $Name
    $partStream = $null
    $algorithm = $null
    try {
        $partStream = [System.IO.File]::Open($partPath,
            [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write,
            [System.IO.FileShare]::None)
        $partStream.Write($Bytes, 0, $Bytes.Length)
        $partStream.Flush()
        $partStream.Dispose()
        $partStream = $null
        $algorithm = [System.Security.Cryptography.SHA256]::Create()
        $hash = ([BitConverter]::ToString($algorithm.ComputeHash($Bytes))).Replace('-', '').ToLowerInvariant()
        return [pscustomobject][ordered]@{
            file = $Name
            roles = @($Roles)
            absoluteOffset = $Offset
            absoluteOffsetHex = ('0x{0:X16}' -f $Offset)
            requestedBytes = $Requested
            capturedBytes = $Bytes.Length
            clampedAtEndOfSource = ($Bytes.Length -lt $Requested)
            sha256 = $hash
        }
    }
    finally {
        if ($null -ne $algorithm) { $algorithm.Dispose() }
        if ($null -ne $partStream) { $partStream.Dispose() }
    }
}

if ($CandidateOffset -lt 0) { throw 'CandidateOffset must be nonnegative.' }
foreach ($offset in $IfdOffsets) {
    if ($offset -lt 0) { throw 'IFD offsets must be nonnegative absolute file offsets.' }
}

$source = Get-Item -LiteralPath $SourceFile -Force
if ($source -isnot [System.IO.FileInfo]) { throw 'SourceFile must identify a regular file.' }
$sourcePath = $source.FullName
$source.Refresh()
$modifiedBefore = $source.LastWriteTimeUtc.ToString('o')
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $OutputDirectory = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
    if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
        $OutputDirectory = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath('.')
    }
}
$outputRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
[void][System.IO.Directory]::CreateDirectory($outputRoot)
$identifier = 'RAW_metadata_{0}_{1}' -f [DateTime]::UtcNow.ToString('yyyyMMdd_HHmmss'), [Guid]::NewGuid().ToString('N')
$bundleDirectory = Join-Path $outputRoot $identifier
$zipPath = Join-Path $outputRoot ($identifier + '.zip')
if ([System.IO.Directory]::Exists($bundleDirectory) -or [System.IO.File]::Exists($zipPath)) {
    throw 'Output name already exists; rerun to obtain a new unique name.'
}
[void][System.IO.Directory]::CreateDirectory($bundleDirectory)

$sourceStream = $null
$manifestStream = $null
try {
    $share = [System.IO.FileShare]([System.IO.FileShare]::ReadWrite -bor [System.IO.FileShare]::Delete)
    $sourceStream = [System.IO.File]::Open($sourcePath,
        [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, $share)
    [long]$sourceLength = $sourceStream.Length
    if ($CandidateOffset -ge $sourceLength) { throw 'CandidateOffset is outside the source file.' }
    [int]$headerBytes = [Math]::Min([long]64, $sourceLength - $CandidateOffset)
    [byte[]]$header = Read-Span $sourceStream $CandidateOffset $headerBytes
    $parts = New-Object 'System.Collections.Generic.List[object]'
    $part = Write-Part $header 'candidate_header_64.bin' $CandidateOffset 64 @('candidate-header') $bundleDirectory
    $parts.Add($part)

    $headerInfo = [ordered]@{
        byteOrder = 'unrecognized'
        magic = $null
        firstIfdRelativeOffset = $null
        firstIfdAbsoluteOffset = $null
        note = ''
    }
    $firstIfdAbsolute = $null
    if ($header.Length -ge 8 -and
        (($header[0] -eq 73 -and $header[1] -eq 73) -or
         ($header[0] -eq 77 -and $header[1] -eq 77))) {
        [bool]$little = $header[0] -eq 73
        $headerInfo.byteOrder = if ($little) { 'little-endian (II)' } else { 'big-endian (MM)' }
        [uint64]$magic = Read-Unsigned $header 2 2 $little
        $headerInfo.magic = $magic
        [int]$minimumIfd = 8
        $relative = $null
        if ($magic -in @(42, 85, 0x4f52, 0x5352)) {
            $relative = Read-Unsigned $header 4 4 $little
        }
        elseif ($magic -eq 43 -and $header.Length -ge 16) {
            $minimumIfd = 16
            $offsetSize = Read-Unsigned $header 4 2 $little
            $reserved = Read-Unsigned $header 6 2 $little
            if ($offsetSize -eq 8 -and $reserved -eq 0) {
                $relative = Read-Unsigned $header 8 8 $little
            }
            else { $headerInfo.note = 'BigTIFF offset-size/reserved fields are invalid.' }
        }
        else { $headerInfo.note = 'Magic is not a supported TIFF/RAW metadata header.' }
        if ($null -ne $relative) {
            # Keep the untrusted UInt64 pointer losslessly, even when invalid.
            $headerInfo.firstIfdRelativeOffset = $relative.ToString([Globalization.CultureInfo]::InvariantCulture)
            if ($relative -ge [uint64]$minimumIfd -and
                $relative -lt [uint64]($sourceLength - $CandidateOffset)) {
                $firstIfdAbsolute = $CandidateOffset + [long]$relative
                $headerInfo.firstIfdAbsoluteOffset = $firstIfdAbsolute
            }
            else { $headerInfo.note = 'First-IFD pointer is zero, inside the header, or outside the source.' }
        }
    }
    else { $headerInfo.note = 'Candidate header has no recognized II/MM byte-order marker.' }

    # Two requested witness windows plus the first IFD: never more than 3 MiB.
    $windows = New-Object 'System.Collections.Generic.List[object]'
    foreach ($offset in $IfdOffsets) {
        $windows.Add([pscustomobject]@{ offset = $offset; role = 'witness-ifd' })
    }
    if ($null -ne $firstIfdAbsolute) {
        $windows.Add([pscustomobject]@{ offset = [long]$firstIfdAbsolute; role = 'header-first-ifd' })
    }
    $seen = @{}
    $skipped = New-Object 'System.Collections.Generic.List[object]'
    foreach ($window in $windows) {
        [long]$offset = $window.offset
        if ($offset -ge $sourceLength) {
            $skipped.Add([pscustomobject]@{ absoluteOffset = $offset; reason = 'outside source'; role = $window.role })
            continue
        }
        $key = $offset.ToString([Globalization.CultureInfo]::InvariantCulture)
        if ($seen.ContainsKey($key)) {
            $seen[$key].roles = @($seen[$key].roles) + @($window.role)
            continue
        }
        [int]$amount = [Math]::Min([long](1024 * 1024), $sourceLength - $offset)
        [byte[]]$bytes = Read-Span $sourceStream $offset $amount
        $name = 'ifd_absolute_{0:D20}_1MiB.bin' -f $offset
        $part = Write-Part $bytes $name $offset (1024 * 1024) @($window.role) $bundleDirectory
        $parts.Add($part)
        $seen[$key] = $part
    }

    [long]$lengthAfter = $sourceStream.Length
    $source.Refresh()
    $modifiedAfter = if ($source.Exists) { $source.LastWriteTimeUtc.ToString('o') } else { $null }
    $sourceStream.Dispose()
    $sourceStream = $null
    $manifest = [ordered]@{
        format = 'JPEGsnoop RAW metadata sample v1'
        createdUtc = [DateTime]::UtcNow.ToString('o')
        sourceAbsolutePath = $sourcePath
        sourceLogicalLengthBytes = $sourceLength
        sourceLastWriteTimeUtc = $modifiedBefore
        sourceLogicalLengthBytesAfterCapture = $lengthAfter
        sourceLastWriteTimeUtcAfterCapture = $modifiedAfter
        sourceChangedDuringCapture = ($sourceLength -ne $lengthAfter -or $modifiedBefore -ne $modifiedAfter)
        candidateAbsoluteOffset = $CandidateOffset
        candidateHeader = $headerInfo
        parts = @($parts.ToArray())
        skippedWindows = @($skipped.ToArray())
        note = 'Offsets are absolute in the original source. Only listed parts were read; no full-source hash was calculated.'
    }
    $json = $manifest | ConvertTo-Json -Depth 8
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [byte[]]$jsonBytes = $encoding.GetBytes($json)
    $manifestPath = Join-Path $bundleDirectory 'manifest.json'
    $manifestStream = [System.IO.File]::Open($manifestPath,
        [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write,
        [System.IO.FileShare]::None)
    $manifestStream.Write($jsonBytes, 0, $jsonBytes.Length)
    $manifestStream.Flush()
    $manifestStream.Dispose()
    $manifestStream = $null

    [string[]]$archiveFiles = @($parts.ToArray() | ForEach-Object { Join-Path $bundleDirectory $_.file }) + @($manifestPath)
    # No -Force or -Update: an existing ZIP is never replaced.
    Compress-Archive -LiteralPath $archiveFiles -DestinationPath $zipPath -CompressionLevel Optimal
    if ((Get-Item -LiteralPath $zipPath).Length -ge 4MB) {
        throw 'The diagnostic ZIP unexpectedly exceeds 4 MiB; do not attach it.'
    }
    Write-Host ('Attach this ZIP: {0}' -f $zipPath)
    Write-Host ('Source opened read-only; sampled {0} binary bytes.' -f (($parts.ToArray() | Measure-Object -Property capturedBytes -Sum).Sum))
    if ($manifest.sourceChangedDuringCapture) {
        Write-Warning 'Source metadata changed during capture; manifest records both observations.'
    }
}
finally {
    if ($null -ne $manifestStream) { $manifestStream.Dispose() }
    if ($null -ne $sourceStream) { $sourceStream.Dispose() }
}
