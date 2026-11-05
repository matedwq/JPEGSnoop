# JPEGsnoop Modern - forensic regression comparator for two Batch exports.
# Windows PowerShell 5.1 and PowerShell 7 compatible. Read-only on both inputs.
# No deduplication: equal byte hashes are compared with their multiplicities.
param(
    [Parameter(Mandatory = $true)][string]$ReferenceDirectory,
    [Parameter(Mandatory = $true)][string]$CandidateDirectory,
    [string]$ReportPath = '',
    [switch]$FailOnDifference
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
    $totalFiles = 0L
    $totalBytes = 0L
    $rootPrefix = $root.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    foreach ($file in Get-ChildItem -LiteralPath $root -File -Recurse -ErrorAction Stop) {
        # Ignore own reports, incomplete temporary copies, and unrelated data.
        if ($file.Name -notmatch '\.export(?:\.|$)' -or
            $file.Name -match '\.writing\.' -or
            $file.Extension -in @('.txt', '.csv', '.log')) { continue }
        $relative = $file.FullName.Substring($rootPrefix.Length)
        $group = ($relative -split '[\\/]')[0].ToUpperInvariant()
        if ($file.Name -match '\.legacy\.export\.') { $group = 'LEGACY_JPEG' }
        elseif ($file.Name -match '\.carver\.export\.') { $group = 'MODERN_JPEG' }
        $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash
        $key = "$group|$($file.Length)|$digest"
        if ($hashes.ContainsKey($key)) {
            $hashes[$key].Count++
        } else {
            $hashes[$key] = [pscustomobject]@{
                Group = $group
                Bytes = [long]$file.Length
                SHA256 = $digest
                Count = 1L
                Example = $relative
            }
        }
        $totalFiles++
        $totalBytes += [long]$file.Length
    }
    return [pscustomobject]@{
        Hashes = $hashes
        Files = $totalFiles
        Bytes = $totalBytes
    }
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

$rows = New-Object 'System.Collections.Generic.List[object]'
$rows.Add((New-Row 'TOTAL' 'ALL_EXPORTS' '' 0 $before.Files $after.Files))
$groups = @{}
$different = 0L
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
        $oldExample = if ($null -ne $left) { $left.Example } else { '' }
        $newExample = if ($null -ne $right) { $right.Example } else { '' }
        $rows.Add((New-Row 'DIFF' $sample.Group $sample.SHA256 $sample.Bytes $oldCount $newCount $oldExample $newExample))
    }
}
foreach ($group in @($groups.Keys | Sort-Object)) {
    $entry = $groups[$group]
    $rows.Add((New-Row 'GROUP' $group '' 0 $entry.Reference $entry.Candidate))
}
if ($before.Files -eq 0 -and $after.Files -eq 0) {
    $rows[0].Status = 'EMPTY'
}
$rows | Export-Csv -LiteralPath $fullReport -NoTypeInformation -Encoding UTF8
Write-Host "Reference: $($before.Files) exports, $($before.Bytes) bytes"
Write-Host "Candidate: $($after.Files) exports, $($after.Bytes) bytes"
Write-Host "Different SHA-256/multiplicity groups: $different"
Write-Host "Report: $fullReport"
if ($different -eq 0 -and $before.Files -eq $after.Files -and $before.Files -gt 0) {
    Write-Host 'PASS: byte hashes, formats and duplicate multiplicities match.'
} else {
    Write-Host 'REVIEW: at least one export differs, or no exports were found.'
    if ($FailOnDifference) { throw 'Batch output comparison differs.' }
}
