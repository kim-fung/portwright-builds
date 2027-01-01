// Asks Sabaki's own src/updater.js which file it offers, for a list of release files.
const { createRequire } = require('module'), assert = require('assert'), fs = require('fs'), os = require('os'), { join } = require('path');
const root = process.argv[2], built = fs.readdirSync(process.argv[3]).filter((f) => f.startsWith('sabaki-')), version = require(join(root, 'package.json')).version;
const others = ['linux-aarch64-beta.flatpak', 'linux-arm64.AppImage', 'linux-x64.AppImage', 'linux-x86_64-beta.flatpak', 'mac-arm64.dmg', 'mac-x64.dmg'].map((f) => `sabaki-v${version}-${f}`);
let names;
const electron = { app: { getVersion: () => '0.1.0' }, net: { request: () => ({ on(event, f) { if (event === 'response') this.f = f; return this }, end() { const h = {}; const r = { on(e, f) { h[e] = f; return this } }; this.f(r); h.data(JSON.stringify({ tag_name: 'v' + version, assets: [...names, 'SHA256SUMS'].sort().map((n) => ({ browser_download_url: `https://github.com/SabakiHQ/Sabaki/releases/download/v${version}/${n}` })) })); h.end() } }) } };
require('module')._load = ((load) => (id, ...rest) => (id === 'electron' ? electron : load(id, ...rest)))(require('module')._load);
const updater = require(join(root, 'src/updater.js'));
(async () => {
  for (const [title, list, arm] of [['with Arm64', [...built, ...others], `sabaki-v${version}-win-arm64-setup.exe`], ['without Arm64', [...built.filter((f) => !f.includes('win-arm64')), ...others], undefined]]) {
    names = list;
    for (const [platform, arch, want] of [['win32', 'x64', `sabaki-v${version}-win-x64-setup.exe`], ['win32', 'arm64', arm], ['darwin', 'arm64', `sabaki-v${version}-mac-arm64.dmg`], ['darwin', 'x64', `sabaki-v${version}-mac-x64.dmg`], ['linux', 'x64', `sabaki-v${version}-linux-x64.AppImage`], ['linux', 'arm64', `sabaki-v${version}-linux-arm64.AppImage`]]) {
      os.arch = () => arch; os.platform = () => platform;
      const got = (await updater.check('SabakiHQ/Sabaki')).downloadUrl?.split('/').pop();
      console.log(`Release ${title}, ${platform} ${arch}: ${got ?? 'no file, so the release page'}`);
      assert.equal(got, want);
    }
  }
})().catch((e) => { console.error(e); process.exit(1) });
