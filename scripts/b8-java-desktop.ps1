# For tests only. Uses a Java desktop app (Swing, JavaFX, SWT) like a person: drops a file from another program on it, works its dialogs, reads its windows through Windows UI Automation and closes it. Every step stops with "CRASH" and the log of Java if the app is gone.
#
#   . .\pw\scripts\b8-java-desktop.ps1
#   Test-Session 'drop from Explorer' {
#     Start-App C:\app\app.exe -Process app, javaw        # waits for the window
#     Read-Windows 5
#     Drop-File C:\sample\a.apk -From Explorer -Title a    # waits for the title; or from a small program of its own, see b8-java-drag.ps1
#     Send-ToApp '^o'; Use-Dialog C:\sample\b.dex         # waits for a dialog, reads it, types the path and Enter
#     Close-App -Dialogs { Use-Question '%n' }            # leave -Dialogs out if the app asks nothing
#   }
#   Show-Sessions                                         # table; exit code 1 if a session failed. With -Report, a crash is a result and not a failure
. $PSScriptRoot\b6-window.ps1
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System; using System.Collections.Generic; using System.Runtime.InteropServices; using System.Text;
public static class Wins {
  delegate bool Each(IntPtr w, IntPtr p);
  [DllImport("user32.dll")] static extern bool EnumWindows(Each e, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr w);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint id);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassNameW(IntPtr w, StringBuilder s, int n);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowTextW(IntPtr w, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool PostMessageW(IntPtr w, uint m, IntPtr a, IntPtr b);
  [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr w, int x, int y, int cx, int cy, bool r);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr w, IntPtr after, int x, int y, int cx, int cy, uint f);
  public static string Class(IntPtr w) { var s = new StringBuilder(256); GetClassNameW(w, s, 256); return s.ToString(); }
  public static string Title(IntPtr w) { var s = new StringBuilder(512); GetWindowTextW(w, s, 512); return s.ToString(); }
  public static IntPtr[] Of(int id) { var l = new List<IntPtr>(); EnumWindows((w, p) => { uint i; GetWindowThreadProcessId(w, out i); if (i == id && IsWindowVisible(w)) l.Add(w); return true; }, IntPtr.Zero); return l.ToArray(); }
}
"@
$CrashDir = 'C:\crash'; $null = New-Item -ItemType Directory $CrashDir -Force
if (-not $env:RESULTS) { $env:RESULTS = 'C:\results' }; $null = New-Item -ItemType Directory $env:RESULTS -Force
$env:JAVA_TOOL_OPTIONS = "-XX:ErrorFile=$CrashDir\hs_err_%p.log"
# Questions of Windows that would lie on top: about the firewall, and the settings at the first login
Set-NetFirewallProfile -All -NotifyOnListen False -ErrorAction Continue
function Close-Setup { Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, consent -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore }
Close-Setup; Start-Sleep 3
# The Arm64 machine opens a window about WSL again and again
$null = Start-Job { while ($true) { Get-Process WindowsTerminal -ErrorAction Ignore | Where-Object MainWindowTitle -Match 'wsl' | Stop-Process -Force -ErrorAction Ignore; Get-Process wsl -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore; Start-Sleep -Milliseconds 400 } }
$Sessions = [Collections.Generic.List[object]]::new(); $App = $null; $Picture = 0

