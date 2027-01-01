// Uses an open Restfox: sends requests, shows the responses, and reads in the log what the update check did.
import { createServer } from 'node:http';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { connect, until, wait } from './b6-p-page.mjs';

const seen = [];
const server = createServer((req, res) => {
  let body = '';
  req.on('data', (c) => (body += c)).on('end', () => {
    seen.push({ method: req.method, url: req.url, agent: req.headers['user-agent'] });
    res.setHeader('content-type', 'application/json');
    res.end(JSON.stringify({ answer: `hello from the test server, request ${seen.length}` }));
  });
});
await new Promise((r) => server.listen(8123, '127.0.0.1', r));

const page = await connect((t) => t.url.includes('index.html'));
const send = '[data-testid="request-panel-address-bar__send-button"]';
const mouse = async (selector, button) => {
  const [x, y] = await page.js(`(() => { const r = document.querySelector(${JSON.stringify(selector)}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()`);
  for (const type of ['mousePressed', 'mouseReleased']) await page.ask('Input.dispatchMouseEvent', { type, x, y, button, clickCount: 1 });
};
const request = async (url, answer) => {
  await mouse('.request-panel-address-bar .cm-content', 'left');
  await page.key('a', 'KeyA', 65, 2);
  await page.key('Backspace', 'Backspace', 8);
  await page.ask('Input.insertText', { text: url });
  await wait(1000);
  await page.click(send);
  await until(`answer of ${url}: ${answer}`, async () => (await page.text()).includes(answer), 40);
};
try {
  await until('the page is ready', () => page.js(`!!document.querySelector('.sidebar-list-container')`));
  await wait(2000);
  await page.picture('1-start');
  await mouse('.sidebar-list-container', 'right');
  await until('the menu', async () => (await page.text()).includes('HTTP Request'));
  await page.js(`(() => { const e = [...document.querySelectorAll('*')].filter((e) => !e.children.length || e.tagName === 'BUTTON').find((e) => e.textContent.trim() === 'HTTP Request'); e.click(); })()`);
  await until('the dialog', () => page.js(`!!document.querySelector('input[placeholder="My Request"]')`));
  await page.input('input[placeholder="My Request"]', 'Test request');
  await page.click('button', 'Create');
  await until('the request', () => page.js(`!!document.querySelector(${JSON.stringify(send)})`));
  await request('http://127.0.0.1:8123/get?hello=there', 'hello from the test server, request 1');
  if (seen[0].method !== 'GET' || seen[0].url !== '/get?hello=there') throw new Error(JSON.stringify(seen));
  console.log('OK: the server got', JSON.stringify(seen[0]));
  await page.picture('2-answer');
  await request('https://raw.githubusercontent.com/flawiddsouza/Restfox/main/LICENSE', 'MIT License');
  await page.picture('3-https');

  const log = () => { try { return readFileSync(join(process.env.APPDATA, 'Restfox', 'logs', 'main.log'), 'utf8'); } catch { return ''; } };
  await until('the update check in the log', () => /updater error|update-not-available|update-available/.test(log()), 60).catch(() => {});
  console.log('Log of the app:\n' + log().split('\n').slice(-40).join('\n'));
  if (!/Can not find Squirrel/i.test(log()) || /update-available|update-downloaded|downloading/.test(log())) throw new Error('The update check did something else than expected');
  console.log('OK: the update check stops before it asks the server, because the ZIP has no Update.exe');
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 2000));
  throw error;
}
process.exit(0);
