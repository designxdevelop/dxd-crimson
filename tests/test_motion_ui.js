// node --test tests/test_motion_ui.js
// No installed app, project files or external dependencies required.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const M = require('../web/motion/model.js');
const { captions, lottie } = require('../web/motion/imports.js');
const near = (a, b, epsilon = .0001) => assert.ok(Math.abs(a - b) < epsilon, a + ' ≠ ' + b);

test('timeline uses the same rounded millisecond boundaries as the editor', () => {
  for (const fps of [24, 25, 30, 60, 120, 240]) {
    for (let n = 0; n <= 1000; n++) {
      const t = Math.floor(n * 1000 / fps);
      assert.equal(M.frameMS(t, fps), t);
      assert.equal(M.frameMS(t + 1000 / fps, fps), Math.floor((n + 1) * 1000 / fps));
    }
  }
  assert.equal(M.asTimecode(89999, 30), '00:01:30:00');
  assert.equal(M.asTimecode(60066, 30), '00:01:00:02');
  assert.equal(M.aspectKey(2160, 3840), '9:16');
});

test('interpolation, hold and outgoing curves preserve exact keys', () => {
  const obj = {};
  M.put(obj, 'x', 900, 90);
  M.put(obj, 'y', 500, 33);
  M.put(obj, 'x', 100, 10, 'hold');
  assert.equal(M.value(obj, 'x', 0), 10);
  assert.equal(M.value(obj, 'x', 899), 10);
  assert.equal(M.value(obj, 'x', 900), 90);
  assert.equal(M.value(obj, 'x', 9999), 90);
  M.put(obj, 'x', 100, 10, 'linear');
  assert.equal(M.value(obj, 'x', 300), 30);
  M.put(obj, 'x', 100, 10, 'easeOut');
  assert.equal(M.value(obj, 'x', 500), 70);
  near(M.ease(.5, { easing: 'bezier', curve: [.42, 0, .58, 1] }), .5);
  near(M.ease(.5, { easing: 'bezier', curve: [.25, .1, .25, 1] }), .802403);
  assert.ok(M.ease(.25, { easing: 'spring' }) > 1);
  assert.equal(M.ease(1, { easing: 'spring' }), 1);
});

test('editing, key removal and sparse aspect overrides leave defaults intact', () => {
  const item = { x: 25 };
  M.edit(item, '', 'rotation', 100, 12);
  assert.equal(item.rotation, 12);
  M.toggleKey(item, '', 'x', 100);
  M.edit(item, '', 'x', 300, 75);
  near(M.value(item, 'x', 200), 50);
  M.edit(item, '9:16', 'x', 300, 60);
  assert.equal(M.value(item, 'x', 300), 75);
  assert.equal(M.value(M.resolve(item, '9:16'), 'x', 300), 60);
  M.clearKeys(item, '9:16', 'x', 200);
  assert.equal(M.value(M.resolve(item, '9:16'), 'x', 200), 42.5);
  M.toggleKey(item, '', 'x', 100);
  M.toggleKey(item, '', 'x', 300);
  assert.equal(item.x, 75);
  assert.equal(item.keyframes.length, 0);
  M.put(item, 'y', 80, 28);
  M.put(item, 'x', 80, 13);
  item.overrides['1:1'] = { y: 60 };
  assert.equal(M.value(M.resolve(item, '1:1'), 'y', 80), 60);
  assert.equal(M.value(M.resolve(item, '1:1'), 'x', 80), 13);
});

test('crop before fit, anchors and rotation match native canvas coordinates', () => {
  const source = { width: 1600, height: 900 };
  const full = M.boxFor({}, 0, 900, 900, source);
  near(full.width, 1600); near(full.height, 900);
  near(M.point(full.matrix, 0, 0).x, -350);
  const fit = M.boxFor({ fit: 'fit', cropLeft: 25, cropRight: 25 }, 0, 900, 900, source);
  assert.equal(fit.width, 800);
  assert.equal(fit.height, 900);
  const box = M.boxFor({ width: 20, height: 40, rotation: 90, anchorX: 0, anchorY: 0 }, 0, 1000, 500);
  const p = M.point(box.matrix, 110, 60);
  near(p.x, 440); near(p.y, 360);
  const back = M.point(M.inverse(box.matrix), p.x, p.y);
  near(back.x, 110); near(back.y, 60);
  assert.equal(M.contains(box, p.x, p.y), true);
  assert.equal(M.contains(box, 0, 0), false);
});

