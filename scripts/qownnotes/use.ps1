# Uses the extracted QOwnNotes like a person: writes, saves, searches, exports, restarts and looks for updates.
param([string]$Dir, [string]$Expect, [string]$Out = 'C:\qon-out')
$ErrorActionPreference = 'Stop'
$python = (Get-Command python).Source
$git = (Get-Command git).Source
$data = "$PSScriptRoot\data.py"
# No Qt, Visual Studio or other tools from this machine.
$env:PATH = 'C:\Windows\System32;C:\Windows;C:\Windows\System32\Wbem;C:\Windows\System32\WindowsPowerShell\v1.0'
Get-ChildItem env: | Where-Object Name -Match '^(QT|QML|Qt\d|VC|VS)' | ForEach-Object { Remove-Item "env:$($_.Name)" }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing, UIAutomationClient, UIAutomationTypes
New-Item $Out -ItemType Directory -Force | Out-Null
. "$PSScriptRoot\..\b6-window.ps1"
Add-Type -Namespace Win -Name Front -MemberDefinition '[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr window, out uint id); [DllImport("user32.dll")] public static extern bool IsWindowEnabled(System.IntPtr window); [DllImport("user32.dll")] public static extern System.IntPtr GetLastActivePopup(System.IntPtr window);'
$exe = "$Dir\QOwnNotes.exe"
$notes = "$Dir\Data\Notes"
$script:failed = @()
$AE = [System.Windows.Automation.AutomationElement]
$Scope = [System.Windows.Automation.TreeScope]

function Check($name, $ok) { "$(if ($ok) { 'PASS' } else { 'FAIL' }): $name"; if (!$ok) { $script:failed += $name } }
function Save-Screen($name) {
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
  $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
  $bmp.Save("$Out\$name.png")
}
function Windows-Of($id) { @($AE::RootElement.FindAll($Scope::Children, (New-Object System.Windows.Automation.PropertyCondition $AE::ProcessIdProperty, $id))) }
function Names-Of($element, $type) {
  @($element.FindAll($Scope::Descendants, (New-Object System.Windows.Automation.PropertyCondition $AE::ControlTypeProperty, ([System.Windows.Automation.ControlType]::$type))))
}
function Start-App {
  $script:app = Start-Process $exe -ArgumentList '--portable' -PassThru -RedirectStandardError "$Out\log-$((Get-ChildItem $Out -Filter log-*).Count).txt"
  foreach ($i in 1..30) { Start-Sleep 2; $script:app.Refresh(); if ($script:app.HasExited) { throw "The app closed: $($script:app.ExitCode)" }; if ($script:app.MainWindowHandle -ne 0) { break } }
  Start-Sleep 6; Close-Wsl
}
function Stop-App($name) {
  [void]$script:app.CloseMainWindow()
  $done = $script:app.WaitForExit(20000)
  Check "$name closes normally" ($done -and $script:app.ExitCode -eq 0)
  if (!$done) { Save-Screen "not-closed-$name"; $script:app.Kill(); $script:app.WaitForExit() }
}
function Action($name) {
  Close-Wsl
  Start-Process $exe -ArgumentList '--portable', '--action', $name -Wait -RedirectStandardError "$Out\second.txt"
  Start-Sleep 2; Close-Wsl
}
function Is-Front { $id = [uint32]0; [void][Win.Front]::GetWindowThreadProcessId([Desk]::GetForegroundWindow(), [ref]$id); $id -eq $script:app.Id }
function Click($x, $y) { [void][Desk]::SetCursorPos($x, $y); Start-Sleep -Milliseconds 200; [Desk]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); [Desk]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero); Start-Sleep 1 }
# Windows doesn't let the app come to the front by itself, so click on its title bar.
function To-Front {
  foreach ($try in 1..5) {
    Close-Wsl
    if (Is-Front) { return }
    Get-Process StartMenuExperienceHost -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore
    $script:app.Refresh(); $w = $script:app.MainWindowHandle
    if (![Win.Front]::IsWindowEnabled($w)) { $w = [Win.Front]::GetLastActivePopup($w) }
    $r = New-Object Desk+Rect; [void][Desk]::GetWindowRect($w, [ref]$r)
    $x = [int]($r.Left + ($r.Right - $r.Left) / 2); $y = $r.Top + 12
    $id = [uint32]0; [void][Win.Front]::GetWindowThreadProcessId([Desk]::GetForegroundWindow(), [ref]$id)
    "To the front, try $try`: $((Get-Process -Id $id -ErrorAction Ignore).Name) is in front, click at $x,$y" | Out-Host
    Click $x $y; Start-Sleep 1
  }
  if (!(Is-Front)) { 'The app is not in front.' | Out-Host }
}
function Keys($text) { To-Front; [System.Windows.Forms.SendKeys]::SendWait($text); Start-Sleep 1 }
function Search($name) {
  Action 'action_Find_note'
  Keys '^a'; Keys 'quagga'; Start-Sleep 3
  Save-Screen $name
  $items = Windows-Of $script:app.Id | ForEach-Object { Names-Of $_ 'TreeItem' } | ForEach-Object { $_.Current.Name }
  "Items: $($items -join ' | ')"
  Check "$name finds the new note" (@($items | Where-Object { $_ -like "*$($script:note.BaseName)*" }).Count -gt 0)
  Check "$name hides the other notes" (@($items | Where-Object { $_ -match '^(Alpha|Beta)' }).Count -eq 0)
}

