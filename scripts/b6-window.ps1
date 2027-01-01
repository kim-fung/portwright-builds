# For tests only. Gives a window the keyboard with a real mouse click on its title bar (AppActivate isn't enough on GitHub's Arm64 machines) and takes pictures.
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type @'
using System; using System.Runtime.InteropServices;
public static class Desk {
  [StructLayout(LayoutKind.Sequential)] public struct Rect { public int Left, Top, Right, Bottom; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr window, out Rect rect);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(int flags, int x, int y, int data, IntPtr extra);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
}
'@
# The Arm64 machine shows a window about WSL updates from time to time
function Close-Wsl { Get-Process WindowsTerminal -ErrorAction Ignore | Where-Object MainWindowTitle -Match 'wsl' | Stop-Process -Force -ErrorAction Ignore; Get-Process wsl -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore }
function Save-Screen($file) {
  Close-Wsl; Start-Sleep 1
  $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $p = [Drawing.Bitmap]::new($b.Width, $b.Height)
  $g = [Drawing.Graphics]::FromImage($p); $g.CopyFromScreen(0, 0, 0, 0, $p.Size); $p.Save($file)
}
function Set-Front([int[]]$Ids) {
  $window = (Get-Process -Id $Ids -ErrorAction Ignore | Where-Object MainWindowHandle -ne 0 | Select-Object -First 1).MainWindowHandle
  if (-not $window) { throw "No window for $Ids" }
  foreach ($try in 1..5) {
    # Not Windows Terminal: GitHub's own runner can be in there
    Close-Wsl; Get-Process StartMenuExperienceHost -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore
    Start-Sleep 2
    $r = New-Object Desk+Rect; $null = [Desk]::GetWindowRect($window, [ref]$r)
    $null = [Desk]::SetCursorPos($r.Left + 250, $r.Top + 15)
    [Desk]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); [Desk]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero)
    Start-Sleep 1
    if ([Desk]::GetForegroundWindow() -eq $window) { Write-Host "In front after click $try"; return }
  }
  throw 'The window did not come to the front'
}
function Hide-Window([int]$Id) { $w = (Get-Process -Id $Id).MainWindowHandle; if ($w -eq 0) { throw 'No window' }; $null = [Desk]::ShowWindow($w, 6); Write-Host 'Window minimized' }
function Send-Keys($keys) { [Windows.Forms.SendKeys]::SendWait($keys) }
