// node --test tests/baku_motion.mjs — no renderer, assets or network.
import assert from 'node:assert/strict';
import test from 'node:test';
import { origin, trajectory, validate } from '../bridges/baku/scene_spec.js';

const camera = { position: [0, -5, 2], target: [0, 0, 1] };
const check = (...objects) => validate({ version: 1, objects, camera }, { frames: 48 });
const ball = (physics, fields) => ({
  id: 'ball', type: 'sphere', size: [0.4, 0.4, 0.4], position: [0, 0, 1.45], physics, ...fields,
});
function flight(o, index = 0, source = o) {
  let seed = 71 + index;
  const rng = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  return trajectory(o, source, o.position ?? origin, (o.rotation ?? origin).map(a => a * Math.PI / 180),
    o.scale ?? [1, 1, 1], index, rng);
}
const near = (value, expected, eps = 1e-9) => assert.ok(Math.abs(value - expected) < eps, value + ' ≠ ' + expected);

test('ballistic flight, ground contact, recoil, friction, spin and a finite slide', () => {
  const p = { gravity: 10, velocity: [2, 0, 0], spin: [0, 0, 180], ground: 0,
    restitution: 0.5, friction: 0.25, slide: 0.4 };
  const path = flight(ball(p));
  near(path.at(0.5)[2], 0.2);
  near(path.at(0.75)[2], 0.5125);
  near(path.at(0.75)[0], 1.375);
  near(path.at(0.75)[5], Math.PI * 0.6875);
  near(path.at(3)[2], 0.2);
  const stop = flight(ball({ ...p, restitution: 0 }));
  near(stop.at(0.7)[0], 1.225);
  near(stop.at(0.9)[0], 1.3);
  assert.deepEqual(stop.at(0.9), stop.at(500));
  assert.equal(stop.samples(2, 4000, 24).length, 1);
});

test('subframe impacts survive a close grid key, a long clock offset and a cut', () => {
  const hit = 0.5002;
  const o = ball({ start: 560000, ground: 0, gravity: 10, restitution: 0.8 },
    { position: [0, 0, 0.2 + 5 * hit ** 2] });
  const path = flight(o);
  const first = path.samples(560000, 48, 24);
  const second = flight(o).samples(560000.5, 24, 24);
  const impact = first.find(r => r[3] === 0.2);
  near(impact[0], 1 + hit * 24, 1e-6);
  assert.ok(first.some(row => row[0] === 13 && row[3] > 0.2));
  assert.ok(second.some(row => row[0] > 1 && row[0] < 1.01 && row[3] === 0.2));
  for (const row of second) {
    const found = first.find(r => Math.abs(r[0] - row[0] - 12) < 2e-6);
    assert.deepEqual(found.slice(1), row.slice(1));
  }
  assert.deepEqual(path.samples(560000, 48, 24), first);
  assert.ok(first.every((r, i) => !i || r[0] > first[i - 1][0]));
  assert.deepEqual(path.samples(999, 3, 24), [[1, ...path.at(999)]]);
});

test('wind accelerates lighter objects faster and very small drag stays stable', () => {
  const air = { drag: 2, wind: [4, 0, 0], gravity: 0 };
  const light = flight(ball(air)).at(1);
  const heavy = flight(ball({ ...air, mass: 4 })).at(1);
  near(light[0], 4 - 2 * (1 - Math.exp(-2)));
  assert.ok(light[0] > heavy[0]);
  near(flight(ball({ drag: 1e-13 })).at(1)[2], 1.45 - 9.81 / 2);
  const rising = flight(ball({ ground: 0, velocity: [0, 0, 5], gravity: 10 },
    { position: [0, 0, 0.2] }));
  near(rising.at(0.5)[2], 1.45);
  near(rising.at(1)[2], 0.2);
});

