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

    # Superset mode accepts additions, but still rejects a changed old byte.
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\z.carver.export.jpg'), $different)
    [IO.File]::WriteAllBytes((Join-Path $newRoot 'JPG\extra.carver.export.jpg'), $same)
    & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot `
        -ReportPath (Join-Path $scratch 'superset.csv') -AllowAdditionalExports -FailOnDifference
    $rejected = $false
    try {
        & $comparator -ReferenceDirectory $oldRoot -CandidateDirectory $newRoot `
            -ReportPath (Join-Path $scratch 'strict_addition.csv') -FailOnDifference
    } catch { $rejected = $true }
    if (-not $rejected) { throw 'Strict comparison unexpectedly allowed additional exports.' }

    # Equal bytes/counts from the wrong source must fail when origins exist.
    # Use an isolated tree so the earlier intentionally corrupted tests cannot
    # influence the result. Output names are deliberately different.
    $originOld = Join-Path $scratch 'origin_old'
    $originNew = Join-Path $scratch 'origin_new'
    New-Item -ItemType Directory -Path $originOld, $originNew | Out-Null
    foreach ($name in @('one', 'two')) {
        [IO.File]::WriteAllBytes((Join-Path $originOld "$name.export.jpg"), $same)
        [IO.File]::WriteAllBytes((Join-Path $originNew "$name.export.jpg"), $same)
    }
    $oldManifest = Join-Path $scratch 'origins_old.csv'
    $newManifest = Join-Path $scratch 'origins_new.csv'
    $originRows = @(
        [pscustomobject]@{source_id='disk A';source_offset=37;engine='JPEG';variant='original';export_path='one.export.jpg'},
        [pscustomobject]@{source_id='disk B';source_offset=41;engine='JPEG';variant='original';export_path='two.export.jpg'}
    )
    $originRows | Export-Csv -LiteralPath $oldManifest -NoTypeInformation -Encoding UTF8
    $originRows | Export-Csv -LiteralPath $newManifest -NoTypeInformation -Encoding UTF8
    # Flat roots are grouped by extension, rather than output basename.
    & $comparator -ReferenceDirectory $originOld -CandidateDirectory $originNew `
        -ReferenceProvenance $oldManifest -CandidateProvenance $newManifest `
        -ReportPath (Join-Path $scratch 'origins_match.csv') -FailOnDifference
    $originRows[1].source_id = 'disk A'
    $originRows[1].source_offset = 37
    $originRows | Export-Csv -LiteralPath $newManifest -NoTypeInformation -Encoding UTF8
    $rejected = $false
    try {
        & $comparator -ReferenceDirectory $originOld -CandidateDirectory $originNew `
            -ReferenceProvenance $oldManifest -CandidateProvenance $newManifest `
            -ReportPath (Join-Path $scratch 'origins_lost.csv') -AllowAdditionalExports -FailOnDifference
    } catch { $rejected = $true }
    if (-not $rejected) { throw 'Provenance failed to detect losing disk B while duplicating disk A.' }

    # Only an explicit JP2 allowance can reduce exact duplicate multiplicity.
    $jp2Old = Join-Path $scratch 'jp2_old'
    $jp2New = Join-Path $scratch 'jp2_new'
    New-Item -ItemType Directory -Path (Join-Path $jp2Old 'JP2'), (Join-Path $jp2New 'JP2') | Out-Null
    [IO.File]::WriteAllBytes((Join-Path $jp2Old 'JP2\one.export.jp2'), $same)
    [IO.File]::WriteAllBytes((Join-Path $jp2Old 'JP2\two.export.jp2'), $same)
    [IO.File]::WriteAllBytes((Join-Path $jp2New 'JP2\one.export.jp2'), $same)
    & $comparator -ReferenceDirectory $jp2Old -CandidateDirectory $jp2New `
        -ReportPath (Join-Path $scratch 'jp2_allowed.csv') -AllowExactJp2Duplicates -FailOnDifference
    $rejected = $false
    try {
        & $comparator -ReferenceDirectory $jp2Old -CandidateDirectory $jp2New `
            -ReportPath (Join-Path $scratch 'jp2_not_allowed.csv') -AllowAdditionalExports -FailOnDifference
    } catch { $rejected = $true }
    if (-not $rejected) { throw 'Superset mode incorrectly removed JP2 duplicates without the opt-in.' }
    Write-Host 'PASS: renamed byte-exact outputs match; missing duplicate is detected.'
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
}
