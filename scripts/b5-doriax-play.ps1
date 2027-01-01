# Plays a project with C++ scripts in the Doriax editor and reads its log. Publishes nothing.
param([string]$Editor, [string]$Kit, [string]$Arch, [string]$Name = $Kit, [switch]$Filter)
$ErrorActionPreference = 'Stop'
$project = "$env:RUNNER_TEMP\play-$Name\lostslime"; $work = "$env:RUNNER_TEMP\play-$Name\run"
New-Item -ItemType Directory $work | Out-Null
Copy-Item lostslime $project -Recurse
$build = switch ($Kit) {
  'msvc' { 'build: {}' }
  'ninja-cl' { "build:`n  c_compiler: cl`n  cxx_compiler: cl`n  generator: Ninja" }
  'clang' {
    $c = (Get-Command clang).Source.Replace('\', '/'); $cxx = (Get-Command clang++).Source.Replace('\', '/')
    "$(& clang++ --version | Select-Object -First 2)" | Out-Host
    "build:`n  c_compiler: $c`n  cxx_compiler: $cxx`n  generator: Ninja"
  }
}
New-Item -ItemType Directory "$project\.doriax\user" -Force | Out-Null
Set-Content "$project\.doriax\user\build.yaml" $build
$editorPath = (Resolve-Path "$Editor\doriax-editor-cmd.exe").Path
# copies the engine headers into the project, as opening it in the editor does
& $editorPath ide --project $project | Select-Object -Last 5
if ($LASTEXITCODE) { exit 1 }
if ($Filter) {
  # leaves out two options that Clang does not know for the MSVC ABI
  Set-Content "$work\filter.py" "import subprocess, sys`nsys.exit(subprocess.call([a for a in sys.argv[1:] if a not in ('-fPIC', '-Wl,--no-undefined')]))"
  $launcher = "$((Get-Command python).Source);$work\filter.py".Replace('\', '/')
  $env:CMAKE_CXX_COMPILER_LAUNCHER = $launcher; $env:CMAKE_CXX_LINKER_LAUNCHER = $launcher
}
$p = Start-Process $editorPath -ArgumentList 'play', '--project', $project -WorkingDirectory $work -PassThru -RedirectStandardOutput "$work\out.txt" -RedirectStandardError "$work\err.txt"
$null = $p.Handle
$bad = 'Failed to load library|Build failed|CMake configuration failed|Build exception|Cannot play|Failed to (?!initialize audio output)' # GitHub's machines have no sound device
$log = ''; $end = (Get-Date).AddMinutes(25)
while ((Get-Date) -lt $end) {
  Start-Sleep 5
  $log = (Get-ChildItem $work, "$env:APPDATA" -Recurse -Filter editor.log -ErrorAction SilentlyContinue | ForEach-Object { Get-Content $_.FullName -Raw }) -join "`n"
  if ($p.HasExited -or $log -match $bad) { break }
  if ($log -match 'Build completed successfully') {
    Start-Sleep 40
    $log = (Get-ChildItem $work, "$env:APPDATA" -Recurse -Filter editor.log -ErrorAction SilentlyContinue | ForEach-Object { Get-Content $_.FullName -Raw }) -join "`n"
    break
  }
}
$running = !$p.HasExited
if ($running) { Stop-Process -Id $p.Id -Force } else { "The editor ended by itself, exit code $($p.ExitCode)" }
$lines = $log -split "`r?`n"
if ($lines.Count -gt 170) { $lines[0..39]; '[...]'; $lines[-120..-1] } else { $lines }
Get-Content "$work\out.txt", "$work\err.txt" | Select-Object -Last 15
New-Item -ItemType Directory "play-logs" -Force | Out-Null; Set-Content "play-logs\$Name.log" $log
$machines = @{ 0x8664 = 'x64'; 0xAA64 = 'arm64' }; $wrong = $false
Get-ChildItem "$project\.doriax" -Recurse -Filter *.dll | ForEach-Object {
  $b = [IO.File]::ReadAllBytes($_.FullName); $m = [int][BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4)
  "Script library: $($_.Name) is $($machines[$m])"; if ($machines[$m] -ne $Arch) { $script:wrong = $true }
}
if (Test-Path "$project\CMakeUserPresets.json") { $c = (Get-Content "$project\CMakeUserPresets.json" -Raw | ConvertFrom-Json).configurePresets[0]; "IDE preset: generator $($c.generator), architecture $($c.architecture | ConvertTo-Json -Compress)" }
$ok = $running -and !$wrong -and $log -match 'Build completed successfully' -and $log -match 'Successfully connected to library' -and $log -match "Scene '.*' started" -and $log -notmatch $bad
"RESULT $Name on ${Arch}: $(if ($ok) { 'passed' } else { 'FAILED' })"
exit [int](!$ok)
