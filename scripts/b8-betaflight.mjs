// For tests only. Uses an installed Betaflight App: native calls for serial ports, USB and the network, then the app's virtual flight controller and its tabs.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import { connect, sleep, withText } from './b8-cdp.mjs';

const [exe, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const app = spawn(exe, { stdio: 'ignore' });
let failed = false, ui;
const check = (name, ok, more = '') => { console.log(`${ok ? 'ok      ' : 'FAILED  '}${name}`, more); if (!ok) failed = true; };
try {
  ui = await connect();
  await ui.until("document.querySelector('.sidebar-connect')", 60, 'the connect button');
  console.log(await ui.run('navigator.userAgent'));
  for (const command of ['plugin:serialplugin|available_ports']) {
    const r = await ui.run(`window.__TAURI_INTERNALS__.invoke(${JSON.stringify(command)}).then(r => JSON.stringify(r), e => 'ERROR ' + e)`);
    check('The app lists serial ports', !r.startsWith('ERROR'), r);
  }
  await ui.run("for (const k of ['expertMode', 'showVirtualMode', 'showManualMode']) localStorage.setItem(k, JSON.stringify({ [k]: true }))");
  await ui.send('Page.reload'); await sleep(6000);

  // A stand-in flight controller on TCP: it only has to receive the app's first request
  const first = new Promise(ok => { const s = net.createServer(c => { c.on('data', d => { ok(d); c.destroy(); s.close(); }); c.on('error', () => {}); }); s.listen(5761, '127.0.0.1'); setTimeout(() => ok(null), 40000).unref(); });
  const menu = "document.querySelector('.sidebar-connect__group button:not(.sidebar-connect__main)')";
  await ui.click(menu, 'the connection menu');
  await ui.picture(out + '/1-menu.png');
  const items = await ui.run("[...document.querySelectorAll('[role=menuitem], [role=menuitemcheckbox]')].map(e => e.textContent.trim())");
  console.log('Connection menu:', items);
  const manual = items.find(i => /manual/i.test(i));
  if (manual) {
    await ui.click(withText('[role=menuitem]', manual));
    await ui.run("(() => { const i = document.querySelector('.connect-options input'); i.focus(); i.select(); })()");
    await ui.send('Input.insertText', { text: 'tcp://127.0.0.1:5761' });
    await ui.click("[...document.querySelectorAll('.connect-options__actions button')].at(-1)", 'the Connect button');
    const data = await first;
    check('The app talks to a flight controller over TCP', data && data.subarray(0, 2).toString() === '$M' || data && data.includes('$'), data && data.toString('latin1').replace(/[^ -~]/g, '.'));
    await sleep(14000); await ui.send('Page.reload'); await sleep(6000);
  } else console.log('No manual connection in the menu');

  await ui.click(menu, 'the connection menu');
  await ui.click("[...document.querySelectorAll('[role=menuitem]')].find(e => /virtual/i.test(e.textContent))", 'the virtual flight controller');
  await ui.picture(out + '/2-virtual.png');
  await ui.click("[...document.querySelectorAll('.connect-options__actions button')].at(-1)", 'the Connect button');
  await sleep(6000); await ui.picture(out + '/3-connected.png');
  const tabs = await ui.run("[...document.querySelectorAll('.sidebar-nav a, .sidebar-nav button')].map(e => e.textContent.trim()).filter(Boolean)");
  check('The virtual flight controller is connected', tabs.length > 10, tabs.length + ' tabs');
  const seen = {};
  for (const tab of tabs) {
    const before = ui.problems.length;
    await ui.click(withText('.sidebar-nav a, .sidebar-nav button', tab), tab).catch(e => console.log('   ', e.message));
    await sleep(1200);
    if (await ui.run(`!!${withText('button', 'Leave without saving')}`)) await ui.click(withText('button', 'Leave without saving'));
    await sleep(1500);
    seen[tab] = await ui.run("(document.querySelector('.tab_title')?.textContent ?? '').trim() + '/' + (document.querySelector('#content, main')?.innerText ?? '').trim().length");
    if (/setup|pid|motor|osd/i.test(tab)) await ui.picture(`${out}/tab-${tab.replace(/\W+/g, '-')}.png`);
    for (const p of ui.problems.slice(before)) console.log(`   ${tab}: ${p.slice(0, 200)}`);
  }
  console.log('Title and length of the text in each tab:', JSON.stringify(seen));
  const titles = new Set(Object.values(seen).map(v => v.split('/')[0]));
  check('Every tab opens', titles.size >= tabs.length - 2, titles.size + ' different titles in ' + tabs.length + ' tabs');
  check('No exceptions', !ui.problems.some(p => p.startsWith('exception')), ui.problems.filter(p => p.startsWith('exception')).join(' | '));
} catch (e) { failed = true; console.log('FAILED  ', e.message); await ui?.picture(out + '/failed.png').catch(() => {}); console.log(ui?.problems.slice(-10)); }
app.kill(); await sleep(1000);
process.exit(failed ? 1 : 0);
