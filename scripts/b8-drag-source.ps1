# For tests only. A window from which a file can be dragged, as a separate program. -After: stay = keeps running, exit = ends right after the drop, kill = ends while the target takes the file.
param([string]$File, [string]$After = 'stay', [string]$Result)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$form = [Windows.Forms.Form]@{ Text = 'Drag source'; StartPosition = 'Manual'; Location = '10,10'; Size = '220,160'; TopMost = $true; BackColor = 'Orange' }
$form.Add_QueryContinueDrag({ if ($After -eq 'kill' -and $_.Action -eq 'Drop') { 'killed at the drop' > $Result; Stop-Process -Id $PID -Force } })
$form.Add_MouseDown({
  $list = [Collections.Specialized.StringCollection]::new(); [void]$list.Add($File)
  $data = [Windows.Forms.DataObject]::new(); $data.SetFileDropList($list)
  $effect = $form.DoDragDrop($data, 'Copy, Move')
  "$effect" > $Result
  if ($After -eq 'exit') { [Diagnostics.Process]::GetCurrentProcess().Kill() }
})
[Windows.Forms.Application]::Run($form)
