// Lets Aictionary download its dictionary and looks up words.
import { connect, until, wait } from './b6-p-page.mjs';

const page = await connect((t) => t.url.includes('tauri.localhost') && !t.url.includes('popup'));
try {
  console.log('Agent:', await page.js('navigator.userAgent'));
  await until('the question about the dictionary', () => page.js(`!!document.querySelector('[role=alertdialog]')`));
  await page.picture('1-first');
  await page.js(`[...document.querySelectorAll('[role=alertdialog] button')].pop().click()`);
  await wait(5000);
  await page.picture('2-download');
  const path = (await page.invoke('get_default_dictionary_path')).ok;
  await until('the dictionary, downloaded and unpacked', async () => (await page.invoke('count_dictionary_entries', { cachePath: path })).ok > 1000 && await page.js(`!document.querySelector('[role=dialog], [role=alertdialog]')`), 600);
  console.log('Entries:', (await page.invoke('count_dictionary_entries', { cachePath: path })).ok);
  for (const word of ['serendipity', 'water']) {
    await page.input('input[type=search]', word);
    await page.js(`document.querySelector('input[type=search]').form.requestSubmit()`);
    await until('an entry for ' + word, () => page.js(`[...document.querySelectorAll('h1, h2')].some((e) => e.innerText.trim().toLowerCase() === ${JSON.stringify(word)})`), 30);
    await wait(1500);
    await page.picture('3-' + word);
    console.log('Page:', (await page.text()).slice(0, 600));
  }
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500));
  throw error;
}
process.exit(0);
