// Signs in to a small local stand-in for GitHub Enterprise, reads a snippet and saves a new one.
import http from 'node:http';
import { connect, until, wait } from './b6-p-page.mjs';

const owner = { id: 1, login: 'octo', html_url: 'http://localhost:3999/octo' };
const gists = new Map();
const add = ({ description, files, public: isPublic }) => {
  const id = `gist${gists.size + 1}`, now = new Date(Date.now() + gists.size * 1000).toISOString();
  const gist = { id, description, public: !!isPublic, owner, user: owner, comments: 0, created_at: now, updated_at: now, html_url: `http://localhost:3999/gist/${id}`, files: {} };
  for (const [filename, f] of Object.entries(files)) {
    gist.files[filename] = { filename, type: 'text/plain', language: { py: 'Python', js: 'JavaScript', md: 'Markdown' }[filename.split('.').pop()], size: f.content.length, truncated: false, content: f.content, raw_url: `http://localhost:3999/raw/${id}/${filename}` };
  }
  gists.set(id, gist);
  return gist;
};
add({ description: '[First snippet] from the test server #demo', files: { 'hello.py': { content: 'def hello():\n    return "Hello from Python"\n' } } });
const seen = [];
http.createServer(async (q, r) => {
  let body = '';
  for await (const part of q) body += part;
  const path = q.url.split('?')[0].replace('/api/v3', '');
  seen.push(`${q.method} ${path}`);
  let answer = {};
  if (path === '/user') answer = owner;
  else if (q.method === 'POST' && path === '/gists') answer = add(JSON.parse(body));
  else if (/^\/(users\/octo\/)?gists$/.test(path)) answer = [...gists.values()].map((g) => ({ ...g, files: Object.fromEntries(Object.entries(g.files).map(([n, { content, ...f }]) => [n, f])) }));
  else if (path.startsWith('/gists/')) answer = gists.get(path.split('/')[2]) ?? {};
  r.setHeader('Content-Type', 'application/json');
  r.end(JSON.stringify(answer));
}).listen(3999);

const page = await connect();
const has = (selector, text = '') => page.js(`[...document.querySelectorAll(${JSON.stringify(selector)})].some((e) => e.innerText.includes(${JSON.stringify(text)}))`);
try {
  console.log('Agent:', await page.js('navigator.userAgent'));
  await until('the token form', () => has('.login-modal form input'));
  await page.picture('1-login');
  await page.input('.login-modal form input', 'a'.repeat(40));
  await wait(500);
  await page.click('.login-modal form button');
  await until('the first snippet in the list', () => has('.snippet-thumnail-description', 'First snippet'));
  await page.click('.snippet-thumnail-description', 'First snippet');
  await until('its code with colours', () => has('.code-area .hljs-string', 'Hello from Python'));
  await page.picture('2-snippet');
  await page.click('.user-panel-button', 'New');
  await until('the editor', () => has('.gist-editor-form'));
  await page.input('.gist-editor-input-area', '[Second snippet] written in the app #new');
  await page.input('.gist-editor-filename-area', 'second.js');
  await page.js(`document.querySelector('.gist-editor-form .CodeMirror').CodeMirror.setValue('console.log("Saved by Lepton")\\n')`);
  await wait(500);
  await page.picture('3-editor');
  await page.click('.gist-editor-form button[type=submit]');
  await until('the new snippet on the server', () => gists.get('gist2')?.files['second.js']?.content.includes('Saved by Lepton'));
  await until('the new snippet in the list', () => has('.snippet-thumnail-description', 'Second snippet'));
  await page.click('.snippet-thumnail-description', 'Second snippet');
  await until('its code with colours', () => has('.code-area .hljs-string', 'Saved by Lepton'));
  await wait(1000);
  await page.picture('4-saved');
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500)); console.log(seen.join('\n'));
  throw error;
}
process.exit(0);
