# Checks the sign-in to the stand-in server and clicks the tile "Kitchen".
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type 'using System; using System.Runtime.InteropServices; public static class Mouse { [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y); [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, IntPtr e); [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string c, string t); [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr w, out Box b); public struct Box { public int L, T, R, B; } }'
$log = "$env:RUNNER_TEMP\ha.log"
if ((Get-Content $log -Raw) -notmatch 'AUTH True') { throw 'Prism did not sign in to the server' }
# The tile "Kitchen" is at the top left.
$box = [Mouse+Box]::new(); $null = [Mouse]::GetWindowRect([Mouse]::FindWindow([NullString]::Value, 'Prism Desktop'), [ref]$box); "Window at $($box.L), $($box.T)"
$null = [Mouse]::SetCursorPos($box.L + 68, $box.T + 65); Start-Sleep 1
[Mouse]::mouse_event(2, 0, 0, 0, 0); Start-Sleep -Milliseconds 80; [Mouse]::mouse_event(4, 0, 0, 0, 0); Start-Sleep 3
$b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $pic = [Drawing.Bitmap]::new($b.Width, $b.Height); $g = [Drawing.Graphics]::FromImage($pic)
$g.CopyFromScreen(0, 0, 0, 0, $pic.Size); $pic.Save("$env:RESULTS\light-on.png")
Copy-Item $log $env:RESULTS
$call = Select-String -Path $log -Pattern 'POST /api/services/.*light.kitchen'; $call.Line
if (-not $call) { throw 'The click did not switch the light' }
