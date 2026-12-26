// Render the small texture picker images with the app's real Baku shaders.
// node scripts/render-surface-swatches.mjs [output folder]
import {execFileSync} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {scans} from '../bridges/baku/scene_spec.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const kit = join(root, 'bridges/baku');
const destination = resolve(process.argv[2] || join(root, 'assets/surfaces'));
const script = readFileSync(join(kit, 'directed.js'), 'utf8');
const sizes = {dark_rock: .48, walnut: .42, jute: .051, plaster: .25, steel: .54, soil: .68, shore: .72, ochre: .74};

// Vary the physical area in frame to make a thread as legible as a crack.
// The same raking light, environment and exposure reveal the relative finish.
function plate(source) {
  const w = sizes[source.replace(/^scan:/, '')];
  if (!w) throw new Error('Set a physical width for ' + source);
  return {
    version: 1, seed: 33, environment: { panorama: { source: 'studio_window', strength: .52, turn: -30 } },
    camera: { position: [.32 * w, -1.8 * w, 1.35 * w], target: [0, 0, 0], ortho: w },
    objects: [{ id: 'top', type: 'box', size: [2.1 * w, 2.1 * w, .08 * w], position: [0, 0, -.04 * w], material: 'sample' }],
    materials: [{ id: 'sample', texture: source === 'dark_rock' ? { source, tile: 1.6 } : { source } }],
    lights: [{ id: 'key', type: 'area', position: [-1.1 * w, .5 * w, .57 * w], target: [0, 0, 0], power: 64 * w * w, size: .44 * w }],
  };
}

const session = 'crimson-swatch-' + randomUUID().slice(0, 12);
function ba(action, ...args) {
  const start = action === 'session.reset' ? [] : ['--no-start'];
  const res = execFileSync(process.env.BAKU_BIN || 'ba', ['--session', session, ...start, action, ...args], {
    encoding: 'utf8', timeout: 120_000, env: { ...process.env, BAKU_GPU: '0' }
  });
  return JSON.parse(res);
}

const folder = mkdtempSync(join(tmpdir(), 'crimson-swatch-'));
const output = [];
try {
  for (const file of ['stage.js', 'scene_spec.js', 'surfaces.js', 'finish.js']) copyFileSync(join(kit, file), join(folder, file));
  for (const source of scans.keys()) {
    const name = source.replace(':', '-') + '.png';
    const params = { width: 256, height: 96, frames: 24, fps: 24, samples: 28, quality: 'final',
      review: 0, card: false, draft: false, elapsed_ms: 0, kit, scene: plate(source) };
    const file = join(folder, 'shot.js');
    writeFileSync(file, 'const PARAMS=JSON.parse(' + JSON.stringify(JSON.stringify(params)) + ');\n' + script);
    ba('session.reset', '--width', '256', '--height', '96', '--fps', '24', '--samples', '28');
    ba('script.run', '--path', file);
    const result = ba('render.frame', '--frame', '1', '--attach', 'none', '--device', 'CPU', '--path', join(folder, name));
    if (result.device !== 'CPU' || result.stats?.is_blank) throw new Error('No usable image for ' + source);
    output.push(name);
  }
  mkdirSync(destination, { recursive: true });
  for (const name of output) copyFileSync(join(folder, name), join(destination, name));
} finally {
  try { ba('session.shutdown'); } finally { rmSync(folder, { recursive: true, force: true }); }
}
