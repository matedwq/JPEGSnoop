# JPEGsnoop Modern - forensic regression comparator for two Batch exports.
# Windows PowerShell 5.1 and PowerShell 7 compatible. Read-only on both inputs.
# Exact multiplicity is the default. Additions and exact JP2/J2K deduplication
# require explicit switches; optional provenance also verifies source offsets.
param(
    [Parameter(Mandatory = $true)][string]$ReferenceDirectory,
    [Parameter(Mandatory = $true)][string]$CandidateDirectory,
    [string]$ReportPath = '',
    [switch]$FailOnDifference,
    [switch]$AllowAdditionalExports,
    [Alias('AllowExactJp2Duplicates')][switch]$AllowExactJpeg2000Duplicates,
    [string]$ReferenceProvenance = '',
    [string]$CandidateProvenance = ''
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Resolve-Directory([string]$path) {
    $resolved = (Resolve-Path -LiteralPath $path -ErrorAction Stop).ProviderPath
    if (-not (Test-Path -LiteralPath $resolved -PathType Container)) {
        throw "Not a directory: $resolved"
    }
    return [System.IO.Path]::GetFullPath($resolved).TrimEnd('\', '/')
}

function Is-Within([string]$parent, [string]$child) {
    return $child.Equals($parent, [StringComparison]::OrdinalIgnoreCase) -or
        $child.StartsWith($parent + [IO.Path]::DirectorySeparatorChar,
                          [StringComparison]::OrdinalIgnoreCase)
}

function Find-Exports([string]$root) {
    $hashes = @{}
    $files = @{}
    $totalFiles = 0L
    $totalBytes = 0L
    $rootPrefix = $root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    foreach ($file in Get-ChildItem -LiteralPath $root -File -Recurse -ErrorAction Stop) {
        # Ignore own reports, incomplete temporary copies, and unrelated data.
        if ($file.Name -notmatch '\.export(?:\.|$)' -or
            $file.Name -match '\.writing\.' -or
            $file.Extension -in @('.txt', '.csv', '.log')) { continue }
        $relative = $file.FullName.Substring($rootPrefix.Length)
        $parts = $relative -split '[\\/]'
        $group = if ($parts.Count -gt 1) { $parts[0].ToUpperInvariant() }
                 else { $file.Extension.ToUpperInvariant() }
        if ($file.Name -match '\.legacy\.export\.') { $group = 'LEGACY_JPEG' }
        elseif ($file.Name -match '\.carver\.export\.') { $group = 'MODERN_JPEG' }
        $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash
        $key = "$group|$($file.Length)|$digest"
        $files[$relative.Replace('\', '/')] = [pscustomobject]@{
            Bytes = [long]$file.Length; SHA256 = $digest; Group = $group
            Extension = $file.Extension.ToLowerInvariant()
        }
        if ($hashes.ContainsKey($key)) {
            $hashes[$key].Count++
        } else {
            $hashes[$key] = [pscustomobject]@{
                Group = $group
                Bytes = [long]$file.Length
                SHA256 = $digest
                Count = 1L
                Example = $relative
                AllJp2 = $file.Extension -in @('.jp2', '.j2k')
            }
        }
        if ($file.Extension -notin @('.jp2', '.j2k')) { $hashes[$key].AllJp2 = $false }
        $totalFiles++
        $totalBytes += [long]$file.Length
    }
    return [pscustomobject]@{
        Hashes = $hashes
        Files = $totalFiles
        Bytes = $totalBytes
        ExportFiles = $files
    }
}

# A provenance CSV is optional because older production builds did not emit
# one. Required columns: source_id,source_offset,engine,variant,export_path.
# export_path is relative to its export tree. Hashes and lengths are computed
# from actual files, never trusted from the manifest. Every export must be
# covered; one saved JP2 may have several source references after exact dedup.
function Read-Provenance([string]$path, $exports) {
    # source_id is an opaque identity, including its letter case.
    $groups = [System.Collections.Hashtable]::new([StringComparer]::Ordinal)
    $covered = @{}
    foreach ($row in Import-Csv -LiteralPath $path -Encoding UTF8) {
        foreach ($column in @('source_id', 'source_offset', 'engine', 'variant', 'export_path')) {
            if ($null -eq $row.PSObject.Properties[$column] -or
                [string]::IsNullOrWhiteSpace([string]$row.$column)) {
                throw "Provenance requires a nonempty $column column: $path"
            }
        }
        $relative = ([string]$row.export_path).Replace('\', '/')
        if (-not $exports.ExportFiles.ContainsKey($relative)) {
            throw "Provenance references a missing or non-export file: $relative"
        }
        $offset = 0L
        if (-not [long]::TryParse([string]$row.source_offset, [ref]$offset) -or $offset -lt 0) {
            throw "Invalid source_offset in provenance: $path"
        }
        $file = $exports.ExportFiles[$relative]
        # JSON escapes separators and quotes in source IDs; no ambiguous
        # concatenation and no dependency on output names or enumeration order.
        $key = ConvertTo-Json -Compress -InputObject @(
            [string]$row.source_id, [string]$offset, [string]$row.engine,
            [string]$row.variant, [string]$file.Bytes, [string]$file.SHA256)
        if ($groups.ContainsKey($key)) { $groups[$key].Count++ }
        else {
            $groups[$key] = [pscustomobject]@{
                Count = 1L; Bytes = $file.Bytes; SHA256 = $file.SHA256
                Group = "SOURCE:$($row.source_id) OFFSET:$offset ENGINE:$($row.engine) VARIANT:$($row.variant)"
                Example = $relative; AllJp2 = $file.Extension -in @('.jp2', '.j2k')
            }
        }
        $covered[$relative] = $true
    }
    if ($covered.Count -ne $exports.ExportFiles.Count) {
        throw "Provenance must cover every export ($($covered.Count)/$($exports.ExportFiles.Count)): $path"
    }
    return $groups
}

function Is-Accepted([long]$reference, [long]$candidate, [bool]$allJp2) {
    if ($reference -eq $candidate) { return $true }
    if ($AllowAdditionalExports -and $candidate -ge $reference) { return $true }
    return $AllowExactJpeg2000Duplicates -and $allJp2 -and $reference -gt 0 -and
        $candidate -gt 0 -and $candidate -lt $reference
}

function New-Row([string]$kind, [string]$group, [string]$sha,
                 [long]$bytes, [long]$reference, [long]$candidate,
                 [string]$oldExample = '', [string]$newExample = '') {
    [pscustomobject][ordered]@{
        Kind = $kind
        Group = $group
        SHA256 = $sha
        Bytes = $bytes
        ReferenceCount = $reference
        CandidateCount = $candidate
        ReferenceExample = $oldExample
        CandidateExample = $newExample
        Status = if ($reference -eq $candidate) { 'MATCH' } else { 'DIFFERENT' }
    }
}

$referenceRoot = Resolve-Directory $ReferenceDirectory
$candidateRoot = Resolve-Directory $CandidateDirectory
if ((Is-Within $referenceRoot $candidateRoot) -or
    (Is-Within $candidateRoot $referenceRoot)) {
    throw 'The reference and candidate directories must be separate, non-overlapping trees.'
}
if ([string]::IsNullOrWhiteSpace($ReportPath)) {
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $ReportPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) "BatchComparison_$stamp.csv"
}
$fullReport = [IO.Path]::GetFullPath($ReportPath)
if ((Is-Within $referenceRoot $fullReport) -or
    (Is-Within $candidateRoot $fullReport)) {
    throw 'The comparison report must be outside both export trees.'
}
if (Test-Path -LiteralPath $fullReport) {
    throw "Refusing to overwrite an earlier comparison report: $fullReport"
}
$reportParent = Split-Path -Parent $fullReport
if (-not (Test-Path -LiteralPath $reportParent -PathType Container)) {
    throw "Report parent directory does not exist: $reportParent"
}

Write-Host 'Indexing reference exports and computing SHA-256...'
$before = Find-Exports $referenceRoot
Write-Host 'Indexing candidate exports and computing SHA-256...'
$after = Find-Exports $candidateRoot

if ([string]::IsNullOrWhiteSpace($ReferenceProvenance) -ne
    [string]::IsNullOrWhiteSpace($CandidateProvenance)) {
    throw 'Provide both provenance CSV paths, or neither.'
}
$hasProvenance = -not [string]::IsNullOrWhiteSpace($ReferenceProvenance)
if ($hasProvenance) {
    $referenceOrigins = Read-Provenance $ReferenceProvenance $before
    $candidateOrigins = Read-Provenance $CandidateProvenance $after
} else {
    Write-Host 'Coverage: global byte multiplicity only; source offsets were not supplied.'
}

$rows = New-Object 'System.Collections.Generic.List[object]'
$rows.Add((New-Row 'TOTAL' 'ALL_EXPORTS' '' 0 $before.Files $after.Files))
$groups = @{}
$different = 0L
$rejected = 0L
$allKeys = @($before.Hashes.Keys) + @($after.Hashes.Keys) | Sort-Object -Unique
foreach ($key in $allKeys) {
    $left = $before.Hashes[$key]
    $right = $after.Hashes[$key]
    $sample = if ($null -ne $left) { $left } else { $right }
    $oldCount = if ($null -eq $left) { 0L } else { [long]$left.Count }
    $newCount = if ($null -eq $right) { 0L } else { [long]$right.Count }
    if (-not $groups.ContainsKey($sample.Group)) {
        $groups[$sample.Group] = [pscustomobject]@{ Reference = 0L; Candidate = 0L }
    }
    $groups[$sample.Group].Reference += $oldCount
    $groups[$sample.Group].Candidate += $newCount
    if ($oldCount -ne $newCount) {
        $different++
        $allJp2 = $sample.AllJp2 -and ($null -eq $right -or $right.AllJp2)
        $accepted = Is-Accepted $oldCount $newCount $allJp2
        if (-not $accepted) { $rejected++ }
        $oldExample = if ($null -ne $left) { $left.Example } else { '' }
        $newExample = if ($null -ne $right) { $right.Example } else { '' }
        $row = New-Row 'DIFF' $sample.Group $sample.SHA256 $sample.Bytes $oldCount $newCount $oldExample $newExample
        if ($accepted) { $row.Status = 'ALLOWED_ADDITION_OR_JP2_DUPLICATE' }
        $rows.Add($row)
    }
}
if ($hasProvenance) {
    $originKeys = @($referenceOrigins.Keys) + @($candidateOrigins.Keys) | Sort-Object -Unique -CaseSensitive
    foreach ($key in $originKeys) {
        $left = $referenceOrigins[$key]
        $right = $candidateOrigins[$key]
        $sample = if ($null -ne $left) { $left } else { $right }
        $oldCount = if ($null -eq $left) { 0L } else { [long]$left.Count }
        $newCount = if ($null -eq $right) { 0L } else { [long]$right.Count }
        if ($oldCount -ne $newCount) {
            # A JP2 origin cannot disappear merely because its saved file is
            # shared. Each source/offset reference must still be represented.
            $accepted = ($oldCount -eq $newCount) -or
                ($AllowAdditionalExports -and $newCount -ge $oldCount)
            if (-not $accepted) { $rejected++ }
            $row = New-Row 'PROVENANCE_DIFF' $sample.Group $sample.SHA256 $sample.Bytes $oldCount $newCount
            if ($accepted) { $row.Status = 'ALLOWED_ADDITION' }
            $rows.Add($row)
        }
    }
}
foreach ($group in @($groups.Keys | Sort-Object)) {
    $entry = $groups[$group]
    $rows.Add((New-Row 'GROUP' $group '' 0 $entry.Reference $entry.Candidate))
}
if ($before.Files -eq 0 -and $after.Files -eq 0) {
    $rows[0].Status = 'EMPTY'
} elseif ($rejected -eq 0 -and $before.Files -ne $after.Files) {
    $rows[0].Status = 'ACCEPTED_WITH_EXPLICIT_ALLOWANCE'
}
$rows | Export-Csv -LiteralPath $fullReport -NoTypeInformation -Encoding UTF8
Write-Host "Reference: $($before.Files) exports, $($before.Bytes) bytes"
Write-Host "Candidate: $($after.Files) exports, $($after.Bytes) bytes"
Write-Host "Different SHA-256/multiplicity groups: $different"
Write-Host "Report: $fullReport"
if ($rejected -eq 0 -and $before.Files -gt 0) {
    if ($hasProvenance) { Write-Host 'PASS: source/offset references and all required exported bytes are retained.' }
    else { Write-Host 'PASS: all required global byte hashes and duplicate multiplicities are retained.' }
} else {
    Write-Host 'REVIEW: at least one export differs, or no exports were found.'
    if ($FailOnDifference) { throw 'Batch output comparison differs.' }
}
