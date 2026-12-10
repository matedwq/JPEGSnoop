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
$expected='e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564'
# Reuse a verified reference archive where available; otherwise try the
# canonical upstream URL, then the byte-identical Debian orig.tar.gz.
function Test-PinnedArchive([string]$path){
    return (Test-Path -LiteralPath $path) -and ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $expected)
}
if(!(Test-PinnedArchive $archive)){
    $referenceArchive=Join-Path $root '_r1_source/_webp_arm64/libwebp-1.6.0.tar.gz'
    if(Test-PinnedArchive $referenceArchive){
        Copy-Item -LiteralPath $referenceArchive -Destination $archive -Force
        Write-Host 'Reused SHA-256 verified reference source archive.'
    }else{
        $urls=@(
            'https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz',
            'https://downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz',
            'https://deb.debian.org/debian/pool/main/libw/libwebp/libwebp_1.6.0.orig.tar.gz'
        )
        foreach($url in $urls){
            $temp=$archive+'.partial'
            Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
            try{
                Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $temp -TimeoutSec 120
                if(!(Test-PinnedArchive $temp)){throw 'Archive SHA-256 mismatch'}
                Move-Item -LiteralPath $temp -Destination $archive -Force
                Write-Host "Verified pinned WebP source: $url"
                break
            }catch{
                Write-Warning ("Source retrieval failed: "+$url+" : "+$_.Exception.Message)
            }finally{
                Remove-Item -LiteralPath $temp -Force -ErrorAction SilentlyContinue
            }
        }
    }
}
if(!(Test-PinnedArchive $archive)){throw 'Pinned libwebp source unavailable; no unverified fallback allowed'}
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
New-Item -ItemType Directory -Force $lib | Out-Null
if($Platform -eq 'ARM64'){
    $referenceSharp=Join-Path $root '_r1_source/third_party/libwebp/lib/ARM64/libsharpyuv.lib'
    if(!(Test-Path -LiteralPath $referenceSharp)){throw 'Reference sharpyuv archive missing'}
    Copy-Item -LiteralPath $referenceSharp -Destination (Join-Path $lib 'libsharpyuv.lib') -Force
}
Copy-Item $decoder[0].FullName (Join-Path $lib 'libwebp.lib') -Force
Copy-Item $demux (Join-Path $lib 'libwebpdemux.lib') -Force
Get-FileHash (Join-Path $lib 'libwebp.lib'),(Join-Path $lib 'libwebpdemux.lib') -Algorithm SHA256
Write-Host 'Pinned decoder-only experiment prepared; no codec source changes.'
