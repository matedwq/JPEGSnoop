<#
.SYNOPSIS
Joins contiguous JPEGsnoop video parts using VIDEO/video_parts.tsv.
.DESCRIPTION
Restores the exact exported source span, including its original damage, if any.
Does not guess the order of unrelated fragments or rebuild missing metadata.
Use -List to see source/group combinations. Select one with -SourceFile and
-Group and supply a new -OutputPath. Existing outputs are never overwritten.
.EXAMPLE
./Assemble-VideoParts.ps1 -Manifest 'D:\recovered\VIDEO\video_parts.tsv' -List
.EXAMPLE
./Assemble-VideoParts.ps1 -Manifest 'D:\recovered\VIDEO\video_parts.tsv' -SourceFile 'D:\input\image.bin' -Group 1 -OutputPath 'D:\joined\movie.mp4'
#>
param(
    [Parameter(Mandatory=$true)][string]$Manifest,
    [string]$SourceFile='',
    [UInt64]$Group=0,
    [string]$OutputPath='',
    [switch]$List
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
function Unescape-Field([string]$Value) {
    # Decode once; chained replacements would misinterpret literal backslash-t.
    [regex]::Replace($Value, '\\([\\trn])', {
        param($Match)
        switch ($Match.Groups[1].Value) {
            't' { "`t" } 'r' { "`r" } 'n' { "`n" } default { '\' }
        }
    })
}
$manifestPath=(Resolve-Path -LiteralPath $Manifest).Path
$rows=@(Import-Csv -LiteralPath $manifestPath -Delimiter "`t" -Encoding UTF8)
if (!$rows.Count) { throw 'The video manifest is empty.' }
foreach ($row in $rows) {
    foreach ($column in @('source_file','source_offset','stream_bytes','format','structure',
                          'group','part','parts','part_offset','bytes','output_path')) {
        if ($row.PSObject.Properties.Name -notcontains $column) { throw "Missing column: $column" }
    }
    $row.source_file=Unescape-Field $row.source_file
    $row.output_path=Unescape-Field $row.output_path
}
if ($List) {
    $rows | Where-Object { [UInt64]$_.part -eq 1 } |
        Select-Object source_file,group,format,structure,stream_bytes,parts
    return
}
if (!$SourceFile -or !$Group -or !$OutputPath) {
    throw 'Select -SourceFile, -Group and a new -OutputPath; use -List to see available streams.'
}
$selected=@($rows | Where-Object { $_.source_file -ceq $SourceFile -and [UInt64]$_.group -eq $Group } |
    Sort-Object { [UInt64]$_.part })
if (!$selected.Count) { throw 'The selected source/group was not found.' }
$first=$selected[0]
[UInt64]$total=$first.stream_bytes
if ([UInt64]$first.parts -ne $selected.Count) { throw 'Missing or duplicate video parts.' }
[UInt64]$offset=0
for ($i=0;$i -lt $selected.Count;$i++) {
    $row=$selected[$i]
    if ([UInt64]$row.part -ne $i+1 -or [UInt64]$row.part_offset -ne $offset -or
        [UInt64]$row.parts -ne $selected.Count -or [UInt64]$row.stream_bytes -ne $total -or
        $row.format -cne $first.format -or $row.structure -cne $first.structure -or
        [UInt64]$row.source_offset -ne [UInt64]$first.source_offset) { throw 'Parts are inconsistent or have gaps.' }
    [UInt64]$length=$row.bytes
    if (!$length -or $offset -gt $total -or $length -gt $total-$offset) { throw 'Invalid part extent.' }
    $item=Get-Item -LiteralPath $row.output_path
    if ($item.PSIsContainer -or [UInt64]$item.Length -ne $length) { throw "Part length changed: $($row.output_path)" }
    $offset+=$length
}
if ($offset -ne $total) { throw 'The stream has missing bytes.' }
$destination=[IO.Path]::GetFullPath($OutputPath)
if (Test-Path -LiteralPath $destination) { throw 'Output already exists; choose another path.' }
$temporary=$destination+'.'+[guid]::NewGuid().ToString('N')+'.writing'
$output=$null
try {
    $output=[IO.File]::Open($temporary,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    $buffer=New-Object byte[] (1024*1024)
    foreach ($row in $selected) {
        $partStream=[IO.File]::Open($row.output_path,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
        try {
            [UInt64]$left=$row.bytes
            if ([UInt64]$partStream.Length -ne $left) { throw 'A part changed during assembly.' }
            while ($left) {
                $wanted=[int][Math]::Min([UInt64]$buffer.Length,$left)
                $read=$partStream.Read($buffer,0,$wanted)
                if (!$read) { throw 'A part was truncated during assembly.' }
                $output.Write($buffer,0,$read)
                $left-=[UInt64]$read
            }
        } finally { $partStream.Dispose() }
    }
    $output.Flush();$output.Dispose();$output=$null
    # Two-argument Move refuses an existing target, including a concurrent one.
    [IO.File]::Move($temporary,$destination)
    Write-Output "Joined $($selected.Count) parts, $total bytes: $destination"
    if ($first.structure -ne 'STRUCTURE_COMPLETE') {
        Write-Output 'The original exported span was incomplete; joining does not repair missing source bytes or headers.'
    }
} finally {
    if ($output) { $output.Dispose() }
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
}
