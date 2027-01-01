// For tests only. Runs the "latest.json" steps of both release workflows with a stand-in for GitHub, on the real file list of a release.
// node b8-omnilogue-latest.mjs STEPS.json RELEASE.json OLD-latest.json OUT [SIGNATURE-FILE]
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
const [stepsFile, releaseFile, oldFile, out, signatureFile] = process.argv.slice(2);
const require = createRequire(path.resolve('x.js'));
const steps = JSON.parse(fs.readFileSync(stepsFile)), release = JSON.parse(fs.readFileSync(releaseFile)), old = JSON.parse(fs.readFileSync(oldFile));
const AsyncFunction = (async () => {}).constructor;
const version = release.tag_name.slice(1), base = `https://github.com/jhlee0409/omnilogue/releases/download/${release.tag_name}/`;
const armNames = [`Claude.Code.History.Viewer_${version}_arm64-setup.exe`, `Claude.Code.History.Viewer_${version}_arm64_en-US.msi`];
const armSignature = signatureFile ? fs.readFileSync(signatureFile, 'utf8') : 'arm64-signature';
let failed = false;
const check = (name, ok, more = '') => { console.log(`${ok ? 'ok      ' : 'FAILED  '}${name}`, ok ? '' : more); if (!ok) failed = true; };

async function run(script, change) {
  const assets = release.assets.map(a => ({ ...a })), calls = [];
  const add = (name, text) => assets.unshift({ id: 900000 + assets.length, name, text });
  const remove = name => assets.splice(assets.findIndex(a => name.test(a.name)), 1);
  change(add, remove);
  let sent = null;
  const rest = {
    getRelease: async () => ({ data: { ...release, assets } }),
    getReleaseAsset: async ({ asset_id }) => {
      const a = assets.find(a => a.id === asset_id);
      if (a.text === null) throw new Error('not reachable');
      if (a.text !== undefined) return { data: new TextEncoder().encode(a.text).buffer };
      const entry = Object.values(old.platforms).find(p => p.url.endsWith('/' + a.name.replace(/\.sig$/, '')));
      return { data: new TextEncoder().encode(entry.signature).buffer };
    },
    deleteReleaseAsset: async ({ asset_id }) => { calls.push('delete ' + assets.find(a => a.id === asset_id).name); },
    getContent: async () => { throw new Error('stand-in'); },
  };
  const github = { rest: { repos: rest }, request: async r => { calls.push(r.method + ' ' + r.url.split('/').pop()); sent = JSON.parse(r.data); } };
  const core = { setOutput() {}, warning() {} };
  const log = console.log; console.log = () => {};
  try { await new AsyncFunction('github', 'context', 'core', 'require', 'process', script)(github, { repo: { owner: 'jhlee0409', repo: 'omnilogue' } }, core, require, { env: { RELEASE_ID: String(release.id) } }); }
  catch (e) { return { error: e.message, sent, calls }; } finally { console.log = log; }
  return { sent, calls };
}
const plain = p => JSON.stringify(Object.fromEntries(Object.entries(p).sort()));
fs.mkdirSync(out, { recursive: true });
for (const [name, script] of Object.entries(steps)) {
  console.log('---', name);
  const none = await run(script, () => {});
  check('Without Arm64 files the entries are those of the published latest.json', none.sent && plain(none.sent.platforms) === plain(old.platforms), none.error ?? JSON.stringify(none.sent?.platforms));
  const all = add => { for (const n of armNames) { add(n); add(n + '.sig', armSignature); } add(`Claude.Code.History.Viewer_${version}_arm64-portable.zip`); };
  const both = await run(script, all);
  const { 'windows-aarch64': arm, ...rest } = both.sent?.platforms ?? {};
  check('With Arm64 files all other entries stay the same', plain(rest) === plain(old.platforms), both.error);
  check('The Arm64 entry has the Arm64 installer and its signature', arm?.url === base + armNames[0] && arm?.signature === armSignature, JSON.stringify(arm));
  console.log('        calls:', both.calls.join(', '));
  if (both.sent) fs.writeFileSync(path.join(out, name + '.json'), JSON.stringify(both.sent, null, 2));
  const unsigned = await run(script, add => add(armNames[0]));
  check('An Arm64 installer without a signature is left out', unsigned.sent && plain(unsigned.sent.platforms) === plain(old.platforms), unsigned.error);
  const unread = await run(script, add => { add(armNames[0]); add(armNames[0] + '.sig', null); });
  check('An Arm64 signature that cannot be read is left out', unread.sent && plain(unread.sent.platforms) === plain(old.platforms), unread.error);
  if (name === 'updater-release') {
    const noX64 = await run(script, (add, remove) => { all(add); remove(/_x64-setup\.exe\.sig$/); });
    check('Without the x64 signature it stops before it changes anything, as before', noX64.error?.includes('windows-x86_64') && !noX64.calls.length, noX64.error);
  }
}
const site = fs.readFileSync('docs/assets/site.js', 'utf8').match(/windows: \{[^}]*file: \/(.+?)\/i/)[1];
check('The download button of the website does not match an Arm64 file', ![...armNames, `Claude.Code.History.Viewer_${version}_arm64-portable.zip`].some(n => new RegExp(site, 'i').test(n)), site);
process.exit(failed ? 1 : 0);