test('stack honors camera order, group-local time, trimming, beats and layout variants', () => {
  const layers = [
    { type: 'group', id: 'g', start_ms: 500, width: 50, height: 50, layers: [
      { id: 'i', type: 'shape', start_ms: 100, duration_ms: 300, x: 25, overrides: { '1:1': { x: 0 } } },
    ] },
    { type: 'camera', id: 'c', scale: 200 },
    { id: 'f', type: 'text', width: 40, x: 30, beat: { property: 'x', bpm: 120, amount: 10, offset: 100 } },
  ];
  const shot = { keyframes: [{ property: 'x', time: 0, value: 50 }, { property: 'x', time: 1000, value: 60 }] };
  const at = (t, shape) => M.layout(layers, shot, shape, t, 500, 1000, 1000);
  assert.equal(at(599).has('i'), false);
  near(at(600).get('i').pivot.x, 250);
  near(at(600, '1:1').get('i').pivot.x, 0);
  near(at(600).get(null).pivot.x, 600);
  near(at(600).get('f').pivot.x, 400);
  assert.equal(at(900).has('i'), false);
  const copy = M.copyLayer(layers[0]);
  assert.notEqual(copy.id, 'g'); assert.notEqual(copy.layers[0].id, 'i');
  copy.layers[0].x = 99;
  assert.equal(layers[0].layers[0].x, 25);
});

test('preview freezes a chosen layout without changing the saved defaults or nested overrides', () => {
  const group = { type: 'group', overrides: { '16:9': { x: 70 } }, layers: [
    { type: 'shape', x: 20, overrides: { '16:9': { x: 30 } } },
  ] };
  assert.equal(M.preview(group, '').layers[0].x, 20);
  const wide = M.preview(group, '16:9');
  assert.equal(wide.x, 70);
  assert.equal(wide.layers[0].x, 30);
  assert.equal(wide.layers[0].overrides, undefined);
  assert.equal(group.layers[0].x, 20);
  assert.equal(group.overrides['16:9'].x, 70);
  assert.equal(M.aspectKey(2520, 1080), '21:9');
});

test('a cropped camera projects both clips and layers through its visible source', () => {
  const layers = [
    { type: 'shape', id: 'before', x: 25 },
    { type: 'camera', id: 'lens', cropLeft: 25, cropRight: 25 },
    { type: 'shape', id: 'after', x: 25 },
  ];
  const sample = () => M.layout(layers, { x: 75 }, '', 0, 0, 1000, 500);
  const scene = sample();
  near(scene.get('before').pivot.x, 0);
  near(scene.get('after').pivot.x, 250);
  near(scene.get(null).pivot.x, 1000);
  near(scene.get('lens').height, 1000);
  layers[1].fit = 'fit';
  near(sample().get('before').pivot.x, 250);
  layers[1].fit = 'stretch';
  near(sample().get('before').pivot.x, 0);
  near(sample().get('lens').height, 500);
});

test('automatic word times and explicit hold keys can replace each other per layout', () => {
  const caption = { type: 'caption', wordTimes: [0, 100, 300] };
  assert.equal(M.value(caption, 'activeWord', 120), 1);
  const key = M.toggleKey(caption, '', 'activeWord', 0);
  assert.equal(key.easing, 'hold');
  M.put(caption, 'activeWord', 200, 2);
  assert.equal(M.value(caption, 'activeWord', 120), 0);
  M.wordTiming(caption, '9:16', [0, 100, 190]);
  assert.equal(M.value(M.resolve(caption, '9:16'), 'activeWord', 120), 1);
  assert.equal(M.value(caption, 'activeWord', 120), 0);
  M.wordTiming(caption, '', [0, 150, 300]);
  assert.equal(M.value(caption, 'activeWord', 170), 1);
  M.wordTiming(caption, '', []);
  assert.equal(M.value(caption, 'activeWord', 170), -1);
});

test('presets apply to the visible part of a split source and preserve unrelated tracks', () => {
  const shot = { x: 40, y: 50 };
  M.put(shot, 'x', 300, 60);
  M.applyPreset(shot, '', 'rise', 1600, 33, 2000);
  assert.equal(M.keys(shot, 'y')[0].time, 2000);
  assert.equal(M.value(shot, 'y', 2480), 50);
  assert.equal(M.value(shot, 'x', 2300), 60);
  assert.equal(M.value(shot, 'opacity', 2000), 0);
});

