# Research-only: build pinned upstream decoder + demux, preserving Release /O2 and SIMD.
param([ValidateSet('x64','ARM64')][string]$Platform)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
$root=Split-Path -Parent $PSScriptRoot
$targetArch=if($Platform -eq 'ARM64'){'arm64'}else{'x64'}
if($env:VSCMD_ARG_TGT_ARCH -notin @($targetArch, 'amd64') -or ($Platform -eq 'ARM64' -and $env:VSCMD_ARG_TGT_ARCH -ne 'arm64')){throw 'Wrong native MSVC target'}
$work=Join-Path $root '_webp_decoder_experiment'
New-Item -ItemType Directory -Force $work | Out-Null
$archive=Join-Path $work 'libwebp-1.6.0.tar.gz'
if(!(Test-Path $archive)){Invoke-WebRequest -Uri 'https://storage.googleapis.com/downloads/webmproject.org/releases/webp/libwebp-1.6.0.tar.gz' -OutFile $archive}
if((Get-FileHash $archive -Algorithm SHA256).Hash -ne 'e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564'){throw 'Unexpected WebP source hash'}
& tar -xf $archive -C $work
if($LASTEXITCODE -ne 0){throw 'WebP extraction failed'}
$source=Join-Path $work 'libwebp-1.6.0'
$build=Join-Path $work ("build-"+$Platform)
$disable=@('ANIM_UTILS','CWEBP','DWEBP','GIF2WEBP','IMG2WEBP','VWEBP','WEBPINFO','LIBWEBPMUX','WEBPMUX','EXTRAS') | ForEach-Object {"-DWEBP_BUILD_$_=OFF"}
# Official decoder target; demux upstream normally links full webp. Change
# only the build dependency, not a single line of codec implementation.
$cmakeFile=Join-Path $source 'CMakeLists.txt'
$cmake=[IO.File]::ReadAllText($cmakeFile)
$anchor='target_link_libraries(webpdemux webp)'
if(([regex]::Matches($cmake,[regex]::Escape($anchor))).Count -ne 1){throw 'Unexpected upstream demux dependency'}
[IO.File]::WriteAllText($cmakeFile,$cmake.Replace($anchor,'target_link_libraries(webpdemux webpdecoder)'),[Text.UTF8Encoding]::new($false))
& cmake -S $source -B $build -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_POLICY_DEFAULT_CMP0091=NEW -DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded -DBUILD_SHARED_LIBS=OFF -DWEBP_ENABLE_SIMD=ON '-DCMAKE_C_FLAGS=/Gy /Gw' @disable
if($LASTEXITCODE -ne 0){throw 'WebP configuration failed'}
& cmake --build $build --target webpdecoder webpdemux
if($LASTEXITCODE -ne 0){throw 'WebP decoder build failed'}
$decoder=@(Get-ChildItem $build -File -Recurse | Where-Object {$_.Name -in @('libwebpdecoder.lib','libwebpdec.lib','webpdecoder.lib','webpdec.lib')})
if($decoder.Count -ne 1){throw 'Expected exactly one decoder archive'}
$demux=Join-Path $build 'libwebpdemux.lib'
if(!(Test-Path $demux)){throw 'Demux archive missing'}
$lib=Join-Path $root 'third_party/libwebp/lib'
if($Platform -eq 'ARM64'){$lib=Join-Path $lib 'ARM64'}
# Preserve reference sharpyuv archive on ARM64, although the decoder does
# not need it. Existing project/test link inputs remain unchanged.
& (Join-Path $root 'Restore_WebP.ps1') -Platform $Platform
Copy-Item $decoder[0].FullName (Join-Path $lib 'libwebp.lib') -Force
Copy-Item $demux (Join-Path $lib 'libwebpdemux.lib') -Force
Get-FileHash (Join-Path $lib 'libwebp.lib'),(Join-Path $lib 'libwebpdemux.lib') -Algorithm SHA256
Write-Host 'Pinned decoder-only experiment prepared; no codec source changes.'
