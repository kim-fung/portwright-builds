# Which setting makes the Arm64 app close, and where?
$ErrorActionPreference = 'Continue'
$cdb = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\Debuggers' -Recurse -Filter cdb.exe -ErrorAction SilentlyContinue | Where-Object FullName -Match '\\arm64\\' | Select-Object -First 1
"Debugger: $($cdb.FullName)"
$dumps = 'C:\dumps'; New-Item $dumps -ItemType Directory -Force | Out-Null
$k = 'HKLM:\SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps\QOwnNotes.exe'
New-Item $k -Force | Out-Null
New-ItemProperty $k DumpFolder -Value $dumps -PropertyType ExpandString -Force | Out-Null
New-ItemProperty $k DumpType -Value 2 -PropertyType DWord -Force | Out-Null
$head = "import QtQml 2.0`nimport QOwnNotesTypes 1.0`n"
$full = Get-Content "$PSScriptRoot\data.py" -Raw
$full = [regex]::Match($full, "(?s)import QtQml 2\.0.*?\n\}\n(?=''')").Value
$cases = [ordered]@{
  'nothing'          = @($null, 0)
  'git only'         = @($null, 1)
  'empty object'     = @("import QtQml 2.0`nQtObject { }`n", 0)
  'with our types'   = @("${head}QtObject { }`n", 0)
  'a function'       = @("${head}QtObject { function init() { } }`n", 0)
  'log in init'      = @("${head}QtObject { function init() { script.log(`"PW log`"); } }`n", 0)
  'custom action'    = @("${head}QtObject { function init() { script.registerCustomAction(`"pwtest`", `"PW test`"); } }`n", 0)
  'action with icon' = @("${head}QtObject { function init() { script.registerCustomAction(`"pwtest`", `"PW test`", `"PW`", `"task-new`"); } }`n", 0)
  'test script'      = @($full, 0)
  'test script, git' = @($full, 1)
}
foreach ($c in $cases.Keys) {
  $script, $git = $cases[$c]
  Remove-Item C:\qon\Data -Recurse -Force -ErrorAction SilentlyContinue
  python "$PSScriptRoot\data.py" C:\qon start
  $p = Start-Process C:\qon\QOwnNotes.exe -ArgumentList '--portable' -PassThru; Start-Sleep 12
  [void]$p.CloseMainWindow(); if (!$p.WaitForExit(15000)) { $p.Kill() }
  python "$PSScriptRoot\data.py" C:\qon script | Out-Null
  if ($script) { [IO.File]::WriteAllText('C:\qon\Data\pwtest.qml', $script) }
  python -c "import sqlite3;d=sqlite3.connect('C:/qon/Data/QOwnNotes.sqlite');d.execute('update noteFolder set use_git=$git');$(if (!$script) { "d.execute('delete from script');" })d.commit()"
  $p = Start-Process C:\qon\QOwnNotes.exe -ArgumentList '--portable' -PassThru -RedirectStandardError "C:\dumps\log-$($c -replace '\W','_').txt"
  $gone = $p.WaitForExit(15000)
  "CASE $c`: $(if ($gone) { 'closed {0:X8}' -f $p.ExitCode } else { 'runs' })"
  if (!$gone) { $p.Kill(); $p.WaitForExit() }
  Start-Sleep 2
}
$d = Get-ChildItem $dumps -Filter *.dmp | Sort-Object LastWriteTime
"Dumps: $($d.Count)"
foreach ($f in @($d | Select-Object -First 1) + @($d | Select-Object -Last 1)) {
  if ($f -and $cdb) { "### $($f.Name)"; & $cdb.FullName -z $f.FullName -y 'srv*C:\sym*https://msdl.microsoft.com/download/symbols' -c '.ecxr; kn 60; r; u @pc-20 L12; lm m Qt6*; q' }
}
