# Runs while Neovide is open: edits a file through Neovide's Neovim, types text into the window, saves, and checks the file.
$ErrorActionPreference='Stop'
$pipe='\\.\pipe\neovide-test'
$file="$env:RUNNER_TEMP\hello.lua"
$expr={ param($e) (& nvim --server $pipe --remote-expr $e 2>&1 | Out-String).Trim() }
for($i=0; $i -lt 30; $i++){ if((& $expr '1+1') -eq '2'){ break }; Start-Sleep 1 }
"Neovim: $(& $expr 'execute("version")')".Substring(0,60)
"Attached window: $(& $expr 'json_encode(nvim_list_uis())')"
"g:neovide = $(& $expr 'get(g:,"neovide",0)'), version $(& $expr 'get(g:,"neovide_version","?")')"
# Real keys into the window
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace W -Name U -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr h);'
$p=Get-Process -Id $env:APP_PROCESS_ID
[W.U]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; Start-Sleep 1
[System.Windows.Forms.SendKeys]::SendWait('ggO-- typed in the window{ESC}'); Start-Sleep 1
& nvim --server $pipe --remote-send '<Esc>:set number cursorline<CR>:w<CR>'; Start-Sleep 2
Get-Content $file
if((Get-Content $file)[0] -ne '-- typed in the window'){ throw 'The typed text is not in the file' }
& nvim --server $pipe --remote-send ':vsplit | terminal<CR>'; Start-Sleep 3
'The typed text is in the file'
