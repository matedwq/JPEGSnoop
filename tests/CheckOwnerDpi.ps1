# Owner-only readback. The only output written is DPI-<Scale>.json beside this script.
# No settings, registry values, application state or processes are changed.
# Windows PowerShell 5.1 or PowerShell 7 on Windows 10 1607 / Windows 11.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet(125, 150, 200)]
    [int]$Scale,
    [string]$CandidateFolder = $PSScriptRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$destination = Join-Path $PSScriptRoot ("DPI-{0}.json" -f $Scale)
$expectedDpi = [int](96 * $Scale / 100)
$report = [ordered]@{
    schema = 'jpegsnoop-owner-dpi-readback-v1'
    status = 'DPI_READBACK_FAILED'
    visual_review = 'PENDING_OWNER'
    recorded_utc = [DateTime]::UtcNow.ToString('o')
    requested_windows_scale_percent = $Scale
    expected_dpi = $expectedDpi
    actual_dpi = $null
    dpi_awareness = $null
    version = $null
    numeric_version = $null
    arch = $null
    sha256 = $null
    identity_match = $false
    os = $null
    process_id = $null
    executable = $null
    window_handle = $null
    qualification = $null
    error = $null
}

try {
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        throw 'Проверка выполняется в Windows с запущенным JPEGsnoop.'
    }
    $system = Get-CimInstance -ClassName Win32_OperatingSystem -Property Caption, Version, BuildNumber, OSArchitecture
    $report.os = [ordered]@{
        caption = $system.Caption
        version = $system.Version
        build = $system.BuildNumber
        architecture = $system.OSArchitecture
    }

    $candidateDirectory = (Resolve-Path -LiteralPath $CandidateFolder).ProviderPath
    $qualificationPath = Join-Path $candidateDirectory 'qualification.json'
    $qualification = Get-Content -LiteralPath $qualificationPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($qualification.version -cne '1.8.6.9.1' -or
        $qualification.release_ready -ne $false -or
        $qualification.status -cne 'AUTOMATED_GATES_PASSED_PENDING_OWNER_DPI') {
        throw 'Нужен qualification.json финального кандидата 1.8.6.9.1, ожидающего проверки DPI владельцем.'
    }
    $report.qualification = [ordered]@{
        path = $qualificationPath
        sha256 = (Get-FileHash -LiteralPath $qualificationPath -Algorithm SHA256).Hash.ToLowerInvariant()
        status = $qualification.status
        commit = $qualification.commit
    }

    $targets = @(Get-Process -Name 'JPEGsnoop*' -ErrorAction SilentlyContinue)
    if ($targets.Count -ne 1) {
        throw ('Должен быть запущен ровно один JPEGsnoop — проверяемый кандидат. Найдено: {0}. Скрипт ничего не закрывает.' -f $targets.Count)
    }
    $target = $targets[0]
    $target.Refresh()
    $targetWindow = $target.MainWindowHandle
    if ($targetWindow -eq [IntPtr]::Zero) {
        throw 'Дождитесь основного окна JPEGsnoop и повторите проверку.'
    }

    if (-not ('JpegSnoopOwnerDpiReadback' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.ComponentModel;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
public static class JpegSnoopOwnerDpiReadback {
    [DllImport("kernel32.dll", ExactSpelling = true, SetLastError = true)]
    private static extern IntPtr OpenProcess(uint access, bool inherit, uint id);
    [DllImport("kernel32.dll", ExactSpelling = true, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool CloseHandle(IntPtr handle);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool QueryFullProcessImageNameW(IntPtr process, uint flags, StringBuilder name, ref uint size);
    [DllImport("user32.dll", ExactSpelling = true)]
    public static extern uint GetDpiForWindow(IntPtr window);
    [DllImport("user32.dll", ExactSpelling = true)]
    public static extern IntPtr GetWindowDpiAwarenessContext(IntPtr window);
    [DllImport("user32.dll", ExactSpelling = true)]
    public static extern int GetAwarenessFromDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", ExactSpelling = true, SetLastError = true)]
    public static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, ExactSpelling = true, SetLastError = true)]
    private static extern int GetClassNameW(IntPtr window, StringBuilder name, int count);

    public static string ImagePath(uint id) {
        IntPtr handle = OpenProcess(0x1000, false, id); // PROCESS_QUERY_LIMITED_INFORMATION only.
        if (handle == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error());
        try {
            StringBuilder path = new StringBuilder(32768);
            uint size = (uint)path.Capacity;
            if (!QueryFullProcessImageNameW(handle, 0, path, ref size))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            return path.ToString();
        } finally { CloseHandle(handle); }
    }
    public static string WindowClass(IntPtr window) {
        StringBuilder name = new StringBuilder(256);
        if (GetClassNameW(window, name, name.Capacity) == 0)
            throw new Win32Exception(Marshal.GetLastWin32Error());
        return name.ToString();
    }
    public static string Architecture(string path) {
        using (FileStream stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read))
        using (BinaryReader input = new BinaryReader(stream)) {
            if (stream.Length < 64 || input.ReadUInt16() != 0x5a4d)
                throw new InvalidDataException("Executable is not a PE image.");
            stream.Position = 60;
            uint offset = input.ReadUInt32();
            if (offset < 64 || (long)offset + 26 > stream.Length)
                throw new InvalidDataException("Invalid PE header offset.");
            stream.Position = offset;
            if (input.ReadUInt32() != 0x4550) throw new InvalidDataException("Invalid PE signature.");
            ushort machine = input.ReadUInt16();
            stream.Position = (long)offset + 24;
            if (input.ReadUInt16() != 0x20b) throw new InvalidDataException("Expected a PE32+ image.");
            if (machine == 0x8664) return "x64";
            if (machine == 0xaa64) return "ARM64";
            throw new InvalidDataException("Expected an x64 or ARM64 executable.");
        }
    }
}
'@
    }

    $report.process_id = $target.Id
    $imagePath = [IO.Path]::GetFullPath([JpegSnoopOwnerDpiReadback]::ImagePath([uint32]$target.Id))
    $report.executable = $imagePath
    $report.arch = [JpegSnoopOwnerDpiReadback]::Architecture($imagePath)
    $productProperty = $qualification.products.PSObject.Properties[$report.arch]
    if ($null -eq $productProperty) { throw 'Архитектура процесса отсутствует в qualification.json.' }
    $product = $productProperty.Value
    $publicArch = if ($report.arch -ceq 'x64') { 'AMD64' } else { 'ARM64' }
    $pinnedHashes = @{
        AMD64 = '2a0484f0e4f5827f548c7480ccf41f927e49d7c73ad2067cd036e01b4d016765'
        ARM64 = '74dc9188ea84bb85e0fe5f1a5ffa7214198db673a6b222708429cfc50e145a55'
    }
    $expectedName = 'JPEGsnoop-1.8.6.9.1-{0}.exe' -f $publicArch
    if ($product.filename -cne $expectedName) { throw 'Неожиданное имя кандидата в qualification.json.' }
    $expectedPath = [IO.Path]::GetFullPath((Join-Path $candidateDirectory $product.filename))
    if (-not [string]::Equals($imagePath, $expectedPath, [StringComparison]::OrdinalIgnoreCase)) {
        throw ('Запущен EXE из другой папки. Требуется: {0}' -f $expectedPath)
    }

    $version = [Diagnostics.FileVersionInfo]::GetVersionInfo($imagePath)
    $numericFileVersion = '{0}.{1}.{2}.{3}' -f $version.FileMajorPart, $version.FileMinorPart, $version.FileBuildPart, $version.FilePrivatePart
    $numericProductVersion = '{0}.{1}.{2}.{3}' -f $version.ProductMajorPart, $version.ProductMinorPart, $version.ProductBuildPart, $version.ProductPrivatePart
    $report.version = $version.FileVersion
    $report.numeric_version = $numericFileVersion
    if ($numericFileVersion -cne '1.8.6.901' -or $numericProductVersion -cne '1.8.6.901' -or
        $version.FileVersion -cne '1.8.6.9.1' -or $version.ProductVersion -cne '1.8.6.9.1') {
        throw 'Ожидаются числовая версия 1.8.6.901 и текстовая 1.8.6.9.1 для FileVersion и ProductVersion.'
    }
    $report.sha256 = (Get-FileHash -LiteralPath $imagePath -Algorithm SHA256).Hash.ToLowerInvariant()
    $expectedHash = [string]$product.identity.sha256
    if ($expectedHash -cnotmatch '^[0-9a-f]{64}$' -or $report.sha256 -cne $expectedHash -or
        $expectedHash -cne $pinnedHashes[$publicArch] -or
        (Get-Item -LiteralPath $imagePath).Length -ne $product.identity.bytes) {
        throw 'Размер или SHA-256 запущенного EXE не совпадает с qualification.json.'
    }
    $report.identity_match = $true

    [uint32]$windowProcess = 0
    $windowThread = [JpegSnoopOwnerDpiReadback]::GetWindowThreadProcessId($targetWindow, [ref]$windowProcess)
    if ($windowThread -eq 0 -or $windowProcess -ne $target.Id -or
        [JpegSnoopOwnerDpiReadback]::WindowClass($targetWindow) -cne 'JPEGsnoop.Native.MainFrame') {
        throw 'Нужно основное окно выбранного кандидата. Завершите стартовый диалог и повторите проверку.'
    }
    $report.window_handle = '0x{0:X}' -f $targetWindow.ToInt64()
    $context = [JpegSnoopOwnerDpiReadback]::GetWindowDpiAwarenessContext($targetWindow)
    $awareness = [JpegSnoopOwnerDpiReadback]::GetAwarenessFromDpiAwarenessContext($context)
    $report.dpi_awareness = $awareness
    $report.actual_dpi = [JpegSnoopOwnerDpiReadback]::GetDpiForWindow($targetWindow)
    if ($awareness -ne 1) {
        throw ('Окно должно работать в режиме SYSTEM_AWARE (1), указанном в manifest; прочитано: {0}.' -f $awareness)
    }
    $target.Refresh()
    if ($target.HasExited -or $target.MainWindowHandle -ne $targetWindow) {
        throw 'Окно или процесс изменился во время чтения. Повторите проверку с открытым основным окном.'
    }
    if ($report.actual_dpi -ne $expectedDpi) {
        throw ('Фактический DPI окна: {0}; для {1}% требуется {2}. Закройте и заново запустите JPEGsnoop после изменения масштаба. Если DPI остался прежним (например, 96), выйдите из Windows и войдите снова, затем запустите программу. При нескольких мониторах проверяйте системный масштаб основного экрана.' -f $report.actual_dpi, $Scale, $expectedDpi)
    }
    $report.status = 'DPI_READBACK_PASS_VISUAL_REVIEW_PENDING'
} catch {
    $report.error = $_.Exception.Message
}

$json = $report | ConvertTo-Json -Depth 8
[IO.File]::WriteAllText($destination, $json + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
Write-Host ('Результат: {0}' -f $report.status)
Write-Host ('DPI: {0}; требуется: {1}; архитектура: {2}' -f $report.actual_dpi, $expectedDpi, $report.arch)
Write-Host ('Файл: {0}' -f $destination)
if ($report.status -ne 'DPI_READBACK_PASS_VISUAL_REVIEW_PENDING') {
    Write-Host $report.error -ForegroundColor Red
    exit 1
}
Write-Host 'DPI и EXE подтверждены. Визуальное сравнение ещё должен подтвердить владелец.'
exit 0
