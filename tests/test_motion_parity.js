// Writes cases with the numbers the editor gets. tests/test_motion_parity.m compares them with the compositor's.
'use strict';
const M = require('../web/motion/model.js');
let seed = 7;
const chance = () => (seed = (seed * 48271) % 2147483647) / 2147483647;
const pick = list => list[Math.floor(chance() * list.length)];
const between = (lo, hi) => Math.round((lo + chance() * (hi - lo)) * 100) / 100;

const easings = ['linear', 'hold', 'easeIn', 'easeOut', 'easeInOut', 'spring', 'bounce', 'bezier', 'unknown', undefined];
const props = ['x', 'y', 'scale', 'rotation', 'opacity', 'width', 'blur', 'radius', 'contrast'];
const key = (property, time) => ({ property, time, value: between(-50, 150), easing: pick(easings),
  ...(chance() < .8 && { curve: [between(-.2, 1.2), between(-1, 2), between(0, 1), between(-1, 2)] }) });
function item(type = pick(['text', 'callout', 'shape', 'image', 'video', 'cursor', 'group', 'null', undefined])) {
  const out = { type, start_ms: Math.floor(between(-300, 300)), keyframes: [null, { property: 'x' }] };
  for (const p of props) {
    if (chance() < .4) out[p] = between(-20, 120);
    const times = new Set(Array.from({ length: Math.floor(chance() * 5) }, () => Math.floor(between(-400, 1500))));
    if (chance() < .6) for (const t of times) out.keyframes.push(key(p, t));
  }
  if (chance() < .5) out.loop = pick(['cycle', 'pingpong', 'bad', { x: 'cycle', y: 'pingpong', scale: 3 }]);
  if (chance() < .3) out.beat = { property: pick(props), bpm: between(60, 200), amount: between(-20, 20), offset: between(-100, 400) };
  const wave = () => ({ property: pick(props), amount: between(-20, 20), perSecond: between(.2, 9), seed: Math.floor(between(-9e5, 9e9)), offset: between(-500, 500) });
  if (chance() < .5) out.wiggle = pick([wave(), [wave(), wave(), null, { property: 'x' }], 'bad']);
  return JSON.parse(JSON.stringify(out));
}

const values = [], poses = [], boxes = [];
for (let i = 0; i < 400; i++) {
  const spec = item();
  for (let n = 0; n < 6; n++) {
    const time = between(-900, 6000);
    const box = M.boxFor(spec, time, 100, 100);  // Only for what a beat and a wiggle add to x and y.
    for (const p of props) {
      const plain = !spec.wiggle && !spec.beat;
      if (plain || p === 'x' || p === 'y') values.push({ spec, time, property: p, want: plain ? M.value(spec, p, time) : p === 'x' ? box.pivot.x : box.pivot.y });
    }
  }
}
for (let i = 0; i < 200; i++) {
  const phase = () => ({ duration: between(0, 900), stagger: between(0, 90), order: pick(['forward', 'backward', 'center', 'random', 'bad', undefined]),
    seed: Math.floor(between(-99, 9e9)), easing: pick(easings), curve: [.34, 1.56, .64, 1], x: between(-300, 300), y: between(-300, 300), scale: between(0, 300),
    rotation: between(-360, 360), opacity: between(0, 100), blur: between(0, 80), scatter: chance() < .3 });
  const animator = JSON.parse(JSON.stringify({ in: pick([phase(), phase(), undefined, 'bad', {}]), out: pick([phase(), undefined]) }));
  const n = 1 + Math.floor(chance() * 40), duration = pick([0, 400, 3000]), time = between(-100, 3200);
  poses.push({ animator, n, duration, time, want: Array.from({ length: n }, (_, k) => Object.values(M.animated(animator, k, n, time, duration))) });
}
for (let i = 0; i < 200; i++) {
  const layers = Array.from({ length: 5 }, (_, n) => ({ ...item(pick(['text', 'shape', 'null'])), id: 'l' + n, parent: pick(['l0', 'l1', 'l2', 'l3', 'l4', 'gone', undefined]),
    anchorX: between(-50, 150), anchorY: between(0, 100), overrides: { '9:16': { x: between(0, 100), rotation: between(-90, 90) } } }));
  for (const l of layers) {
    l.start_ms = Math.min(0, l.start_ms); l.type = 'shape';
    l.keyframes = l.keyframes.filter(k => k?.property !== 'scale' && k?.property !== 'width');  // A box cannot be smaller than nothing.
    l.width = 30; l.scale = between(20, 200);
    for (const w of [l.wiggle, l.beat].flat()) if (['scale', 'width', 'height'].includes(w?.property)) w.property = 'y';
  }
  const aspect = pick(['', '9:16']), [w, h] = aspect ? [900, 1600] : [1600, 900], time = between(0, 3000);
  const clean = JSON.parse(JSON.stringify(layers));
  if (!aspect) for (const l of clean) delete l.overrides;
  const found = M.layout(clean, {}, aspect, time, 0, w, h);
  for (const l of clean) {
    const box = found.get(l.id);
    boxes.push({ layers: clean, id: l.id, time, size: [w, h], want: [[0, 0], [box.width, 0], [box.width, box.height], [0, box.height]]
      .flatMap(([x, y]) => Object.values(M.point(box.matrix, x, y))) });
  }
}
process.stdout.write(JSON.stringify({ values, poses, boxes }));
