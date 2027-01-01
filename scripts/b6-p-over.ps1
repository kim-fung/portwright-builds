# Installs a released x64 version, then the Arm64 build over it, and says what is installed before and after.
param($Repo, $Tag, $Pattern, $New, $Exe)
$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true
function Install($file) {
  $p = if ($file -like '*.msi') { Start-Process msiexec "/i `"$file`" /qn /norestart" -Wait -PassThru } else { Start-Process $file /S -Wait -PassThru }
  "Installed $(Split-Path $file -Leaf): exit code $($p.ExitCode)"
  if ($p.ExitCode) { throw 'The installer failed' }
  Start-Sleep 5
}
function Show($want) {
  $script:apps = @(Get-ChildItem "$env:LOCALAPPDATA\Programs", "$env:LOCALAPPDATA\$($Exe -replace '[.*].*')", $env:ProgramFiles, ${env:ProgramFiles(x86)} -Recurse -Filter $Exe -ErrorAction Ignore | Sort-Object FullName -Unique)
  foreach ($a in $apps) {
    $b = [IO.File]::ReadAllBytes($a.FullName); $m = '{0:X4}' -f [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4)
    "  $($a.FullName): machine $m, version $($a.VersionInfo.ProductVersion)"
    if ($m -ne $want) { throw "Expected machine $want" }
  }
  $keys = 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*'
  $entries = @(Get-ItemProperty $keys -ErrorAction Ignore | Where-Object DisplayName -Like "$($Exe -replace '[.*].*')*")
  $entries | ForEach-Object { "  In the list of installed apps: $($_.DisplayName) $($_.DisplayVersion)" }
  if ($apps.Count -ne 1 -or $entries.Count -ne 1) { throw "$($apps.Count) apps and $($entries.Count) entries instead of one" }
}
gh release download @(if ($Tag) { $Tag }) -R $Repo -p $Pattern -D old
Install (Get-Item old/*).FullName; Show '8664'
Install (Get-Item $New).FullName; Show 'AA64'
"path=$($apps[0].DirectoryName)" >> $env:GITHUB_OUTPUT
