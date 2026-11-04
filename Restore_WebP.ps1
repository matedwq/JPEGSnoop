# Restore the original static x64 libwebp.lib from its lossless gzip archive.
# The source is retained in Git so a checkout can be built without downloading
# a different libwebp release or altering recovered WebP decoding behaviour.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
$archive = Join-Path $project 'third_party\libwebp\lib\libwebp.lib.gz'
$target = Join-Path $project 'third_party\libwebp\lib\libwebp.lib'
if (Test-Path -LiteralPath $target) {
    Write-Host 'Static libwebp.lib is already present.'
    return
}
if (-not (Test-Path -LiteralPath $archive)) {
    throw "The bundled WebP archive is missing: $archive"
}
$inputFile = [System.IO.File]::OpenRead($archive)
try {
    $gzip = [System.IO.Compression.GzipStream]::new(
        $inputFile, [System.IO.Compression.CompressionMode]::Decompress)
    try {
        $outputFile = [System.IO.File]::Create($target)
        try { $gzip.CopyTo($outputFile) }
        finally { $outputFile.Dispose() }
    }
    finally { $gzip.Dispose() }
}
finally { $inputFile.Dispose() }
if ((Get-Item -LiteralPath $target).Length -ne 1793568) {
    Remove-Item -LiteralPath $target -Force
    throw 'Bundled WebP library failed the expected original size check.'
}
Write-Host 'Restored original static x64 libwebp.lib; no network required.'
