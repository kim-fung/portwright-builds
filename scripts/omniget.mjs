// Use OmniGet's own window like a person would: skip the welcome screens, enter a link, click Download.
import { writeFileSync, readdirSync, statSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';
mkdirSync('pictures', { recursive: true });
let tab;
for (let i = 0; i < 60 && !tab; i++) {
  await wait(2000);
  const tabs = await fetch('http://127.0.0.1:9222/json').then((r) => r.json()).catch((e) => { if (i % 15 === 0) console.log('no connection:', e.cause?.code ?? e.message); return []; });
  if (i % 15 === 0) console.log('pages:', tabs.map((t) => `${t.type} ${t.url}`));
  tab = tabs.find((t) => t.type === 'page' && /tauri\.localhost\/?($|[?#])/.test(t.url)) ?? tabs.find((t) => t.type === 'page' && t.url.includes('tauri.localhost'));
}
if (!tab) throw new Error('The window did not open its page.');
console.log('page', tab.url, '|', tab.title);
const ws = new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((r) => (ws.onopen = r));
let n = 0;
const ask = (method, params = {}) => new Promise((r) => { const id = ++n; const h = (e) => { const m = JSON.parse(e.data); if (m.id === id) { ws.removeEventListener('message', h); r(m.result ?? m); } }; ws.addEventListener('message', h); ws.send(JSON.stringify({ id, method, params })); });
const js = async (expression) => (await ask('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result?.value;
let shot = 0;
const picture = async (name) => { const p = await ask('Page.captureScreenshot'); if (p.data) writeFileSync(`pictures/${++shot}-${name}.png`, Buffer.from(p.data, 'base64')); };
const text = () => js("document.body.innerText.replace(/\\s*\\n\\s*/g, ' | ').slice(0, 900)");
const visible = "[...document.querySelectorAll('button')].filter((b) => b.offsetParent && !b.disabled)";
const click = (words) => js(`(() => { const b = ${visible}.find((b) => ${words}.test((b.innerText || b.ariaLabel || '').trim())); if (b) b.click(); return b ? (b.innerText || b.ariaLabel).trim() : null; })()`);
console.log('app processor:', await js("navigator.userAgent"));
await wait(8000);
await picture('start');
console.log('start:', await text());
for (let i = 0; i < 8; i++) {
  const hit = await click('/^(skip|skip setup|i understand|i agree|agree|accept|got it|continue|close|not now)/i');
  if (!hit) break;
  console.log('clicked', hit);
  await wait(2500);
}
await picture('home');
const install = await click('/^install now/i');
console.log('install FFmpeg:', install);
for (let i = 0; i < 60 && install && (await js("/FFmpeg . Missing/.test(document.body.innerText)")); i++) await wait(3000);
console.log('FFmpeg still missing:', await js("/FFmpeg . Missing/.test(document.body.innerText)"));
const invoke = (name, args) => js(`window.__TAURI_INTERNALS__.invoke('${name}', ${JSON.stringify(args ?? {})}).then((v) => JSON.stringify(v), (e) => 'error ' + (e.message ?? JSON.stringify(e)))`);
for (const [name, force] of [['yt-dlp', false], ['yt-dlp', true], ['FFmpeg', false], ['FFmpeg', true], ['FFmpeg', true]]) {
  const from = Date.now();
  const answer = await invoke('install_dependency', { name, force });
  console.log(`INSTALL ${name}${force ? ' again' : ''} after ${Math.round((Date.now() - from) / 1000)}s:`, answer);
}
console.log('TOOLS', await invoke('check_dependencies'));
const tunnel = async (what) => { const a = await invoke(what); try { const s = JSON.parse(a); return `${s.state} ${s.error ?? ''} link: ${!!s.url}`; } catch { return a; } };
console.log('TUNNEL start', await tunnel('connect_tunnel_start'));
for (let i = 0; i < 30 && /^(downloading|starting)/.test(await tunnel('connect_tunnel_status')); i++) await wait(2000);
console.log('TUNNEL status', await tunnel('connect_tunnel_status'));
console.log('TUNNEL stop', await tunnel('connect_tunnel_stop'));
console.log('home:', await text());
const roots = [join(process.env.USERPROFILE, 'Downloads'), join(process.env.USERPROFILE, 'Videos'), join(process.env.USERPROFILE, 'Desktop'), join(process.env.USERPROFILE, 'Documents')];
const files = () => roots.flatMap((root) => { try { return readdirSync(root, { recursive: true, withFileTypes: true }).filter((f) => f.isFile()).map((f) => join(f.parentPath, f.name)); } catch { return []; } });
let good = 0;
const links = process.argv.slice(2);
for (const [index, entry] of links.entries()) {
  const audio = entry.startsWith('audio:');
  const link = entry.replace(/^audio:/, '');
  console.log('\n====', entry);
  const before = new Set(files());
  await js("location.pathname === '/' || document.querySelector('a[href=\"/\"]')?.click()");
  await wait(3000);
  await js("(() => { const i = document.querySelector('.url-input'); i.focus(); i.select(); })()");
  await ask('Input.insertText', { text: link });
  if (audio) {
    let mode = null;
    for (let i = 0; i < 60 && !mode; i++) { await wait(2000); mode = await js("(() => { document.querySelectorAll('details.options-panel').forEach((d) => (d.open = true)); const b = [...document.querySelectorAll('button[aria-pressed]')].find((b) => b.offsetParent && /audio/i.test(b.innerText)); if (b) { b.click(); return b.innerText.trim(); } })()"); }
    console.log('MODE', mode);
    await wait(1500);
    await picture(`audio-${index}`);
  }
  let clicked = null;
  for (let i = 0; i < 90 && !clicked; i++) {
    await wait(2000);
    clicked = await js("(() => { const b = [...document.querySelectorAll('.download-primary-btn')].find((b) => b.offsetParent && !b.disabled && /download/i.test(b.innerText)); if (b) { b.click(); return b.innerText.trim(); } })()");
    if (i === 10 || i === 45) { await picture(`waiting-${index}`); console.log('waiting:', await text()); }
  }
  console.log('clicked:', clicked);
  if (!clicked) await click('/^(retry|try again)/i');
  let done = null, last = '';
  const started = Date.now();
  for (let i = 0; i < 50 && !done; i++) {
    await wait(3000);
    const now = files().filter((f) => !before.has(f) && (!audio || /\.(mp3|m4a|aac|opus|ogg|oga|flac|wav)$/i.test(f)) && !/\.(part|ytdl|tmp|temp|json|omniget\w*)$/i.test(f) && statSync(f).size > 100_000);
    const key = now.map((f) => `${f} ${statSync(f).size}`).join();
    if (key && key === last) done = now;
    last = key;
    if (!key && i > 3 && await js("/\\b1 failed/.test(document.body.innerText) && !/downloading/.test(document.body.innerText)")) break;
  }
  await js("document.querySelector('a[href^=\"/downloads\"]')?.click()");
  await wait(2500);
  await picture(`after-${index}`);
  console.log('downloads page:', await js("(document.querySelector('main') ?? document.body).innerText.replace(/\\s*\\n\\s*/g, ' | ').slice(0, 900)"));
  await click('/^(dismiss notice|clear (finished|failed|all))/i');
  if (done) { good++; for (const f of done) console.log('FILE', f, statSync(f).size, `${Math.round((Date.now() - started) / 1000)}s`); } else console.log('NO FILE, unfinished parts:', files().filter((f) => !before.has(f)).length);
}
writeFileSync('files.txt', files().filter((f) => /\.(mp4|webm|mkv|mov)$/i.test(f)).join('\n'));
ws.close();
console.log(`\n${good} of ${links.length} downloads finished`);
process.exit(good === links.length ? 0 : 1);
