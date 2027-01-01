# Drives the Prowl editor with its own command line tool: a new project, a script, play mode, pictures, a game build, and the built game.
param([string]$Arch, [string]$Target)
$ErrorActionPreference = 'Stop'
$results = New-Item -ItemType Directory results -Force
$cli = 'C:\editor\Prowl\Prowl.Cli.exe'; $project = 'C:\games\Second'
New-Item -ItemType Directory "$project\Assets" -Force | Out-Null
Add-Type -AssemblyName System.Drawing, System.Windows.Forms
function Save-Picture($name) {
  # GitHub's machine opens its own windows over the app.
  # On x64 the machine's own agent runs in Windows Terminal, so it stays there.
  $close = 'wsl', 'WWAHost', 'UserOOBEBroker', 'CloudExperienceHost*'; if ($Arch -eq 'arm64') { $close += 'WindowsTerminal' }
  Get-Process $close -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore; Start-Sleep 3
  $s = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $b = [Drawing.Bitmap]::new($s.Width, $s.Height); $g = [Drawing.Graphics]::FromImage($b)
  $g.CopyFromScreen(0, 0, 0, 0, $b.Size); $b.Save("$results\$name.png"); $g.Dispose(); $b.Dispose()
}
function Prowl { Write-Host ">>> prowl $args"; $o = & $cli --project $project @args 2>&1 | Out-String; $c = $LASTEXITCODE; Write-Host $o; if ($c) { Save-Picture 'failed'; throw "prowl $args failed with $c" }; $o }
function Shot($view, $name) {
  $o = Prowl command screenshot --view $view --json --timeout 300
  $path = [regex]::Match($o, '"path":\s*"((?:[^"\\]|\\.)*)"').Groups[1].Value.Replace('\\', '\')
  Copy-Item $path "$results\$name.png"
  $b = [Drawing.Bitmap]::new($path); $c = @{}
  for ($x = 0; $x -lt $b.Width; $x += 9) { for ($y = 0; $y -lt $b.Height; $y += 9) { $c[$b.GetPixel($x, $y).ToArgb()] = 1 } }
  Write-Host "$name : $($b.Width) x $($b.Height), $($c.Count) colors"; $b.Dispose()
  if ($c.Count -lt 20) { throw "$name is nearly empty" }
}

Get-Process Prowl.Editor -ErrorAction Ignore | Stop-Process -Force
$null = Prowl command scene --action new --timeout 900
$null = Prowl status
@"
using Prowl.Runtime;
using Prowl.Vector;
public class Spin : Component
{
    public int Frames;
    public override void Update()
    {
        Frames++;
        Transform.Rotate(new Float3(0, 60, 0) * Time.DeltaTime);
        if (Frames == 30) Debug.Log("SPINNING " + System.Runtime.InteropServices.RuntimeInformation.ProcessArchitecture);
    }
}
"@ | Set-Content "$project\Assets\Spin.cs"
$o = Prowl command compile --timeout 900
$null = Prowl command component add /Cube --type Spin
$null = Prowl command scene --action saveas --path Main.scene
Shot scene 'scene'
$null = Prowl command package
$null = Prowl command play --action start --timeout 600
$null = Prowl command play --action wait --seconds 20 --timeout 600
$o = Prowl command get /Cube:Spin
if ([int][regex]::Match($o, 'Frames\D+(\d+)').Groups[1].Value -lt 30) { throw 'The script does not run' }
$o = Prowl command logs
if ($o -notmatch "SPINNING $Arch") { throw 'The log line is missing' }
Shot game 'game'
Save-Picture 'editor'
Get-Process Prowl.Editor | ForEach-Object { $_.Modules } | Where-Object ModuleName -Match 'miniaudio|SDL|vulkan|lvp|openxr' | ForEach-Object { "module $($_.ModuleName) $($_.FileName)" } | Tee-Object "$results\modules.txt"
$null = Prowl command play --action stop
$null = Prowl command logs --level error

@"
using Prowl.Editor.GUI.SceneView;
using Prowl.Editor.Projects.Settings;
using Prowl.Editor.Build;
var build = EditorRegistries.GetSettings<BuildSettings>();
foreach (OpenScene open in EditorSceneManager.OpenScenes)
    if (open.Scene.IsValid() && open.Path is { } path && !build.Scenes.Exists(s => s.SceneGuid == open.Scene.AssetID))
        build.Scenes.Add(new SceneBuildEntry { Path = path, SceneGuid = open.Scene.AssetID });
build.GetOrCreateProfile<DesktopBuildProfile>().SelectTarget(TargetRegistry.Shared.Get("$Target"));
EditorRegistries.SaveSettings();
return build.Scenes.Count;
"@ | Set-Content eval.txt
Write-Host '>>> eval'; Get-Content eval.txt -Raw | & $cli --project $project eval - 2>&1 | Out-Host; if ($LASTEXITCODE) { throw 'eval failed' }
$null = Prowl command scene --action save
$o = Prowl command build --out Builds --json --timeout 1800
if ($o -notmatch '"ok":\s*true') { throw 'The game build failed' }
$null = Prowl quit --discard
$exe = Get-ChildItem "$project\Builds" -Recurse -Filter *.exe | Select-Object -First 1
$b = [IO.File]::ReadAllBytes($exe); $machine = '{0:X4}' -f [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4); "$($exe.FullName) machine $machine"
if ($machine -ne @{ arm64 = 'AA64'; x64 = '8664' }[$Arch]) { throw 'The game has the wrong architecture' }
Get-ChildItem $exe.DirectoryName -Recurse -Filter *.dll | Where-Object FullName -Match 'native' | ForEach-Object { $_.FullName }
$game = Start-Process $exe -WorkingDirectory $exe.DirectoryName -PassThru
Start-Sleep 45
if ($game.HasExited) { throw "The game ended with $($game.ExitCode)" }
$game.Refresh(); "Game window: '$($game.MainWindowTitle)' $($game.MainWindowHandle)"
$game.Modules | Where-Object ModuleName -Match 'miniaudio|SDL|vulkan' | ForEach-Object { "game module $($_.FileName)" } | Tee-Object "$results\game-modules.txt"
# On top of the windows that GitHub's machine opens by itself.
Add-Type -Name Window -Namespace Native -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int width, int height, uint flags);'
"On top: $([Native.Window]::SetWindowPos($game.MainWindowHandle, [IntPtr](-1), 0, 0, 1000, 700, 0x40))"; Start-Sleep 5
Save-Picture 'built-game'
# The middle of the picture must show the game: its sky and floor, not one flat color.
$b = [Drawing.Bitmap]::new("$results\built-game.png"); $c = @{}
for ($x = 20; $x -lt 980; $x += 7) { for ($y = 50; $y -lt 680; $y += 7) { $c[$b.GetPixel($x, $y).ToArgb()] = 1 } }
$b.Dispose(); "built-game: $($c.Count) colors"; if ($c.Count -lt 100) { throw 'The game window is nearly empty' }
Stop-Process $game -Force
'All passed'