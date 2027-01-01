// For tests only. Talks to the WebView2 window of a running app over its debugging port.
import fs from 'node:fs';
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export async function connect(port = 9222) {
  let page;
  for (let i = 0; i < 60 && !page; i++) {
    await sleep(2000);
    page = await fetch(`http://127.0.0.1:${port}/json`).then(r => r.json()).then(l => l.find(t => t.type === 'page' && !t.url.startsWith('devtools'))).catch(() => null);
  }
  if (!page) throw new Error('The window has no debugging port');
  const socket = new WebSocket(page.webSocketDebuggerUrl), waiting = new Map(), problems = [];
  await new Promise((ok, no) => { socket.onopen = ok; socket.onerror = no; });
  let id = 0;
  socket.onmessage = e => {
    const m = JSON.parse(e.data);
    if (m.id) { const w = waiting.get(m.id); waiting.delete(m.id); m.error ? w.no(new Error(JSON.stringify(m.error))) : w.ok(m.result); return; }
    if (m.method === 'Runtime.exceptionThrown') problems.push('exception: ' + (m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text).slice(0, 400));
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') problems.push('console: ' + m.params.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 400));
  };
  const send = (method, params = {}) => new Promise((ok, no) => { waiting.set(++id, { ok, no }); socket.send(JSON.stringify({ id, method, params })); });
  const run = async code => {
    const r = await send('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text);
    return r.result.value;
  };
  await send('Runtime.enable'); await send('Page.enable');
  const until = async (code, seconds, what = code) => {
    for (let i = 0; i < seconds * 2; i++) { const r = await run(code).catch(() => null); if (r) return r; await sleep(500); }
    throw new Error('Not seen: ' + what);
  };
  // A real mouse click in the middle of the first element that the code returns
  const click = async (code, what = code) => {
    const at = await until(`(() => { const e = ${code}; if (!e) return null; e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect(); return r.width ? [r.x + r.width / 2, r.y + r.height / 2] : null; })()`, 20, what);
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await send('Input.dispatchMouseEvent', { type, x: at[0], y: at[1], button: type === 'mouseMoved' ? 'none' : 'left', clickCount: 1 });
    await sleep(700);
  };
  const picture = async file => fs.writeFileSync(file, Buffer.from((await send('Page.captureScreenshot', { format: 'png' })).data, 'base64'));
  return { send, run, until, click, picture, problems, page, close: () => socket.close() };
}
export const withText = (selector, text) => `[...document.querySelectorAll(${JSON.stringify(selector)})].find(e => e.textContent.trim() === ${JSON.stringify(text)} && e.getBoundingClientRect().width)`;
