# Starts a real Linux Eternal Terminal server (the project's own Debian package, arm64) inside WSL 1 on GitHub's Arm64 machine.
$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'
function Get-Checked($url, $file, $hash) {
  Invoke-WebRequest $url -OutFile $file
  if ((Get-FileHash $file).Hash -ne $hash) { throw "Wrong checksum for $file : $((Get-FileHash $file).Hash)" }
}
Get-Checked $env:WSL_MSI_URL wsl.msi $env:WSL_MSI_SHA
$p = Start-Process msiexec -ArgumentList '/i', 'wsl.msi', '/qn', '/norestart' -Wait -PassThru; "WSL setup: $($p.ExitCode)"
Get-Checked https://raw.githubusercontent.com/debuerreotype/docker-debian-artifacts/c6456e3451089a15330de6fa33c75d47fa1ef247/trixie/slim/oci/blobs/rootfs.tar.gz rootfs.tar.gz 9ECB652BE573C707BD41B8B97F2597C2EDD52A5CA421B966F5C8FC8A118BA6ED
cmd /c "wsl --import server C:\server rootfs.tar.gz --version 1 <nul 2>&1"
if ($LASTEXITCODE) { throw 'WSL import failed' }
New-Item -ItemType Directory "$HOME\.ssh" -Force | Out-Null
ssh-keygen -q -t ed25519 -N '' -f "$HOME\.ssh\wsl_key"
Copy-Item "$HOME\.ssh\wsl_key.pub" key.pub
@"
set -ex
uname -a
export DEBIAN_FRONTEND=noninteractive
printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d; chmod +x /usr/sbin/policy-rc.d
# The setup of systemd fails in WSL 1, and nothing here needs it, so an empty package takes its place.
mkdir -p stub/DEBIAN stub/usr/bin
printf '#!/bin/sh\nexit 0\n' | tee stub/usr/bin/systemd-sysusers > stub/usr/bin/systemd-tmpfiles; chmod 755 stub/usr/bin/*
printf 'Package: systemd\nVersion: 999\nArchitecture: all\nProvides: systemd-sysusers, systemd-tmpfiles, default-logind, logind\nMaintainer: test <test@example.com>\nDescription: empty stand-in\n' > stub/DEBIAN/control
chmod -R go-w stub; cp -r stub /tmp/stub; chmod 755 /tmp/stub/DEBIAN; dpkg-deb -b /tmp/stub /tmp/systemd.deb; dpkg -i /tmp/systemd.deb
apt-get update -qq
apt-get install -y -qq openssh-server curl ca-certificates procps python3-minimal >apt.log 2>&1 || { tail -n 40 apt.log; exit 1; }
curl -fsSLO https://raw.githubusercontent.com/MisterTea/debian-et/6825b00b9cb7d8e68d5da91cd0bb0586bb79ad62/debian-source/pool/main/e/et/et_7.1.1-trixie1_arm64.deb
apt-get install -y -qq ./et_7.1.1-trixie1_arm64.deb >apt.log 2>&1 || { tail -n 40 apt.log; exit 1; }
etserver --version
mkdir -p /srv/w; echo through the tunnel > /srv/w/a.txt
id sshd >/dev/null 2>&1 || useradd -r -d /run/sshd -s /usr/sbin/nologin sshd
ssh-keygen -A
useradd -m -s /bin/bash tester
mkdir -p /home/tester/.ssh /run/sshd
cp key.pub /home/tester/.ssh/authorized_keys
chown -R tester /home/tester/.ssh; chmod 700 /home/tester/.ssh; chmod 600 /home/tester/.ssh/authorized_keys
"@.Replace("`r", '') | ForEach-Object { [IO.File]::WriteAllText("$PWD\setup.sh", $_ + "`n") }
cmd /c "wsl -d server -- bash ./setup.sh <nul 2>&1"
if ($LASTEXITCODE) { throw 'The Linux setup failed' }
# Its question window would cover the pictures.
Set-NetFirewallProfile -All -NotifyOnListen False
# /run is empty again when WSL has restarted in the meantime.
Start-Process wsl -ArgumentList '-d', 'server', '--', 'bash', '-c', '"mkdir -p /run/sshd && exec /usr/sbin/sshd -D -e -p 2222 -o ListenAddress=127.0.0.1"' -WindowStyle Hidden -RedirectStandardError sshd.txt
Start-Process wsl -ArgumentList '-d', 'server', '--', 'etserver', '--port', '2022', '--bindip', '127.0.0.1', '--logtostdout' -WindowStyle Hidden -RedirectStandardOutput etserver.txt -RedirectStandardError etserver-errors.txt
Start-Sleep 8
@"
Host wsltest
  HostName 127.0.0.1
  Port 2222
  User tester
  IdentityFile ~/.ssh/wsl_key
  StrictHostKeyChecking no
  LogLevel ERROR
"@ | Set-Content "$HOME\.ssh\config"
$answer = cmd /c "ssh wsltest `"uname -sm; which etterminal`" <nul 2>&1"; $answer
if ("$answer" -notmatch 'aarch64.*etterminal') { Get-Content sshd.txt, etserver.txt; throw 'ssh does not reach the server' }
# Both servers must still be there after a few seconds.
Start-Sleep 5
foreach ($port in 2222, 2022) {
  $c = [Net.Sockets.TcpClient]::new()
  try { $c.Connect('127.0.0.1', $port); "Port $port answers" } catch { cmd /c "wsl -d server -- ps aux <nul 2>&1"; Get-Content sshd.txt, etserver.txt, etserver-errors.txt; throw "Nothing answers on port $port" } finally { $c.Dispose() }
}
