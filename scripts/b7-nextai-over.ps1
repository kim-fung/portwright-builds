# Installs the released x64 version of NextAI Translator, then the Arm64 build over it, and says what is installed before and after.
param($New)
$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true
function Install($file, $want) {
  $p = Start-Process $file /S -Wait -PassThru
  "Installed $(Split-Path $file -Leaf): exit code $($p.ExitCode)"
  if ($p.ExitCode) { throw 'The installer failed' }
  Start-Sleep 5
  $keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
  $entries = @(Get-ItemProperty $keys -ErrorAction Ignore | Where-Object DisplayName -Like 'NextAI Translator*')
  if ($entries.Count -ne 1) { throw "$($entries.Count) entries in the list of installed apps instead of one" }
  $script:folder = $entries[0].InstallLocation.Trim('"')
  $exe = Join-Path $folder app.exe
  $b = [IO.File]::ReadAllBytes($exe); $m = '{0:X4}' -f [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4)
  "  ${exe}: machine $m, installed as $($entries[0].DisplayName) $($entries[0].DisplayVersion)"
  if ($m -ne $want) { throw "Expected machine $want" }
}
gh release download v0.6.87 -R nextai-translator/nextai-translator -p '*_x64-setup.exe' -D old
Install (Get-Item old/*).FullName '8664'
Install $New 'AA64'
"path=$folder" >> $env:GITHUB_OUTPUT
