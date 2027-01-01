# Connects et.exe to the server from b7-eternalterminal-server.ps1: a command, a session whose connection is cut, and a tunnel.
param([string]$Et, [string]$Name)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory results -Force | Out-Null
Add-Type -AssemblyName System.Drawing
Get-Item $Et | ForEach-Object { $_.FullName }
$b = [IO.File]::ReadAllBytes($Et); "Machine type: $('{0:X4}' -f [BitConverter]::ToUInt16($b, [BitConverter]::ToInt32($b, 60) + 4))"
& $Et --version
$failed = @()
# A new console window, as a user would have it. The server writes what it saw to a file, so the check doesn't depend on the picture.
function Connect($test, $port, $command, $seconds, $more) {
  cmd /c "wsl -d server -- rm -f /tmp/$test.txt <nul 2>&1" | Out-Null
  $bat = "$PWD\$test.cmd"
  "@echo off`r`nmode con cols=110 lines=30`r`n`"$Et`" --port $port $more --command `"$command`" wsltest`r`nset code=%errorlevel%`r`necho et ended with code %code%`r`n(echo %code%)> `"$PWD\results\$Name-$test-code.txt`"`r`nping -n 6 127.0.0.1 >nul" | Set-Content $bat
  $p = Start-Process conhost -ArgumentList 'cmd', '/c', "`"$bat`"" -PassThru
  $end = (Get-Date).AddSeconds($seconds)
  while ((Get-Date) -lt $end -and !(Test-Path "results\$Name-$test-code.txt")) { Start-Sleep 1 }
  Start-Sleep 1
  Get-Process WindowsTerminal, WWAHost, UserOOBEBroker, CloudExperienceHost* -ErrorAction Ignore | Where-Object MainWindowHandle | Stop-Process -Force -ErrorAction Ignore; Start-Sleep 1
  $s = [Windows.Forms.Screen]::PrimaryScreen.Bounds; $i = [Drawing.Bitmap]::new($s.Width, $s.Height); $g = [Drawing.Graphics]::FromImage($i)
  $g.CopyFromScreen(0, 0, 0, 0, $i.Size); $i.Save("$PWD\results\$Name-$test.png"); $g.Dispose(); $i.Dispose()
  if (!$p.HasExited) { $null = $p.WaitForExit(15000) }
  Get-Process et -ErrorAction Ignore | Stop-Process -Force
  $code = if (Test-Path "results\$Name-$test-code.txt") { (Get-Content "results\$Name-$test-code.txt").Trim() } else { 'still running' }
  $text = (cmd /c "wsl -d server -- cat /tmp/$test.txt <nul 2>&1") -join "`n"
  Write-Host "--- $test : code $code`n$text"
  $text
}
Add-Type -AssemblyName System.Windows.Forms

$text = Connect 'command' 2022 '(uname -sm; tty; whoami) | tee /tmp/command.txt' 60
if ($text -notmatch 'Linux aarch64\n/dev/pts/\d+\ntester') { $failed += 'command' }

# A small relay that cuts all connections once, after 8 seconds. ET has to connect again and lose nothing.
@"
import socket, threading, time
s = socket.create_server(('127.0.0.1', 2023)); n = 0; live = []; print('READY', flush=True)
def cut():
    time.sleep(8)
    for c in list(live):
        try: c.shutdown(2)
        except OSError: pass
    print('CUT', len(live) // 2, 'connections', flush=True)
def pipe(a, b):
    try:
        while (d := a.recv(65536)): b.sendall(d)
    except OSError: pass
    for c in (a, b):
        try: c.shutdown(2)
        except OSError: pass
while True:
    a, _ = s.accept(); n += 1; print('connection', n, flush=True)
    b = socket.create_connection(('127.0.0.1', 2022)); live += [a, b]
    if n == 1: threading.Thread(target=cut, daemon=True).start()
    threading.Thread(target=pipe, args=(a, b), daemon=True).start(); threading.Thread(target=pipe, args=(b, a), daemon=True).start()
"@ | Set-Content relay.py
$relay = Start-Process python -ArgumentList 'relay.py' -PassThru -WindowStyle Hidden -RedirectStandardOutput relay.txt -RedirectStandardError relay-errors.txt
for ($k = 0; $k -lt 30 -and "$(Get-Content relay.txt -ErrorAction Ignore)" -notmatch 'READY'; $k++) { Start-Sleep 1 }
"Relay after $k seconds: $(Get-Content relay.txt, relay-errors.txt)"
$text = Connect 'reconnect' 2023 'for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do echo tick $i; echo tick $i >> /tmp/reconnect.txt; sleep 1; done' 90
Stop-Process $relay -Force; Get-Content relay.txt, relay-errors.txt
$code = Get-Content "results\$Name-reconnect-code.txt" -ErrorAction Ignore
if ($text -ne ((1..20 | ForEach-Object { "tick $_" }) -join "`n") -or $code -ne '0' -or (Get-Content relay.txt -Raw) -notmatch 'CUT \d connections[\s\S]*\nconnection \d') { $failed += 'reconnect' }

# A tunnel: port 8090 here to a web server on port 8080 in Linux.
$web = Start-Process wsl -ArgumentList '-d', 'server', '--', 'python3', '-m', 'http.server', '8080', '--bind', '127.0.0.1', '--directory', '/srv/w' -PassThru -WindowStyle Hidden
$p = Start-Process conhost -ArgumentList "`"$Et`"", '--port', '2022', '--tunnel', '8090:8080', '--command', '"sleep 25"', 'wsltest' -PassThru
Start-Sleep 12
$answer = try { (Invoke-WebRequest http://127.0.0.1:8090/a.txt -TimeoutSec 10).Content } catch { $_.Exception.Message }
if ($answer -is [byte[]]) { $answer = [Text.Encoding]::UTF8.GetString($answer) }
"--- tunnel: $answer"
if ("$answer" -notmatch 'through the tunnel') { $failed += 'tunnel' }
Get-Process et -ErrorAction Ignore | Stop-Process -Force
Stop-Process $web -Force -ErrorAction Ignore
Get-ChildItem $env:TEMP -Filter 'et*' -ErrorAction Ignore | ForEach-Object { $_.Name }
if ($failed) { cmd /c "wsl -d server -- ps aux <nul 2>&1"; Get-Content etserver.txt, etserver-errors.txt -Tail 60 -ErrorAction Ignore; Get-ChildItem $env:TEMP -Filter 'etclient*.log' | ForEach-Object { "== $($_.Name)"; Get-Content $_ -Tail 40 }; throw "Failed: $($failed -join ', ')" }
"All passed for $Name"