test('stagger, scatter, sway and flutter on the same copy survive out-of-order sampling', () => {
  const leaf = ball({ start: 1, stagger: 0.25, scatter: [1, 1, 0], drag: 0.4, wind: [1, 0, 0],
    ground: 0, flutter: [80, 47, 0], sway: [0.1, 0.2], frequency: 6 },
  { type: 'box', size: [1.3, 0.8, 0.01], repeat: { count: 10 } });
  check(leaf);
  const l = flight(leaf, 2);
  assert.deepEqual(l.at(1.4), [0, 0, 1.45, 0, 0, 0]);
  const saved = l.at(1.7);
  assert.notDeepEqual(saved, flight(leaf, 1).at(1.45));
  for (let i = 500; i >= 0; i--) {
    const [, , z, x, y] = l.at(1.5 + i / 500);
    const base = 0.65 * Math.abs(Math.sin(y)) + 0.4 * Math.abs(Math.sin(x)*Math.cos(y)) +
      0.005 * Math.abs(Math.cos(x)*Math.cos(y));
    assert.ok(z >= base - 1e-8);
  }
  assert.deepEqual(l.at(1.7), saved);
  assert.deepEqual(flight(leaf, 2).at(1.7), saved);
});

test('contact derives from source shape, transform and rounded rim, with explicit group proxies', () => {
  const source = { id: 'source', type: 'cylinder', size: [1, 1, 0.4], bevel: 0.05 };
  const copy = { id: 'disc', type: 'instance', source: 'source', position: [0, 0, 3], rotation: [45, 0, 0],
    physics: { ground: 0, restitution: 0 } };
  check(copy, source);
  near(flight(copy, 0, source).at(4)[2], 0.6 * Math.SQRT1_2 + 0.05);
  const rig = { id: 'rig', type: 'group', scale: [1, 2, 1], position: [0, 0, 2],
    physics: { ground: 0, radius: 0.4 } };
  check(rig, { ...source, parent: 'rig', keys: [{ t: 1, bend: 30 }] });
  near(flight(rig).at(5)[2], 0.8);
  const mesh = { id: 'tri', type: 'mesh', vertices: [[0,0,0], [0,1,0], [1,0,-0.2]],
    faces: [[0,1,2]], position: [0,0,2], physics: { ground: 0 } };
  check(mesh);
  near(flight(mesh).at(4)[2], 0.2);
});

test('vertical repeat jitter clamps copies to the plane while the base stays strict', () => {
  const drops = ball({ ground: 0, restitution: 0, slide: 0 }, {
    id: 'splash_droplets', position: [0, 0, 0.2],
    repeat: { count: 12, jitter: [0.2, 0.2, 0.5] },
  });
  check(drops);
  const start = [0, 0, -0.3];
  for (const index of [1, 5, 11]) {
    const path = trajectory(drops, drops, start, origin, [1, 1, 1], index, () => 0.5);
    near(path.at(0)[2], 0.2);
    near(path.at(2)[2], 0.2);
  }
  assert.deepEqual(start, [0, 0, -0.3]);
  assert.throws(() => trajectory(drops, drops, [0, 0, 0.1], origin, [1, 1, 1], 0, () => 0.5),
    /starts below/);
});

test('reject unsafe or ambiguous motion before allocating geometry', () => {
  for (const [params, reason] of [
    [{ wind: [1, 0, 0] }, /drag/], [{ radius: 0.2 }, /ground/], [{ frequency: 2 }, /sway/],
    [{ ground: 0, wind: [0,0,11], drag: 1 }, /downward/], [{ mass: 0 }, /mass/],
    [{ ground: 0, restitution: 1 }, /restitution/], [{ stagger: 0.5 }, /repeat/],
    [{ duration: 100 }, /duration/], [{ gravity: Infinity }, /gravity/],
    [{ program: 'none' }, /unsupported/], [{ ground: 2 }, /below/],
  ]) assert.throws(() => check(ball(params)), reason);
  for (const extra of [{ keys: [{ t: 1, position: origin }] }, { ease: 'linear' }, { parent: 'rig' }, { ground: true }])
    assert.throws(() => check(ball({}, extra)), /root/);
  assert.throws(() => check(ball({ ground: 0, spin: [1, 0, 0] }, { type: 'box' })), /radius/);
  assert.throws(() => check(ball({ ground: 0 }, { type: 'cylinder', bevel: 0.2 })), /bevel/);
  assert.throws(() => check(ball({ duration: 60, stagger: 1 }, { repeat: { count: 22 } })), /motion budget/);
  assert.throws(() => check(...[1, 2, 3].map(i => ball({ duration: 0.5, stagger: 0.1 },
    { id: 'swarm' + i, segments: 8, repeat: { count: 90 } }))), /motion budget/);
});