# First start, then the test script and Git are switched on.
Start-App
$m = [IO.File]::ReadAllBytes($exe); $machine = '{0:X4}' -f [BitConverter]::ToUInt16($m, [BitConverter]::ToInt32($m, 60) + 4)
Check "QOwnNotes.exe is $Expect ($machine)" ($machine -eq $(if ($Expect -eq 'arm64') { 'AA64' } else { '8664' }))
Save-Screen 'first-start'
Stop-App 'first start'
& $python $data $Dir spelling
Check 'the dictionary is found and spell checking stays on' ($LASTEXITCODE -eq 0)
& $python $data $Dir script

# Write, save and change a note.
Start-App
$old = (Get-ChildItem $notes -Filter *.md).FullName
Action 'action_New_note'
$script:note = Get-ChildItem $notes -Filter *.md | Where-Object FullName -NotIn $old | Select-Object -First 1
foreach ($typing in 1..3) {
  To-Front; Start-Sleep 2; To-Front
  Click 650 400
  Keys '^{END}'; Keys 'Zebra and quagga. Mispeled wrod here.'
  Set-Clipboard "`r`n`r`n## Häding 你好`r`n`r`n- [x] done`r`n- **bold** and *italic*`r`n"
  Keys '^v'; Keys '^s'; Start-Sleep 3
  if ((Get-Content $script:note.FullName -Raw -Encoding utf8) -match 'Zebra') { break }
  Save-Screen "typing-$typing"; Keys '{ESC}'
}
"Typing worked at try $typing."
Check 'a new note file exists' ($null -ne $script:note)
"Note: $($script:note.Name)"
$text = Get-Content $script:note.FullName -Raw -Encoding utf8
Check 'typed and pasted text is saved' ($text -match 'Zebra and quagga' -and $text -match 'Häding 你好')
Keys '^{END}'; Keys 'Changed later.'; Keys '^s'; Start-Sleep 3
Check 'a change is saved' ((Get-Content $script:note.FullName -Raw -Encoding utf8) -match 'Changed later\.')
Start-Sleep 3
Save-Screen 'note'

