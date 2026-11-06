param([switch]$SkipTests)
# Compatibility entry point: current source builds the versioned 1.8.6.5.9b2 executable.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'Build_1.8.6.5.9b2.ps1') -SkipTests:$SkipTests
