# Restore the original static x64 libwebp.lib from its lossless gzip archive.
# The source is retained in Git so a checkout can be built without downloading
# a different libwebp release or altering recovered WebP decoding behaviour.
param([ValidateSet('x64', 'ARM64')][string]$Platform = 'x64')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Platform -eq 'ARM64') {
    if ($env:VSCMD_ARG_TGT_ARCH -ne 'arm64') {
        throw 'Use Visual Studio Developer PowerShell targeting ARM64 before building libwebp.'
    }
    $directory = Join-Path $project '_webp_arm64'
    $libraries = Join-Path $project 'third_party/libwebp/lib/ARM64'
    $libraryNames = @('libwebp.lib', 'libwebpdemux.lib', 'libsharpyuv.lib')
    $missing = @($libraryNames | Where-Object { !(Test-Path -LiteralPath (Join-Path $libraries $_)) })
    if ($missing.Count -eq 0) { return }

    New-Item -ItemType Directory -Force -Path $directory, $libraries | Out-Null
    $archive = Join-Path $directory 'libwebp-1.6.0.tar.gz'
    if (!(Test-Path -LiteralPath $archive)) {
        Invoke-WebRequest -Uri 'https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz' -OutFile $archive
    }
    $expected = 'e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564'
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $expected) {
        throw "Unexpected libwebp 1.6.0 source SHA-256: $archive"
    }
    $sources = Join-Path $directory 'libwebp-1.6.0'
    & tar -xf $archive -C $directory
    if ($LASTEXITCODE -ne 0) { throw 'Could not extract libwebp source.' }
    $build = Join-Path $directory 'build'
    $disable = @('ANIM_UTILS', 'CWEBP', 'DWEBP', 'GIF2WEBP', 'IMG2WEBP', 'VWEBP',
        'WEBPINFO', 'LIBWEBPMUX', 'WEBPMUX', 'EXTRAS') | ForEach-Object { "-DWEBP_BUILD_$_=OFF" }
    & cmake -S $sources -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release `
        -DCMAKE_POLICY_DEFAULT_CMP0091=NEW -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded `
        -DBUILD_SHARED_LIBS=OFF @disable
    if ($LASTEXITCODE -ne 0) { throw 'Could not configure ARM64 libwebp.' }
    & cmake --build $build --target webpdemux
    if ($LASTEXITCODE -ne 0) { throw 'Could not compile ARM64 libwebp.' }
    foreach ($name in $libraryNames) {
        Copy-Item -LiteralPath (Join-Path $build $name) -Destination $libraries
    }
    Write-Host 'Built original libwebp 1.6.0 for ARM64 with the static C runtime.'
    return
}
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
