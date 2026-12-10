param([ValidateSet('x64', 'ARM64')][string]$Platform = 'x64')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command msbuild -ErrorAction SilentlyContinue) -or
    -not (Get-Command cl -ErrorAction SilentlyContinue)) {
    throw 'Run this script from Developer PowerShell targeting the selected architecture for Visual Studio 2022 or 2026, with MFC/ATL and the Windows SDK installed.'
}
& (Join-Path $PSScriptRoot 'Restore_WebP.ps1') -Platform $Platform
& msbuild JPEGsnoop.sln /m /p:Configuration=Release "/p:Platform=$Platform" /verbosity:minimal
if ($LASTEXITCODE -ne 0) { throw 'Windows Release build failed.' }
$exeName = if ($Platform -eq 'ARM64') { 'JPEGsnoop-1.8.6.7-ARM64.exe' } else { 'JPEGsnoop-1.8.6.7.exe' }
$exe = Join-Path $PSScriptRoot "$Platform/Release/$exeName"
if (-not (Test-Path -LiteralPath $exe)) { throw 'Expected versioned executable was not created.' }
if ((Get-Item -LiteralPath $exe).VersionInfo.FileVersion -ne '1.8.6.7') {
    throw 'Executable FileVersion does not match the 1.8.6.7 source.'
}
Get-FileHash -Algorithm SHA256 -LiteralPath $exe
Write-Host "Built: $exe"
