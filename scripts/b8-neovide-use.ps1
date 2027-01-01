# Runs while Neovide is open: reads its state through Neovim, types text into the window, saves, and checks the file.
$ErrorActionPreference='Stop'
$pipe='\\.\pipe\neovide-test'
$file="$env:RUNNER_TEMP\hello.lua"
function Ask($e){ (& nvim --headless --server $pipe --remote-expr $e 2>&1 | Out-String).Trim() }
for($i=0; $i -lt 30; $i++){ if((Ask '1+1') -eq '2'){ break }; Start-Sleep 1 }
"Neovim: $((Ask 'execute("version")').Split("`n")[0])"
"g:neovide = $(Ask 'get(g:,"neovide",0)'), version $(Ask 'get(g:,"neovide_version","?")')"
"Attached window: $(Ask 'json_encode(nvim_list_uis())')"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h); [DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow(); [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint p);'
# GitHub's Arm64 machine sometimes opens a window about WSL in front of the app
Get-CimInstance Win32_Process -Filter "Name='wsl.exe'" | ForEach-Object { $parent=Get-Process -Id $_.ParentProcessId -ErrorAction SilentlyContinue; "Closing $($_.CommandLine), started by $($parent.Name)" }
Get-Process wsl,WindowsTerminal -ErrorAction SilentlyContinue | Stop-Process -Force
$shell=New-Object -ComObject WScript.Shell
for($i=0; $i -lt 10; $i++){
  $p=Get-Process -Id $env:APP_PROCESS_ID
  [void]$shell.AppActivate($p.Id); [void][W.U]::SetForegroundWindow($p.MainWindowHandle); Start-Sleep 1
  $front=[uint32]0; [void][W.U]::GetWindowThreadProcessId([W.U]::GetForegroundWindow(),[ref]$front)
  if($front -eq $p.Id){ break }
}
"In front: $((Get-Process -Id $front).Name)"
[System.Windows.Forms.SendKeys]::SendWait('ggO-- typed in the window{ESC}'); Start-Sleep 2
[void](Ask 'execute("set number cursorline | write")'); Start-Sleep 1
Get-Content $file
if((Get-Content $file)[0] -ne '-- typed in the window'){ throw 'The typed text is not in the file' }
'The typed text is in the file'
[void](Ask 'execute("vsplit | terminal")'); Start-Sleep 4
"Windows in Neovim: $(Ask 'winnr("$")')"
# A picture of the window after typing
Add-Type -AssemblyName System.Drawing
$b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); $bmp.Save("$env:RESULTS\after-typing.png")