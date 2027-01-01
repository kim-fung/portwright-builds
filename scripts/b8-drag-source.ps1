# For tests only. A small window with one file in it, to drag to another program. With -Quit it ends right after the drop.
param([string]$File, [switch]$Quit)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$form = [Windows.Forms.Form]::new(); $form.Text = 'Drag source'; $form.TopMost = $true; $form.StartPosition = 'Manual'
$form.Location = [Drawing.Point]::new(0, 0); $form.Size = [Drawing.Size]::new(260, 160)
$label = [Windows.Forms.Label]::new(); $label.Dock = 'Fill'; $label.Text = $File; $form.Controls.Add($label)
$label.Add_MouseDown({
  $files = [Collections.Specialized.StringCollection]::new(); $null = $files.Add($File)
  $data = [Windows.Forms.DataObject]::new(); $data.SetFileDropList($files)
  $effect = $label.DoDragDrop($data, [Windows.Forms.DragDropEffects]::Copy)
  Set-Content "$env:TEMP\drag-result.txt" $effect
  if ($Quit) { [Environment]::Exit(0) }
})
$null = $form.ShowDialog()
