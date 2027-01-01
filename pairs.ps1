$ErrorActionPreference = 'Stop'
if ($env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Disposable runner required' }
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Text;
public static class WindowReadback {
  private delegate bool Callback(IntPtr h, IntPtr l);
  [DllImport("user32.dll")] private static extern bool EnumChildWindows(IntPtr w, Callback cb, IntPtr param);
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] private static extern int GetClassName(IntPtr h, StringBuilder s,int n);
  [DllImport("user32.dll")] private static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] private static extern IntPtr SendMessage(IntPtr h,int m,IntPtr w,IntPtr l);
  public static string Tree(IntPtr w) {
    var found = new List<string>();
    EnumChildWindows(w, (h,l) => {
      var s = new StringBuilder(100);
      GetClassName(h,s,100);
      if (s.ToString() == "SysTreeView32" && IsWindowVisible(h)) {
        var root=SendMessage(h,0x110a,IntPtr.Zero,IntPtr.Zero);
        var n=SendMessage(h,0x110a,(IntPtr)5,IntPtr.Zero);
        int count=(int)SendMessage(h,0x1105,IntPtr.Zero,IntPtr.Zero);
        var caret=SendMessage(h,0x110a,(IntPtr)9,IntPtr.Zero);
        int height=(int)SendMessage(h,0x111c,IntPtr.Zero,IntPtr.Zero);
        int capacity=(int)SendMessage(h,0x1110,IntPtr.Zero,IntPtr.Zero);
        int top=0,index=-1,selected=-1,prefix=0;
        var first=n;
        while(n!=IntPtr.Zero && prefix<100) {
          var before=SendMessage(h,0x110a,(IntPtr)7,n);
          if (before==IntPtr.Zero) break;
          n=before;
          prefix++;
        }
        while(n!=IntPtr.Zero && top<100) {
          if (n==caret) index=top;
          if ((int)SendMessage(h,0x1127,n,(IntPtr)2)==2) selected=top;
          n=SendMessage(h,0x110a,(IntPtr)6,n);
          top++;
        }
        found.Add("count="+count+" height="+height+" rows="+capacity+" prefix="+prefix+" visible="+top+" index="+index+" selected="+selected+" caret="+caret.ToInt64());
      }
      return true;
    }, IntPtr.Zero);
    return String.Join(",",found);
  }
  [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string cls,string title);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr window, out uint process);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr window, uint msg, IntPtr w, IntPtr l);
}
'@
$dialog = @'
Add-Type -AssemblyName System.Windows.Forms
foreach ($attempt in 1..2) {
$dialog = if ($env:DIALOG_KIND -eq 'Save') { [Windows.Forms.SaveFileDialog]::new() } else { [Windows.Forms.OpenFileDialog]::new() }
$dialog.Title = "Observe Shell"
$dialog.InitialDirectory = $env:TEST_DIR
$dialog.Filter = 'JPEG Image (*.jpg;*.jpeg)|*.jpg;*.jpeg'
[void]$dialog.ShowDialog()
$dialog.Dispose()
Start-Sleep -Milliseconds 400
}
'@
$encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($dialog))
function Inspect-Dialog($phase) {
  $p = Start-Process pwsh -WindowStyle Hidden -ArgumentList @('-NoProfile','-STA','-EncodedCommand',$encoded) -PassThru
  foreach ($attempt in 1..2) {
  $index="$phase-$attempt"
  $h=[IntPtr]::Zero
  try {
    $watch = [Diagnostics.Stopwatch]::StartNew()
    do {
      Start-Sleep -Milliseconds 10
      $p.Refresh()
      $h=[WindowReadback]::FindWindow('#32770',"Observe Shell")
    } while (!$p.HasExited -and $h -eq [IntPtr]::Zero -and $watch.Elapsed.TotalSeconds -lt 15)
    [uint32]$owner = 0
    if ($p.HasExited -or !$h -or ![WindowReadback]::GetWindowThreadProcessId($h,[ref]$owner) -or $owner -ne $p.Id) { throw 'No dialog' }
    Write-Host "$index $($p.MainWindowTitle)"
    $start=[Diagnostics.Stopwatch]::StartNew()
    $last=$null
    while ($start.ElapsedMilliseconds -lt 1350) {
      $sample=[WindowReadback]::Tree($h)
      if ($last -cne $sample) { Write-Host "TREE $index $($start.ElapsedMilliseconds) ms $sample" }
      $last=$sample
      Start-Sleep -Milliseconds 40
    }
    Write-Host "BEFORE $index $last"
    $bounds=[Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp=[Drawing.Bitmap]::new($bounds.Width,$bounds.Height)
    $g=[Drawing.Graphics]::FromImage($bmp)
    try {
      $g.CopyFromScreen(0,0,0,0,$bounds.Size)
      $bmp.Save("$PWD\captures\pre-$index.png",[Drawing.Imaging.ImageFormat]::Png)
    } finally { $g.Dispose();$bmp.Dispose() }
    [Windows.Forms.SendKeys]::SendWait('{F5}')
    Start-Sleep -Milliseconds 1300
    $post=[WindowReadback]::Tree($h)
    if ($post -ne $last) { throw 'Tree drift across F5' }
    Write-Host "FINAL $index $post"
    $bounds=[Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp=[Drawing.Bitmap]::new($bounds.Width,$bounds.Height)
    $g=[Drawing.Graphics]::FromImage($bmp)
    try {
      $g.CopyFromScreen(0,0,0,0,$bounds.Size)
      $bmp.Save("$PWD\captures\$index.png",[Drawing.Imaging.ImageFormat]::Png)
    } finally { $g.Dispose();$bmp.Dispose() }
    $finals.Add(($last -replace ' caret=.*$',''))
  } finally {
    if (!$p.HasExited -and $h -and $owner -eq $p.Id) {
      [void][WindowReadback]::PostMessage($h,16,0,0)
      Start-Sleep -Milliseconds 210
    }
  }
  }
    Start-Sleep -Milliseconds 400
  if (!$p.WaitForExit(10000) -or $p.ExitCode -ne 0) { throw 'Dialog failed to close' }
}
$finals = [Collections.Generic.List[string]]::new()
foreach ($kind in @('Open','Save')) {
  $env:DIALOG_KIND=$kind
  foreach ($i in 1..6) {
    Inspect-Dialog "expand-0-$kind-$i"
  }
}
if ($finals.Count -ne 24) { throw 'Missing dialogs' }
foreach ($i in 0..11) {
  $first = $finals[2*$i]
  $second = $finals[2*$i+1]
  if ($first -ne $second -or $first -notmatch 'index=(\d+) selected=\1$') { throw "$i changed, $first / $second" }
}
