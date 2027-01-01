# For tests only. Presses a button of a JavaFX or Swing app by its name, through Windows UI Automation.
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
function Get-Buttons([int]$Id) {
  $window = [Windows.Automation.AutomationElement]::FromHandle((Get-Process -Id $Id).MainWindowHandle)
  $button = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::ControlTypeProperty, [Windows.Automation.ControlType]::Button)
  $window.FindAll([Windows.Automation.TreeScope]::Descendants, $button)
}
function Push-Button([int]$Id, [string]$name) {
  $all = @(Get-Buttons $Id); $found = $all | Where-Object { $_.Current.Name -match $name } | Select-Object -First 1
  if (-not $found) { throw "No button $name among: $($all.Current.Name -join ', ')" }
  $found.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke(); Write-Host "Pressed '$($found.Current.Name)'"
}
