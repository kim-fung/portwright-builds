"""Installs HASS.Agent and uses the client and the satellite service through a small MQTT broker on this machine.

usage: b8-hass-agent.py <arm64|x64|x86> <folder for the results> <installer>...
Several installers are installed one after the other, to test an update.
"""
import http.server
import json
import os
import pathlib
import queue
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import uuid

arch, out, installers = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3:]
out.mkdir(parents=True, exist_ok=True)
client = pathlib.Path(os.environ['LOCALAPPDATA']) / 'HASS.Agent' / 'Client'
service = pathlib.Path(os.environ['ProgramFiles(x86)' if arch == 'x86' else 'ProgramW6432']) / 'HASS.Agent Satellite Service' / 'Service'
messages, sockets, pages = {}, {}, []


# ---- MQTT 3.1.1, only what this test needs
def packet(kind, body):
    n, size = len(body), b''
    while True:
        n, d = divmod(n, 128)
        size += bytes([d | (128 if n else 0)])
        if not n:
            return bytes([kind]) + size + body


def serve(s):
    topics = set()
    f = s.makefile('rb')
    try:
        while head := f.read(1):
            n = shift = 0
            while True:
                b = f.read(1)[0]
                n |= (b & 127) << shift
                shift += 7
                if b < 128:
                    break
            body, kind = f.read(n), head[0] >> 4
            if kind == 1:
                size = struct.unpack('>H', body[10:12])[0]
                sockets[body[12:12 + size].decode()] = (s, topics)
                s.sendall(packet(0x20, b'\0\0'))
            elif kind == 3:
                size, qos = struct.unpack('>H', body[:2])[0], head[0] >> 1 & 3
                topic, rest = body[2:2 + size].decode(), body[2 + size:]
                if qos:
                    s.sendall(packet(0x40 if qos == 1 else 0x50, rest[:2]))
                    rest = rest[2:]
                messages.setdefault(topic, []).append(rest)
            elif kind == 6:
                s.sendall(packet(0x70, body[:2]))
            elif kind in (8, 10):
                i, count = 2, 0
                while i < len(body):
                    size = struct.unpack('>H', body[i:i + 2])[0]
                    name = body[i + 2:i + 2 + size].decode()
                    topics.add(name) if kind == 8 else topics.discard(name)
                    i += 2 + size + (kind == 8)
                    count += 1
                s.sendall(packet(0x90, body[:2] + b'\0' * count) if kind == 8 else packet(0xB0, body[:2]))
            elif kind == 12:
                s.sendall(packet(0xD0, b''))
            elif kind == 14:
                break
    except OSError:
        pass
    s.close()


def publish(topic, payload):
    sent = 0
    for s, topics in list(sockets.values()):
        if topic in topics:
            s.sendall(packet(0x30, struct.pack('>H', len(topic)) + topic.encode() + payload.encode()))
            sent += 1
    print(f'sent to {sent} client(s): {topic} {payload}')
    return sent


broker = socket.create_server(('127.0.0.1', 1883))
threading.Thread(target=lambda: [threading.Thread(target=serve, args=(broker.accept()[0],), daemon=True).start() for _ in iter(int, 1)], daemon=True).start()


