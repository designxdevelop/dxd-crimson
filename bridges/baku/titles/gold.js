// Gold laid into black rock, found by the light as it passes.
import { Stage, hex, animate } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0, contrast: 1.25 });
const P = s.P;
s.dark();
const tall = P.height / P.width;
const words = s.title({ wide: 7.6, high: Math.min(10 * tall * 0.62, 7.6), depth: 0.1, bevel: 0.012, spacing: 1.06, caps: true, face: '/System/Library/Fonts/Supplemental/BigCaslon.ttf' });
const wall = s.box('Wall', [40, 2, 40], [0, 1, 0], s.material('Rock', (g) => {
  const spot = g.vec('ADD', g.n('NewGeometry').outputs.get('Position'), [31.7, 0, 12.4]);
  const grain = g.n('TexNoise', { Vector: spot, Scale: 38, Detail: 6, Roughness: 0.7 }).outputs[0];
  const chips = g.n('TexVoronoi', { Vector: g.vec('ADD', spot, g.vec('SCALE', g.n('TexNoise', { Vector: spot, Scale: 3, Detail: 4 }).outputs[1], undefined, 0.35)), Scale: 1.3, Detail: 4, Roughness: 0.6 }, { feature: 'F1' }).outputs[0];
  const ridges = g.n('TexNoise', { Vector: spot, Scale: 0.9, Detail: 13, Roughness: 0.66 }, { noise_type: 'RIDGED_MULTIFRACTAL' }).outputs[0];
  const height = g.math('ADD', g.math('MULTIPLY', grain, 0.06), g.math('ADD', g.math('MULTIPLY', chips, 0.5), g.math('MULTIPLY', ridges, 0.22)));
  return { 'Base Color': g.mix(g.range(grain, 0.3, 0.7, 0, 1, true), hex('#17181b'), hex('#3b3a3c')), Roughness: g.range(chips, 0.1, 0.6, 0.42, 0.7), Normal: g.n('Bump', { Strength: 1, Distance: 0.22, Height: height }).outputs[0] };
}, { air: 0 }), 0);
s.press(wall, words, 0.1);
const gold = s.material('Gold', (g) => {
  const where = g.n('NewGeometry').outputs.get('Position');
  const beaten = g.n('TexNoise', { Vector: where, Scale: 7, Detail: 5, Roughness: 0.6 }).outputs[0];
  return { 'Base Color': hex('#e8a94c'), Metallic: 1, Roughness: g.range(beaten, 0.3, 0.7, 0.2, 0.42), Normal: g.n('Bump', { Strength: 0.5, Distance: 0.05, Height: beaten }).outputs[0] };
}, { air: 0 });
for (const ob of words.letters) ob.data.materials.append(gold);
// The sun goes by behind something that is not in the picture. Low over the wall it finds the rock; in front of it, the gold.
const sun = s.lamp('Sun', [-9, -1.7, 4.4], [0, 0, 0], [0.5, 0.5], 1900, '#ffdcb4');
const glint = s.lamp('Glint', [-9, -11, 3], [0, 0, 0], [9, 9], 1500, '#fff0dc');
const slide = (ob, from, to) => {
  const keys = [[], [], []];
  for (let f = 1; f <= P.frames; f += 2) {
    const w = 1 - (1 - Math.min(1, (f - 1) / (P.frames * 0.85))) ** 2;
    keys.forEach((k, i) => k.push([f, from[i] + (to[i] - from[i]) * w]));
  }
  keys.forEach((k, i) => animate(ob, 'location', i, k));
};
slide(sun, [-9.5, -1.3, 4.8], [-4.5, -2.2, 5.2]);
slide(glint, [-19, -9, 2], [-1.2, -11, 3.5]);
animate(sun.data, 'energy', null, [[1, 0], [1 + P.frames * 0.35, 1500], [P.frames, 1900]]);
s.lamp('Sky', [6, -8, 6], [0, 0, 0], [9, 9], 70, '#7ea2e6');
s.fly([[0.7, -10.9, -1.2], [0, -10, -0.3]], { look: [[0.25, 0, -0.1], [0, 0, 0]], lens: 36, shake: 0.2, pace: [1.3, 0.3] });
s.lens({ bloom: 0.3, threshold: 1.3 });
return s.done();