function Start-App([string]$Path, [string[]]$Process, [string]$Arguments, [int]$Seconds = 90) {
  Close-Setup; $null = [Desk]::SetCursorPos(5, 740)
  $o = @{ FilePath = $Path; WorkingDirectory = $CrashDir }; if ($Arguments) { $o.ArgumentList = $Arguments }
  Start-Process @o
  foreach ($i in 1..$Seconds) {
    Start-Sleep 1
    $p = Get-Process $Process -ErrorAction Ignore | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle } | Select-Object -First 1
    if ($p) { break }
  }
  if (-not $p) { Save-Picture 'no-window'; throw 'The app has no window' }
  $null = $p.Handle; $script:App = $p; $script:Main = $p.MainWindowHandle
  Start-Sleep 8; Test-App
  Write-Host "Started: $($p.ProcessName) ($($p.Id)), window '$([Wins]::Title($Main))'"
}
function Save-Picture([string]$name) { $script:Picture++; Save-Screen ("$env:RESULTS\{0:00}-{1}.png" -f $Picture, $name) }
# Stops if Java wrote a crash log or the app is gone
function Test-App {
  $log = Get-ChildItem $CrashDir -Filter hs_err_*.log | Select-Object -First 1
  if ($log) {
    Start-Sleep 5; $text = Get-Content $log.FullName
    $text | Select-Object -First 75 | ForEach-Object { Write-Host "  $_" }
    Copy-Item $log.FullName $env:RESULTS
    throw "CRASH $(($text | Select-String 'Internal Error|EXCEPTION_|SIG' | Select-Object -First 1).Line.Trim('# ')) $(($text | Select-String '^# C ' | Select-Object -First 1).Line)"
  }
  if ($App.HasExited) { throw "The app ended, exit code $($App.ExitCode), without a log of Java" }
}
function Get-Dialogs { @([Wins]::Of($App.Id) | Where-Object { $_ -ne $Main -and [Wins]::Class($_) -match '^(SunAwtDialog|#32770|SWT_Window0|GlassWndClass.*)$' -and [Wins]::Title($_) }) }
function Read-Window([IntPtr]$Window) {
  $root = [Windows.Automation.AutomationElement]::FromHandle($Window)
  $all = $root.FindAll([Windows.Automation.TreeScope]::Subtree, [Windows.Automation.Condition]::TrueCondition)
  "$($all.Count) elements: " + (($all | ForEach-Object { $_.Current.Name } | Where-Object { $_ } | Select-Object -First 8) -join ' | ')
}
function Read-Windows([int]$Rounds = 5) {
  foreach ($r in 1..$Rounds) {
    foreach ($w in @($Main) + (Get-Dialogs)) { try { Write-Host "Read ${r}: $(Read-Window $w)" } catch { Write-Host "Read ${r}: $($_.Exception.Message)" } }
    Start-Sleep 2; Test-App
  }
}
function Wait-Title([string]$Pattern, [int]$Seconds = 60) {
  foreach ($i in 1..$Seconds) { Start-Sleep 1; Test-App; if ([Wins]::Title($Main) -match $Pattern) { Write-Host "Title: $([Wins]::Title($Main))"; return } }
  Save-Picture 'title'; throw "The title is '$([Wins]::Title($Main))', not '$Pattern'"
}
function Send-ToApp([string]$Keys) { Set-Front $App.Id; Send-Keys $Keys; Start-Sleep 1; Test-App }
function Wait-Dialog([string]$Title = '.', [int]$Seconds = 30) {
  foreach ($i in 1..$Seconds) { Start-Sleep 1; Test-App; $d = Get-Dialogs | Where-Object { [Wins]::Title($_) -match $Title } | Select-Object -First 1; if ($d) { Start-Sleep 2; Write-Host "Dialog: $([Wins]::Title($d)) ($([Wins]::Class($d)))"; return $d } }
  Save-Picture 'no-dialog'; throw "No dialog '$Title'"
}
# A real click on the title bar, so that the keys reach this dialog
function Set-DialogFront([IntPtr]$Dialog) {
  $r = New-Object Desk+Rect; $null = [Desk]::GetWindowRect($Dialog, [ref]$r)
  foreach ($try in 1..5) {
    $null = [Desk]::SetCursorPos($r.Left + 120, $r.Top + 14); [Desk]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); [Desk]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Start-Sleep 1
    if ([Desk]::GetForegroundWindow() -eq $Dialog) { return }
  }
  Save-Picture 'behind'; throw 'The dialog did not come to the front'
}
# For a question: waits for it and presses the keys of the answer
function Use-Question([string]$Keys, [string]$Title = '.') { $d = Wait-Dialog $Title; Set-DialogFront $d; Save-Picture 'question'; Send-Keys $Keys; Wait-Gone $d }
function Wait-Gone([IntPtr]$Dialog) {
  foreach ($i in 1..20) { Start-Sleep 1; if ($Closing -and $App.HasExited) { return }; Test-App; if ((Get-Dialogs) -notcontains $Dialog) { return } }
  Save-Picture 'still-open'; throw 'The dialog is still open'
}
# For the open and save dialogs of Windows and of Java: both have Alt+N for the file name
function Use-Dialog([string]$File, [string]$Title = '.') {
  $d = Wait-Dialog $Title
  foreach ($r in 1..2) { try { Write-Host "  Read: $(Read-Window $d)" } catch { Write-Host "  Read: $($_.Exception.Message)" }; Test-App }
  Set-DialogFront $d; Save-Picture 'dialog'
  Send-Keys '%n'; Start-Sleep 1; Send-Keys '^a'; Send-Keys $File; Start-Sleep 1; Save-Picture 'dialog-path'; Send-Keys '{ENTER}'
  Wait-Gone $d; Write-Host "  Chosen: $File"
}
function Push-Mouse([int]$X1, [int]$Y1, [int]$X2, [int]$Y2) {
  $null = [Desk]::SetCursorPos($X1, $Y1); Start-Sleep 1; [Desk]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Start-Sleep -Milliseconds 600
  foreach ($s in 1..40) { $null = [Desk]::SetCursorPos($X1 + ($X2 - $X1) * $s / 40, $Y1 + ($Y2 - $Y1) * $s / 40); [Desk]::mouse_event(1, 0, 0, 0, [IntPtr]::Zero); Start-Sleep -Milliseconds 40 }
  Start-Sleep 1; Save-Picture 'dragging'; [Desk]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Start-Sleep 2
}
function Drop-File([string]$File, [ValidateSet('Stay', 'Exit', 'DieAtDrop', 'DieInRead', 'Explorer')][string]$From = 'Stay', [string]$Title, [int]$X = 800, [int]$Y = 450) {
  # With -Title: waits for the title that shows that the file is open, and tries up to three times
  foreach ($try in 1..3) {
    Start-Drop $File $From $X $Y; if (-not $Title) { return }
    foreach ($i in 1..30) { Start-Sleep 1; Test-App; if ([Wins]::Title($Main) -match $Title) { Write-Host "Title after drop ${try}: $([Wins]::Title($Main))"; return } }
    Write-Host "Drop $try did not arrive"
  }
  throw 'The file did not arrive'
}
function Start-Drop([string]$File, [string]$From, [int]$X, [int]$Y) {
  Set-Front $App.Id; $null = [Desk]::ShowWindow($Main, 3); Start-Sleep 2
  if ($From -eq 'Explorer') {
    $dir = "C:\drag-$(Get-Random)"; $null = New-Item -ItemType Directory $dir; Copy-Item $File $dir; $name = Split-Path $File -LeafBase
    Start-Process explorer.exe $dir; $shell = New-Object -ComObject Shell.Application
    foreach ($i in 1..20) { Start-Sleep 1; $w = @($shell.Windows()) | Where-Object { $_.LocationURL -like "*$(Split-Path $dir -Leaf)*" } | Select-Object -First 1; if ($w) { break } }
    if (-not $w) { Save-Picture 'no-explorer'; throw 'No Explorer window' }
    $h = [IntPtr]$w.HWND; $null = [Wins]::SetWindowPos($h, [IntPtr]-1, 0, 0, 620, 420, 0x40); Start-Sleep 4
    $type = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ControlTypeProperty, [Windows.Automation.ControlType]::ListItem)
    $item = [Windows.Automation.AutomationElement]::FromHandle($h).FindAll([Windows.Automation.TreeScope]::Descendants, $type) | Where-Object { $_.Current.Name -like "$name*" } | Select-Object -First 1
    if (-not $item) { Save-Picture 'no-item'; throw 'No file in Explorer' }
    $r = $item.Current.BoundingRectangle
    Push-Mouse ($r.Left + 30) ($r.Top + $r.Height / 2) $X $Y
    try { $w.Quit() } catch { Write-Host "Explorer: $($_.Exception.Message)" }
  } else {
    $out = "$env:TEMP\drag-$(Get-Random).txt"
    $s = Start-Process powershell.exe "-NoProfile -STA -File `"$PSScriptRoot\b8-java-drag.ps1`" -File `"$File`" -After $From -Result `"$out`"" -PassThru -NoNewWindow; $null = $s.Handle
    foreach ($i in 1..30) { Start-Sleep 1; if ([Wins]::Of($s.Id) | Where-Object { [Wins]::Title($_) -eq 'Drag source' }) { break } }; Start-Sleep 2
    Push-Mouse 130 90 $X $Y
    foreach ($i in 1..10) { if (Test-Path $out) { break }; Start-Sleep 1 }; Start-Sleep 1
    Write-Host "Drop from a program: $(Get-Content $out -ErrorAction Ignore), it has ended: $($s.HasExited)"
    if (-not (Test-Path $out)) { Write-Host 'The mouse did not start a drag' }
    if (-not $s.HasExited) { Stop-Process -Id $s.Id -Force }
  }
  Write-Host "Dropped $File ($From)"; Save-Picture 'dropped'; Test-App
}
# Closes the window like a person. Java must not write a crash log while it ends.
function Close-App([int]$Seconds = 30, [scriptblock]$Dialogs) {
  $script:Closing = $true; $null = [Wins]::PostMessageW($Main, 0x10, [IntPtr]::Zero, [IntPtr]::Zero)
  if ($Dialogs) { & $Dialogs }
  foreach ($i in 1..$Seconds) { Start-Sleep 1; if ($App.HasExited) { break } }
  Start-Sleep 2; $log = Get-ChildItem $CrashDir -Filter hs_err_*.log
  if ($log) { Test-App }
  if (-not $App.HasExited) { Save-Picture 'not-closed'; throw 'The app did not close' }
  Write-Host "Closed, exit code $($App.ExitCode)"; if ($App.ExitCode) { throw "Exit code $($App.ExitCode) at the end" }
}
function Test-Session([string]$Name, [scriptblock]$Steps) {
  Write-Host "##[group]$Name"; $result = 'ok'; $script:Closing = $false; Get-ChildItem $CrashDir -Filter hs_err_*.log | Remove-Item -Force
  try { $ErrorActionPreference = 'Stop'; & $Steps } catch { $result = $_.Exception.Message; Write-Host "$_ $($_.ScriptStackTrace)"; try { Save-Picture 'failed' } catch {} }
  if ($script:App -and -not $App.HasExited) { Stop-Process -Id $App.Id -Force -ErrorAction Ignore }
  $script:App = $null; Start-Sleep 3
  Write-Host '##[endgroup]'; Write-Host "SESSION $Name => $result"; $Sessions.Add([pscustomobject]@{ Session = $Name; Result = $result })
}
function Show-Sessions([switch]$Report) { $Sessions | Format-Table -AutoSize -Wrap | Out-String -Width 220 | Write-Host; if ($Sessions | Where-Object { $_.Result -ne 'ok' -and -not ($Report -and $_.Result -like 'CRASH*') }) { exit 1 }; exit 0 }