# The app commits every 30 seconds. Git itself is only used here to check the result.
function Commits { @(& $git -C $notes -c safe.directory=* log --format=%h -- "$($script:note.Name)" 2>$null).Count }
foreach ($i in 1..20) { if ((Commits) -ge 1) { break }; Start-Sleep 3 }
foreach ($version in 3..5) {
  $before = Commits
  Keys '^{END}'; Keys " Version $version."; Keys '^s'
  foreach ($i in 1..20) { if ((Commits) -gt $before) { break }; Start-Sleep 3 }
  "Commits of the new note: $before, then $(Commits)"
  Check "the app commits change $version" ($before -ge 1 -and (Commits) -gt $before)
}
$log = @(& $git -C $notes -c safe.directory=* log --reverse '--format=%h parent:%p %s')
$log | ForEach-Object { "History: $_" }
$parents = @($log | ForEach-Object { ($_ -split 'parent:')[1].Split(' ')[0] })
$linked = @(1..($log.Count - 1) | Where-Object { $parents[$_] -ne $log[$_ - 1].Split(' ')[0] }).Count -eq 0
Check "$($log.Count) commits in a row, the first without a parent" ($log.Count -ge 5 -and $parents[0] -eq '' -and $linked)
& $git -C $notes -c safe.directory=* fsck --strict 2>&1 | Out-Host
Check 'Git finds no error in the repository' ($LASTEXITCODE -eq 0)

# Modules of the running app: only from its folder and from Windows.
$script:app.Refresh()
$modules = $script:app.Modules.FileName
$own = $modules | Where-Object { $_ -like "$Dir\*" } | ForEach-Object { $_.Substring($Dir.Length + 1) }
"Loaded from the ZIP: $($own -join ', ')"
$other = $modules | Where-Object { $_ -notlike "$Dir\*" -and $_ -notlike 'C:\Windows\*' -and $_ -notlike 'C:\Program Files\WindowsApps\*' -and $_ -notlike 'C:\ProgramData\Microsoft\*' }
Check "nothing is loaded from other folders $other" (!$other)

Search 'search'

# HTTPS through a user script, which also uses the QML files.
Remove-Item "$Out\https.txt" -ErrorAction SilentlyContinue
Action 'customAction_pwtest'; Start-Sleep 12
$https = Get-Content "$Out\https.txt" -Raw -ErrorAction SilentlyContinue
"HTTPS: README, expired certificate, current note: $https"
Check 'the script gets a file over HTTPS' ([int]("$https" -split ' ')[0] -gt 1000)
Check 'an expired certificate is refused' (("$https" -split ' ')[1] -eq '0')
$script:app.Refresh()
"TLS: $($script:app.Modules.FileName | Where-Object { $_ -match 'tls|ssl|crypto-|schannel' })"

# PDF export: page size, orientation, file name.
Action 'action_Export_note_as_PDF_markdown'
Keys '{ENTER}'; Start-Sleep 1; Keys '{ENTER}'; Start-Sleep 3
Save-Screen 'pdf-dialog'
Keys '^a'; Keys "$Out\export.pdf"; Keys '{ENTER}'; Start-Sleep 5
Save-Screen 'pdf-done'
Keys '{ESC}'
$pdf = Get-Item "$Out\export.pdf" -ErrorAction SilentlyContinue
Check "PDF export ($($pdf.Length) bytes)" ($pdf -and [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($pdf)[0..3]) -eq '%PDF')
Start-Sleep 2
Stop-App 'writing'
$tree = @(& $git -C $notes -c safe.directory=* -c core.quotepath=off ls-tree -r --name-only HEAD | Where-Object { $_ -like '*.md' })
"Git: $($tree -join ' | ')"
Check 'all notes are in the last commit' ($tree.Count -eq @(Get-ChildItem $notes -Filter *.md).Count)