test('undo coalesces a field edit and drops the redo branch on a new edit', () => {
  const history = new M.History();
  history.begin('first', 'x'); history.begin('second', 'x'); history.begin('third', 'y');
  assert.equal(history.step(true, 'fourth'), 'third');
  assert.equal(history.step(true, 'third'), 'first');
  assert.equal(history.step(false, 'first'), 'third');
  history.begin('third');
  assert.equal(history.step(false, 'fifth'), undefined);
});

test('SRT/WebVTT imports use absolute cue time and local inline timestamps', () => {
  const srt = '1\r\n00:00:01,500 --> 00:00:02,800\r\nHello\r\nworld\r\n\r\n2\r\n00:00:06,000 --> 00:00:08,000\r\nOutside';
  const cues = captions(srt, 2400);
  assert.equal(cues.length, 1);
  assert.equal(cues[0].start_ms, 1500);
  assert.equal(cues[0].duration_ms, 900);
  assert.equal(cues[0].text, 'Hello\nworld');
  const vtt = 'WEBVTT\n\n00:01.200 --> 00:03.300 align:start\n<i>Watch</i> <00:02.100>this';
  const [line] = captions(vtt, 4000);
  assert.deepEqual(line.wordTimes, [0, 900]);
  assert.equal(line.text, 'Watch this');
  assert.throws(() => captions('bad', 4000), /No SRT/);
});

test('Bodymovin imports only supported artwork and transform keys as native layers', () => {
  const example = { w: 1000, h: 500, fr: 30, ip: 10, op: 70, layers: [
    { ty: 4, ip: 20, op: 65, ks: { p: { a: 1, k: [{ t: 20, s: [200, 50] }, { t: 50, s: [800, 450] }] } },
      shapes: [{ ty: 'sh', ks: { k: { v: [[20, 30], [90, 50], [70, 80]], c: true } } }, { ty: 'fl', c: { k: [1, 0, 0] } }] },
    { ty: 2, refId: 'remote' },
  ] };
  const { layer, warnings } = lottie(JSON.stringify(example), 'Motion.json', 500, 5000, 1);
  assert.ok(warnings.length);
  assert.equal(layer.start_ms, 500);
  assert.equal(layer.duration_ms, 2000);
  assert.equal(layer.width, 100);
  assert.equal(layer.height, 50);
  const group = layer.layers[0], shape = group.layers[0];
  assert.equal(group.start_ms, 333);
  assert.equal(shape.closed, true);
  assert.equal(shape.color, '#ff0000ff');
  assert.equal(M.value(group, 'x', 500), 50);
  assert.equal(M.value(group, 'y', 500), 50);
  assert.throws(() => lottie('{}', 'Empty', 0, 1000, 1), /Bodymovin/);
});

test('website moves use the source clock and omit fly, wall and unrelated shots', () => {
  assert.equal(M.websiteStyle({ kind: 'website', camera_motion: 'zoom_in' }), 'scroll');
  assert.equal(M.websiteStyle({ kind: 'website', camera_motion: 'static' }), 'hold');
  for (const camera_motion of ['fly', 'wall']) assert.equal(M.websiteStyle({ kind: 'website', camera_motion }), '');
  assert.equal(M.websiteStyle({ kind: 'media', camera_motion: 'scroll' }), '');
  const plan = M.scrollPlan({ selector: '#pricing', align: 0, offset: -16 }, 1050, 2000, 33);
  assert.deepEqual(plan.stops[0], { time: 1050, easing: 'easeInOut', selector: '#pricing', align: 0, offset: -16 });
  assert.deepEqual(plan.stops[1], { time: 3017, position: 100, easing: 'hold' });
  assert.equal(M.webIssue(plan), '');
  assert.match(M.webIssue({ stops: [...plan.stops, plan.stops[0]] }), /share a time/);
  assert.match(M.webIssue({ selector: '  ' }), /selector/);
  assert.match(M.webIssue({ stops: [{ time: 1, position: 101 }] }), /position/);
  assert.match(M.webIssue({ stops: [{ time: 1, selector: '' }] }), /selector/);
  assert.equal(M.webIssue({}), '');
});

test('subpixel positions survive normalization on an 8K canvas', () => {
  const layer = M.newLayer('rect', 0, 1000);
  M.edit(layer, '', 'width', 0, 443 * 100 / 8192);
  near(layer.width * 8192 / 100, 443);
  M.put(layer, 'x', 0, 1200 * 100 / 8192);
  near(layer.keyframes[0].value * 8192 / 100, 1200);
});

