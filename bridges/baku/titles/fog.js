// The words are openings in a dark wall, and there is light and fog behind them.
import { Stage, hex, nodes, animate } from './stage.js';
import bpy from 'bpy';

const s = new Stage(PARAMS, { exposure: 0, contrast: 1.25 });
const P = s.P;
s.dark();
const tall = P.height / P.width;
const words = s.title({ wide: 7.4, high: Math.min(10 * tall * 0.6, 7.4), bevel: 0, spacing: 1.12, caps: true, face: '/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf' });
const wall = s.box('Wall', [40, 0.6, 40], [0, 0.3, 0], s.material('Wall', { 'Base Color': [0.012, 0.012, 0.014, 1], Roughness: 0.35 }, { air: 0 }), 0);
s.press(wall, words, 0.7);
for (const ob of words.letters) ob.hide_render = true;
// Fog on both sides of the wall, thicker in some places, and slowly moving.
const fog = s.box('Fog', [30, 14, 24], [0, -1, 0], null, 0);
const mat = bpy.data.materials.new('Fog');
{
  const g = nodes(mat.node_tree);
  mat.node_tree.nodes.remove(mat.node_tree.nodes.get('Principled BSDF'));
  const now = g.n('Value');
  now.name = 'Now';
  animate(g.tree, 'nodes["Now"].outputs[0].default_value', null, [[1, 0], [P.frames, s.seconds]], 'LINEAR');
  const where = g.n('NewGeometry').outputs.get('Position');
  const smoke = g.n('TexNoise', { Vector: g.vec('ADD', where, g.n('CombineXYZ', { X: g.math('MULTIPLY', now.outputs[0], -0.35), Z: g.math('MULTIPLY', now.outputs[0], 0.1) }).outputs[0]), W: g.math('MULTIPLY', now.outputs[0], 0.12), Scale: 0.42, Detail: 4, Roughness: 0.55 }, { noise_dimensions: '4D' }).outputs[0];
  g.link(g.n('VolumePrincipled', { Color: [0.9, 0.93, 1, 1], Density: g.range(smoke, 0.35, 0.75, 0.004, 0.06, true), Anisotropy: 0.55 }).outputs[0], mat.node_tree.nodes.get('Material Output').inputs.get('Volume'));
}
fog.data.materials.append(mat);
const light = s.lamp('Behind', [-3.5, 7, 1.2], [0, 0, 0], [0.5, 0.5], 4500, '#ffe6c8');
animate(light, 'location', 0, [[1, -4.5], [P.frames, 0.7]]);
animate(light.data, 'energy', null, [[1, 0], [1 + P.frames * 0.45, 4500], [P.frames, 5500]]);
s.lamp('Edge', [6, -5, 5], [0, 0, 0], [2, 6], 30, '#7f9dff');
s.fly([[-0.8, -11, -0.7], [0, -10.2, -0.3]], { look: [[-0.2, 0, 0], [0, 0, 0]], lens: 36, shake: 0.2, pace: [1.3, 0.3] });
s.lens({ bloom: 0.45, threshold: 1.3, size: 0.75 });
return s.done();
