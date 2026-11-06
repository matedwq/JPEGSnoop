#requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$scratch = Join-Path ([IO.Path]::GetTempPath()) ('raw_bundle_smoke_' + [Guid]::NewGuid().ToString('N'))
$handles = New-Object 'System.Collections.Generic.List[System.IO.FileStream]'
try {
    $extracted = Join-Path $scratch 'EXTRACTED'
    $diagnostics = Join-Path $extracted 'DIAGNOSTICS'
    $output = Join-Path $scratch 'bundles'
    [void][IO.Directory]::CreateDirectory($diagnostics)
    [void][IO.Directory]::CreateDirectory($output)
    $source = Join-Path $scratch 'large_source.sys'
    [IO.File]::WriteAllBytes($source, [byte[]]@(1, 2, 3, 4))
    $before = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
    $header = '{"event":"header","format":"JPEGsnoop RAW diagnostics","schema":1,"build":"smoke-b5","source":"D:\\source.sys"}'
    for ($part = 0; $part -lt 2; ++$part) {
        $path = Join-Path $diagnostics ('part' + $part + '.jsonl')
        $text = $header + "`n" + '{"event":"part","generation":0}' + "`n" + '{"event":"progress","seq":1}' + "`n"
        if ($part -eq 1) { $text += '{"event":"progress","unfinished":' }
        [byte[]]$bytes = (New-Object System.Text.UTF8Encoding($false)).GetBytes($text)
        $handle = [IO.File]::Open($path, [IO.FileMode]::CreateNew,
            [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
        $handle.Write($bytes, 0, $bytes.Length); $handle.Flush(); $handles.Add($handle)
    }
    & (Join-Path $root 'tools\Collect_RAW_Diagnostics.ps1') -ExtractionDirectory $extracted -OutputDirectory $output
    $zips = @(Get-ChildItem -LiteralPath $output -Filter '*.zip' -File)
    if ($zips.Count -ne 1) { throw 'Collector did not create one diagnostic ZIP.' }
    $firstHash = (Get-FileHash -LiteralPath $zips[0].FullName -Algorithm SHA256).Hash
    $unpacked = Join-Path $scratch 'unpacked'
    Expand-Archive -LiteralPath $zips[0].FullName -DestinationPath $unpacked
    $manifest = Get-Content -LiteralPath (Join-Path $unpacked 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if (@($manifest.parts).Count -ne 2 -or @($manifest.skipped).Count -ne 0) { throw 'Live-open files were skipped.' }
    if (@(Get-ChildItem -LiteralPath $unpacked -File).Count -ne 3) { throw 'ZIP contains unrelated files.' }
    foreach ($part in $manifest.parts) {
        $path = Join-Path $unpacked $part.file
        if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -ne $part.sha256) { throw 'Snapshot hash mismatch.' }
        $lines = @(Get-Content -LiteralPath $path -Encoding UTF8)
        if ($lines.Count -ne 3) { throw 'Incomplete JSON row was not removed.' }
        foreach ($line in $lines) { $null = $line | ConvertFrom-Json }
    }
    if (@($manifest.parts | Where-Object { $_.discardedTrailingBytes -gt 0 }).Count -ne 1) { throw 'Partial-tail handling was not reported.' }
    & (Join-Path $root 'tools\Collect_RAW_Diagnostics.ps1') -ExtractionDirectory $diagnostics -OutputDirectory $output
    if (@(Get-ChildItem -LiteralPath $output -Filter '*.zip' -File).Count -ne 2) { throw 'Repeated collection overwrote the prior ZIP.' }
    if ((Get-FileHash -LiteralPath $zips[0].FullName -Algorithm SHA256).Hash -ne $firstHash) { throw 'First ZIP changed.' }
    if ((Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne $before) { throw 'Input source changed.' }
    Write-Host 'RAW bundle collection: PASS (live-open journals, complete JSON, no images, hashes, unique ZIP)'
}
finally {
    foreach ($handle in $handles) { $handle.Dispose() }
    if (Test-Path -LiteralPath $scratch) { Remove-Item -LiteralPath $scratch -Recurse -Force }
}
