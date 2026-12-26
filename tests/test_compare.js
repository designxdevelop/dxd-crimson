// Run with jsdom on the Node module path. Frames are supplied by a fake native panel.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
let JSDOM;
try { ({ JSDOM } = require('jsdom')); }
catch (err) { if (err.code !== 'MODULE_NOT_FOUND') throw err; }
const skip = !JSDOM && 'Install jsdom to test the comparison panel';
const read = name => readFileSync(join(__dirname, '../web/compare', name), 'utf8');

function panel(t, change = () => {}) {
  const dom = new JSDOM(read('index.html'), { runScripts: 'outside-only' });
  const w = dom.window, $ = id => w.document.getElementById(id);
  t.after(() => w.close());
  const sent = [];
  w.webkit = { messageHandlers: { compare: { postMessage: m => sent.push({ ...m }) } } };
  w.HTMLImageElement.prototype.decode = async () => {};
  w.eval(read('compare.js'));
  assert.deepEqual(sent.shift(), { type: 'ready' });
  const shot = {
    id: 's', name: 'Soundstage', video_path: 'active.mp4', source_ms: 2000, trim_in_ms: 500, duration_ms: 1650,
    takes: [
      { id: 'one', video_path: 'a.mp4', source_ms: 500, trim_in_ms: 100 },
      { id: 'two', video_path: 'b.mp4', source_ms: 5000, trim_in_ms: 0 },
      { id: 'three', video_path: 'c.mp4', source_ms: 2000, trim_in_ms: 0 }
    ]
  };
  const payload = {
    project: { id: 'p', shots: [shot], format: { width: 1920, height: 1080, fps: 24 } },
    selectedId: 's', currentTakeId: 'two', headMS: 1125,
    timeline: { fps: 24, shots: [{ id: 's', start_frame: 24, frames: 40 }] }
  };
  change(shot, payload);
  w.CrimsonCompare.open(payload);
  function reply(request, extra = {}) {
    return w.CrimsonCompare.receive({ type: 'preview', id: request.id, dataURL: 'data:image/jpeg;base64,' + request.id, ...extra });
  }
  async function pair() {
    assert.equal(sent.length, 2);
    const [a, b] = sent.splice(0);
    await Promise.all([reply(b), reply(a)]);
  }
  function set(id, value, event = 'input') {
    $(id).value = value;
    $(id).dispatchEvent(new w.Event(event, { bubbles: true }));
  }
  function key(key) { w.document.dispatchEvent(new w.KeyboardEvent('keydown', { key })); }
  return { w, $, sent, payload, reply, pair, set, key };
}

test('starts at the project playhead and uses the active trim and shorter available footage', { skip }, async t => {
  const { $, sent, pair, set, key } = panel(t);
  assert.deepEqual(sent.map(m => [m.shotId, m.takeId, m.side, m.localMS]), [['s', 'two', 0, 125], ['s', 'three', 1, 125]]);
  assert.ok(sent.every(m => !m.path && m.width === 1600 && m.height === 900));
  assert.equal($('scrub').max, '35');
  assert.equal($('time').textContent, '00:00:00:03');
  assert.equal($('takeA').value, 'two');
  assert.equal($('takeB').value, 'three');
  assert.ok($('takeA').selectedOptions[0].textContent.includes('Current'));
  assert.ok($('useA').disabled);
  await pair();
  assert.equal($('images').childElementCount, 2);
  set('splitter', 73);
  assert.equal($('picture').style.getPropertyValue('--cut'), '73%');
  $('beside').click();
  assert.ok($('picture').classList.contains('beside') && $('splitter').hidden);
  $('split').click();
  assert.ok(!$('picture').classList.contains('beside') && !$('splitter').hidden);
  assert.equal(sent.length, 0);
  key('ArrowRight');
  assert.equal(sent[0].localMS, 4000 / 24);
  await pair();
  set('scrub', 27);
  await pair();
  set('takeB', 'one', 'change');
  assert.ok($('picture').hidden && $('useA').disabled);
  assert.equal($('scrub').max, '9');
  assert.equal($('frame').textContent, 'Frame 9 / 9');
  assert.ok(sent.every(m => m.localMS === 375));
  await pair();
  $('useB').click();
  assert.deepEqual(sent, [{ type: 'chooseTake', project_id: 'p', shotId: 's', takeId: 'one' }]);
});

