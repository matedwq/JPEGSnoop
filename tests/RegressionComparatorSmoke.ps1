# Test the actual Windows PowerShell 5.1-compatible regression comparator.
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$comparator = Join-Path $root 'tools\Compare_Batch_Exports.ps1'
$scratch = Join-Path ([IO.Path]::GetTempPath()) ('jpegsnoop_compare_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $scratch | Out-Null
try {
    $oldRoot = Join-Path $scratch 'before'
    $newRoot = Join-Path $scratch 'after'
    foreach ($dir in @((Join-Path $oldRoot 'JPG'), (Join-Path $newRoot 'JPG'))) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }
    $same = [Text.Encoding]::ASCII.GetBytes('jpeg bytes preserved')
    $different = [Text.Encoding]::ASCII.GetBytes('another JPEG image')
    [IO.File]::WriteAllBytes((Join-Path $oldRoot 'JPG\a.legacy.export.jpg'), $same)
    [IO.File]::WriteAllBytes((Join-Path $oldRoot 'JPG\b.legacy.export.jpg'), $same)
    [IO.File]::WriteAllBytes((Join-Path $oldRoot 'JPG\c.carver.export.jpg'), $different)
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\x.legacy.export.jpg'), $same)
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\y.legacy.export.jpg'), $same)
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\z.carver.export.jpg'), $different)
    $goodReport = Join-Path $scratch 'match.csv'
    & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot -ReportPath $goodReport
    $good = @(Import-Csv -LiteralPath $goodReport)
    if ($good[0].Kind -ne 'TOTAL' -or $good[0].Status -ne 'MATCH' -or
        $good[0].ReferenceCount -ne '3' -or $good[0].CandidateCount -ne '3') {
        throw 'Comparator did not accept identical bytes with renamed outputs.'
    }
    if (@($good | Where-Object { $_.Kind -eq 'DIFF' }).Count -ne 0) {
        throw 'Comparator invented a mismatch in identical results.'
    }
    [IO.File]::Delete((Join-Path $newRoot 'JPG\y.legacy.export.jpg'))
    $badReport = Join-Path $scratch 'changed.csv'
    & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot -ReportPath $badReport
    $bad = @(Import-Csv -LiteralPath $badReport)
    $legacy = @($bad | Where-Object { $_.Kind -eq 'DIFF' -and $_.Group -eq 'LEGACY_JPEG' })
    if ($bad[0].Status -ne 'DIFFERENT' -or $legacy.Count -ne 1 -or
        $legacy[0].ReferenceCount -ne '2' -or $legacy[0].CandidateCount -ne '1') {
        throw 'Comparator failed to detect the loss of one duplicate legacy JPEG.'
    }
    # Counts can match even when one byte of output is corrupted.
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\y.legacy.export.jpg'), $same)
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\z.carver.export.jpg'),
        [Text.Encoding]::ASCII.GetBytes('another JPEG imagE'))
    $corruptReport = Join-Path $scratch 'corrupt.csv'
    & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot -ReportPath $corruptReport
    $corrupt = @(Import-Csv -LiteralPath $corruptReport)
    if ($corrupt[0].ReferenceCount -ne '3' -or $corrupt[0].CandidateCount -ne '3' -or
        @($corrupt | Where-Object { $_.Kind -eq 'DIFF' -and $_.Group -eq 'MODERN_JPEG' }).Count -ne 2) {
        throw 'Comparator failed to detect altered bytes with unchanged total counts.'
    }
    # A previous report must not be silently replaced.
    $refused = $false
    try {
        & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot -ReportPath $goodReport
    } catch { $refused = $true }
    if (-not $refused) { throw 'Comparator overwrote an earlier report.' }
    Write-Host 'PASS: renamed byte-exact outputs match; missing duplicate is detected.'
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
}
