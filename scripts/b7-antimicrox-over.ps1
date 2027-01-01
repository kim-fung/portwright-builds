# For tests only. What happens when the Arm64 version of AntiMicroX is installed over the released x64 version, and after x64 was uninstalled first.
param($New)
$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true
$exe = "$env:ProgramFiles\AntiMicroX\bin\antimicrox.exe"
function Run($file) { $p = Start-Process $file /S -Wait -PassThru; "$(Split-Path $file -Leaf): exit code $($p.ExitCode)"; if ($p.ExitCode) { throw 'It failed' }; Start-Sleep 10 }
function Machine { if (!(Test-Path $exe)) { return 'not installed' }; $b = [IO.File]::ReadAllBytes($exe); '{0:X4}' -f [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4) }
function Entries { @(Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction Ignore | Where-Object DisplayName -Like 'AntiMicroX*') }
function Show($text, $machine, $entries) {
  $m = Machine; $e = Entries
  "== ${text}: machine $m, $($e.Count) in the list of installed apps"; $e | ForEach-Object { "     $($_.DisplayName) $($_.DisplayVersion) $($_.PSParentPath -replace '.*::')" }
  if ($m -ne $machine -or $e.Count -ne $entries) { throw "Expected $machine and $entries" }
}
function Left($text) { "Files left ${text}:"; Get-ChildItem "$env:ProgramFiles\AntiMicroX" -Recurse -File -ErrorAction Ignore | ForEach-Object { "     $($_.FullName)" } }
gh release download 3.6.2 -R AntiMicroX/antimicrox -p '*-Windows-AMD64.exe' -D old
$old = (Get-Item old/*).FullName; $uninstall = "$env:ProgramFiles\AntiMicroX\Uninstall.exe"
Run $old; Show 'x64 installed' '8664' 1
Run $New; Show 'Arm64 installed over it' 'AA64' 1
Run $uninstall; Show 'Uninstalled' 'not installed' 0
Left 'after x64, Arm64 over it and uninstalling'
Run $old; Run $uninstall; Show 'x64 installed and uninstalled' 'not installed' 0
Left 'after x64 and uninstalling'
Run $New; Show 'Arm64 installed after that' 'AA64' 1
"path=$env:ProgramFiles\AntiMicroX" >> $env:GITHUB_OUTPUT
