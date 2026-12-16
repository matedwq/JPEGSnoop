[CmdletBinding()]
param(
    [ValidateSet('x64','ARM64')][string]$Platform = 'x64',
    [ValidateSet('Release','Debug')][string]$Configuration = 'Release',
    [string]$BuildDirectory = '',
    [string]$OutputDirectory = '',
    [switch]$Rebuild,
    [switch]$Clean
)
$ErrorActionPreference = 'Stop'
if (!$BuildDirectory) { $BuildDirectory = Join-Path $PSScriptRoot "_native_product/$Platform" }
$source = Join-Path $PSScriptRoot 'source/native_ui'
if ($Clean) {
    if (Test-Path -LiteralPath (Join-Path $BuildDirectory 'CMakeCache.txt')) {
        & cmake --build $BuildDirectory --config $Configuration --target clean
        if ($LASTEXITCODE -ne 0) { throw "Native clean failed: $LASTEXITCODE" }
    }
    exit 0
}
& cmake -S $source -B $BuildDirectory -G 'Visual Studio 18 2026' -A $Platform -T v145
if ($LASTEXITCODE -ne 0) { throw "Native configure failed: $LASTEXITCODE" }
$buildArguments = @('--build', $BuildDirectory, '--config', $Configuration, '--target', 'JPEGsnoopNativeGUI', '--parallel', '2')
if ($Rebuild) { $buildArguments += '--clean-first' }
& cmake @buildArguments
if ($LASTEXITCODE -ne 0) { throw "Native build failed: $LASTEXITCODE" }
$product = Join-Path $BuildDirectory "product/$Configuration/JPEGsnoop.exe"
if (!(Test-Path -LiteralPath $product -PathType Leaf)) { throw 'Native product was not produced' }
if ($OutputDirectory) {
    New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
    $destination = Join-Path $OutputDirectory 'JPEGsnoop.exe'
    if ([IO.Path]::GetFullPath($product) -ne [IO.Path]::GetFullPath($destination)) {
        Copy-Item -LiteralPath $product -Destination $destination -Force
    }
}