test('coalesces seeks and displays pairs atomically despite stale and out-of-order replies', { skip }, async t => {
  const { $, set, sent, reply, key } = panel(t);
  const [initialA, initialB] = sent.splice(0);
  await reply(initialA);
  set('scrub', 11);
  set('scrub', 15);
  key('ArrowLeft');
  assert.equal(sent.length, 0);
  await reply(initialB, { error: 'Old frame failed' });
  assert.equal(sent.length, 2);
  const [a, b] = sent.splice(0);
  assert.equal(a.localMS, 14000 / 24);
  await reply(b);
  await reply(b);
  await reply(initialB);
  assert.ok($('picture').hidden && $('useB').disabled);
  await reply(a);
  assert.deepEqual([...$('images').children].map(i => i.src), [a, b].map(m => 'data:image/jpeg;base64,' + m.id));
  assert.ok(!$('picture').hidden && !$('useB').disabled);
  key('ArrowRight');
  const [oldA, oldB] = sent.splice(0);
  key('Escape');
  await reply(oldA);
  await reply(oldB);
  assert.equal($('images').childElementCount, 0);
  assert.deepEqual(sent, [{ type: 'cancel', project_id: 'p' }]);
});

test('a two-take comparison can swap sides and drag the divider anywhere in the image', { skip }, async t => {
  const { $, set, sent, pair } = panel(t, shot => shot.takes.pop());
  await pair();
  set('takeA', 'one', 'change');
  assert.deepEqual(sent.map(m => m.takeId), ['one', 'two']);
  assert.equal($('takeB').value, 'two');
  await pair();
  const splitter = $('splitter');
  let pointer;
  splitter.setPointerCapture = id => { pointer = id; };
  splitter.hasPointerCapture = id => id === pointer;
  splitter.getBoundingClientRect = () => ({ left: 10, width: 200 });
  splitter.onpointerdown({ button: 0, isPrimary: true, pointerId: 7, clientX: 60, preventDefault() {} });
  assert.equal($('picture').style.getPropertyValue('--cut'), '25%');
  splitter.onpointermove({ pointerId: 7, clientX: 500 });
  assert.equal($('picture').style.getPropertyValue('--cut'), '100%');
  assert.ok(!$('picture').classList.contains('showB'));
  assert.deepEqual(sent, []);
});

test('blind mode removes take identities, shuffles, and picks the correct take by ID', { skip }, async t => {
  const { w, $, sent, pair } = panel(t);
  await pair();
  w.Math.random = () => .1;
  $('blind').click();
  assert.equal($('takeA').value, '');
  assert.ok($('takeA').disabled && $('takeB').disabled);
  assert.doesNotMatch(w.document.querySelector('footer').textContent, /Take [123]|Current/);
  assert.deepEqual(sent.map(m => m.takeId), ['three', 'two']);
  assert.equal($('images').childElementCount, 0);
  await pair();
  $('useA').click();
  assert.deepEqual(sent, [{ type: 'chooseTake', project_id: 'p', shotId: 's', takeId: 'three' }]);
});

test('unreadable frames hide source names and cannot be picked until a successful retry', { skip }, async t => {
  const { $, sent, reply, pair } = panel(t);
  await pair();
  $('blind').click();
  const [a, b] = sent.splice(0);
  await reply(a, { note: 'File /data/private-name.mp4 is missing' });
  await reply(b);
  assert.ok($('useA').disabled && $('useB').disabled && !$('retry').hidden);
  assert.doesNotMatch($('notice').textContent, /private-name/);
  $('retry').click();
  await pair();
  assert.ok(!$('useA').disabled && $('notice').hidden);
});

test('only distinct, stable take IDs with render files can be compared', { skip }, t => {
  const { $, sent } = panel(t, shot => {
    shot.takes = [{ id: '', video_path: 'a' }, { id: 'two' }, { id: 'two' }, { id: 'missing' }];
  });
  assert.ok($('useA').disabled && $('useB').disabled && $('blind').disabled);
  assert.match($('message').textContent, /two takes/);
  assert.deepEqual(sent, []);
});

test('playback stays in lockstep and pausing at the playhead replaces draft frames', { skip }, async t => {
  const { $, sent, pair } = panel(t, (_, p) => { p.headMS = 1000; });
  await pair();
  $('play').click();
  assert.equal($('play').getAttribute('aria-label'), 'Pause');
  assert.deepEqual(sent.map(m => [m.localMS, m.width]), [[0, 800], [0, 800]]);
  $('play').click();
  await pair();
  assert.deepEqual(sent.map(m => [m.localMS, m.width]), [[0, 1600], [0, 1600]]);
  await pair();
  assert.equal($('play').getAttribute('aria-label'), 'Play');
});
