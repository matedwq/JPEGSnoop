# Downloads official Microsoft vcpkg once, builds the open-source libheif
# HEIC/AVIF decoders, and stages ONLY local runtime DLLs for the VS2022 build.
# No Microsoft Store, admin privileges, system codec installation or updates.
param([ValidateSet('x64', 'ARM64')][string]$Platform = 'x64')
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $MyInvocation.MyCommand.Path
if ($Platform -eq 'x64') { & (Join-Path $project 'Restore_WebP.ps1') }
$triplet = if ($Platform -eq 'ARM64') { 'arm64-windows' } else { 'x64-windows' }
$revision = '9a5dfef5d1a0438a7d24856a85bd60f309d355e9'
$expectedHash = '6f24b9f2ba5ebb46aad809c8e3488f61edf8d02f59fc24f521c276b7cecaaacb'
$cacheParent = Join-Path $env:LOCALAPPDATA 'JPEGsnoopModern'
$vcpkgRoot = Join-Path $cacheParent 'vcpkg'
$vcpkgExe = Join-Path $vcpkgRoot 'vcpkg.exe'
$installRoot = Join-Path $cacheParent 'vcpkg-installed'
$runtime = Join-Path $project 'third_party/heif_runtime'
if ($Platform -eq 'ARM64') { $runtime = Join-Path $runtime 'ARM64' }
$staging = Join-Path $runtime 'bin'
$env:VCPKG_DISABLE_METRICS = '1'
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

New-Item -ItemType Directory -Force -Path $cacheParent | Out-Null
if (-not (Test-Path -LiteralPath $vcpkgExe)) {
    $zipFile = Join-Path $cacheParent 'vcpkg-source.zip'
    $unpacked = Join-Path $cacheParent "vcpkg-$revision"
    Write-Host 'Downloading official Microsoft vcpkg sources...'
    Invoke-WebRequest -Uri "https://github.com/microsoft/vcpkg/archive/$revision.zip" -OutFile $zipFile
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $zipFile).Hash.ToLowerInvariant()
    if ($actualHash -ne $expectedHash) { throw 'vcpkg archive SHA256 check failed.' }
    Expand-Archive -LiteralPath $zipFile -DestinationPath $cacheParent -Force
    if (-not (Test-Path -LiteralPath $vcpkgRoot)) {
        Move-Item -LiteralPath $unpacked -Destination $vcpkgRoot
    }
    Write-Host 'Bootstrapping vcpkg...'
    Push-Location $vcpkgRoot
    try { & (Join-Path $vcpkgRoot 'bootstrap-vcpkg.bat') -disableMetrics }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw 'vcpkg bootstrap failed.' }
}
if (-not (Test-Path -LiteralPath $vcpkgExe)) { throw 'vcpkg.exe missing after bootstrap.' }

Write-Host "Building libheif, libde265 (HEIC) and libaom (AVIF) for Windows $Platform..."
& $vcpkgExe install --triplet $triplet "--x-manifest-root=$project" "--x-install-root=$installRoot"
if ($LASTEXITCODE -ne 0) { throw 'vcpkg library build failed.' }

$dllDirectory = Join-Path $installRoot "$triplet/bin"
$libheif = Join-Path $dllDirectory 'libheif.dll'
if (-not (Test-Path -LiteralPath $libheif)) {
    throw "libheif.dll not found at $libheif"
}
New-Item -ItemType Directory -Force -Path $staging | Out-Null
Copy-Item -Path (Join-Path $dllDirectory '*.dll') -Destination $staging -Force

$licenses = Join-Path $runtime 'licenses'
New-Item -ItemType Directory -Force -Path $licenses | Out-Null
$share = Join-Path $installRoot "$triplet/share"
foreach ($name in @('libheif', 'libde265', 'aom')) {
    $notice = Join-Path $share "$name\copyright"
    if (Test-Path -LiteralPath $notice) {
        Copy-Item -LiteralPath $notice -Destination (Join-Path $licenses "$name.txt") -Force
    }
}

$release = Join-Path $project "$Platform/Release"
if (Test-Path -LiteralPath $release) {
    $releaseCodecs = Join-Path $release 'codecs'
    New-Item -ItemType Directory -Force -Path $releaseCodecs | Out-Null
    Copy-Item -Path (Join-Path $staging '*.dll') -Destination $releaseCodecs -Force
    $releaseLicenses = Join-Path $releaseCodecs 'licenses'
    New-Item -ItemType Directory -Force -Path $releaseLicenses | Out-Null
    Copy-Item -Path (Join-Path $licenses '*.txt') -Destination $releaseLicenses -Force
}
Write-Host 'SUCCESS: HEIC/AVIF decoder DLLs staged locally. No Store codec required.'
