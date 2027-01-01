// Uses an open INAV Configurator without a flight controller: opens a serial port that doesn't exist, then connects to the simulator in the app (demo mode).
import { connect, until, wait } from './b6-p-page.mjs';

const page = await connect((t) => t.url.includes('main_window'));
const log = () => page.js(`document.querySelector('#log')?.innerText ?? ''`);
try {
  await until('the page is ready', () => page.js(`document.querySelectorAll('#port option').length > 3`));
  console.log('Connections offered:', await page.js(`[...document.querySelectorAll('#port option')].map((o) => o.value + ' = ' + o.textContent.trim()).join(', ')`));
  console.log('Serial ports:', JSON.stringify(await page.js('window.electronAPI.listSerialDevices()')));
  const missing = await page.js(`window.electronAPI.serialConnect('COM99', { bitrate: 115200 })`);
  console.log('Opening COM99:', JSON.stringify(missing));
  if (!missing.error || !/COM99/.test(missing.msg)) throw new Error('The serial port driver gave no clear answer');
  console.log('USB devices:', await page.js('navigator.usb.getDevices().then((d) => d.length)'));
  await page.picture('1-start');

  const connected = () => page.js(`!!document.querySelector('#tabs ul.mode-connected')?.offsetParent`);
  let tries = 0;
  for (; tries < 3 && !(await connected()); tries++) {
    await page.js(`(() => { const s = document.querySelector('#port'); s.value = 'sitl-demo'; s.dispatchEvent(new Event('change', { bubbles: true })); })()`);
    await wait(500);
    await page.click('div.connect_controls a.connect');
    for (let i = 0; i < 20 && !(await connected()); i++) await wait(1000);
    console.log(`Try ${tries + 1}: connected ${await connected()}`);
  }
  if (!(await connected())) throw new Error('No connection to the simulator');
  await wait(4000);
  await page.picture('2-connected');
  console.log('Log of the app:\n' + await log());
  // A new simulator asks for the kind of aircraft first.
  const keep = await page.js(`(() => { const e = [...document.querySelectorAll('a, button')].find((e) => e.offsetParent && /Keep current settings/i.test(e.textContent)); e?.click(); return !!e; })()`);
  console.log('Asked for default settings:', keep);
  const profiles = () => page.js(`[...document.querySelectorAll('select')].filter((s) => /profile/i.test(s.id)).map((s) => s.id + '=' + s.value).join(' ')`);
  console.log('Profiles:', await profiles());
  await wait(4000);
  for (const [tab, selector] of [['setup', '.tab-setup'], ['ports', '.tab-ports'], ['receiver', '.tab-receiver'], ['sensors', '.tab-sensors'], ['cli', '.tab-cli']]) {
    await page.click(`#tabs ul.mode-connected .tab_${tab} a`);
    await until(`tab ${tab}`, () => page.js(`!!document.querySelector('#content ${selector}')?.offsetParent`), 30);
    await wait(2500);
    await page.picture('3-' + tab);
    if (tab === 'setup') console.log('3D view:', (await page.text()).includes('3D view unavailable') ? 'not available on this machine' : 'shown', '| profiles:', await profiles());
  }
  await page.js(`document.querySelector('.tab-cli textarea[name=commands]').focus()`);
  await page.ask('Input.insertText', { text: 'version' });
  await page.ask('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' });
  await page.ask('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await until('answer of the simulator to "version"', async () => /INAV\/SITL/.test(await page.js(`document.querySelector('.tab-cli .wrapper').innerText`)), 30);
  console.log(await page.js(`document.querySelector('.tab-cli .wrapper').innerText`));
  await page.picture('4-cli');
} catch (error) {
  await page.picture('error');
  console.log('Log of the app:\n' + await log());
  console.log('Page:', (await page.text()).slice(0, 2000));
  throw error;
}
process.exit(0);