test('Lottie artwork remains inside nested clips even when its local origin is centered', () => {
  const data = { w: 1000, h: 500, fr: 30, ip: 0, op: 60, layers: [
    { ty: 4, ks: { p: { k: [400, 200] } }, shapes: [{ ty: 'gr', it: [
      { ty: 'rc', p: { k: [0, 0] }, s: { k: [120, 100] } }, { ty: 'fl', c: { k: [1, 1, 1, .5] } },
      { ty: 'tr', p: { k: [0, 0] } },
    ] }] },
    { ty: 5, ks: { p: { k: [500, 250] } }, t: { d: { k: [{ s: { t: 'Hello', s: 30, j: 2 } }] } } },
  ] };
  const { layer } = lottie(JSON.stringify(data), 'Centered', 0, 4000, 2);
  const boxes = M.layout([layer], {}, '', 0, 0, 1000, 500);
  const [text, art] = layer.layers;
  const shape = art.layers[0].layers[0];
  assert.equal(shape.color, '#ffffff80');
  near(boxes.get(shape.id).pivot.x, 400, .01);
  near(boxes.get(shape.id).pivot.y, 200, .01);
  near(boxes.get(shape.id).width, 120, .01);
  near(boxes.get(text.layers[0].id).pivot.y, 250, .01);
  assert.ok(text.layers[0].y > 0);
  assert.ok(shape.x >= 50 && shape.y >= 50);
});

test('position paths sample sparse axes and dragging a point keeps the other endpoints still', () => {
  const layer = { y: 42 };
  M.put(layer, 'x', 500, 20, 'linear');
  M.put(layer, 'x', 1000, 40, 'linear');
  M.put(layer, 'x', 1500, 80, 'linear');
  const track = M.trajectory(layer, 700, 1400);
  assert.equal(track.handles.length, 1);
  near(track.points[0].x, 28);
  assert.deepEqual(track.handles[0], { time: 1000, x: 40, y: 42 });
  M.moveWaypoint(layer, '1:1', 1000, 30, 20);
  const square = M.resolve(layer, '1:1');
  near(M.value(square, 'y', 500), 42);
  near(M.value(square, 'y', 1500), 42);
  near(M.value(square, 'y', 1000), 20);
  near(M.value(square, 'x', 1000), 30);
  near(M.value(layer, 'x', 1000), 40);
  assert.equal(M.keys(layer, 'y').length, 0);
});

test('a preview omits hidden and inactive children on each group clock without altering the project', () => {
  const group = { type: 'group', start_ms: 500, duration_ms: 650, layers: [
    { id: 'a', start_ms: 0, duration_ms: 200 },
    { id: 'b', start_ms: 200, duration_ms: 0, overrides: { '9:16': { x: 10 } } },
    { id: 'c', hidden: true },
    { id: 'd', type: 'group', start_ms: 100, layers: [
      { id: 'word', start_ms: 100, duration_ms: 10 },
    ] },
  ] };
  assert.equal(M.preview(group, '9:16', 499), null);
  assert.deepEqual(M.preview(group, '9:16', 500).layers.map(l => l.id), ['a']);
  assert.deepEqual(M.preview(group, '9:16', 699).layers[1].layers, []);
  const active = M.preview(group, '9:16', 700);
  assert.deepEqual(active.layers.map(l => l.id), ['b', 'd']);
  assert.equal(active.layers[0].x, 10);
  assert.equal(active.layers[1].layers[0].id, 'word');
  assert.equal(M.preview(group, '9:16', 710).layers[1].layers.length, 0);
  assert.equal(M.preview(group, '9:16', 1150), null);
  assert.equal(group.layers.length, 4);
  assert.equal(group.layers[1].x, undefined);
  assert.equal(group.layers[3].layers.length, 1);
});

test('large motion edits retire old snapshots but retain one recoverable edit', () => {
  const history = new M.History(80, 8);
  for (const value of ['1111', '2222', '3333']) history.begin(value);
  assert.deepEqual(history.undo, ['2222', '3333']);
  history.begin('a very large import', 'field');
  history.begin('next character', 'field');
  assert.deepEqual(history.undo, ['a very large import']);
  assert.equal(history.step(true, 'updated'), 'a very large import');
  assert.equal(history.step(false, 'a very large import'), 'updated');
});
