# Writes a small Markdown file and Zettlr's settings for the test.
param($Folder, $Version, [switch]$Dev, $Dictionary)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force "$Folder\notes", "$Folder\data" | Out-Null
@'
# A small test

The quick brown fox jumps over the lazy dog. This sentense has one mistake.

Some **bold** text, a formula $x^2 + y^2 = z^2$ and a table:

| Name | Value |
|------|-------|
| One  | 1     |
| Two  | 2     |

'@ | Set-Content "$Folder\notes\test.md"
if ($Dictionary) {
  New-Item -ItemType Directory -Force "$Folder\data\dict\en-US" | Out-Null
  foreach ($f in 'en-US.aff', 'en-US.dic') { Invoke-WebRequest "$Dictionary/$f" -OutFile "$Folder\data\dict\en-US\$f" }
}
$settings = @{
  version = $Version; appLang = 'en-US'; selectedDicts = @('en-US'); debug = $false
  editor = @{ autoSave = 'immediately' }
  export = @{ dir = 'cwd'; autoOpenExportedFiles = $false }
} | ConvertTo-Json -Depth 5
# JSON is valid YAML, so the project's own test settings can be written the same way.
Set-Content $(if ($Dev) { 'test-config.yml' } else { "$Folder\data\config.json" }) $settings
"ZT_FILE=$Folder\notes\test.md" >> $env:GITHUB_ENV
