// Talks to the WebView2 window of an open Tauri app over its debugging port.
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

export { wait };

export async function connect() {
  let tab;
  for (let i = 0; i < 45 && !tab; i++) {
    const tabs = await fetch('http://127.0.0.1:9222/json').then((r) => r.json()).catch(() => []);
    tab = tabs.find((t) => t.type === 'page' && t.url.includes('tauri.localhost'));
    await wait(1000);
  }
  if (!tab) throw new Error('The window did not open its page');
  const ws = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise((r) => (ws.onopen = r));
  let n = 0;
  const answers = new Map();
  const contexts = new Map();
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data);
    if (m.id) { answers.get(m.id)?.(m.result ?? m); answers.delete(m.id); }
    if (m.method === 'Runtime.executionContextCreated') contexts.set(m.params.context.id, m.params.context);
    if (m.method === 'Runtime.executionContextDestroyed') contexts.delete(m.params.executionContextId);
    if (m.method === 'Runtime.executionContextsCleared') contexts.clear();
  });
  const ask = (method, params = {}) => new Promise((r) => { answers.set(++n, r); ws.send(JSON.stringify({ id: n, method, params })); });
  await ask('Runtime.enable');
  const js = async (expression, contextId) => {
    const r = await ask('Runtime.evaluate', { expression, contextId, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result?.value;
  };
  return {
    ask,
    js,
    text: () => js("document.body.innerText.replace(/\\s*\\n\\s*/g, ' | ')"),
    // Also the pages inside the window, such as the page of a book
    frames: async () => (await Promise.all([...contexts.keys()].map((id) => js("document.body?.innerText ?? ''", id).catch(() => '')))).join('\n'),
    invoke: async (name, args = {}) => JSON.parse(await js(`window.__TAURI_INTERNALS__.invoke(${JSON.stringify(name)}, ${JSON.stringify(args)}).then((v) => JSON.stringify({ ok: v ?? null }), (e) => JSON.stringify({ error: e?.message ?? e }))`)),
    picture: async (name) => { const p = await ask('Page.captureScreenshot'); writeFileSync(join(process.env.RESULTS, name + '.png'), Buffer.from(p.data, 'base64')); },
    close: () => ws.close(),
  };
}

export async function until(what, check, seconds = 60) {
  for (let i = 0; i < seconds; i++) { if (await check()) { console.log('OK:', what); return; } await wait(1000); }
  throw new Error('Not seen: ' + what);
}
