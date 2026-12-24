// Metal runs into the letters of a mould, white at its front, and cools behind it.
import { Stage, hex, animate } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0, contrast: 1.25 });
const P = s.P;
s.dark();
const tall = P.height / P.width;
// Everything lies in a frame 10 m wide.
const words = s.title({ wide: 7.6, high: Math.min(10 * tall * 0.62, 7.6), depth: 0.5, bevel: 0, spacing: 1.04, face: '/System/Library/Fonts/Supplemental/BigCaslon.ttf' });
const [half, top] = [words.width / 2, words.height / 2];

/** Seconds since the metal came by, at a point of the letters. It comes from the left and finds its way. */
const since = (g, from, takes) => {
  const p = g.n('SeparateXYZ', { Vector: g.n('NewGeometry').outputs.get('Position') }).outputs;
  const wander = g.n('TexNoise', { Vector: g.n('NewGeometry').outputs.get('Position'), Scale: 0.9, Detail: 3, Roughness: 0.55 }).outputs[0];
  const u = g.math('DIVIDE', g.math('ADD', p.get('X'), half), half * 2);
  const v = g.math('DIVIDE', g.math('SUBTRACT', top, p.get('Z')), top * 2);
  const way = g.math('ADD', g.math('ADD', g.math('MULTIPLY', u, 0.72), g.math('MULTIPLY', v, 0.16)), g.math('MULTIPLY', g.math('SUBTRACT', wander, 0.5), 0.34));
  const now = g.n('Value');
  now.name = 'Now';
  animate(g.tree, 'nodes["Now"].outputs[0].default_value', null, [[1, -from], [P.frames, s.seconds - from]], 'LINEAR');
  return g.math('SUBTRACT', now.outputs[0], g.math('MULTIPLY', way, takes));
};
const takes = Math.min(1.5, s.seconds * 0.42);
const melt = s.material('Metal', (g) => {
  const age = since(g, 0.12, takes);
  const there = g.range(age, 0, 0.02, 0, 1);
  const where = g.n('NewGeometry').outputs.get('Position');
  const skin = g.n('TexNoise', { Vector: where, W: g.math('MULTIPLY', age, 0.25), Scale: 2.2, Detail: 7, Roughness: 0.6, Distortion: 1.4 }, { noise_dimensions: '4D' }).outputs[0];
  // It cools unevenly: a dark skin forms and tears.
  const heat = g.math('ADD', g.range(age, 0, s.seconds * 0.8, 2700, 1750), g.math('MULTIPLY', g.math('SUBTRACT', skin, 0.5), g.range(age, 0, 1.2, 200, 1500)));
  const glow = g.math('MULTIPLY', g.math('POWER', g.range(heat, 950, 2700, 0, 1), 2.2), 7);
  return {
    'Base Color': g.mix(there, [0.006, 0.005, 0.005, 1], [0.95, 0.62, 0.3, 1]),
    Metallic: there,
    Roughness: g.range(age, 0, 2, 0.12, 0.3),
    'Emission Color': g.n('Blackbody', { Temperature: g.math('MAXIMUM', heat, 900) }).outputs[0],
    'Emission Strength': g.math('MULTIPLY', glow, there),
    Normal: g.n('Bump', { Strength: 0.35, Distance: 0.05, Height: skin }).outputs[0],
  };
}, { air: 0 });
for (const ob of words.letters) ob.data.materials.append(melt);

// The mould: a block of black sand, the letters pressed into it.
const wall = s.box('Mould', [40, 1, 40], [0, 0.5, 0], s.material('Sand', (g) => {
  const where = g.n('NewGeometry').outputs.get('Position');
  const grain = g.n('TexNoise', { Vector: where, Scale: 60, Detail: 4, Roughness: 0.7 }).outputs[0];
  const lumps = g.n('TexNoise', { Vector: where, Scale: 2.4, Detail: 9, Roughness: 0.62 }).outputs[0];
  return { 'Base Color': g.mix(lumps, [0.012, 0.011, 0.012, 1], [0.05, 0.045, 0.045, 1]), Roughness: 0.75, Normal: g.n('Bump', { Strength: 0.7, Distance: 0.05, Height: g.math('ADD', g.math('MULTIPLY', grain, 0.25), lumps) }).outputs[0] };
}, { air: 0 }), 0);
s.press(wall, words, 0.16);
s.lamp('Rim', [-7, -5, 6], [0, 0, 0], [6, 1], 160, '#7f9dff');
s.drift({ kind: 'embers', count: 140, along: 3, from: -9, wide: 6, tall: 6 });
s.fly([[-1.1, -9.6, -1.6], [0, -10.4, -0.5]], { look: [[-0.5, 0, -0.1], [0, 0, 0]], lens: 36, shake: 0.25, pace: [1.5, 0.2], fstop: 1.4, focus: 10 });
s.lens({ bloom: 0.5, threshold: 1.6, size: 0.7 });
return s.done();
