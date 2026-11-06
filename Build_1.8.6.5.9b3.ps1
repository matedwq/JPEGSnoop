param([switch]$SkipTests, [string]$RawBaselineSourceRoot = '', [string]$RawRangeBaselineSourceRoot = '')
# Compatibility entry point: current source builds the versioned 1.8.6.5.9b4 executable.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'Build_1.8.6.5.9b4.ps1') -SkipTests:$SkipTests -RawBaselineSourceRoot $RawBaselineSourceRoot -RawRangeBaselineSourceRoot $RawRangeBaselineSourceRoot
