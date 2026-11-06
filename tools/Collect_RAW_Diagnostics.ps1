#requires -Version 5.1
# Snapshot live JSONL journals; no input images/source files are read.
[CmdletBinding()]
param([string]$ExtractionDirectory = '', [string]$OutputDirectory = '')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($ExtractionDirectory)) {
    $ExtractionDirectory = (Read-Host 'Enter the EXTRACTED folder (or its DIAGNOSTICS folder)').Trim('"')
}
$selected = (Resolve-Path -LiteralPath $ExtractionDirectory).ProviderPath
$diagnostics = if ((Split-Path -Leaf $selected) -eq 'DIAGNOSTICS') { $selected }
               else { Join-Path $selected 'DIAGNOSTICS' }
if (-not (Test-Path -LiteralPath $diagnostics -PathType Container)) {
    throw ('DIAGNOSTICS folder not found: {0}. Start RAW processing with b5 first.' -f $diagnostics)
}
if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
    $OutputDirectory = [Environment]::GetFolderPath([Environment+SpecialFolder]::DesktopDirectory)
    if ([string]::IsNullOrWhiteSpace($OutputDirectory)) { $OutputDirectory = '.' }
}
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
[void][IO.Directory]::CreateDirectory($output)
$name = 'JPEGsnoop_RAW_diagnostics_{0}_{1}' -f [DateTime]::UtcNow.ToString('yyyyMMdd_HHmmss'), [Guid]::NewGuid().ToString('N')
$bundle = Join-Path $output $name
$zip = Join-Path $output ($name + '.zip')
[void][IO.Directory]::CreateDirectory($bundle)
$items = New-Object 'System.Collections.Generic.List[object]'
$skipped = New-Object 'System.Collections.Generic.List[object]'
foreach ($file in Get-ChildItem -LiteralPath $diagnostics -Filter '*.jsonl' -File) {
    $stream = $null
    try {
        $share = [IO.FileShare]([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
        $stream = [IO.File]::Open($file.FullName, [IO.FileMode]::Open, [IO.FileAccess]::Read, $share)
        [long]$length = $stream.Length
        if ($length -le 0 -or $length -gt 4MB) { throw 'Not a bounded b5 diagnostic part.' }
        [byte[]]$buffer = New-Object byte[] ([int]$length)
        [int]$done = 0
        while ($done -lt $buffer.Length) {
            $read = $stream.Read($buffer, $done, $buffer.Length - $done)
            if ($read -le 0) { break }
            $done += $read
        }
        $stream.Dispose(); $stream = $null
        # Rotation or an in-flight append may leave a short final line.
        # Keep complete JSON only and validate every retained row as data.
        $text = [Text.Encoding]::UTF8.GetString($buffer, 0, $done)
        $newline = $text.LastIndexOf("`n")
        if ($newline -lt 0) { throw 'No complete diagnostic row yet; collect again.' }
        $complete = $text.Substring(0, $newline + 1)
        $lines = @($complete -split "`n" | Where-Object { $_.Length -gt 0 })
        $header = $lines[0] | ConvertFrom-Json
        if ($header.event -ne 'header' -or $header.format -ne 'JPEGsnoop RAW diagnostics') {
            throw 'Unrecognized diagnostic header.'
        }
        foreach ($line in $lines) { $null = $line | ConvertFrom-Json }
        [byte[]]$snapshot = (New-Object System.Text.UTF8Encoding($false)).GetBytes($complete)
        $target = Join-Path $bundle $file.Name
        $copy = [IO.File]::Open($target, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
        try { $copy.Write($snapshot, 0, $snapshot.Length) } finally { $copy.Dispose() }
        $items.Add([pscustomobject]@{
            file = $file.Name; build = $header.build; source = $header.source
            capturedBytes = $snapshot.Length; observedLength = $length
            discardedTrailingBytes = $done - $snapshot.Length
            sha256 = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
        })
    }
    catch {
        $skipped.Add([pscustomobject]@{ file = $file.Name; reason = $_.Exception.Message })
    }
    finally { if ($null -ne $stream) { $stream.Dispose() } }
}
if ($items.Count -eq 0) { throw 'No readable b5 journal parts captured. Wait a few seconds and collect again.' }
$manifest = [ordered]@{
    format = 'JPEGsnoop RAW diagnostic bundle v1'; createdUtc = [DateTime]::UtcNow.ToString('o')
    diagnosticDirectory = $diagnostics; parts = @($items.ToArray()); skipped = @($skipped.ToArray())
    note = 'Only live diagnostic JSONL parts were copied. Input images, recovered images and the large source were not read or modified. Parts are rotating tails; a final footer is not required.'
}
$manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $bundle 'manifest.json') -Encoding UTF8
Compress-Archive -LiteralPath @((Get-ChildItem -LiteralPath $bundle -File).FullName) -DestinationPath $zip -CompressionLevel Optimal
Write-Host ('Send this ZIP: {0}' -f $zip)
if ($skipped.Count) { Write-Warning ('Some parts were unavailable; see manifest. You can collect a second ZIP: {0}' -f $skipped.Count) }
