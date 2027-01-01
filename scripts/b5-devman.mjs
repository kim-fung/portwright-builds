// Lets webOS Dev Manager run a command over SSH on a small server on the same machine, in place of a TV.
import { createRequire } from 'node:module';
import { resolve } from 'node:path';
import { connect, until, wait } from './b5-webview.mjs';

const { Server, utils } = createRequire(resolve('ssh/package.json'))('ssh2');
const key = utils.generateKeyPairSync('ed25519');
let login;
new Server({ hostKeys: [utils.generateKeyPairSync('ed25519').private, utils.generateKeyPairSync('rsa', { bits: 2048 }).private] }, (client) => {
  client.on('authentication', (ctx) => {
    if (ctx.method === 'password' && ctx.password === 'test') { login = 'password'; return ctx.accept(); }
    if (ctx.method === 'publickey') {
      const known = utils.parseKey(key.public);
      if (ctx.key.data.equals(known.getPublicSSH()) && (!ctx.signature || known.verify(ctx.blob, ctx.signature, ctx.hashAlgo) === true)) { if (ctx.signature) login = 'key'; return ctx.accept(); }
    }
    ctx.reject(['password', 'publickey']);
  });
  client.on('handshake', (n) => console.log('SSH:', n.kex, n.srvHostKey, n.cs.cipher));
  client.on('error', (e) => console.log('SSH client:', e.message));
  client.on('ready', () => client.on('session', (accept) => accept().on('exec', (ok, no, info) => {
    const s = ok();
    s.write(info.command === 'id' ? 'uid=0(root) gid=0(root)\n' : `answer to: ${info.command}\n`);
    s.exit(0); s.end();
  })));
}).listen(2222, '127.0.0.1');

const app = await connect();
console.log('Browser:', await app.js('navigator.userAgent'));
await until('the main window has text', async () => (await app.text()).length > 30);
await wait(4000);
console.log('Window:', (await app.text()).slice(0, 500));
await app.picture('1-start');
const base = { profile: 'ose', name: 'test', host: '127.0.0.1', port: 2222, username: 'root', new: true };
for (const [how, more] of [['password', { password: 'test' }], ['key', { privateKey: { openSshData: key.private } }]]) {
  login = undefined;
  const out = await app.invoke('plugin:remote-command|exec', { device: { ...base, name: how, ...more }, command: 'hello ' + how, encoding: 'string' });
  console.log(how, JSON.stringify(out));
  if (out.ok?.stdout?.trim() !== 'answer to: hello ' + how || login !== how) throw new Error('No answer over SSH with a ' + how);
}
const list = await app.invoke('plugin:device-manager|list');
console.log('Devices:', JSON.stringify(list));
if (list.error) throw new Error('The device list fails');
await app.picture('2-end');
app.close();
process.exit(0);
