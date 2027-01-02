# For tests only. A small window with one file in it, to drag to another program. Used by b8-java-desktop.ps1.
# DRAG_EFFECT: what the program allows, Copy if it is not set. Some apps only take a file that may also be moved: 'Copy, Move'
# -After: Stay, Exit (ends right after the drop), DieAtDrop (is killed when the mouse is released), DieInRead (is killed when the other program asks for the file)
param([string]$File, [string]$After = 'Stay', [string]$Result)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition @"
using System.Diagnostics; using System.Windows.Forms;
public class DyingData : DataObject {
  public static string Result;
  public override object GetData(string format, bool autoConvert) { System.IO.File.WriteAllText(Result, "killed while the file was read"); Process.GetCurrentProcess().Kill(); return null; }
}
"@
[DyingData]::Result = $Result
$effects = if ($env:DRAG_EFFECT) { $env:DRAG_EFFECT } else { 'Copy' }
$form = [Windows.Forms.Form]::new(); $form.Text = 'Drag source'; $form.TopMost = $true; $form.StartPosition = 'Manual'
$form.Location = [Drawing.Point]::new(0, 0); $form.Size = [Drawing.Size]::new(260, 160)
$label = [Windows.Forms.Label]::new(); $label.Dock = 'Fill'; $label.Text = "$After $File"; $form.Controls.Add($label)
$label.Add_QueryContinueDrag({ if ($After -eq 'DieAtDrop' -and $_.Action -eq 'Drop') { Set-Content $Result 'killed at the drop'; [Diagnostics.Process]::GetCurrentProcess().Kill() } })
$label.Add_MouseDown({
  $files = [Collections.Specialized.StringCollection]::new(); $null = $files.Add($File)
  $data = if ($After -eq 'DieInRead') { [DyingData]::new() } else { [Windows.Forms.DataObject]::new() }; $data.SetFileDropList($files)
  $effect = $label.DoDragDrop($data, [Windows.Forms.DragDropEffects]$effects)
  Set-Content $Result "effect $effect"
  if ($After -eq 'Exit') { [Diagnostics.Process]::GetCurrentProcess().Kill() }
})
$null = $form.ShowDialog()
