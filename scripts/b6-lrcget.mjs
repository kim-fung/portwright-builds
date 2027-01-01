// Lets LRCGET scan a folder with generated music and download lyrics from a small local stand-in for LRCLIB.
import http from 'node:http';
import { readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import { connect, until, wait } from './b6-p-page.mjs';

const music = process.argv[2];
const formats = readdirSync(music).filter((f) => f.startsWith('tone.')).map((f) => f.split('.')[1]);
const seen = [];
http.createServer((q, r) => {
  const url = new URL(q.url, 'http://localhost:3999');
  seen.push(decodeURIComponent(q.url));
  r.setHeader('Content-Type', 'application/json');
  const name = url.searchParams.get('track_name');
  if (url.pathname !== '/api/get' || !name) { r.writeHead(404); return r.end('{}'); }
  r.end(JSON.stringify({ id: 1, trackName: name, artistName: 'Test Artist', albumName: 'Test Album', duration: 5, instrumental: false, plainLyrics: `First line of ${name}\nSecond line`, syncedLyrics: `[00:01.00] First line of ${name}\n[00:03.00] Second line` }));
}).listen(3999);

let page = await connect((t) => t.url.includes('tauri.localhost'));
const need = async (name, args) => { const r = await page.invoke(name, args); if (r.error) throw new Error(`${name}: ${JSON.stringify(r.error)}`); return r.ok; };
try {
  console.log('Agent:', await page.js('navigator.userAgent'));
  await until('the first page', async () => (await page.text()).includes('Select directories'));
  await page.picture('1-first');
  await need('set_directories', { directories: [music] });
  await need('set_config', { skipTracksWithSyncedLyrics: false, skipTracksWithPlainLyrics: false, showLineCount: true, tryEmbedLyrics: true, themeMode: 'auto', lrclibInstance: 'http://localhost:3999', volume: 1 });
  await page.js('location.reload()');
  await wait(3000);
  await until('the folder', async () => (await page.text()).includes('b6music'));
  await page.click('button', 'Continue');
  await until('all songs in the library', async () => { const t = await page.text(); return formats.every((f) => t.includes(`Tone ${f}`)); });
  await page.picture('2-library');
  const tracks = await need('get_tracks');
  console.log(tracks.map((t) => [t.title, t.artist_name, t.album_name, t.duration, t.file_path].join(' | ')).join('\n'));
  if (tracks.length !== formats.length) throw new Error(`${tracks.length} songs instead of ${formats.length}`);
  for (const t of tracks) {
    const embed = /\.(mp3|flac)$/.test(t.file_path);
    const beside = (ext) => t.file_path.replace(/\.\w+$/, ext);
    const download = (plainText, syncedLrc, embedIntoTrack) => need('download_lyrics', { trackId: t.id, autoExport: { plainText, syncedLrc, embedIntoTrack } });
    // LRCGET keeps one of the two files: saving the .lrc file removes the .txt file.
    console.log(t.title, await download(true, false, false));
    const txt = readFileSync(beside('.txt'), 'utf8');
    if (!txt.includes(`First line of ${t.title}`)) throw new Error('Wrong TXT file: ' + txt);
    console.log(t.title, await download(false, true, embed));
    const lrc = readFileSync(beside('.lrc'), 'utf8');
    if (!lrc.includes(`First line of ${t.title}`) || !lrc.includes('[00:03.00]')) throw new Error('Wrong LRC file: ' + lrc);
    const song = readFileSync(t.file_path);
    if (embed && !song.includes('Second line') && !song.includes(Buffer.from('Second line', 'utf16le'))) throw new Error('No lyrics in the song file');
  }
  console.log('OK: lyrics saved next to all songs, and in the MP3 and FLAC files');
  console.log(readdirSync(music).join(', '));
  // GitHub's machines have no sound device, so this only shows what the app says then.
  console.log('Playing:', JSON.stringify(await page.invoke('play_track', { trackId: tracks[0].id })));
  await page.js('location.reload()');
  await wait(4000);
  await page.picture('3-after-download');
  console.log('Page:', (await page.text()).slice(0, 800));
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500)); console.log(seen.join('\n'));
  throw error;
}
process.exit(0);
