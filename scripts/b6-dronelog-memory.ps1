# Memory (MB), CPU time (s) and processor type of an app and of the WebView2 processes it started.
param([int]$Root)
Add-Type -Namespace B6 -Name P -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern IntPtr OpenProcess(uint access, bool inherit, int id);
[DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);
[DllImport("kernel32.dll")] public static extern bool GetProcessInformation(IntPtr h, int kind, byte[] data, int size);
'@
function Machine($id) {
  $h = [B6.P]::OpenProcess(0x1000, $false, $id); $b = [byte[]]::new(8)
  $ok = [B6.P]::GetProcessInformation($h, 9, $b, 8); [void][B6.P]::CloseHandle($h)
  if (!$ok) { return 'unknown' }
  switch ([BitConverter]::ToUInt16($b, 0)) { 0x8664 { 'x64' } 0xAA64 { 'arm64' } 0x14C { 'x86' } default { "$_" } }
}
$all = Get-CimInstance Win32_Process
$ids = [Collections.Generic.List[int]]::new(); $ids.Add($Root)
for ($i = 0; $i -lt $ids.Count; $i++) { $all | Where-Object { $_.ParentProcessId -eq $ids[$i] -and $_.ProcessId -ne $ids[$i] } | ForEach-Object { if (!$ids.Contains([int]$_.ProcessId)) { $ids.Add([int]$_.ProcessId) } } }
$sets = @{}; Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | ForEach-Object { $sets[[int]$_.IDProcess] = [double]$_.WorkingSetPrivate }
function Sum($list) {
  $private = 0.0; $set = 0.0; $cpu = 0.0
  foreach ($p in $list) { $private += $p.PrivatePageCount; $set += $sets[[int]$p.ProcessId]; $cpu += ($p.KernelModeTime + $p.UserModeTime) / 1e7 }
  @{ private = $private / 1MB; set = $set / 1MB; cpu = $cpu }
}
$tree = $all | Where-Object { $ids.Contains([int]$_.ProcessId) }
$app = @($tree | Where-Object ProcessId -eq $Root); $web = @($tree | Where-Object { $_.ProcessId -ne $Root -and $_.Name -eq 'msedgewebview2.exe' })
@{ app = Sum $app; web = Sum $web; machines = "app $(Machine $Root), WebView2 $(($web | ForEach-Object { Machine $_.ProcessId } | Sort-Object -Unique) -join '+')" } | ConvertTo-Json -Compress
