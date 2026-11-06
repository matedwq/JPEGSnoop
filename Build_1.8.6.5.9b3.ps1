param([switch]$SkipTests, [string]$RawBaselineSourceRoot = '', [string]$RawRangeBaselineSourceRoot = '', [string]$RawDiagnosticBaselineSourceRoot = '')
# Compatibility entry point for the current diagnostic build.
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'Build_1.8.6.5.9b5.ps1') -SkipTests:$SkipTests -RawBaselineSourceRoot $RawBaselineSourceRoot -RawRangeBaselineSourceRoot $RawRangeBaselineSourceRoot -RawDiagnosticBaselineSourceRoot $RawDiagnosticBaselineSourceRoot
