# For tests only. Starts an app and reads its whole window through Windows UI Automation, like a screen reader does, several times. Says if the app is still running after that.
param([string]$Path, [string]$Arguments, [string]$Process, [int]$Seconds = 25, [int]$Rounds = 5)
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
$start = Get-Date
if ($Arguments) { Start-Process $Path $Arguments -WorkingDirectory (Split-Path $Path) } else { Start-Process $Path -WorkingDirectory (Split-Path $Path) }
Start-Sleep $Seconds
$app = Get-Process $Process -ErrorAction Ignore | Where-Object MainWindowHandle -ne 0 | Select-Object -First 1
if (-not $app) { Write-Host 'RESULT no window'; exit 2 }
foreach ($round in 1..$Rounds) {
  try {
    $window = [Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
    $all = $window.FindAll([Windows.Automation.TreeScope]::Subtree, [Windows.Automation.Condition]::TrueCondition)
    "Round ${round}: $($all.Count) elements: " + (($all | ForEach-Object { $_.Current.Name } | Where-Object { $_ } | Select-Object -First 12) -join ' | ')
  } catch { "Round ${round}: $($_.Exception.Message)" }
  Start-Sleep 3
  if ($app.HasExited) { break }
}
$logs = Get-ChildItem (Split-Path $Path), (Split-Path $app.Path -ErrorAction Ignore), $env:TEMP, $PWD -Filter hs_err*.log -ErrorAction Ignore | Where-Object LastWriteTime -gt $start | Select-Object -First 1
if ($logs) { Get-Content $logs.FullName | Select-Object -First 90 }
if ($app.HasExited) { Write-Host "RESULT the app crashed, exit code $($app.ExitCode)"; exit 1 }
Write-Host 'RESULT the app is still running'; Stop-Process -Id $app.Id -Force; exit 0
