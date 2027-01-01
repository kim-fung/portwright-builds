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
