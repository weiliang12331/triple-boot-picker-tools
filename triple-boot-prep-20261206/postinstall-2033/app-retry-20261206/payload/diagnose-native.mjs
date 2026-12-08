#!/usr/bin/env node
// Real Linux checks: native libraries, a PNG encode, an actual PTY subprocess,
// ripgrep execution and the published Web frontend. No model/account calls.
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';
const project = path.resolve(process.argv[2] || '.');
const store = path.join(project, 'node_modules', '.pnpm');
let failures = 0;
function packageRoot(name) {
  for (const folder of fs.readdirSync(store)) {
    const candidate = path.join(store, folder, 'node_modules', ...name.split('/'));
    const meta = path.join(candidate, 'package.json');
    if (!fs.existsSync(meta)) continue;
    try {
      if (JSON.parse(fs.readFileSync(meta, 'utf8')).name === name) return fs.realpathSync(candidate);
    } catch { /* skip nonpackages */ }
  }
  throw new Error(`Published package not installed: ${name}`);
}
async function load(name, subpath = '') {
  const root = packageRoot(name);
  const require = createRequire(path.join(root, 'package.json'));
  const entry = require.resolve(subpath ? `${name}/${subpath}` : root);
  const mod = await import(pathToFileURL(entry).href);
  return { api: mod.default ?? mod, namespace: mod, root };
}
async function check(name, fn) {
  try { await fn(); console.log(`PASS ${name}`); }
  catch (error) { failures++; console.error(`FAIL ${name}: ${error.stack || error}`); }
}
if (process.platform !== 'linux' || process.arch !== 'x64') {
  console.error('This check must load the real Linux x64 libraries. Windows is not an acceptance substitute.');
  process.exit(2);
}
await check('Node built-in SQLite', async () => {
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(':memory:');
  if (db.prepare('select 42 as n').get().n !== 42) throw new Error('SQLite query failed');
  db.close();
});
await check('koffi native FFI', async () => {
  const { api } = await load('koffi');
  if (api.sizeof('int') !== 4) throw new Error('Unexpected native sizeof(int)');
});
await check('sharp + libvips PNG encode', async () => {
  const { api } = await load('sharp');
  const b = await api({ create: { width: 2, height: 2, channels: 3, background: '#123456' } }).png().toBuffer();
  if (b.subarray(1, 4).toString() !== 'PNG') throw new Error('No PNG produced');
});
await check('Linux Landlock launcher functional probe', async () => {
  const { namespace } = await load('@deepseek-ai/node-addon-system', 'landlock-run');
  const launcher = namespace.launcherPath();
  if (!fs.statSync(launcher).isFile()) throw new Error('Missing published Linux Landlock binary');
  const verdict = namespace.probe(launcher, { timeoutMs: 5000 });
  if (verdict === 'unusable') throw new Error('Kernel cannot enforce the bundled Landlock sandbox');
  console.log(`Landlock enforcement: ${verdict}`);
});
await check('node-addon-require-builtin binding', async () => {
  const { api } = await load('node-addon-require-builtin');
  const info = api.getBindingInfo();
  if (!info || typeof info !== 'object') throw new Error('No binding info returned');
});
await check('node-pty real /bin/bash subprocess', async () => {
  const { api } = await load('node-pty');
  await new Promise((resolve, reject) => {
    const p = api.spawn('/bin/bash', ['--noprofile', '--norc', '-c', 'printf DSH_PTY_OK'], {
      name: 'xterm-256color', cols: 80, rows: 24, cwd: project, env: { ...process.env },
    });
    let output = '';
    const timer = setTimeout(() => { try { p.kill(); } catch {} reject(new Error('PTY timeout')); }, 10000);
    p.onData(data => { output += data; });
    p.onExit(event => {
      clearTimeout(timer);
      if (event.exitCode === 0 && output.includes('DSH_PTY_OK')) resolve();
      else reject(new Error(`PTY exit=${event.exitCode}, output=${JSON.stringify(output)}`));
    });
  });
});
await check('published Linux ripgrep execute', async () => {
  const { api } = await load('@vscode/ripgrep');
  const p = spawnSync(api.rgPath, ['--version'], { encoding: 'utf8', timeout: 10000 });
  if (p.error || p.status !== 0 || !p.stdout.includes('ripgrep')) throw p.error || new Error(p.stderr || `exit ${p.status}`);
  console.log(p.stdout.split('\n')[0]);
});
await check('Web frontend HTML + referenced local assets', async () => {
  const root = packageRoot('@deepseek-ai/dsh-web-frontend');
  const dist = path.join(root, 'dist');
  const html = fs.readFileSync(path.join(dist, 'index.html'), 'utf8');
  if (!html.toLowerCase().includes('<html')) throw new Error('Missing published frontend HTML');
  const refs = [...html.matchAll(/(?:src|href)=["']([^"']+\.(?:js|css)(?:\?[^"']*)?)["']/g)].map(m => m[1]);
  if (!refs.length) throw new Error('No local JS/CSS asset references found');
  for (const ref of refs) {
    if (/^https?:/.test(ref)) throw new Error(`Unexpected external startup asset: ${ref}`);
    const file = path.join(dist, ref.split('?')[0].replace(/^\//, ''));
    if (!fs.statSync(file).isFile()) throw new Error(`Missing frontend asset: ${ref}`);
  }
});
console.log(JSON.stringify({ linuxNativeChecks: true, failures, accountLogin: false, modelCalls: false }));
process.exitCode = failures ? 1 : 0;
