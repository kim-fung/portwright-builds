// Uses the open Sabaki like a player: opens a game, goes through it, places stones, saves, and plays against two engines.
import { createHash } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { connect, until, wait } from './b6-p-page.mjs';

const { APP_ARCH, RESULTS } = process.env;
const page = await connect();
const app = (code) => page.js(`(async () => { const s = window.__sabaki, tree = () => s.state.gameTrees[s.state.gameIndex]; ${code} })()`);
const depth = () => app(`let n = 0, t = tree(), p = s.state.treePosition; while (p !== t.root.id) { p = t.get(p).parentId; n++ } return n`);
// Reads the stones from the page, not from the app's data
const board = () => page.js(`[...document.querySelectorAll('#goban .shudan-vertex')].map((v) => v.classList.contains('shudan-sign_1') ? 'X' : v.classList.contains('shudan-sign_-1') ? 'O' : '.').join('')`);
const stones = async () => (await board()).replaceAll('.', '').length;
const click = async (x, y) => {
  const r = await page.js(`(() => { const b = document.querySelector('#goban .shudan-vertex[data-x="${x}"][data-y="${y}"]').getBoundingClientRect(); return { x: b.x + b.width / 2, y: b.y + b.height / 2 } })()`);
  for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) await page.ask('Input.dispatchMouseEvent', { type, ...r, button: type === 'mouseMoved' ? 'none' : 'left', clickCount: type === 'mouseMoved' ? 0 : 1 });
  await wait(300);
};
// The busy screen covers the board for a moment after a game is opened
const ready = async () => { await until('the board is ready', () => app(`return s.state.busy === 0 && !document.querySelector('#busy.show')`)); await wait(1000); };
const newGame = async () => { await app(`await s.newFile({ suppressAskForSave: true })`); await ready(); await until('an empty board', async () => (await stones()) === 0); };
const machine = (file) => { const b = readFileSync(file); return b.readUInt16LE(b.readUInt32LE(60) + 4).toString(16); };
const attach = async (engine) => {
  const id = await app(`return s.attachEngines([${JSON.stringify(engine)}])[0].id`);
  await until(`${engine.name} (${engine.path}, machine ${machine(engine.path)}) answers`, async () => {
    const r = await app(`const e = s.state.attachedEngineSyncers.find((e) => e.id === ${JSON.stringify(id)}); return { n: e?.commands?.length ?? 0, error: e?.error ?? null }`);
    if (r.error) throw new Error(r.error);
    return r.n > 0;
  }, 120);
  return id;
};
const detach = async (id) => { await app(`s.detachEngines([${JSON.stringify(id)}])`); await until('the engine is gone', () => app(`return s.state.attachedEngineSyncers.length === 0`)); };
const playAgainst = async (id) => {
  await newGame();
  await app(`s.setState({ blackEngineSyncerId: null, whiteEngineSyncerId: ${JSON.stringify(id)} })`);
};

try {
  const info = await page.js(`({ arch: process.arch, electron: process.versions.electron, title: document.title })`);
  console.log('App:', info);
  if (info.arch !== APP_ARCH) throw new Error(`The app runs as ${info.arch}, not ${APP_ARCH}`);

  await until('the game from the command line is open', () => app(`return tree().root.children.length > 0 && s.state.representedFilename?.endsWith('pro_game.sgf')`));
  await app(`s.setCurrentTreePosition(tree(), tree().root.id)`);
  await wait(500);
  for (let i = 0; i < 10; i++) { await page.key('ArrowDown', 'ArrowDown', 40); await wait(150); }
  await until('10 presses of the down arrow go to move 10', async () => (await depth()) === 10);
  if ((await stones()) !== 10) throw new Error(`${await stones()} stones after 10 moves`);
  await app(`s.goToEnd()`);
  await wait(1000);
  const last = await board(), hash = createHash('sha256').update(last).digest('hex');
  console.log(`Last position: move ${await depth()}, ${last.replaceAll('.', '').length} stones, ${hash}`);
  writeFileSync(join(RESULTS, 'position.txt'), `${await depth()} ${hash}\n${last.match(/.{19}/g).join('\n')}\n`);
  await page.picture('1-game');
  await app(`s.setMode('scoring')`);
  await until('the territory in scoring mode', () => page.js(`document.querySelectorAll('#goban .shudan-paint_1, #goban .shudan-paint_-1').length > 20`));
  await page.picture('2-scoring');
  await app(`s.setMode('play')`);

  await newGame();
  await click(3, 3); await click(15, 15); await click(15, 3);
  await until('three stones after three clicks', async () => (await stones()) === 3);
  const before = await board(), file = 'C:/game/saved.sgf';
  await app(`await s.saveFile(${JSON.stringify(file)})`);
  await until('the saved file', () => existsSync(file));
  const sgf = readFileSync(file, 'utf8');
  console.log(sgf.trim());
  for (const move of ['B[dd]', 'W[pp]', 'B[pd]']) if (!sgf.includes(move)) throw new Error(`${move} is missing in the file`);
  await newGame();
  await app(`await s.loadFile(${JSON.stringify(file)}, { suppressAskForSave: true })`);
  await ready();
  await app(`s.goToEnd()`);
  await until('the same stones after opening the saved file', async () => (await board()) === before);

  const standIn = await attach({ name: 'Stand-in engine', path: process.execPath, args: 'C:/game/test/engines/replayEngine.js --transcript C:/game/test/resources/engine-transcripts/katago-1.16.4/opening-19.kata-analyze.txt --generated-move Q16' });
  await playAgainst(standIn);
  await click(3, 3);
  await until('the stand-in engine answers the move', async () => (await depth()) === 2 && (await stones()) === 2);
  await detach(standIn);

  const katago = await attach({ name: 'KataGo', path: 'C:/game/katago/katago.exe', args: 'gtp -model C:/game/model.bin.gz -config C:/game/katago/default_gtp.cfg -override-config maxVisits=50,numSearchThreads=2,logDir=C:/game/logs' });
  await playAgainst(katago);
  await click(3, 3);
  await until('KataGo answers the first move', async () => (await depth()) === 2, 120);
  await click(9, 9);
  await until('KataGo answers the second move', async () => (await depth()) === 4 && (await stones()) === 4, 120);
  await app(`await s.startAnalysis(${JSON.stringify(katago)})`);
  await until('a win rate from KataGo', () => app(`return tree().get(s.state.treePosition).data.SBKV != null`), 120);
  console.log('Win rate of black:', await app(`return tree().get(s.state.treePosition).data.SBKV[0]`));
  await wait(1000);
  await page.picture('3-katago');
  await detach(katago);
} catch (error) {
  await page.picture('error');
  console.log('Page:', (await page.text()).slice(0, 1500));
  throw error;
}
process.exit(0);
