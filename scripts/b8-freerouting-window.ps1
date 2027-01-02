# For tests only. Starts Freerouting several times and uses its window: reads it through Windows UI Automation, uses the open and save dialogs, and drops a board on it from other programs. Says for each if the app is still running and has a JVM crash report.
param([string]$Path, [string]$Results, [string[]]$Cases = @('read', 'dialogs', 'drop', 'explorer', 'exit', 'kill'))
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, System.Windows.Forms, System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class W {
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint f, int x, int y, uint d, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int w, int hh, uint f);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr h, System.Text.StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
  public struct R { public int L, T, Rt, B; }
}
"@
$UIA = [Windows.Automation.AutomationElement]; $any = [Windows.Automation.Condition]::TrueCondition
$boards = 'C:\board\Issue957-smoke-ldo-led.dsn', 'C:\board\Issue508-DAC2020_bm01.dsn'
New-Item -ItemType Directory C:\crash, C:\drop, $Results -Force | Out-Null
Copy-Item $boards[0] C:\drop
function Shot($name) { $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $pic = [Drawing.Bitmap]::new($b.Width, $b.Height); [Drawing.Graphics]::FromImage($pic).CopyFromScreen(0, 0, 0, 0, $pic.Size); $pic.Save("$Results\$name.png") }
function Wait-For($what, [scriptblock]$test, $seconds = 30) { foreach ($i in 1..($seconds * 2)) { if ($app.HasExited) { throw "the app ended while waiting for $what" }; $v = & $test; if ($v) { return $v }; Start-Sleep -Milliseconds 500 }; throw "no $what" }
function Title { $t = [Text.StringBuilder]::new(300); [void][W]::GetWindowText($main, $t, 300); "$t" }
function Windows-Of-App { $UIA::RootElement.FindAll('Children', [Windows.Automation.PropertyCondition]::new($UIA::ProcessIdProperty, $app.Id)) }
function Read-Windows($what) { foreach ($w in Windows-Of-App) { $all = $w.FindAll('Subtree', $any); foreach ($e in $all) { [void]$e.Current.Name; [void]$e.GetSupportedPatterns() }; Write-Host "  read $what, '$($w.Current.Name)': $($all.Count) elements" } }
# A setup page and the Start menu cover the screen of a new machine, and WSL opens a window.
function Clear-Screen { Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, wsl -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore; Start-Sleep 2 }
function Front { $r = [W+R]::new(); [void][W]::GetWindowRect($main, [ref]$r); [void][W]::SetCursorPos($r.L + 330, $r.T + 14); [W]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 100; [W]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 700 }
function Dialog($title) { Wait-For "dialog '$title'" { Windows-Of-App | ForEach-Object { $_; $_.FindAll('Children', $any) } | Where-Object { $_.Current.Name -eq $title } | Select-Object -First 1 } 15 }
# Clicks the title of the dialog first, in case another window took the keyboard.
function Type-In($title, $keys) {
  Get-Process wsl -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore; Start-Sleep 1
  $r = (Dialog $title).Current.BoundingRectangle; [void][W]::SetCursorPos($r.X + $r.Width / 2, $r.Y + 14)
  [W]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 100; [W]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 500
  [Windows.Forms.SendKeys]::SendWait($keys)
}
function Drag($x1, $y1, $x2, $y2) {
  [void][W]::SetCursorPos($x1, $y1); Start-Sleep -Milliseconds 400; [W]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 400
  foreach ($i in 1..30) { [void][W]::SetCursorPos($x1 + ($x2 - $x1) * $i / 30, $y1 + ($y2 - $y1) * $i / 30); [W]::mouse_event(1, 1, 0, 0, [UIntPtr]::Zero); Start-Sleep -Milliseconds 40 }
  Start-Sleep -Milliseconds 700
}
function Release { [W]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero); Start-Sleep 2 }
function Target { $r = [W+R]::new(); [void][W]::GetWindowRect($main, [ref]$r); [int](($r.L + $r.Rt) / 2), [int](($r.T + $r.B) / 2) }
function Drop-From-Program($file, $after) {
  $old = Title; $out = "$Results\source.txt"; Remove-Item $out -ErrorAction Ignore
  $src = Start-Process pwsh -ArgumentList '-NoProfile', '-STA', '-File', "$PSScriptRoot\b8-drag-source.ps1", '-File', $file, '-After', $after, '-Result', $out -NoNewWindow -PassThru
  Start-Sleep 5; Clear-Screen; $x, $y = Target; if ($after -eq 'stay') { Shot 'source' }
  Drag 120 100 $x $y; Release
  Write-Host "  dropped $(Split-Path $file -Leaf), source ($after) says: $(Get-Content $out -ErrorAction Ignore), source ended: $($src.HasExited)"
  if ($after -ne 'kill') { [void](Wait-For "new title after the drop (was '$old')" { (Title) -ne $old }); Write-Host "  title: $(Title)" } else { Start-Sleep 5; Write-Host "  title: $(Title)" }
  if (-not $src.HasExited) { Stop-Process -Id $src.Id -Force }
}
Get-Process WindowsTerminal -ErrorAction Ignore | Where-Object MainWindowHandle -ne 0 | ForEach-Object { [void][W]::ShowWindow($_.MainWindowHandle, 6) }
$summary = @()
foreach ($case in $Cases) {
  Write-Host "## $case"; $problem = ''; $start = Get-Date
  Start-Process $Path '-de C:\board\Issue508-DAC2020_bm01.dsn --feature_flags.offline_mode=true' -WorkingDirectory C:\crash
  $app = $null; foreach ($i in 1..60) { Start-Sleep 1; 
    $main = [IntPtr]::Zero; foreach ($w in $UIA::RootElement.FindAll('Children', $any)) { if ($w.Current.Name -match ' - Freerouting v') { $main = [IntPtr]$w.Current.NativeWindowHandle; $app = Get-Process -Id $w.Current.ProcessId } }
    if ($main -ne [IntPtr]::Zero -and (Title) -match 'DAC2020') { break } }
  if (-not $app -or $main -eq [IntPtr]::Zero) { Shot "no-window-$case"; Get-Process freerouting -ErrorAction Ignore | Stop-Process -Force; $summary += "${case}: no window"; continue }
  [void]$app.Handle; Start-Sleep 5; Write-Host "  title: $(Title)"
  if ($case -ne 'read') { foreach ($w in Windows-Of-App) { if ($w.Current.Name -eq 'General Settings') { [void][W]::PostMessage([IntPtr]$w.Current.NativeWindowHandle, 16, [IntPtr]::Zero, [IntPtr]::Zero) } } }
  Clear-Screen
  [void][W]::ShowWindow($main, 9); [void][W]::SetWindowPos($main, [IntPtr]::new(-1), 420, 0, 600, 700, 0); Start-Sleep 1; Front
  try {
    if ($case -eq 'read') { foreach ($i in 1..8) { Read-Windows "round $i"; Start-Sleep 2; if ($app.HasExited) { throw 'the app ended' } } }
    if ($case -eq 'dialogs') {
      Front; [Windows.Forms.SendKeys]::SendWait('^o'); [void](Dialog 'Open'); Read-Windows 'the open dialog'; Shot 'open'
      foreach ($dir in 'C:\Windows\Web', "$env:USERPROFILE\Desktop", 'C:\board') { Type-In 'Open' "^a$dir{ENTER}"; Start-Sleep 3; Write-Host "  went to $dir" }
      $old = Title; Shot 'open-board'; Type-In 'Open' "^a$($boards[0]){ENTER}"
      [void](Wait-For 'new title after opening' { (Title) -ne $old }); Write-Host "  opened, title: $(Title)"; Start-Sleep 3
      Front; [Windows.Forms.SendKeys]::SendWait('^s'); [void](Dialog 'Save'); Read-Windows 'the save dialog'; Shot 'save'
      Type-In 'Save' '^aC:\board\saved.dsn{ENTER}'
      [void](Wait-For 'saved file' { (Test-Path C:\board\saved.dsn) -and (Get-Item C:\board\saved.dsn).Length -gt 500 }); Write-Host "  saved: $((Get-Item C:\board\saved.dsn).Length) bytes"; Remove-Item C:\board\saved.dsn
    }
    if ($case -eq 'drop') { foreach ($b in $boards[0], $boards[1], $boards[0]) { Drop-From-Program $b stay }; Shot 'drop' }
    if ($case -eq 'exit') { foreach ($b in $boards[0], $boards[1], $boards[0]) { Drop-From-Program $b exit; Start-Sleep 5 }; Read-Windows 'after the drops' }
    if ($case -eq 'kill') { foreach ($i in 1..3) { Drop-From-Program $boards[0] kill; if ($app.HasExited) { throw 'the app ended' } } }
    if ($case -eq 'explorer') {
      Start-Process explorer.exe C:\drop; Start-Sleep 8
      $win = $UIA::RootElement.FindAll('Children', $any) | Where-Object { $_.Current.ClassName -eq 'CabinetWClass' } | Select-Object -First 1
      if (-not $win) { Shot 'explorer'; throw 'no Explorer window' }
      [void][W]::SetWindowPos([IntPtr]$win.Current.NativeWindowHandle, [IntPtr]::new(-1), 0, 0, 415, 600, 0); Clear-Screen; Start-Sleep 2
      $item = $win.FindAll('Descendants', [Windows.Automation.PropertyCondition]::new($UIA::ControlTypeProperty, [Windows.Automation.ControlType]::ListItem)) | Where-Object { $_.Current.Name -like 'Issue957*' } | Select-Object -First 1
      Shot 'explorer'; if (-not $item) { throw 'no file in the Explorer window' }
      $r = $item.Current.BoundingRectangle; $old = Title; $x, $y = Target
      Drag ([int]($r.X + 40)) ([int]($r.Y + [Math]::Min(12, $r.Height / 2))) $x $y; Shot 'explorer-drag'; Release
      [void](Wait-For "new title after the drop (was '$old')" { (Title) -ne $old }); Write-Host "  dropped from Explorer, title: $(Title)"
    }
  } catch { $problem = $_.Exception.Message; Write-Host "  PROBLEM $problem"; Shot "problem-$case" }
  Start-Sleep 2
  if ($app.HasExited) { $end = "ended by itself, exit code $($app.ExitCode)" } else {
    [void][W]::PostMessage($main, 16, [IntPtr]::Zero, [IntPtr]::Zero); if ($app.WaitForExit(20000)) { $end = "closed, exit code $($app.ExitCode)" } else { Shot "close-$case"; $end = 'did not close'; Stop-Process -Id $app.Id -Force }
  }
  Get-Process freerouting -ErrorAction Ignore | Stop-Process -Force
  Get-CimInstance Win32_Process -Filter "Name='pwsh.exe'" | Where-Object CommandLine -match 'b8-drag-source' | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
  $log = Get-ChildItem C:\crash, (Split-Path $Path), $env:TEMP -Filter hs_err*.log -ErrorAction Ignore | Where-Object LastWriteTime -gt $start | Select-Object -First 1
  if ($log) { Copy-Item $log.FullName "$Results\$case-$($log.Name)"; Get-Content $log.FullName | Select-Object -First 60 }
  $summary += "${case}: $(if ($log) { 'JVM CRASH, ' })$end$(if ($problem) { ", problem: $problem" })"
}
Write-Host '== Summary'; $summary | ForEach-Object { Write-Host "RESULT $_" }
if ($summary -match 'CRASH|problem|no window|did not close|ended by itself|exit code (?!0$)') { exit 1 }
