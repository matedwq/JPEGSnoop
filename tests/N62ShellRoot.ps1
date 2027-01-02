# Keep the actual Windows namespace alive for the complete ordinary cohort.
# The parent never opens a product window, moves a caret or reads pixels.
param([Parameter(Mandatory)][scriptblock]$Collect)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:RUNNER_ARCH -cne 'ARM64' -or
    $env:GITHUB_REF -cnotin @('refs/heads/RC_1_8_7_RC4','refs/heads/RC3_Shell_Controls') -or
    $env:JPS_ROOT_ENUMERATION) {
    throw 'Disposable native ARM64 runner and fresh namespace required'
}
$shell = $folder = $items = $null
$keep = [Collections.Generic.List[object]]::new()
try {
    $shell = New-Object -ComObject Shell.Application
    $namespace = 'shell:::{679f85cb-0220-4080-b29b-5540cc05aab6}'
    $folder = $shell.Namespace($namespace)
    if ($null -eq $folder) { throw 'Quick Access is unavailable' }
    $items = $folder.Items()
    $total = $items.Count
    $read = 0
    foreach ($item in $items) {
        # Resolve paths once, retaining only the number of items.
        $null = $item.Path
        $read++
    }
    if ($read -ne $total -or $read -lt 1 -or $total -ne $items.Count) {
        throw 'Incomplete Quick Access enumeration'
    }
    # These two real navigation roots initialize independently of Quick
    # Access. Retain both folder and collection COM objects until teardown.
    $roots = [ordered]@{
        home = 'shell:::{f874310e-b6b7-47dc-bc84-b9e6b38f5903}'
        gallery = 'shell:::{e88865ea-0e1c-4e20-9aa6-edcd0212c87c}'
    }
    $evidence = @{}
    foreach ($entry in $roots.GetEnumerator()) {
        $root = $shell.Namespace($entry.Value)
        if ($null -eq $root) { throw "Unavailable navigation root $($entry.Key)" }
        $keep.Add($root)
        $children = $root.Items()
        if ($null -eq $children) { throw "No collection for $($entry.Key)" }
        $keep.Add($children)
        $expected = $children.Count
        $seen = 0
        foreach ($child in $children) {
            $null = $child.Path
            $seen++
        }
        if ($expected -ne $seen -or $expected -ne $children.Count) {
            throw "Incomplete navigation root $($entry.Key)"
        }
        $evidence[$entry.Key] = @{ namespace=$entry.Value; count=$expected; enumerated=$seen }
    }
    $env:JPS_ROOT_ENUMERATION = @{
        roots = $evidence
        namespace = $namespace
        count = $total
        enumerated = $read
        script_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash.ToLowerInvariant()
    } | ConvertTo-Json -Depth 4 -Compress
    & $Collect
    if ($LASTEXITCODE -ne 0) { throw 'ARM64 ordinary UI or navigation verification failed' }
}
finally {
    Remove-Item Env:JPS_ROOT_ENUMERATION -ErrorAction SilentlyContinue
    for ($i = $keep.Count - 1; $i -ge 0; $i--) {
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($keep[$i])
    }
    foreach ($object in @($items, $folder, $shell)) {
        if ($null -ne $object) {
            [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($object)
        }
    }
}
