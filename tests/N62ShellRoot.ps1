# Keep the actual Windows namespace alive for the complete ordinary cohort.
# The parent never opens a product window, moves a caret or reads pixels.
param([Parameter(Mandatory)][scriptblock]$Collect)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:RUNNER_ARCH -cne 'ARM64' -or
    $env:GITHUB_REF -cnotin @('refs/heads/RC_1_8_7_RC3','refs/heads/N6_2_ARM64_SHELL') -or
    $env:JPS_ROOT_ENUMERATION) {
    throw 'Disposable native ARM64 runner and fresh namespace required'
}
$shell = $folder = $items = $null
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
    $env:JPS_ROOT_ENUMERATION = @{
        namespace = $namespace
        count = $total
        enumerated = $read
        script_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash.ToLowerInvariant()
    } | ConvertTo-Json -Compress
    & $Collect
    if ($LASTEXITCODE -ne 0) { throw 'ARM64 ordinary UI or navigation verification failed' }
}
finally {
    Remove-Item Env:JPS_ROOT_ENUMERATION -ErrorAction SilentlyContinue
    foreach ($object in @($items, $folder, $shell)) {
        if ($null -ne $object) {
            [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($object)
        }
    }
}