# After a restart the note is found again.
Start-App
Search 'search-after-restart'
$item = Windows-Of $script:app.Id | ForEach-Object { Names-Of $_ 'TreeItem' } | Where-Object { $_.Current.Name -like "*$($script:note.BaseName)*" } | Select-Object -First 1
if ($item) { To-Front; $b = $item.Current.BoundingRectangle; Click ([int]$b.Left + 40) ([int]($b.Top + $b.Height / 2)) }
Action 'actionShow_note_git_versions'; Start-Sleep 5
Save-Screen 'git-versions'
$titles = Windows-Of $script:app.Id | ForEach-Object { $_; Names-Of $_ 'Window' } | ForEach-Object { $_.Current.Name }
"Windows: $($titles -join ' | ')"
Check 'the version history of a note opens' (@($titles | Where-Object { $_ -match 'git versions of note' -and $_ -like "*$($script:note.BaseName)*" }).Count -gt 0)
Keys '{ESC}'
Stop-App 'restart'

# The app says that it's an old version and looks for updates at the start.
& $python $data $Dir update
Remove-Item "$env:TEMP\QOwnNotes-*" -Force -ErrorAction SilentlyContinue
function Update-Window { Windows-Of $script:app.Id | ForEach-Object { $_; Names-Of $_ 'Window' } | Where-Object { (Names-Of $_ 'Button').Current.Name -match '^(Skip version|Just download|Download latest)' } | Select-Object -Last 1 }
function Show-Update($name) {
  foreach ($i in 1..15) { $w = Update-Window; if ($w) { break }; Start-Sleep 2 }
  Close-Wsl; Start-Sleep 1; Save-Screen $name
  $script:buttons = if ($w) { @((Names-Of $w 'Button').Current.Name) } else { @() }
  "Buttons of '$($w.Current.Name)': $($script:buttons -join ' | ')"
  if ($Expect -eq 'arm64') { Check "$name has no in-app update, only the download page" ($script:buttons -contains 'Download latest' -and $script:buttons -notcontains 'Update') }
  else { Check "$name has the in-app update as before" ($script:buttons -contains 'Update' -and $script:buttons -contains 'Just download') }
  $script:updateWindow = $w
}
function Press($text) {
  $b = Names-Of $script:updateWindow 'Button' | Where-Object { $_.Current.Name -eq $text } | Select-Object -First 1
  $b.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke()
}
Start-App
Show-Update 'update-at-start'
if ($script:updateWindow) { Press 'Cancel' }
Start-Sleep 2
Action 'actionCheck_for_updates'
Show-Update 'update-by-menu'
if ($script:updateWindow) {
  if ($Expect -eq 'arm64') {
    # A browser that runs already would take the address without showing it in its command line.
    Get-Process msedge -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore; Start-Sleep 2
    Press 'Download latest'
    foreach ($i in 1..20) { $browser = Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $script:app.Id -and $_.CommandLine -match 'qownnotes\.org/installation' } | Select-Object -First 1; if ($browser) { break }; Start-Sleep 1 }
    Start-Sleep 12; Save-Screen 'download-page'
    "Browser: $($browser.Name) $($browser.CommandLine)"
    Check 'the button opens the download page' ($null -ne $browser)
    Check 'no update was downloaded' (!(Get-ChildItem $env:TEMP -Filter 'QOwnNotes-*'))
  } else {
    Press 'Update'
    foreach ($i in 1..40) { Start-Sleep 3; $zip = Get-ChildItem $env:TEMP -Filter 'QOwnNotes-*.zip' | Where-Object Length -gt 10MB; if ($zip) { break } }
    Start-Sleep 3; Save-Screen 'update-downloaded'
    Check "the in-app updater downloads the ZIP as before ($($zip.Length) bytes)" ($null -ne $zip)
  }
}
Get-Process QOwnNotes -ErrorAction SilentlyContinue | Stop-Process -Force
Get-Content "$Out\log-*.txt" -ErrorAction SilentlyContinue | Select-String -Pattern 'Warning|Critical|Fatal' | ForEach-Object Line | Group-Object | Sort-Object Count -Descending | Select-Object -First 25 | ForEach-Object { "LOG $($_.Count)x $($_.Name)" }
if ($script:failed) { "$($script:failed.Count) checks failed: $($script:failed -join '; ')"; exit 1 }
'All checks passed.'
