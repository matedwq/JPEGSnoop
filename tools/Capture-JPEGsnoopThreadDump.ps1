# One-off external thread-stack snapshot. Does not change JPEGsnoop settings.
# MiniDumpWithThreadInfo includes stacks/modules, not a full-memory dump.
param([int]$TargetProcessId = 0, [string]$OutputDirectory = $PSScriptRoot)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($TargetProcessId) {
    $target = Get-Process -Id $TargetProcessId
} else {
    $targets = @(Get-Process | Where-Object { $_.ProcessName -like 'JPEGsnoop*' } | Sort-Object WorkingSet64 -Descending)
    if (!$targets.Count) { throw 'JPEGsnoop process not found. Keep the stalled program running.' }
    if ($targets.Count -gt 1) { throw 'Several JPEGsnoop processes found. Run with -TargetProcessId followed by its PID from Task Manager.' }
    $target = $targets[0]
}
Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class JpegSnoopThreadSnapshot {
    [DllImport("kernel32.dll", SetLastError=true)]
    private static extern IntPtr OpenProcess(uint access, bool inherit, uint id);
    [DllImport("kernel32.dll", SetLastError=true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr handle);
    [DllImport("dbghelp.dll", SetLastError=true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool MiniDumpWriteDump(IntPtr process, uint id,
        SafeFileHandle file, uint type, IntPtr exception, IntPtr user, IntPtr callback);
    public static void Capture(uint id, string path) {
        IntPtr process = OpenProcess(0x0410, false, id); // QUERY_INFORMATION | VM_READ
        if (process == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error());
        try {
            using (FileStream file = new FileStream(path, FileMode.CreateNew, FileAccess.ReadWrite, FileShare.Read)) {
                if (!MiniDumpWriteDump(process, id, file.SafeFileHandle, 0x00001000,
                    IntPtr.Zero, IntPtr.Zero, IntPtr.Zero))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
            }
        } finally { CloseHandle(process); }
    }
}
'@
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$dumpName = 'JPEGsnoop-thread-stacks-{0}-{1}.dmp' -f $target.Id, ([guid]::NewGuid().ToString('N'))
$destination = Join-Path (Resolve-Path -LiteralPath $OutputDirectory).Path $dumpName
[JpegSnoopThreadSnapshot]::Capture([uint32]$target.Id, $destination)
Get-Item -LiteralPath $destination | Select-Object FullName, Length
