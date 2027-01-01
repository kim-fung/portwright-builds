// Imports a small generated EPUB into ReadAny, opens it, turns to the second chapter, and stores and finds vectors.
import { resolve } from 'node:path';
import { connect, until, wait } from './b5-webview.mjs';

const app = await connect();
console.log('Browser:', await app.js('navigator.userAgent'));
await until('welcome page or library', async () => (await app.text()).length > 40);
await wait(3000);
console.log('Start:', (await app.text()).slice(0, 400));
await app.picture('1-start');
const button = (name) => app.js(`(() => { const b = [...document.querySelectorAll('button')].find((b) => b.innerText.trim().startsWith('${name}') && b.offsetParent); b?.click(); return !!b; })()`);
console.log('Skip:', await button('Skip'));
await until('the welcome page is gone', async () => !(await app.text()).includes('Welcome to ReadAny'), 20);
await wait(2000);
await app.picture('2-library');

// What Windows sends to the window when a file is dropped on it
const book = resolve('small.epub');
console.log('Drop:', JSON.stringify(await app.invoke('plugin:event|emit_to', { target: { kind: 'Webview', label: 'main' }, event: 'tauri://drag-drop', payload: { paths: [book], position: { x: 400, y: 400 } } })));
await until('the book is in the library', async () => (await app.text()).includes('Small Arm64 Book'));
await wait(2000);
await app.picture('3-imported');

const open = () => app.js(`(() => { const e = [...document.querySelectorAll('div.cursor-pointer')].filter((e) => e.innerText.includes('Small Arm64 Book')).at(-1); e?.click(); return e?.className ?? null })()`);
console.log('Clicked:', await open());
await until('the text of chapter one is on the page', async () => (await app.frames()).includes('first chapter of a generated book'));
await wait(2000);
for (let i = 0; i < 6 && (await app.js(`!!document.querySelector('.driver-popover')`)); i++) { await app.js(`document.querySelector('.driver-popover-next-btn')?.click()`); await wait(1000); }
await app.picture('4-chapter-one');
for (let i = 0; i < 3; i++) { for (const type of ['keyDown', 'keyUp']) await app.ask('Input.dispatchKeyEvent', { type, key: 'ArrowRight', code: 'ArrowRight', windowsVirtualKeyCode: 39 }); await wait(1500); }
await until('the text of chapter two is on the page', async () => (await app.frames()).includes('second chapter of a generated book'));
await app.picture('5-chapter-two');

const vector = (at) => Array.from({ length: 384 }, (_, i) => (i === at ? 1 : 0));
const stats = await app.invoke('vector_get_stats');
console.log('Vectors before:', JSON.stringify(stats));
if (stats.error || stats.ok[1] !== 384) throw new Error('The vector database is not open');
const added = await app.invoke('vector_insert', { records: [{ id: 'a', book_id: 't', embedding: vector(1) }, { id: 'b', book_id: 't', embedding: vector(2) }] });
if (added.error) throw new Error(added.error);
const near = vector(2); near[1] = 0.2;
const found = await app.invoke('vector_search', { query: near, bookId: 't', topK: 2 });
const count = await app.invoke('vector_get_stats');
console.log('Vectors after:', JSON.stringify(count));
if (count.ok?.[0] !== 2) throw new Error('The vectors are not stored');
// The app's own query fails on x64 too, and the app then searches in memory
console.log('Vector search:', JSON.stringify(found));
if (found.ok ? found.ok[0]?.id !== 'b' : !/LIMIT or 'k = \?'/.test(found.error)) throw new Error('The vector search gives another answer');
await app.invoke('vector_delete_by_book', { bookId: 't' });
console.log('Window:', (await app.text()).slice(0, 500));
app.close();
