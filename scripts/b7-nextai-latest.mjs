// Runs the changed step of the release workflow with a stand-in for GitHub that keeps the release files in memory.
// Usage: b7-nextai-latest.mjs <step.js> <latest.json> <.sig file>
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { basename } from 'node:path';

const [step, latest, sig] = process.argv.slice(2);
const run = Object.getPrototypeOf(async () => {}).constructor('github', 'context', 'core', 'process', readFileSync(step, 'utf8'));
// GitHub replaces spaces in file names with dots
const sigName = basename(sig).replaceAll(' ', '.');

async function release(files, { failUpload = false, draft = true } = {}) {
  let assets = Object.entries(files).map(([name, data], i) => ({ id: i + 1, name, data }));
  const calls = [];
  const check = (o) => { assert.equal(o.owner, 'nextai-translator'); assert.equal(o.repo, 'nextai-translator'); };
  const repos = {
    getRelease: async (o) => { check(o); assert.equal(o.release_id, '42'); return { data: { id: 42, draft } }; },
    listReleaseAssets: async (o) => { check(o); assert.equal(o.release_id, '42'); return { data: assets.map(({ id, name }) => ({ id, name })) }; },
    getReleaseAsset: async (o) => { check(o); assert.equal(o.headers.accept, 'application/octet-stream'); const b = Buffer.from(assets.find((a) => a.id === o.asset_id).data); return { data: b.buffer.slice(b.byteOffset, b.byteOffset + b.length) }; },
    deleteReleaseAsset: async (o) => { check(o); calls.push('delete ' + assets.find((a) => a.id === o.asset_id).name); assets = assets.filter((a) => a.id !== o.asset_id); },
    uploadReleaseAsset: async (o) => { check(o); assert.equal(o.release_id, '42'); if (failUpload) throw new Error('upload failed'); assert(!assets.some((a) => a.name === o.name)); calls.push('upload ' + o.name); assets.push({ id: 99, name: o.name, data: o.data }); },
  };
  const log = [];
  const core = { info: (t) => log.push(t), warning: (t) => { calls.push('warning'); console.log('Warning:', t); } };
  let error;
  try { await run({ rest: { repos } }, { repo: { owner: 'nextai-translator', repo: 'nextai-translator' } }, core, { env: { release_id: '42' } }); } catch (e) { error = e; }
  return { calls, log, error, latest: assets.find((a) => a.name === 'latest.json')?.data };
}

const before = readFileSync(latest, 'utf8');
const files = { 'NextAI.Translator_0.6.87_x64-setup.exe.sig': 'x64', [sigName]: readFileSync(sig, 'utf8'), 'latest.json': before };

const good = await release(files);
assert.ifError(good.error);
assert.deepEqual(good.calls, ['delete latest.json', 'upload latest.json']);
const old = JSON.parse(before), now = JSON.parse(good.latest);
const added = Object.keys(now.platforms).filter((k) => !(k in old.platforms)).sort();
console.log('Added:', added, now.platforms['windows-aarch64'].url);
assert.deepEqual(added, ['windows-aarch64', 'windows-aarch64-nsis']);
for (const k of added) {
  assert.equal(now.platforms[k].url, 'https://github.com/nextai-translator/nextai-translator/releases/latest/download/NextAI.Translator_0.6.87_arm64-setup.exe');
  assert.equal(now.platforms[k].signature, files[sigName]);
  delete now.platforms[k];
}
assert.deepEqual(now, old);
console.log('OK: all other entries are unchanged');

const again = await release({ ...files, 'latest.json': good.latest });
assert.equal(again.latest, good.latest);
console.log('OK: a second run gives the same file');

const { [sigName]: _, ...without } = files;
const none = await release(without);
assert.ifError(none.error);
assert.deepEqual(none.calls, ['warning']);
assert.equal(none.latest, before);
console.log('OK: without an Arm64 signature nothing changes');

const failed = await release(files, { failUpload: true });
assert(failed.error);
assert.equal(failed.log.at(-1), good.latest);
console.log('OK: a failed upload stops the job, and the log has the new file');

const { 'latest.json': __, ...deleted } = files;
const broken = await release(deleted);
assert(broken.error);
assert.deepEqual(broken.calls, []);
console.log('OK: after such a failure a re-run stops with an error and changes nothing:', broken.error.message);

const repaired = await release({ ...deleted, 'latest.json': failed.log.at(-1) });
assert.ifError(repaired.error);
assert.equal(repaired.latest, good.latest);
console.log('OK: with the file from the log in place, a re-run works');

const published = await release(files, { draft: false });
assert.ifError(published.error);
assert.deepEqual(published.calls, ['warning']);
assert.equal(published.latest, before);
console.log('OK: on a public release nothing is deleted or uploaded');
