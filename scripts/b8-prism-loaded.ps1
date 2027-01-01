# Says which files the running app opened (from Windows' own record) and loaded, and fails if an x64 file is one of them.
$ErrorActionPreference = 'Stop'
$app = Split-Path $env:APP_PATH; $left = Get-Content "$env:RUNNER_TEMP\left.txt"
function Short($file) { $file.Substring($file.IndexOf('\Prism Desktop\') + 15) }
# Opens one of the files itself, to prove that the record would show it.
$null = [IO.File]::ReadAllBytes("$app\$($left[0])"); Start-Sleep 3
$events = Get-WinEvent -FilterHashtable @{ LogName = 'Security'; Id = 4663 } | ForEach-Object { $d = @{}; foreach ($x in ([xml]$_.ToXml()).Event.EventData.Data) { $d[$x.Name] = $x.'#text' }; if ($d.ObjectName -like '*\Prism Desktop\*') { [pscustomobject]@{ File = Short $d.ObjectName; Program = Split-Path $d.ProcessName -Leaf } } }
if (!($events | Where-Object { $_.File -eq $left[0] -and $_.Program -eq 'pwsh.exe' })) { throw 'The record is not complete' }
$opened = @($events | Where-Object Program -EQ 'PrismDesktop.exe' | ForEach-Object File | Sort-Object -Unique)
$loaded = @((Get-Process -Id $env:APP_PROCESS_ID).Modules | Where-Object FileName -Like '*\Prism Desktop\*' | ForEach-Object { Short $_.FileName })
"The app opened $($opened.Count) files in its folder and has $($loaded.Count) programs and libraries loaded."
$opened | Set-Content "$env:RESULTS\opened.txt"; $loaded | Sort-Object | Set-Content "$env:RESULTS\loaded.txt"
if (!$loaded -or ($loaded | Where-Object { $_ -notin $opened })) { "Not in the record: $($loaded | Where-Object { $_ -notin $opened })"; throw 'The record is not complete' }
$wrong = @($left | Where-Object { $_ -in $opened -or $_ -in $loaded })
"x64 files that the app opened or loaded: $($wrong.Count) of $($left.Count). $wrong"
if ($wrong) { throw 'The app uses x64 files' }
