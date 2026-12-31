// Uploads the files of one matrix entry with tauri-action's own upload code, to a GitHub that exists only in a JSON file.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

type Asset = { id: number; name: string; label: string; state: string; size: number; content: string };
const file = process.env.STATE!;
const leg = JSON.parse(process.env.LEG!) as { os: string; arch: string; files: [string, string][] };
const failure = process.env.FAILURE ?? '';
const state = JSON.parse(readFileSync(file, 'utf8')) as { next: number; assets: Asset[] };
const save = () => writeFileSync(file, JSON.stringify(state, null, 2));
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } });

const github = async (input: unknown, options: { method?: string; body?: unknown } = {}) => {
  const url = new URL(String(input));
  const method = options.method ?? 'GET';
  const id = Number(/\/releases\/assets\/(\d+)$/.exec(url.pathname)?.[1]);
  if (method === 'GET' && /\/releases\/1\/assets$/.test(url.pathname)) return json(200, state.assets.map(({ content, ...asset }) => asset));
  const asset = state.assets.find((item) => item.id === id);
  if (method === 'GET' && id) {
    // GitHub's documentation doesn't say what an unfinished file returns, so both an error and an empty file are tried.
    return asset && (asset.state === 'uploaded' || process.env.UNFINISHED === 'empty')
      ? new Response(asset.content, { status: 200, headers: { 'content-type': 'application/octet-stream' } })
      : json(404, { message: 'Not Found' });
  }
  if (method === 'DELETE' && id) {
    state.assets = state.assets.filter((item) => item !== asset);
    save();
    console.log(`  GitHub: deleted ${asset?.name} (${asset?.state})`);
    return new Response(null, { status: asset ? 204 : 404 });
  }
  if (method === 'POST' && /\/releases\/1\/assets$/.test(url.pathname)) {
    const name = url.searchParams.get('name')!;
    if (state.assets.some((item) => item.name === name)) return json(422, { message: 'already_exists' });
    let content = options.body as string;
    if (typeof content !== 'string') {
      const parts: Buffer[] = [];
      for await (const part of content as unknown as AsyncIterable<Uint8Array>) parts.push(Buffer.from(part));
      content = Buffer.concat(parts).toString();
    }
    const broken = name === 'latest.json' && failure;
    if (broken === 'stops') {
      console.log('  The machine stops here.');
      process.exit(1);
    }
    if (broken !== 'nothing-left') {
      state.assets.push({ id: state.next++, name, label: url.searchParams.get('label') ?? '', state: broken ? 'starter' : 'uploaded', size: broken ? 0 : content.length, content: broken ? '' : content });
      save();
    }
    return broken ? json(502, { message: 'Bad Gateway' }) : json(201, {});
  }
  throw new Error(`Not simulated: ${method} ${url}`);
};
globalThis.fetch = github as typeof fetch;
(globalThis as Record<string, unknown>).simulatedGitHub = github;

const { createArtifact, retry } = await import('./src/utils');
const { uploadAssets } = await import('./src/upload-release-assets');
const { uploadVersionJSON } = await import('./src/upload-version-json');
const { retryAttempts } = await import('./src/inputs');

const info = { name: 'Subtitle Translator', mainBinaryName: 'SubtitleTranslator', version: '9.9.9', targetPlatform: leg.os, wixLanguage: 'en-US', unzippedSigs: true } as never;
const folder = join(process.env.RUNNER_TEMP!, 'files', `${leg.os}-${leg.arch}`);
if (!existsSync(folder)) mkdirSync(folder, { recursive: true });
const artifacts = leg.files.flatMap(([name, bundle]) =>
  [name, `${name}.sig`].map((item) => {
    const path = join(folder, item);
    writeFileSync(path, `${leg.os} ${leg.arch} ${item}`);
    return createArtifact({ info, path, arch: leg.arch, bundle });
  }),
);

// The same calls as in tauri-action's index.ts.
try {
  await uploadAssets(1, artifacts, retryAttempts);
  const preserved = {};
  await retry(() => uploadVersionJSON('9.9.9', '', 1, artifacts, info, true, preserved), retryAttempts === 0 ? 3 : retryAttempts);
} catch (error) {
  console.log(`  Failed: ${(error as Error).message}`);
  process.exit(1);
}
