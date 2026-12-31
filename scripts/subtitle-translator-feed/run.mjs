// Runs the matrix of the patched release workflow in its order, one entry at a time, and then the project's own check in `publish`.
import { execFileSync, spawnSync } from 'node:child_process';
import { readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

const [matrixFile, currentFile, releaseFolder] = process.argv.slice(2);
const matrix = JSON.parse(readFileSync(matrixFile, 'utf8'));
const current = JSON.parse(readFileSync(currentFile, 'utf8'));
const temp = process.env.RUNNER_TEMP;
const STATE = join(temp, 'github.json');
const repo = 'rockbenben/subtitle-translator';
// The deb and rpm are left out, because the check on main rejects their entries with or without this patch.
const describe = ({ platform, args, arch = 'x64' }) => {
  if (platform.startsWith('windows')) return { os: 'windows', arch, files: [[`Subtitle Translator_9.9.9_${arch}_en-US.msi`, 'msi'], [`Subtitle Translator_9.9.9_${arch}-setup.exe`, 'nsis']] };
  if (platform.startsWith('macos')) return { os: 'macos', arch: args.includes('aarch64') ? 'aarch64' : 'x64', files: [['Subtitle Translator.app.tar.gz', 'app']] };
  return { os: 'linux', arch: 'amd64', files: [['Subtitle Translator_9.9.9_amd64.AppImage', 'appimage']] };
};
const read = () => JSON.parse(readFileSync(STATE, 'utf8'));

function build(entries, failure, broken, unfinished) {
  let failed = false;
  for (const entry of entries) {
    const leg = describe(entry);
    console.log(` ${entry.platform} ${leg.arch}`);
    const result = spawnSync(process.execPath, [join(temp, 'leg.mjs')], {
      stdio: 'inherit',
      env: {
        ...process.env, STATE, LEG: JSON.stringify(leg), FAILURE: entry === broken ? failure : '', UNFINISHED: unfinished,
        GITHUB_TOKEN: 'not-a-token', GITHUB_API_URL: 'https://api.github.com', INPUT_PROJECTPATH: '.', INPUT_OWNER: 'rockbenben', INPUT_REPO: 'subtitle-translator',
        INPUT_RETRYATTEMPTS: '2', INPUT_ARGS: entry.args, INPUT_RELEASEASSETNAMEPATTERN: '[mainBinaryName]_[version]_[arch][_setup][ext]',
        INPUT_UPLOADUPDATERJSON: 'true', INPUT_UPDATERJSONPREFERNSIS: 'true', INPUT_UPLOADUPDATERSIGNATURES: 'true', INPUT_RELEASEDRAFT: 'true', INPUT_PRERELEASE: 'false',
        INPUT_UPLOADPLAINBINARY: 'false', INPUT_GENERATERELEASENOTES: 'false', INPUT_UPLOADWORKFLOWARTIFACTS: 'false',
      },
    });
    const state = read();
    if (!result.status && leg.os === 'windows') state.assets.push({ id: state.next++, name: `SubtitleTranslator_9.9.9_${leg.arch}_portable.exe`, label: '', state: 'uploaded', size: 1, content: 'x' });
    writeFileSync(STATE, JSON.stringify(state));
    if (result.status && entry.arch !== 'arm64') failed = true;
  }
  return failed;
}

function publish(failed) {
  if (failed) return 'stops: a required build failed';
  const { assets } = read();
  const feeds = assets.filter(({ name, state, size }) => name === 'latest.json' && state === 'uploaded' && size > 0);
  if (feeds.length !== 1) return 'stops: no latest.json';
  writeFileSync(join(temp, 'latest.json'), feeds[0].content);
  writeFileSync(join(temp, 'release.json'), JSON.stringify({ id: 1, draft: true, prerelease: false, tag_name: 'v9.9.9', assets }));
  try {
    execFileSync(process.execPath, [join(releaseFolder, '.github/scripts/verify-updater-feed.mjs'), 'verify', join(temp, 'release.json'), join(temp, 'latest.json'), 'v9.9.9', repo, 'SubtitleTranslator_9.9.9_x64_portable.exe'], { stdio: 'inherit' });
  } catch {
    return 'stops: the check rejects latest.json';
  }
  return `publishes: ${Object.keys(JSON.parse(feeds[0].content).platforms).sort().join(' ')}`;
}

const arm = matrix.filter(({ arch }) => arch === 'arm64');
const others = matrix.filter(({ arch }) => arch !== 'arm64');
if (matrix[0] !== arm[0] || arm.length !== 1) throw new Error('Arm64 is not first');
if (current.length !== 4 || current.some(({ arch }) => arch)) throw new Error('Not the workflow without the patch');
const last = [...others, ...arm];
const required = 'darwin-aarch64 darwin-aarch64-app darwin-x86_64 darwin-x86_64-app linux-x86_64 linux-x86_64-appimage';
const x64 = 'windows-x86_64 windows-x86_64-msi windows-x86_64-nsis';
const complete = `publishes: ${required} windows-aarch64 windows-aarch64-msi windows-aarch64-nsis ${x64}`;
const withoutArm = `publishes: ${required} ${x64}`;
const cases = [
  ['Arm64 first, nothing fails', matrix, '', {}, complete],
  ['Arm64 first, its upload fails and leaves nothing', matrix, 'nothing-left', {}, withoutArm],
  ['Arm64 first, the machine stops before its upload', matrix, 'stops', {}, withoutArm],
  ['Arm64 first, draft used again, the machine stops after deleting the old file', matrix, 'stops', { again: true }, withoutArm],
  ['Arm64 last, the machine stops after deleting the old file', last, 'stops', {}, 'stops: no latest.json'],
  ['Without the patch, nothing fails', current, '', {}, withoutArm],
  ...['error', 'empty'].flatMap((unfinished) => [
    [`Arm64 first, its upload breaks off (reading the file gives: ${unfinished})`, matrix, 'unfinished', { unfinished }, 'stops: a required build failed'],
    ...current.map((broken) => [
      `Without the patch, the upload of ${broken.platform} ${describe(broken).arch} breaks off (reading the file gives: ${unfinished})`,
      current, 'unfinished', { broken, unfinished }, 'stops: a required build failed',
    ]),
  ]),
];
const summary = [];
let wrong = false;
for (const [name, entries, failure, { again, broken = arm[0], unfinished = 'error' }, expected] of cases) {
  console.log(`\n=== ${name}`);
  rmSync(join(temp, 'files'), { recursive: true, force: true });
  writeFileSync(STATE, JSON.stringify({ next: 1, assets: [] }));
  if (again) build(matrix, '');
  const result = publish(build(entries, failure, broken, unfinished));
  const good = result === expected;
  wrong ||= !good;
  summary.push(`${good ? 'ok   ' : 'WRONG'} ${name}\n        ${result}`);
}
console.log(`\nRESULTS\n${summary.join('\n')}`);
process.exit(wrong ? 1 : 0);
