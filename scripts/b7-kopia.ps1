# Uses one kopia.exe the way a person does: makes a repository in a folder, two snapshots, restores both and compares every file.
# With -Old it also shares one repository between that released x64 version and the new one.
param([Parameter(Mandatory)][string]$Kopia, [string]$Old)
$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true
$work = Join-Path $env:RUNNER_TEMP 'kopia-use'; Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
$data = "$work\data"; New-Item -ItemType Directory $data, "$data\empty folder", "$data\deep\er\est" | Out-Null
$random = [Random]::new(7)
function New-File($name, $size) { $bytes = [byte[]]::new($size); $random.NextBytes($bytes); [IO.File]::WriteAllBytes("$data\$name", $bytes) }
1..300 | ForEach-Object { New-File "deep\er\file $_.bin" (37 * $_) }
New-File 'large.bin' 150MB
New-File 'deep\er\est\Grüße 日本語.dat' 70000
[IO.File]::WriteAllText("$data\empty.txt", '')
[IO.File]::WriteAllText("$data\text.txt", ("The same line again and again`r`n" * 50000))
Set-ItemProperty "$data\text.txt" IsReadOnly $true

function Get-Sums($folder) { Get-ChildItem $folder -Recurse -Force | Sort-Object FullName | ForEach-Object { $name = [IO.Path]::GetRelativePath($folder, $_.FullName); if ($_.PSIsContainer) { "$name\" } else { "$name $($_.Length) $($_.LastWriteTimeUtc.ToString('o')) $((Get-FileHash $_.FullName).Hash)" } } }
function Compare-Folders($want, $folder, $what) { $got = @(Get-Sums $folder); $diff = Compare-Object $want $got; if ($diff) { $diff | Select-Object -First 20 | Out-String | Write-Host; throw "$what is different" }; Write-Host "$what`: $($got.Count) entries, all the same (names, sizes, times, SHA-256)" }
function New-Snapshot($exe) { $json = & $exe snapshot create $data --json --no-progress; ($json | Out-String | ConvertFrom-Json).id }

& $Kopia --version
& $Kopia repository create filesystem --path "$work\repo" --password 'only for this test' --no-check-for-updates
& $Kopia policy set --global --compression=zstd
$first = New-Snapshot $Kopia; $wantFirst = @(Get-Sums $data)
"First snapshot: $first"
New-File 'deep\er\file 5.bin' 999
New-File 'new.bin' 12345
Remove-Item "$data\deep\er\file 6.bin"
$second = New-Snapshot $Kopia; $wantSecond = @(Get-Sums $data)
"Second snapshot: $second"
& $Kopia snapshot list
& $Kopia snapshot restore $first "$work\restored1" --no-progress
& $Kopia snapshot restore $second "$work\restored2" --no-progress
Compare-Folders $wantFirst "$work\restored1" 'Restored first snapshot'
Compare-Folders $wantSecond "$work\restored2" 'Restored second snapshot'
if (!(Get-Item "$work\restored1\text.txt").IsReadOnly) { throw 'The read-only mark is gone' }
& $Kopia snapshot verify --verify-files-percent=100 --no-progress
& $Kopia maintenance run --full
& $Kopia repository disconnect

if ($Old) {
  & $Old --version
  & $Old repository create filesystem --path "$work\repo2" --password 'only for this test' --no-check-for-updates
  $fromOld = New-Snapshot $Old
  # No password here: the new version has to read the settings and the saved password of the old one
  & $Kopia repository status
  & $Kopia snapshot restore $fromOld "$work\old-to-new" --no-progress
  Compare-Folders $wantSecond "$work\old-to-new" 'x64 snapshot restored by the new version'
  New-File 'new.bin' 54321
  $fromNew = New-Snapshot $Kopia; $want = @(Get-Sums $data)
  & $Old snapshot restore $fromNew "$work\new-to-old" --no-progress
  Compare-Folders $want "$work\new-to-old" 'New snapshot restored by the x64 version'
  & $Kopia repository disconnect
}
