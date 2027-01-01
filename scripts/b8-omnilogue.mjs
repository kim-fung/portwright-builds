// For tests only. Uses an installed Omnilogue: shows a small Claude Code conversation, then updates the app from a local stand-in for the release page.
import { spawn, execFileSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { connect, sleep } from './b8-cdp.mjs';

const [exe, out, latest, files, target] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
let failed = false, ui;
const check = (name, ok, more = '') => { console.log(`${ok ? 'ok      ' : 'FAILED  '}${name}`, more); if (!ok) failed = true; };

// Two sessions in the format of Claude Code
const cwd = path.join(os.homedir(), 'demo-project'), folder = path.join(os.homedir(), '.claude', 'projects', cwd.replace(/[^A-Za-z0-9]/g, '-'));
fs.mkdirSync(folder, { recursive: true }); fs.mkdirSync(cwd, { recursive: true });
for (const [n, question, answer] of [[1, 'How do I sort a list in Python?', 'Use sorted(items) for a new list, or items.sort() to sort in place.'], [2, 'What is a semaphore?', 'A semaphore limits how many tasks can use something at the same time.']]) {
  const sessionId = `00000000-0000-4000-8000-00000000000${n}`, line = (i, rest) => JSON.stringify({ uuid: `10000000-0000-4000-8000-0000000000${n}${i}`, parentUuid: i > 1 ? `10000000-0000-4000-8000-0000000000${n}${i - 1}` : null, sessionId, cwd, version: '2.1.0', userType: 'external', isSidechain: false, timestamp: `2026-12-3${n - 1}T10:00:0${i}.000Z`, ...rest });
  fs.writeFileSync(path.join(folder, sessionId + '.jsonl'), [
    line(1, { type: 'user', message: { role: 'user', content: question } }),
    line(2, { type: 'assistant', message: { id: 'msg_' + n, type: 'message', role: 'assistant', model: 'claude-opus-4-5', content: [{ type: 'text', text: answer }], stop_reason: 'end_turn', usage: { input_tokens: 1000, output_tokens: 200, cache_creation_input_tokens: 0, cache_read_input_tokens: 0 } } }),
  ].join('\n') + '\n');
}

// The stand-in for the release page: the latest.json that the workflow step made, with a higher version and local addresses
const asked = [], manifest = JSON.parse(fs.readFileSync(latest));
manifest.version = '99.0.0';
for (const p of Object.values(manifest.platforms)) p.url = 'http://127.0.0.1:8123/' + p.url.split('/').pop();
http.createServer((q, s) => {
  asked.push(q.url);
  if (q.url === '/latest.json') return s.writeHead(200, { 'content-type': 'application/json' }).end(JSON.stringify(manifest));
  const wanted = decodeURIComponent(q.url.slice(1)), suffix = wanted.match(/_[^_]+-setup\.exe$/)?.[0];
  const file = suffix && fs.readdirSync(files).find(f => f.endsWith(suffix));
  if (!file) return s.writeHead(404).end();
  s.writeHead(200, { 'content-length': fs.statSync(path.join(files, file)).size }); fs.createReadStream(path.join(files, file)).pipe(s);
}).listen(8123, '127.0.0.1');

const invoke = (command, args = {}) => ui.run(`window.__TAURI_INTERNALS__.invoke(${JSON.stringify(command)}, ${JSON.stringify(args)})`);
const text = () => ui.run('document.body.innerText');
const clickText = (t, role = '*') => ui.click(`[...document.querySelectorAll(${JSON.stringify(role)})].filter(e => e.textContent.includes(${JSON.stringify(t)}) && e.getBoundingClientRect().width).at(-1)`, t);
spawn(exe, { stdio: 'ignore', detached: true }).unref();
try {
  ui = await connect();
  console.log(await ui.run('navigator.userAgent'));
  await ui.until("document.body.innerText.includes('demo-project') || document.body.innerText.includes('demo')", 90, 'the project in the list').catch(async e => { console.log((await text()).slice(0, 1500)); throw e; });
  await ui.picture(out + '/1-projects.png');
  check('The project is listed', true);
  const projects = await invoke('scan_projects', { claudePath: path.join(os.homedir(), '.claude') });
  check('The app reads both sessions', projects.length === 1 && projects[0].session_count === 2, JSON.stringify(projects).slice(0, 300));
  await ui.run("document.querySelectorAll('[role=dialog] button').forEach(b => /close|skip|got it|later/i.test(b.textContent + (b.ariaLabel ?? '')) && b.click())");
  await clickText('demo-project'); await sleep(3000); await ui.picture(out + '/2-sessions.png');
  await clickText('semaphore').catch(() => clickText('sort a list')); await sleep(4000); await ui.picture(out + '/3-messages.png');
  const shown = await text();
  check('The conversation is shown', shown.includes('limits how many tasks') || shown.includes('to sort in place'), shown.slice(0, 200).replace(/\s+/g, ' '));
  const update = await invoke('plugin:updater|check', {});
  check('The app finds the update', update?.version === '99.0.0', JSON.stringify(update ?? null).slice(0, 200));
  const before = fs.statSync(exe).mtimeMs, old = execFileSync('powershell', ['-Command', '(Get-Process claude-code-history-viewer).Id -join ","']).toString().trim();
  ui.run(`(async () => { const c = window.__TAURI_INTERNALS__; window.updateError = null; try { await c.invoke('plugin:updater|download_and_install', { rid: ${update.rid}, onEvent: '__CHANNEL__:' + c.transformCallback(() => {}) }); } catch (e) { window.updateError = String(e); } })()`).catch(() => {});
  await sleep(45000);
  const setup = asked.filter(a => a.endsWith('.exe')); console.log('The app asked for:', [...new Set(asked)].join(', '));
  check(`It downloads only the ${target} installer`, setup.length > 0 && setup.every(a => a.endsWith(`_${target}-setup.exe`)));
  const now = execFileSync('powershell', ['-Command', '(Get-Process claude-code-history-viewer -ErrorAction SilentlyContinue).Id -join ","']).toString().trim();
  check('The installer ran: the app was closed and started again', old !== now && now !== '', `process ${old} -> ${now}, file ${new Date(before).toISOString()} -> ${new Date(fs.statSync(exe).mtimeMs).toISOString()}`);
} catch (e) { failed = true; console.log('FAILED  ', e.message); await ui?.picture(out + '/failed.png').catch(() => {}); }
console.log(ui?.problems.slice(-10));
process.exit(failed ? 1 : 0);
