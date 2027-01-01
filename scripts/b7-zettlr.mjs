// Uses an open Zettlr: reads a Markdown file, finds a spelling mistake (nodehun), types and saves, exports with Pandoc, and asks for updates.
// Settings: ZT_FILE (the open Markdown file), ZT_ARCH (the architecture that the app has to have).
import { existsSync, readFileSync, statSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { connect, until, wait } from './b6-p-page.mjs';

const file = process.env.ZT_FILE, arch = process.env.ZT_ARCH;
const page = await connect((t) => t.url.includes('main_window'));
const invoke = async (channel, message) => JSON.parse(await page.js(`window.ipc.invoke(${JSON.stringify(channel)}, ${JSON.stringify(message)}).then((v) => JSON.stringify(v ?? null))`));
const same = (what, got, want) => {
  if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(`${what}: ${JSON.stringify(got)} instead of ${JSON.stringify(want)}`);
  console.log('OK:', what, JSON.stringify(got));
};
try {
  await until('the page is ready', () => page.js(`typeof window.process?.arch === 'string' && !!document.querySelector('.cm-content')`));
  same('architecture that the app reports', await page.js('window.process.arch'), arch);
  console.log('Electron', await page.js('window.process.versions.electron'), '| bundled Pandoc', await page.js('window.process.env.PANDOC_PATH'));
  const dictionaries = await invoke('application', { command: 'get-available-dictionaries' });
  // Older versions give only the names.
  const builtIn = dictionaries.filter((d) => typeof d === 'string' || d.builtin).length;
  console.log('Dictionaries found:', builtIn, 'built-in,', dictionaries.length - builtIn, 'of the user');
  await until('the text of the file in the editor', () => page.js(`!!document.querySelector('.cm-content')?.innerText.includes('quick brown fox')`));
  await until('a spelling mistake marked in the editor', () => page.js(`!!document.querySelector('.cm-content .cm-lintRange-error')`));
  same('marked words', await page.js(`[...new Set([...document.querySelectorAll('.cm-content .cm-lintRange-error')].map((e) => e.innerText))]`), ['sentense']);
  same('spelling of five words', await invoke('dictionary-provider', { command: 'check', terms: ['sentence', 'sentense', 'Worcestershire', 'qwzx', 'colour'] }), [true, false, true, false, false]);
  const [suggestions] = await invoke('dictionary-provider', { command: 'suggest', terms: ['sentense'] });
  if (!suggestions.includes('sentence')) throw new Error('No suggestion: ' + suggestions);
  console.log('OK: suggestions for sentense:', suggestions.join(', '));
  await page.picture('1-spelling');

  await page.js(`document.querySelector('.cm-content').focus()`);
  await page.key('End', 'End', 35, 2);
  await page.ask('Input.insertText', { text: 'Typed in the app.' });
  await until('the typed text on the disk', () => readFileSync(file, 'utf8').includes('Typed in the app.'));

  for (const [profile, extension] of [['Microsoft Word.yaml', 'docx'], ['HTML.yaml', 'html'], ['Open Document Text.yaml', 'odt']]) {
    const target = file.replace(/md$/, extension);
    await page.click('#toolbar-export');
    await until('the export menu', () => page.js(`[...document.querySelectorAll('.toolbar-export option')].some((o) => o.value === ${JSON.stringify(profile)})`));
    await page.js(`(() => { const s = document.querySelector('.toolbar-export select'); s.value = ${JSON.stringify(profile)}; s.dispatchEvent(new Event('input', { bubbles: true })); s.dispatchEvent(new Event('change', { bubbles: true })) })()`);
    await wait(700);
    if (extension === 'docx') await page.picture('2-export');
    const start = Date.now();
    await page.click('.toolbar-export button', 'Export');
    await until(`${extension} file`, () => existsSync(target) && statSync(target).size > 0 && page.js(`!document.querySelector('.toolbar-export')`), 90);
    console.log(`  ${statSync(target).size} bytes after about ${((Date.now() - start) / 1000).toFixed(1)} s`);
    const text = extension === 'html' ? readFileSync(target, 'utf8') : execFileSync('C:\\Windows\\System32\\tar.exe', ['-xOf', target, extension === 'docx' ? 'word/document.xml' : 'content.xml'], { encoding: 'utf8', maxBuffer: 1e8 });
    for (const word of ['quick brown fox', 'Typed in the app.']) if (!text.includes(word)) throw new Error(`${extension} lacks: ${word}`);
  }
  await wait(1500);
  await page.picture('3-exported');

  await invoke('update-provider', { command: 'check-for-update' });
  const update = await invoke('update-provider', { command: 'update-status' });
  console.log('Update check:', update.tagName, '| error:', update.lastErrorMessage ?? 'none', '| files offered to this app:', update.compatibleAssets.map((a) => a.name).join(', ') || 'none');
  const wrong = update.compatibleAssets.filter((a) => !a.name.endsWith(`-${arch}.exe`));
  if (!update.tagName || wrong.length) throw new Error('The update check failed or offers a wrong file');
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 2000));
  throw error;
}
process.exit(0);
