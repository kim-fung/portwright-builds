// Talks to the page of an open Electron or WebView2 app over its debugging port 9222.
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

export { wait };

export async function connect(match = () => true) {
  let tab;
  for (let i = 0; i < 60 && !tab; i++) {
    const tabs = await fetch('http://127.0.0.1:9222/json').then((r) => r.json()).catch(() => []);
    tab = tabs.find((t) => t.type === 'page' && match(t));
    await wait(1000);
  }
  if (!tab) throw new Error('The window did not open its page');
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let n = 0;
  const answers = new Map();
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data);
    if (m.id) { answers.get(m.id)?.(m.result ?? m); answers.delete(m.id); }
  });
  const ask = (method, params = {}) => new Promise((r) => { answers.set(++n, r); ws.send(JSON.stringify({ id: n, method, params })); });
  const js = async (expression) => {
    const r = await ask('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result?.value;
  };
  return {
    url: tab.url,
    ask,
    js,
    text: () => js("document.body.innerText.replace(/\\s*\\n\\s*/g, ' | ')"),
    // Sets the text of an input the way a user of a React or Vue page does
    input: (selector, value, index = 0) => js(`(() => { const e = document.querySelectorAll(${JSON.stringify(selector)})[${index}]; const p = e instanceof HTMLTextAreaElement ? HTMLTextAreaElement : HTMLInputElement; Object.getOwnPropertyDescriptor(p.prototype, 'value').set.call(e, ${JSON.stringify(value)}); e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); })()`),
    click: (selector, text = '') => js(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(selector)})].find((e) => e.textContent.trim().includes(${JSON.stringify(text)})); if (!e) throw new Error('Nothing to click: ' + ${JSON.stringify(selector + ' ' + text)}); e.click(); })()`),
    key: async (key, code, keyCode, modifiers = 0) => { for (const type of ['rawKeyDown', 'keyUp']) await ask('Input.dispatchKeyEvent', { type, key, code, windowsVirtualKeyCode: keyCode, modifiers }); },
    invoke: async (name, args = {}) => JSON.parse(await js(`window.__TAURI_INTERNALS__.invoke(${JSON.stringify(name)}, ${JSON.stringify(args)}).then((v) => JSON.stringify({ ok: v ?? null }), (e) => JSON.stringify({ error: e?.message ?? e }))`)),
    picture: async (name) => { const p = await ask('Page.captureScreenshot'); if (p.data) writeFileSync(join(process.env.RESULTS, name + '.png'), Buffer.from(p.data, 'base64')); },
    close: () => ws.close(),
  };
}

export async function until(what, check, seconds = 60) {
  for (let i = 0; i < seconds; i++) { if (await check()) { console.log('OK:', what); return; } await wait(1000); }
  throw new Error('Not seen: ' + what);
}
