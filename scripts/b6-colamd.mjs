// Checks the page of the Markdown file that ColaMD was started with, edits it, and changes the file from outside.
import { readFileSync, writeFileSync } from 'node:fs';
import { connect, until, wait } from './b6-p-page.mjs';

const file = process.argv[2];
// On its first start the app also opens its changelog in a second window.
const page = await connect((t) => t.title.includes('note.md'));
try {
  console.log('Agent:', await page.js('navigator.userAgent'));
  await until('the text of the file', async () => (await page.text()).includes('Hello from the test file'));
  await until('a rendered formula', () => page.js(`!!document.querySelector('.katex')`));
  await wait(1000);
  await page.picture('1-opened');
  await page.js(`document.querySelector('#editor .cm-content').focus()`);
  await page.key('End', 'End', 35, 2);
  await page.ask('Input.insertText', { text: ' Typed in the app.' });
  await until('the edit in the file, saved by the app', () => readFileSync(file, 'utf8').includes('Typed in the app.'), 20);
  if (!readFileSync(file, 'utf8').includes('# Hello from the test file')) throw new Error('The rest of the file changed');
  console.log(readFileSync(file, 'utf8'));
  await page.picture('2-edited');
  await wait(3000); // The app ignores changes of the file around its own save.
  writeFileSync(file, readFileSync(file, 'utf8') + '\n\nAdded by another program.\n');
  await until('the change from outside in the window', async () => (await page.text()).includes('Added by another program.'), 20);
  await page.picture('3-changed-outside');
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500));
  throw error;
}
process.exit(0);
