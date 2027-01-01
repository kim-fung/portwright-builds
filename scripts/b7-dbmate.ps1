# Runs real migrations on a SQLite file with one dbmate.exe, and does the same with the released x64 version to compare.
param([Parameter(Mandatory)][string]$New, [Parameter(Mandatory)][string]$Old)
$ErrorActionPreference = 'Stop'; $PSNativeCommandUseErrorActionPreference = $true
$work = Join-Path $env:RUNNER_TEMP 'dbmate-use'; Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory "$work\db\migrations" | Out-Null; Set-Location $work

function Write-Migration($name, $up, $down) { "-- migrate:up`n$up`n`n-- migrate:down`n$down`n" | Set-Content "db\migrations\$name.sql" -NoNewline }
Write-Migration '20260101000001_create_people' "CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT NOT NULL, born INTEGER);`nINSERT INTO people (name, born) VALUES ('Ada', 1815), ('Grüße 日本語', 1900);" 'DROP TABLE people;'
Write-Migration '20260101000002_add_index' "CREATE INDEX people_born ON people (born);`nALTER TABLE people ADD COLUMN details TEXT;`nUPDATE people SET details = json_object('age', 2000 - born, 'root', 1.5 * born);" "DROP INDEX people_born;`nALTER TABLE people DROP COLUMN details;"
Write-Migration '20260101000003_search' "CREATE VIRTUAL TABLE notes USING fts5(body);`nINSERT INTO notes VALUES ('the quick brown fox'), ('a slow green turtle');" 'DROP TABLE notes;'

function Query($file, $sql) { (sqlite3 $file $sql | Out-String).Trim() }
function Assert-Same($what, $got, $want) { if ($got -ne $want) { throw "$what`: got '$got', expected '$want'" }; "$what`: same" }
function Use-Dbmate($exe, $name) {
  $file = "$name.sqlite3"; $url = "sqlite:$file"; $common = @('--url', $url, '--schema-file', "$name.sql")
  & $exe --version | Out-Host
  & $exe @common up | Out-Host
  & $exe @common status | Out-Host
  Assert-Same "$name JSON" (Query $file "SELECT group_concat(name || json_extract(details, '$.root'), ' ') FROM people") 'Ada2722.5 Grüße 日本語2850.0' | Out-Host
  Assert-Same "$name search" (Query $file "SELECT body FROM notes WHERE notes MATCH 'fox'") 'the quick brown fox' | Out-Host
  & $exe @common rollback | Out-Host
  Assert-Same "$name after rollback" (Query $file "SELECT count(*) FROM sqlite_master WHERE name = 'notes'") '0' | Out-Host
  & $exe @common migrate | Out-Host
  Assert-Same "$name versions" (Query $file 'SELECT count(*) FROM schema_migrations') '3' | Out-Host
  Assert-Same "$name check" (Query $file 'PRAGMA integrity_check') 'ok' | Out-Host
}
[Console]::OutputEncoding = [Text.UTF8Encoding]::new()
Use-Dbmate $New 'new'
Use-Dbmate $Old 'old'
Assert-Same 'schema.sql of the new and the released x64 version' (Get-FileHash new.sql).Hash (Get-FileHash old.sql).Hash
Get-Content new.sql

# The new version goes on with a database that the released x64 version made
Write-Migration '20260101000004_more' "INSERT INTO people (name, born) VALUES ('Grace', 1906);" "DELETE FROM people WHERE name = 'Grace';"
& $New --url sqlite:old.sqlite3 --schema-file old.sql up
Assert-Same 'Row added to the x64 database' (Query old.sqlite3 "SELECT born FROM people WHERE name = 'Grace'") '1906'

# A broken migration has to stop with an error and leave nothing behind
Write-Migration '20260101000005_broken' "CREATE TABLE half (id INTEGER);`nINSERT INTO missing VALUES (1);" ''
$PSNativeCommandUseErrorActionPreference = $false
& $New --url sqlite:new.sqlite3 --schema-file new.sql up
"Exit code $LASTEXITCODE"
if (!$LASTEXITCODE) { throw 'The broken migration passed' }
$PSNativeCommandUseErrorActionPreference = $true
Assert-Same 'Nothing left of the broken migration' (Query new.sqlite3 "SELECT count(*) FROM sqlite_master WHERE name = 'half'") '0'
Remove-Item db\migrations\*broken.sql
& $New --url sqlite:new.sqlite3 drop
if (Test-Path new.sqlite3) { throw 'drop left the file' }
'All good'
exit 0
