import os, subprocess, time
subprocess.Popen(
    [os.environ["PRISM_TEST_INSTALLER"], "/VERYSILENT", "/NORESTART", "/NOCANCEL",
     "/LOG=" + os.environ["PRISM_TEST_LOG"]],
    creationflags=subprocess.CREATE_NO_WINDOW,
)
time.sleep(60)
'@ | Set-Content -Path "$tmp\stub.py" -Encoding utf8
python -m PyInstaller --noconfirm --onedir --noconsole --name PrismDesktop `
  --distpath "$tmp\stubdist" --workpath "$tmp\stubbuild" --specpath "$tmp" "$tmp\stub.py" | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Output "::error::Could not build the stand-in app"; exit 1 }

# 3. The update, started by the stand-in
$env:PRISM_TEST_INSTALLER = $inst
$env:PRISM_TEST_LOG = "$tmp\update.log"
Start-Process "$tmp\stubdist\PrismDesktop\PrismDesktop.exe"
$deadline = (Get-Date).AddSeconds(120)
do {
  Start-Sleep -Seconds 2
  $setup = Get-Process | Where-Object { $_.ProcessName -like 'PrismDesktopSetup*' -or $_.ProcessName -like 'is-*' }
  $started = Test-Path "$tmp\update.log"
} while ((-not $started -or $setup) -and (Get-Date) -lt $deadline)
Start-Sleep -Seconds 5

Write-Output '----- installer log -----'
Get-Content "$tmp\update.log" -ErrorAction SilentlyContinue
Write-Output '-------------------------'
$relaunched = Get-Process PrismDesktop -ErrorAction SilentlyContinue |
  Where-Object { $_.Path -and $_.Path.StartsWith($appDir, [StringComparison]::OrdinalIgnoreCase) }
$succeeded = Select-String -Path "$tmp\update.log" -Pattern 'Installation process succeeded' -Quiet -ErrorAction SilentlyContinue
Get-Process PrismDesktop -ErrorAction SilentlyContinue | Stop-Process -Force

if (-not $succeeded) { Write-Output "::error::The in-app update did not finish installing (see the installer log above)"; exit 1 }
if (-not $relaunched) { Write-Output "::error::The update installed but did not relaunch Prism from $appDir"; exit 1 }
Write-Output 'The in-app update installed and relaunched Prism.'
me: Upload Artifact to GitHub Actions Run
es: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
th:
name: PrismDesktop-Windows-${{ matrix.arch }}
path: installer/${{ matrix.setup }}.exe
if-no-files-found: error
retention-days: 5
me: Inspect
: ${{ !cancelled() }}
ell: pwsh
n: |-
python -m pip install -q "git+https://github.com/kim-fung/portwright@v0.11.0"
python -m portwright inspect dist/PrismDesktop
python -m portwright inspect installer/${{ matrix.setup }}.exe
exit 0
me: The project's tests
: ${{ !cancelled() }}
ell: pwsh
v:
QT_QPA_PLATFORM: offscreen
n: |-
python -m pip install -q -r tests/requirements-dev.txt
if ($LASTEXITCODE) { exit 1 }
# Three tests expect Linux or macOS. The job linux runs all of them.
python -m pytest tests/services/test_auto_updater.py tests/test_build_scripts.py -k "not (test_frozen_update_downloads_verifies_and_applies or test_apply_linux_replaces_target_atomically or test_find_appimagetool_uses_local_file_and_makes_it_executable)"
exit $LASTEXITCODE
me: Remove the app and start a Home Assistant stand-in
ell: pwsh
n: |-
@'
"""A small Home Assistant stand-in: one light, one sensor. Writes what it receives to ha.log."""
import json, sys, asyncio
from aiohttp import web, WSMsgType
log = open(sys.argv[1], 'a', buffering=1)
states = {
    'light.kitchen': {'entity_id': 'light.kitchen', 'state': 'off', 'attributes': {'friendly_name': 'Kitchen', 'supported_color_modes': ['onoff']}},
    'sensor.room': {'entity_id': 'sensor.room', 'state': '21.5', 'attributes': {'friendly_name': 'Room', 'unit_of_measurement': '\u00b0C', 'device_class': 'temperature'}},
}
socks = []
def note(*a): print(*a, file=log)
async def rest(q):
    body = await q.text(); note('REST', q.method, q.path, body[:200])
    if q.headers.get('Authorization') != 'Bearer test-token' and '/webhook/' not in q.path: return web.json_response({}, status=401)
    p = q.path
    if p == '/api/states': return web.json_response(list(states.values()))
    if p.startswith('/api/states/'): return web.json_response(states.get(p.split('/')[-1], {}))
    if p == '/api/config': return web.json_response({'version': '2026.12.0', 'location_name': 'Test', 'unit_system': {'temperature': '\u00b0C'}})
    if p == '/api/services': return web.json_response([{'domain': 'light', 'services': {'turn_on': {}, 'turn_off': {}, 'toggle': {}}}])
    if p.startswith('/api/services/'):
        d = json.loads(body or '{}'); e = d.get('entity_id'); e = e[0] if isinstance(e, list) else e
        if e in states:
            s = states[e]; s['state'] = {'turn_on': 'on', 'turn_off': 'off'}.get(p.split('/')[-1], 'off' if s['state'] == 'on' else 'on')
            for ws, i in list(socks): await ws.send_json({'id': i, 'type': 'event', 'event': {'event_type': 'state_changed', 'data': {'entity_id': e, 'new_state': s}}})
        return web.json_response([])
    if p == '/api/mobile_app/registrations': return web.json_response({'webhook_id': 'abc', 'secret': None, 'cloudhook_url': None, 'remote_ui_url': None}, status=201)
    return web.json_response({'message': 'API running.'})
async def sock(q):
    ws = web.WebSocketResponse(); await ws.prepare(q); await ws.send_json({'type': 'auth_required', 'ha_version': '2026.12.0'})
    async for m in ws:
        if m.type != WSMsgType.TEXT: continue
        d = m.json(); note('WS', json.dumps({k: v for k, v in d.items() if k != 'access_token'})[:200])
        t = d.get('type')
        if t == 'auth':
            ok = d.get('access_token') == 'test-token'; note('AUTH', ok); await ws.send_json({'type': 'auth_ok' if ok else 'auth_invalid'}); continue
        if t == 'ping': await ws.send_json({'id': d['id'], 'type': 'pong'}); continue
        if t == 'subscribe_events' and d.get('event_type') == 'state_changed': socks.append((ws, d['id']))
        await ws.send_json({'id': d['id'], 'type': 'result', 'success': True, 'result': list(states.values()) if t == 'get_states' else []})
    socks[:] = [s for s in socks if s[0] is not ws]
    return ws
app = web.Application(); app.router.add_get('/api/websocket', sock); app.router.add_route('*', '/{tail:.*}', rest)
web.run_app(app, host='127.0.0.1', port=8123, print=None)