class Page(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        pages.append(self.path)
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.end_headers()
        self.wfile.write(b'<body style="background:#cfe"><h1>A page in the web view</h1><script>fetch("/script-ran")</script>')


threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1', 8123), Page).serve_forever, daemon=True).start()


# ---- install
def machine(exe):
    b = exe.read_bytes()
    return {0xAA64: 'arm64', 0x8664: 'x64', 0x14C: 'x86'}[struct.unpack_from('<H', b, struct.unpack_from('<I', b, 60)[0] + 4)[0]]


def quiet(*args):
    return subprocess.run(args, capture_output=True, text=True, errors='replace')


def picture(name):
    quiet('powershell', '-NoProfile', '-Command', f"""Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [Windows.Forms.SystemInformation]::VirtualScreen; $i = New-Object Drawing.Bitmap $b.Width, $b.Height
[Drawing.Graphics]::FromImage($i).CopyFromScreen($b.Location, [Drawing.Point]::Empty, $b.Size); $i.Save('{(out / name).resolve()}')""")


def stop():
    quiet('taskkill', '/f', '/im', 'HASS.Agent.exe')
    quiet('net', 'stop', 'hass.agent.svc')
    time.sleep(3)


sensors = {
    'AudioSensors': {}, 'BatterySensors': {}, 'DisplaySensors': {}, 'NetworkSensors': {}, 'StorageSensors': {}, 'WindowsUpdatesSensors': {}, 'PrintersSensors': {},
    'ActiveWindowSensor': {}, 'CpuLoadSensor': {}, 'CurrentClockSpeedSensor': {}, 'CurrentVolumeSensor': {}, 'DummySensor': {}, 'GpuLoadSensor': {}, 'LastActiveSensor': {},
    'LastBootSensor': {}, 'LoggedUserSensor': {}, 'LoggedUsersSensor': {}, 'MemoryUsageSensor': {}, 'MicrophoneActiveSensor': {}, 'SessionStateSensor': {}, 'WebcamActiveSensor': {},
    'UserNotificationStateSensor': {}, 'ActiveDesktopSensor': {}, 'AccentColorSensor': {}, 'BluetoothDevicesSensor': {}, 'SerialPortsSensor': {}, 'ScreenshotSensor': {'Query': '0'},
    'NamedWindowSensor': {'WindowName': 'HASS'}, 'ProcessActiveSensor': {'Query': 'explorer'}, 'ServiceStateSensor': {'Query': 'Schedule'},
    'PerformanceCounterSensor': {'Category': 'Memory', 'Counter': 'Available MBytes'}, 'WmiQuerySensor': {'Query': 'SELECT Caption FROM Win32_OperatingSystem'},
    'PowershellSensor': {'Query': '$env:PROCESSOR_ARCHITECTURE'},
}
in_service = ['CpuLoadSensor', 'MemoryUsageSensor', 'LastBootSensor', 'LoggedUsersSensor', 'StorageSensors', 'NetworkSensors', 'AudioSensors', 'WindowsUpdatesSensors', 'PowershellSensor',
              'PerformanceCounterSensor', 'WmiQuerySensor', 'ServiceStateSensor']
marks = {k: pathlib.Path(os.environ['PUBLIC']) / f'{k}.txt' for k in ('client-cmd', 'client-ps', 'service-cmd')}


def sensor(prefix, kind):
    return {'Type': kind, 'Id': str(uuid.uuid4()), 'Name': f'{prefix} {kind}', 'EntityName': f'{prefix}_{kind}', 'UpdateInterval': 10, **sensors[kind]}


def command(name, kind, text):
    return {'Type': kind, 'Id': str(uuid.uuid4()), 'Name': name, 'EntityName': name.replace('-', '_'), 'EntityType': 'Button', 'Command': text}


def write(folder, files):
    (folder / 'config').mkdir(exist_ok=True)
    for name, data in files.items():
        (folder / 'config' / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')


def install(installer):
    print(f'##[group]Install {installer}', flush=True)
    p = subprocess.run([installer, '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/LOG'], timeout=900)
    for log in sorted(pathlib.Path(os.environ['TEMP']).glob('Setup Log*.txt')):
        text = log.read_text(encoding='utf-8', errors='replace')
        print('\n'.join(l for l in text.splitlines() if any(w in l for w in ('ownload', 'dotnet', 'Exit code', 'exit code', 'architecture', 'rror', 'Filename:', 'succeeded'))))
        log.unlink()
    print('##[endgroup]')
    print('exit', p.returncode, '- client:', machine(client / 'HASS.Agent.exe') if client.exists() else 'none', '- service:', machine(service / 'HASS.Agent.Satellite.Service.exe') if service.exists() else 'none', flush=True)
    print(quiet('sc', 'query', 'hass.agent.svc').stdout)


def configure():
    write(client, {
        'appsettings': {'OnboardingStatus': 9, 'DeviceName': 'test-pc', 'CheckForUpdates': False, 'MqttAddress': '127.0.0.1', 'MqttClientId': 'client', 'EnableStateNotifications': False,
                        'TrayIconShowWebView': False, 'NotificationsEnabled': True, 'MediaPlayerEnabled': True, 'HassUri': 'http://127.0.0.1:8123'},
        'sensors': [sensor('c', k) for k in sensors],
        'commands': [command('client-cmd', 'CustomCommand', f'echo done> {marks["client-cmd"]}'), command('client-ps', 'PowershellCommand', f"'done' | Set-Content {marks['client-ps']}"),
                     command('client-web', 'WebViewCommand', json.dumps({'Url': 'http://127.0.0.1:8123/page', 'Width': 500, 'Height': 300}))]})
    write(service, {
        'servicesettings': {'DeviceName': 'test-pc-satellite'}, 'servicemqttsettings': {'MqttAddress': '127.0.0.1', 'MqttClientId': 'service'},
        'sensors': [sensor('s', k) for k in in_service], 'commands': [command('service-cmd', 'CustomCommand', f'whoami> {marks["service-cmd"]}')]})


def use(name):
    """Starts both, sends the commands, waits for the sensors. Returns what is missing."""
    messages.clear(), pages.clear()
    for m in marks.values():
        m.unlink(missing_ok=True)
    for folder in (client, service):
        shutil.rmtree(folder / 'logs', ignore_errors=True)
    print(quiet('sc', 'start', 'hass.agent.svc').stdout)
    app = subprocess.Popen([str(client / 'HASS.Agent.exe')], cwd=client)
    end, sent, missing = time.time() + 420, set(), ['everything']
    while time.time() < end and missing and app.poll() is None:
        time.sleep(5)
        states = {t: m[-1] for t, m in messages.items() if t.endswith('/state')}
        for t, m in list(messages.items()):
            if t.endswith('/config') and m[-1]:
                c = {k.lower(): v for k, v in json.loads(m[-1]).items()}
                topic = c.get('command_topic')
                if topic and topic not in sent and any(topic in topics for _, topics in sockets.values()):
                    sent.add(topic)
                    publish(topic, 'ON')
        note = 'hass.agent/notifications/test-pc'
        if note not in sent and any(note in topics for _, topics in list(sockets.values())) and time.time() > end - 380:
            sent.add(note)
            publish(note, json.dumps({'title': 'Title of the test', 'message': 'Gärten und 庭'}))
        seen = ' '.join(states).lower()
        missing = [f'c_{k}' for k in sensors if f'c_{k}'.lower() not in seen] + [f's_{k}' for k in in_service if f's_{k}'.lower() not in seen]
        missing += [k for k, m in marks.items() if not m.exists() or not m.stat().st_size] + ([] if '/script-ran' in pages else ['web view'])
        missing += [] if note in sent else ['notification']
    time.sleep(10)
    print('client:', 'running' if app.poll() is None else f'ended with {app.returncode}')
    picture(f'{name}.png')
    print('\n'.join(f'{t} = {m[-1][:150].decode(errors="replace") if b"PNG" not in m[-1][:8] else "a picture"}' for t, m in sorted(messages.items()) if t.endswith(('/state', 'availability', '/attributes')) or t.startswith('hass.agent')))
    for k, m in marks.items():
        print(k, '->', m.read_text(errors='replace').strip() if m.exists() else 'nothing')
    logs = ''
    for folder in (client, service):
        for log in sorted((folder / 'logs').glob('*.log')):
            text = log.read_text(encoding='utf-8', errors='replace')
            logs += text
            shutil.copy(log, out / f'{name}-{log.name}')
            print(f'##[group]{log.name}\n{text}\n##[endgroup]')
    print(f'{name}: missing:', missing, flush=True)
    if app.poll() is not None:
        for line in quiet('powershell', '-NoProfile', '-Command', "Get-WinEvent -FilterHashtable @{LogName='Application'; StartTime=(Get-Date).AddMinutes(-8)} | Where-Object ProviderName -in '.NET Runtime','Application Error' | Select-Object -First 4 | ForEach-Object Message").stdout.splitlines():
            print('  event:', line)
    stop()
    return missing, logs, {t: m[-1].decode(errors='replace') for t, m in messages.items()}


results = {}
for n, installer in enumerate(installers):
    install(installer)
    stop()
    if not n:
        configure()
    results = use(f'{n + 1}-{pathlib.Path(installer).stem}')
missing, logs, last = results

# The steps above run with administrator rights, and Windows shows no notifications for such an app. Try one without.
shutil.rmtree(client / 'logs', ignore_errors=True)
messages.clear()
quiet('icacls', str(client), '/grant', 'Users:(OI)(CI)M', '/t', '/q')
quiet('runas', '/trustlevel:0x20000', str(client / 'HASS.Agent.exe'))
note = 'hass.agent/notifications/test-pc'
for _ in range(24):
    time.sleep(5)
    if 'homeassistant/sensor/test-pc/availability' in messages and any(note in topics for _, topics in list(sockets.values())):
        break
time.sleep(20)
publish(note, json.dumps({'title': 'Title of the test', 'message': 'Gärten und 庭'}))
time.sleep(4)
picture('notification.png')
time.sleep(4)
print('Without administrator rights:')
for log in (client / 'logs').glob('*.log'):
    print('\n'.join(l for l in log.read_text(encoding='utf-8', errors='replace').splitlines() if 'NOTIFIER' in l or '[MAIN]' in l or '[FTL]' in l))
stop()

assert machine(client / 'HASS.Agent.exe') == machine(service / 'HASS.Agent.Satellite.Service.exe') == arch
seen = [v for t, v in last.items() if 'powershellsensor' in t.lower() and t.endswith('/state')]
print('PowerShell started by the app says', seen)
errors = [l for l in logs.splitlines() if '[FTL]' in l or 'BadImageFormat' in l or 'DllNotFound' in l or '[WUPDATE]' in l]
print('\n'.join(errors) or 'No fatal line in the logs')
(out / 'summary.json').write_text(json.dumps({'missing': missing, 'errors': errors, 'topics': sorted(last)}, indent=1))
# GitHub's machines have no sound device
assert set(missing) <= {'c_AudioSensors', 's_AudioSensors'}, missing
assert '[WUPDATE]' not in logs and 'BadImageFormat' not in logs and 'DllNotFound' not in logs
print('PASS')
