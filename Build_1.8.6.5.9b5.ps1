param([switch]$SkipTests, [string]$RawBaselineSourceRoot = '', [string]$RawRangeBaselineSourceRoot = '', [string]$HeifBaselineSourceRoot = '')
# Compatibility entry point for the current source.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'Build_1.8.6.5.9b13.ps1') -SkipTests:$SkipTests -RawBaselineSourceRoot $RawBaselineSourceRoot -RawRangeBaselineSourceRoot $RawRangeBaselineSourceRoot -HeifBaselineSourceRoot $HeifBaselineSourceRoot
