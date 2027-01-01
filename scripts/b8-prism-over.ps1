# Installs the x64 version of Prism Desktop, signs in with it, then installs the Arm64 version over it while it is open.
# Says what is installed, what stays behind and whether the settings are the same. Writes the x64 files that stay to left.txt.
param($Old, $New)
$ErrorActionPreference = 'Stop'
$app = "$env:LOCALAPPDATA\Programs\Prism Desktop"; $config = "$env:APPDATA\PrismDesktop\config.json"; $log = "$env:RUNNER_TEMP\ha-x64.log"
function Machine($file) {
  $b = [IO.File]::ReadAllBytes($file)
  if ($b.Length -lt 64 -or $b[0] -ne 77 -or $b[1] -ne 90) { return '' }
  switch ([BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4)) { 0x8664 { 'x64' } 0xAA64 { 'Arm64' } 0x14C { 'x86' } default { "$_" } }
}
function Install($file, $want) {
  # Wait for the installer only: the app that it starts at the end keeps running.
  $p = Start-Process (Get-Item $file).FullName -ArgumentList '/VERYSILENT', '/NORESTART', '/SUPPRESSMSGBOXES', "/LOG=$env:RUNNER_TEMP\$want.log" -PassThru
  if (!$p.WaitForExit(180000)) { throw 'The installer did not finish in 3 minutes' }
  "Installed $(Split-Path $file -Leaf): exit code $($p.ExitCode)"
  if ($p.ExitCode) { throw 'The installer failed' }
  $keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
  $entries = @(Get-ItemProperty $keys -ErrorAction Ignore | Where-Object DisplayName -Like 'Prism*')
  $entries | ForEach-Object { "  In the list of installed apps: $($_.DisplayName), $($_.InstallLocation)" }
  if ($entries.Count -ne 1) { throw "$($entries.Count) entries instead of one" }
  "  Starts with Windows: $((Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run').'Prism Desktop')"
  $m = Machine "$app\PrismDesktop.exe"; "  PrismDesktop.exe is $m"
  if ($m -ne $want) { throw "Expected $want" }
}
function Wait-SignIn($count) {
  for ($i = 0; $i -lt 90; $i++) { if (@(Select-String -Path $log -Pattern 'AUTH True' -ErrorAction Ignore).Count -ge $count) { "  The app that the installer started signed in to the server"; return }; Start-Sleep 1 }
  Get-Content $log -ErrorAction Ignore; throw 'The app did not sign in'
}
function Settings { Get-Content $config -Raw | ConvertFrom-Json | ConvertTo-Json -Depth 10 }

$server = Start-Process python -ArgumentList "$PSScriptRoot\b8-prism-ha.py", $log -WindowStyle Hidden -PassThru
& "$PSScriptRoot\b8-prism-settings.ps1"
Install $Old 'x64'; Wait-SignIn 1; Start-Sleep 5
$before = Settings
if (($before | ConvertFrom-Json).home_assistant.token) { throw 'The token is still in config.json' }
'  The x64 version moved the token from config.json to its safe place'
$files = Get-ChildItem $app -Recurse -File | ForEach-Object { $_.FullName.Substring($app.Length + 1) }
"  $($files.Count) files"
$open = Get-Process PrismDesktop; "  Open during the next installation: PrismDesktop.exe, process $($open.Id)"

Install $New 'Arm64'; Wait-SignIn 2; Start-Sleep 5
$after = Settings
$changes = Compare-Object ($before -split '\r?\n') ($after -split '\r?\n')
if ($changes) { $changes | Out-Host; throw 'The settings changed' }
'  The settings are the same as before'

$installed = Select-String -Path "$env:RUNNER_TEMP\Arm64.log" -Pattern 'Dest filename: (.+?)\s*$' | ForEach-Object { $_.Matches[0].Groups[1].Value } | Where-Object { $_.StartsWith("$app\") } | ForEach-Object { $_.Substring($app.Length + 1) }
$all = Get-ChildItem $app -Recurse -File | ForEach-Object { [pscustomobject]@{ Name = $_.FullName.Substring($app.Length + 1); Size = $_.Length; Machine = Machine $_.FullName } }
$left = $all | Where-Object { $_.Name -notin $installed -and $_.Name -notlike 'unins*' }
$programs = @($left | Where-Object Machine)
"`n$(@($left).Count) files from the x64 version stay, $('{0:n1}' -f (($left | Measure-Object Size -Sum).Sum / 1MB)) MB. $($programs.Count) of them are programs or libraries:"
$left | Sort-Object Machine, Name | Format-Table Machine, Size, Name -AutoSize | Out-String -Width 200
'All programs and libraries that the Arm64 installer wrote:'
$all | Where-Object { $_.Machine -and $_.Name -in $installed } | Group-Object Machine | ForEach-Object { "  $($_.Count) $($_.Name)" }
$programs.Name | Set-Content "$env:RUNNER_TEMP\left.txt"

Get-Process PrismDesktop -ErrorAction Ignore | Stop-Process -Force
Stop-Process $server -Force
Start-Sleep 2
Start-Process python -ArgumentList "$PSScriptRoot\b8-prism-ha.py", "$env:RUNNER_TEMP\ha.log" -WindowStyle Hidden
"path=$app" >> $env:GITHUB_OUTPUT
