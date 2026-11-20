param([switch]$SkipTests, [string]$RawBaselineSourceRoot = '', [string]$RawRangeBaselineSourceRoot = '', [string]$HeifBaselineSourceRoot = '')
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
    if (-not [string]::IsNullOrWhiteSpace($RawBaselineSourceRoot)) {
        & (Join-Path $PSScriptRoot 'tests/Run_Windows_Raw_Bounded.ps1') -BaselineSourceRoot $RawBaselineSourceRoot
    }
    if (-not [string]::IsNullOrWhiteSpace($RawRangeBaselineSourceRoot)) {
        & (Join-Path $PSScriptRoot 'tests/Run_Windows_Raw_Range.ps1') -BaselineSourceRoot $RawRangeBaselineSourceRoot
    }
    if (-not [string]::IsNullOrWhiteSpace($HeifBaselineSourceRoot)) {
        & (Join-Path $PSScriptRoot 'tests/Run_Windows_Heif_Budget.ps1') -BaselineSourceRoot $HeifBaselineSourceRoot
    }
    & (Join-Path $PSScriptRoot 'tests/ExtractRawMetadataSmoke.ps1')
}
& msbuild JPEGsnoop.sln /m /p:Configuration=Release /p:Platform=x64 /verbosity:minimal
if ($LASTEXITCODE -ne 0) { throw 'Windows Release x64 build failed.' }
$exe = Join-Path $PSScriptRoot 'x64/Release/JPEGsnoop-1.8.6.6.exe'
if (-not (Test-Path -LiteralPath $exe)) { throw 'Expected versioned executable was not created.' }
if ((Get-Item -LiteralPath $exe).VersionInfo.FileVersion -ne '1.8.6.6') {
    throw 'Executable FileVersion does not match the 1.8.6.6 source.'
}
Get-FileHash -Algorithm SHA256 -LiteralPath $exe
Write-Host "Built: $exe"
