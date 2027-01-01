// Translates a text in NextAI Translator with a local stand-in for the AI service, and speaks with its local voices.
import http from 'node:http';
import { writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { connect, until, wait } from './b6-p-page.mjs';

const seen = [];
http.createServer((q, r) => {
  let body = '';
  q.on('data', (d) => (body += d));
  q.on('end', () => {
    seen.push(`${q.method} ${q.url} ${q.headers.authorization} ${body.slice(0, 600)}`);
    r.writeHead(200, { 'Content-Type': 'text/event-stream' });
    for (const word of ['Bonjour', ' le', ' monde', ' depuis', ' Windows']) r.write(`data: ${JSON.stringify({ id: '1', object: 'chat.completion.chunk', choices: [{ index: 0, delta: { role: 'assistant', content: word }, finish_reason: null }] })}\n\n`);
    r.write(`data: ${JSON.stringify({ id: '1', object: 'chat.completion.chunk', choices: [{ index: 0, delta: {}, finish_reason: 'stop' }] })}\n\n`);
    r.end('data: [DONE]\n\n');
  });
}).listen(3999, '127.0.0.1');

const page = await connect((t) => t.url.includes('tauri.localhost'));
try {
  console.log('Agent:', await page.js('navigator.userAgent'), page.url);
  await until('the input box', () => page.js(`!!document.querySelector('textarea')`));
  await wait(3000);
  await page.picture('1-first');
  await page.input('textarea', 'Hello world from Windows');
  await page.js(`document.querySelector('textarea').focus()`);
  await page.ask('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13, text: '\r' });
  await page.ask('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Enter', code: 'Enter', windowsVirtualKeyCode: 13 });
  await until('the translation', async () => (await page.text()).includes('Bonjour le monde depuis Windows'));
  await wait(1000);
  await page.picture('2-translated');
  console.log(seen.join('\n'));
  if (!seen.some((s) => s.startsWith('POST /v1/chat/completions Bearer test-key') && s.includes('Hello world from Windows'))) throw new Error('The request looks wrong');
  for (const [lang, text] of [['en', 'Hello world. This is a test of the local voice on Windows.'], ['zh-Hans', '\u4f60\u597d\uff0c\u4e16\u754c\u3002\u8fd9\u662f\u4e00\u4e2a\u8bed\u97f3\u6d4b\u8bd5\u3002']]) {
    for (const round of [lang === 'en' ? 'first time, with the download of the voice' : 'first time', 'again']) {
      const start = Date.now();
      const r = await page.invoke('synthesize_local_tts', { text, lang, rate: 1 });
      if (r.error) throw new Error(`${lang}: ${JSON.stringify(r.error)}`);
      const wav = Buffer.from(r.ok, 'base64');
      const rate = wav.readUInt32LE(24), n = (wav.length - 44) / 2;
      let sum = 0;
      for (let i = 0; i < n; i++) sum += (wav.readInt16LE(44 + 2 * i) / 32768) ** 2;
      const rms = Math.sqrt(sum / n);
      console.log(`Speech ${lang} (${round}): ${(n / rate).toFixed(2)} s of sound, ${rate} Hz, loudness ${rms.toFixed(3)}, made in ${((Date.now() - start) / 1000).toFixed(1)} s`);
      if (wav.toString('latin1', 0, 4) !== 'RIFF' || n / rate < 1.5 || rms < 0.02) throw new Error('No speech');
      writeFileSync(join(process.env.RESULTS, `speech-${lang}.wav`), wav);
    }
  }
  // Without an Arm64 entry in the published latest.json, this shows what an Arm64 user gets today.
  console.log('Update check:', JSON.stringify(await page.invoke('plugin:updater|check')).slice(0, 400));
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500)); console.log(seen.join('\n'));
  throw error;
}
process.exit(0);
