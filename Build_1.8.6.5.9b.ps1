param([switch]$SkipTests)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command msbuild -ErrorAction SilentlyContinue) -or
    -not (Get-Command cl -ErrorAction SilentlyContinue)) {
    throw 'Run this script from the x64 Developer PowerShell for Visual Studio 2022, with MFC/ATL and the Windows SDK installed.'
}
& (Join-Path $PSScriptRoot 'Restore_WebP.ps1')
if (-not $SkipTests) {
    & (Join-Path $PSScriptRoot 'tests/Run_Windows_Regression.ps1')
    & (Join-Path $PSScriptRoot 'tests/RegressionComparatorSmoke.ps1')
}
& msbuild JPEGsnoop.sln /m /p:Configuration=Release /p:Platform=x64 /verbosity:minimal
if ($LASTEXITCODE -ne 0) { throw 'Windows Release x64 build failed.' }
$exe = Join-Path $PSScriptRoot 'x64/Release/JPEGsnoop-1.8.6.5.9b.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'Expected versioned executable was not created.' }
Get-FileHash -Algorithm SHA256 -LiteralPath $exe
Write-Host "Built: $exe"
