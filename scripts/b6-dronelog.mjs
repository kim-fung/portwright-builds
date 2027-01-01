// Uses and measures Open DroneLog on one Windows machine, through the debugging port of its WebView2 page.
// node b6-dronelog.mjs logs <folder> | use <exe> <logs> | bench <arm64 exe> <x64 exe> <logs> <rounds>
import { spawn, execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync, cpSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { basename, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { connect, until, wait } from './b6-p-page.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const results = process.env.RESULTS;
const data = [join(process.env.APPDATA, 'com.drone-logbook'), join(process.env.LOCALAPPDATA, 'com.drone-logbook')];
const clean = async () => { for (const d of data) for (let i = 0; existsSync(d); i++) { try { rmSync(d, { recursive: true, force: true }); } catch (e) { if (i > 40) throw e; await wait(250); } } };
const pick = (folder, filter) => readdirSync(folder).filter(filter).sort().map((f) => join(folder, f));

function machine(file) {
  const b = readFileSync(file);
  return { 0x8664: 'x64', 0xaa64: 'arm64', 0x14c: 'x86' }[b.readUInt16LE(b.readUInt32LE(0x3c) + 4)];
}

// A Litchi CSV with 10 points per second, like a real flight: numbers only depend on the seed.
function litchi(file, seed, minutes) {
  let r = seed * 7919 + 1;
  const rnd = () => (r = (r * 48271) % 2147483647) / 2147483647;
  const start = Date.UTC(2026, 0, 1 + (seed % 300), 9, seed % 60);
  const rows = ['latitude,longitude,altitude(m),ultrasonicHeight(m),speed(m/s),distance(m),satellites,time(millisecond),datetime(utc),datetime(local),flightmode,velocityX(m/s),velocityY(m/s),velocityZ(m/s),pitch,roll,yaw,gimbalPitchRaw,gimbalRollRaw,gimbalYawRaw,remainPowerPercent,voltage(v),currentCurrent,batteryTemperature,Battery_Cell1,Battery_Cell2,Battery_Cell3,Battery_Cell4,uplinkSignalQuality,downlinkSignalQuality,Rc_aileron,Rc_elevator,Rc_throttle,Rc_rudder,istakingphoto,isTakingVideo,isflying,home_latitude,home_longitude,Dronetype,Planename,FlyControllerSerialNumber,BatterySerialNumber'];
  const lat0 = 47 + (seed % 9) / 10, lon0 = 8 + (seed % 7) / 10, n = minutes * 600;
  for (let i = 0; i < n; i++) {
    const a = i / 900, d = 0.004 * Math.sin(Math.PI * i / n), t = new Date(start + i * 100).toISOString().replace('T', ' ').replace('Z', '');
    const f = (x, p = 2) => x.toFixed(p);
    rows.push([f(lat0 + d * Math.sin(a), 7), f(lon0 + d * Math.cos(a), 7), f(60 + 50 * Math.sin(a / 3) + rnd()), f(3 + rnd()), f(8 + 4 * Math.sin(a) + rnd()), f(d * 1e5), 14 + Math.floor(rnd() * 6), i * 100, t, t, 'GPS', f(4 * Math.cos(a) + rnd()), f(4 * Math.sin(a) + rnd()), f(rnd() - 0.5), f(5 * rnd()), f(5 * rnd()), f((a * 57.3) % 360 - 180), f(-300 + 100 * rnd(), 0), 0, f((a * 573) % 3600 - 1800, 0), Math.round(100 - 75 * i / n), f(16.8 - 2 * i / n), f(-8 - 4 * rnd()), f(25 + 15 * i / n), 4150 - Math.round(500 * i / n), 4148 - Math.round(500 * i / n), 4151 - Math.round(500 * i / n), 4149 - Math.round(500 * i / n), 95 + Math.floor(rnd() * 5), 90 + Math.floor(rnd() * 10), f(rnd() * 100 - 50), f(rnd() * 100 - 50), f(rnd() * 100 - 50), f(rnd() * 100 - 50), i % 1200 === 600 ? 1 : 0, i > 600 && i < n - 600 ? 1 : 0, 1, f(lat0, 7), f(lon0, 7), 23, 'Test ' + seed, 'FC' + String(seed).padStart(8, '0'), 'BAT' + String(seed % 5).padStart(7, '0')].join(','));
  }
  writeFileSync(file, rows.join('\n') + '\n');
}

const snapshot = (pid) => JSON.parse(execFileSync('pwsh', ['-NoProfile', '-File', join(here, 'b6-dronelog-memory.ps1'), String(pid)], { encoding: 'utf8' }));
const portOpen = () => fetch('http://127.0.0.1:9222/json').then(() => true, () => false);

// Starts the app and waits until its first page can be used: the loading screen is gone, and the flights are listed.
async function start(exe, flights) {
  if (await portOpen()) throw new Error('The port is still in use');
  const t0 = performance.now();
  const app = spawn(exe, { stdio: 'ignore', cwd: dirname(exe) });
  let tab;
  while (!tab) {
    const tabs = await fetch('http://127.0.0.1:9222/json').then((r) => r.json()).catch(() => []);
    tab = tabs.find((t) => t.type === 'page' && t.url.includes('tauri.localhost'));
    if (!tab) await wait(20);
    if (performance.now() - t0 > 90000) throw new Error('No page after 90 s');
  }
  const opened = performance.now() - t0;
  const page = await connect((t) => t.url.includes('tauri.localhost'));
  const ready = `!!document.querySelector('.support-banner, [data-flight-id], button') && !document.querySelector('.init-progress-bar') && document.querySelectorAll('[data-flight-id]').length >= ${flights ? 1 : 0} && document.body.innerText.includes('Import')`;
  while (!(await page.js(ready).catch(() => false))) { await wait(20); if (performance.now() - t0 > 90000) { await page.picture('error'); throw new Error('Not usable after 90 s: ' + (await page.text()).slice(0, 600)); } }
  return { app, page, pid: app.pid, opened, usable: performance.now() - t0 };
}

async function stop(run) {
  const gone = new Promise((r) => run.app.once('exit', r));
  const t0 = performance.now();
  try { execFileSync('taskkill', ['/PID', String(run.pid)], { stdio: 'ignore' }); } catch {}
  const late = await Promise.race([gone.then(() => false), wait(20000).then(() => true)]);
  if (late) throw new Error('The app did not close within 20 s');
  const ms = performance.now() - t0;
  for (let i = 0; await portOpen(); i++) { if (i > 80) throw new Error('WebView2 did not close'); await wait(250); }
  await wait(1500);
  return ms;
}

const need = async (page, name, args) => { const r = await page.invoke(name, args); if (r.error) throw new Error(`${name}: ${JSON.stringify(r.error)}`); return r.ok; };
// Times a command inside the page, so the debugging connection isn't part of it.
const timed = (page, name, args) => page.js(`(async () => { const t = performance.now(); const v = await window.__TAURI_INTERNALS__.invoke(${JSON.stringify(name)}, ${JSON.stringify(args)}); return { ms: performance.now() - t, ok: v?.success ?? true, message: v?.message ?? '', points: v?.point_count ?? v?.pointCount ?? 0, id: v?.flight_id ?? v?.flightId ?? null }; })()`);

// Everything the app knows about each flight, without ids and times of the import.
async function content(page) {
  const list = [];
  for (const f of await need(page, 'get_flights')) {
    const d = await need(page, 'get_flight_data', { flightId: f.id, maxPoints: 999999999 });
    list.push({ name: f.fileName ?? f.file_name, points: f.pointCount ?? f.point_count, duration: f.durationSecs ?? f.duration_secs, distance: f.totalDistance ?? f.total_distance, height: f.maxAltitude ?? f.max_altitude, tags: (f.tags ?? []).map((t) => t.tag ?? t).sort().join(', '), telemetry: d.telemetry, track: d.track });
  }
  return list.sort((a, b) => a.name.localeCompare(b.name));
}
function differences(a, b) {
  const out = { same: 0, rounding: 0, different: 0, largest: 0, examples: [] };
  const walk = (x, y, path) => {
    if (typeof x === 'number' && typeof y === 'number') {
      if (x === y) return out.same++;
      const rel = Math.abs(x - y) / Math.max(Math.abs(x), Math.abs(y));
      out.largest = Math.max(out.largest, rel);
      if (rel < 1e-9) return out.rounding++;
    } else if (x && y && typeof x === 'object' && typeof y === 'object') {
      for (const k of new Set([...Object.keys(x), ...Object.keys(y)])) walk(x[k], y[k], path + '.' + k);
      return;
    } else if (x === y) return out.same++;
    out.different++;
    if (out.examples.length < 5) out.examples.push(`${path}: ${x} / ${y}`);
  };
  walk(a, b, '');
  return out;
}

async function use(exe, logs) {
  const files = readdirSync(logs);
  await clean();
  let run = await start(exe, false);
  let { page } = run;
  try {
    console.log('Agent:', await page.js('navigator.userAgent'));
    await page.picture('1-first-start');
    await page.js(`localStorage.setItem('syncFolderPath', ${JSON.stringify(logs)}); window.dispatchEvent(new CustomEvent('syncFolderChanged'))`);
    if (!(await page.js(`[...document.querySelectorAll('button')].some((b) => b.textContent.trim() === 'Sync')`))) { await page.click('button', 'Import'); await wait(1000); }
    await page.js(`[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Sync').click()`);
    // With his shared key the app waits 5 seconds between files.
    await until(`${files.length} flights, imported with the Sync button`, async () => (await need(page, 'get_flights')).length === files.length, 60 + files.length * 8);
    await until('all flights in the list', async () => (await page.js(`document.querySelectorAll('[data-flight-id]').length`)) >= Math.min(files.length, 8));
    await page.picture('2-imported');
    const flights = await need(page, 'get_flights');
    for (const f of flights) console.log(JSON.stringify(f));
    const big = flights.sort((a, b) => (b.pointCount ?? b.point_count) - (a.pointCount ?? a.point_count))[0];
    await page.js(`[...document.querySelectorAll('button')].find((b) => b.textContent.trim() === 'Flights').click()`);
    await wait(1000);
    await page.js(`document.querySelector('[data-flight-id="${big.id}"]').click()`);
    await until('map and charts of the flight, not the overview', async () => { const t = await page.text(); return !t.includes('Total Flights') && /altitude/i.test(t) && (await page.js(`document.querySelectorAll('canvas').length`)) >= 2; });
    await wait(6000);
    await page.picture('3-flight');
    console.log('Page:', (await page.text()).slice(0, 1500));
    const before = createHash('sha256').update(JSON.stringify(await content(page))).digest('hex');
    console.log('Closed in', Math.round(await stop(run)), 'ms');
    run = await start(exe, true); page = run.page;
    await wait(4000);
    await page.picture('4-after-restart');
    const after = createHash('sha256').update(JSON.stringify(await content(page))).digest('hex');
    if (before !== after) throw new Error('The flights changed after the restart');
    console.log(`OK: ${files.length} flights with the same data after a restart`);
    await stop(run);
  } catch (error) {
    await page.picture('error').catch(() => {});
    console.log('Page:', (await page.text().catch(() => '')).slice(0, 1500));
    throw error;
  }
}

async function measure(exe, logs, keep) {
  const one = {};
  await clean();
  let run = await start(exe, false);
  one.firstStart = run.usable;
  const cpu0 = snapshot(run.pid).app.cpu;
  const group = async (files) => { let ms = 0, points = 0; for (const f of files) { const r = await timed(run.page, 'import_log', { filePath: f }); if (!r.ok) throw new Error(`${basename(f)}: ${r.message}`); ms += r.ms; points += r.points; } return { ms, points }; };
  const dji = await group(pick(logs, (f) => f.endsWith('.txt')));
  const large = await group([join(logs, 'large.csv')]);
  const many = await group(pick(logs, (f) => /^many-/.test(f)));
  Object.assign(one, { importDji: dji.ms, importLarge: large.ms, importMany: many.ms, points: [dji.points, large.points, many.points] });
  const s = snapshot(run.pid);
  Object.assign(one, { importCpu: (s.app.cpu - cpu0) * 1000, memoryAfterImport: s.app.private, totalAfterImport: s.app.private + s.web.private });
  await stop(run);
  run = await start(exe, true);
  Object.assign(one, { page: run.opened, start: run.usable });
  await wait(10000);
  const idle = snapshot(run.pid);
  Object.assign(one, { memoryIdle: idle.app.private, memoryIdleSet: idle.app.set, totalIdle: idle.app.private + idle.web.private, machines: idle.machines });
  const flights = await need(run.page, 'get_flights');
  const big = flights.sort((a, b) => (b.pointCount ?? b.point_count) - (a.pointCount ?? a.point_count))[0];
  const median = async (name, args) => { const t = []; for (let i = 0; i < 5; i++) t.push((await timed(run.page, name, args)).ms); return t.sort((a, b) => a - b)[2]; };
  one.openFlight = await median('get_flight_data', { flightId: big.id, maxPoints: 5000 });
  one.overview = await median('get_overview_stats', {});
  if (keep) { one.content = await content(run.page); await run.page.picture(keep); }
  await stop(run);
  return one;
}

const names = { start: ['Start until the flight list is shown', 'ms'], firstStart: ['First start with an empty library', 'ms'], importDji: ['Import 11 real DJI logs', 'ms'], importLarge: ['Import one 45-minute CSV log', 'ms'], importMany: ['Import 50 CSV logs of 15 minutes', 'ms'], importCpu: ['CPU time of the app for all imports', 'ms'], openFlight: ['Load the 45-minute flight', 'ms'], overview: ['Load the overview', 'ms'], memoryIdle: ['Memory of the app (private), 10 s after start', 'MB'], memoryIdleSet: ['Memory of the app (private working set), 10 s after start', 'MB'], totalIdle: ['Memory with WebView2 (private), 10 s after start', 'MB'], memoryAfterImport: ['Memory of the app (private), after the imports', 'MB'], totalAfterImport: ['Memory with WebView2 (private), after the imports', 'MB'] };
const middle = (a) => { const s = [...a].sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

async function bench(arm, x64, logs, rounds) {
  const apps = { arm64: arm, x64 };
  for (const [k, v] of Object.entries(apps)) if (machine(v) !== k) throw new Error(`${v} is ${machine(v)}`);
  const all = { arm64: [], x64: [] }, warm = {}, kept = {};
  for (const k of ['x64', 'arm64']) { const m = await measure(apps[k], logs, 'bench-' + k); kept[k] = m.content; delete m.content; warm[k] = m; console.log('warm-up', k, JSON.stringify(m)); }
  const d = differences(kept.arm64, kept.x64);
  console.log('Data of all flights, Arm64 and x64:', JSON.stringify(d));
  for (let i = 0; i < rounds; i++) for (const k of i % 2 ? ['x64', 'arm64'] : ['arm64', 'x64']) { const m = await measure(apps[k], logs); all[k].push(m); console.log(i + 1, k, JSON.stringify(m)); }
  writeFileSync(join(results, 'bench.json'), JSON.stringify({ warm, all, d }, null, 1));
  const rows = ['| | x64, emulated: median (range) | Arm64: median (range) | Arm64 / x64 | Runs where Arm64 was better |', '| --- | --- | --- | --- | --- |'];
  for (const [key, [title, unit]] of Object.entries(names)) {
    const v = (k) => all[k].map((m) => m[key]), show = (a) => `${Math.round(middle(a))} (${Math.round(Math.min(...a))}-${Math.round(Math.max(...a))}) ${unit}`;
    const a = v('arm64'), x = v('x64');
    rows.push(`| ${title} | ${show(x)} | ${show(a)} | ${(middle(a) / middle(x)).toFixed(2)} | ${a.filter((n, i) => n < x[i]).length} of ${a.length} |`);
  }
  rows.push('', `Imported points: ${all.arm64[0].points.join(', ')}. Flight data compared: ${d.same} values equal, ${d.rounding} differ by rounding, ${d.different} differ.`);
  console.log(rows.join('\n'));
  if (process.env.GITHUB_STEP_SUMMARY) writeFileSync(process.env.GITHUB_STEP_SUMMARY, rows.join('\n') + '\n', { flag: 'a' });
  if (d.different) throw new Error('Arm64 and x64 read different data');
}

const [mode, ...args] = process.argv.slice(2);
if (results) mkdirSync(results, { recursive: true });
if (mode === 'logs') { mkdirSync(args[0], { recursive: true }); litchi(join(args[0], 'large.csv'), 999, 45); for (let i = 1; i <= 50; i++) litchi(join(args[0], `many-${String(i).padStart(2, '0')}.csv`), i, 15); }
if (mode === 'use') await use(args[0], args[1]);
if (mode === 'bench') await bench(args[0], args[1], args[2], Number(args[3]));
process.exit(0);
