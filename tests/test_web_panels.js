// Optional integration test. Run with jsdom on the Node module path.
// No installed Crimson app, server, media files or provider accounts are used.
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
let JSDOM;
try { ({ JSDOM } = require('jsdom')); }
catch (err) { if (err.code !== 'MODULE_NOT_FOUND') throw err; }

const read = file => readFileSync(join(__dirname, '../web', file), 'utf8');
const skip = !JSDOM && 'Install jsdom to exercise the optional Web Studio integration checks.';
const object = v => JSON.parse(JSON.stringify(v));
const tick = () => new Promise(resolve => setImmediate(resolve));
function mockWindow(w) {
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.HTMLElement.prototype.showPopover = function () { this.hidden = false; };
  w.HTMLElement.prototype.hidePopover = function () { this.hidden = true; };
  w.HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  w.HTMLDialogElement.prototype.close = function () { this.open = false; };
  w.ResizeObserver = class { observe() {} };
  w.structuredClone = structuredClone;
  Object.defineProperty(w.HTMLElement.prototype, 'clientWidth', { get() { return this.id === 'scroller' ? 900 : 800; } });
  Object.defineProperty(w.HTMLElement.prototype, 'clientHeight', { get() { return 460; } });
  w.HTMLElement.prototype.getBoundingClientRect = () => ({ top: 0, left: 0, width: 800, height: 450, right: 800, bottom: 450 });
}
function events(w) {
  const el = selector => {
    const found = w.document.querySelector(selector);
    assert.ok(found, 'Missing ' + selector);
    return found;
  };
  return {
    el, click: selector => el(selector).click(),
    change(selector, value, type = 'input') {
      const target = el(selector);
      target.value = value;
      target.dispatchEvent(new w.Event(type, { bubbles: true }));
    },
  };
}

async function studio(t, prepare = () => {}) {
  const dom = new JSDOM(read('index.html'), { url: 'http://localhost:4040/', runScripts: 'outside-only' });
  const w = dom.window;
  mockWindow(w);
  t.after(() => w.close());
  const win = events(w), { el, click } = win;
  const calls = [], errors = [], raf = new Map();
  let nextFrame = 1;
  const onError = e => { errors.push(e.error || Error(e.message)); };
  w.addEventListener('error', onError);
  const project = {
    id: 'sample', name: 'Synthetic cut', updated_at_ms: 1, brand: {},
    format: { width: 3840, height: 2160, aspect: '16:9', fps: 30 },
    provider: { active: 'gemini', opencode_model: 'example/demo', openai_model: 'demo', gemini_text_model: 'example' },
    shots: [{ id: 'intro', name: 'Intro', kind: 'title_card', duration_ms: 4000, motion_offset_ms: 1000, motion: null }],
    layers: [], delivery: {}, presets: [], exports: {},
  };
  const timeline = { fps: 30, total_frames: 120, total_ms: 4000, shots: [
    { id: 'intro', start_frame: 0, end_frame: 120, frames: 120, start_ms: 0, end_ms: 4000 },
  ] };
  prepare(project);
  project.ledger ||= { limit_cents: null, orders: [], receipts: [], local: [], seq: 0 };
  const path = '/api/projects/sample';
  const config = {
    tools: {},
    models: [{ id: 'gemini', models: ['gemini-synthetic'], error: '' }],
    estimate: { cents: 125, unmade: 2, silent: 1, variable: false },
  };
  const ledgerCommitted = () => {
    const l = project.ledger;
    let total = (l.receipts || []).reduce((n, r) => n + (Number(r.amount_cents) || 0), 0);
    for (const o of l.orders || []) if (['reserved', 'submitted', 'unresolved'].includes(o.state)) total += Number(o.amount_cents) || 0;
    return total;
  };
  const spendView = (extra = {}) => {
    const l = project.ledger;
    const committed = ledgerCommitted();
    const limit = l.limit_cents ?? null;
    return {
      limit_cents: limit, committed_cents: committed,
      remaining_cents: limit == null ? null : Math.max(0, limit - committed),
      orders: object(l.orders || []), receipts: object(l.receipts || []), local: object(l.local || []),
      waiting: object((l.orders || []).filter(o => o.state === 'waiting')),
      active: object((l.orders || []).filter(o => ['reserved', 'submitted'].includes(o.state))),
      status: '', order: null, message: '', changed: false, ...extra,
    };
  };
  const rulesView = (changes = [], note = '') => ({
    rules: object(project.rules || []), evidence: object(project.evidence || []),
    pinned: object((project.rules || []).filter(r => r.pinned)),
    changes: object(changes), note,
  });
  const shaderRevisions = () => object(project.shaders || config.shaderRevisions || []);
  const shaderControls = (values = {}) => [
    { id: 'roughness', label: 'Roughness', unit: '0-1', min: 0, max: 1, default: 0.45, value: values.roughness ?? 0.45, step: 0.01 },
    { id: 'grain', label: 'Grain', unit: '0-1', min: 0, max: 1, default: 0.3, value: values.grain ?? 0.3, step: 0.01 },
  ];
  w.fetch = async (url, { method, body, headers }) => {
    const data = body ? JSON.parse(body) : null;
    calls.push({ url, method, data });
    const revision = headers?.['x-crimson-revision'];
    if (config.enforceVersions && method === 'PUT' && revision !== String(project.updated_at_ms)) {
      return { ok: false, status: 409, text: async () => JSON.stringify({ error: 'This film changed in another window.' }) };
    }
    const reply = result => ({ ok: true, text: async () => JSON.stringify(result) });
    if (url === '/api/health') return reply({ tools: config.tools, on_device_writer: config.deviceWriter, providers: [
      { id: 'gemini', status: 'ready', name: 'Google Gemini' },
      { id: 'openai', status: 'needs_api_key', name: 'OpenAI' },
      { id: 'zen', status: 'ready', name: 'OpenCode Zen' },
      { id: 'anthropic', status: 'needs_api_key', name: 'Anthropic' },
    ] });
    if (url === '/api/projects') return reply({ projects: [project] });
    if (url === '/api/models') return reply(config.models);
    if (url === path) {
      if (method === 'PUT') Object.assign(project, data, { updated_at_ms: project.updated_at_ms + 1 });
      return reply({ project, timeline, direction_scope: config.scope });
    }
    if (url === path + '/shots/intro/convert' && method === 'POST') {
      if (data.updated_at_ms !== project.updated_at_ms) {
        return { ok: false, text: async () => JSON.stringify({ error: 'The edit changed.' }) };
      }
      assert.equal(data.to, 'local');
      const shot = project.shots[0];
      Object.assign(shot, { kind: 'baku_3d', template: 'world', render_override: 'local', prompt: shot.headline, video_path: '', alternatives: [{ ...shot }] });
      project.updated_at_ms++;
      return reply({ project, timeline });
    }
    if (url === path + '/shots/intro/materials') {
      if (method === 'GET') return reply({ id: 'intro', source: 'unchanged-room',
        scans: [{ id: 'dark_rock', label: 'Scanned rock' }, { id: 'scan:jute', label: 'Woven jute' }], entries: [
        ...(project.props?.length ? [{ id: 'prop-finish-0', imported: 'Ash', model: 'rail', slot: 0, usage: 'rail · slot 0',
            color: '', roughness: '0.5', texture: '', scale: '1', amount: '1', unlit: false }] : []),
        { id: 'wall', usage: 'hall, stairwell', color: '#cde8f4', roughness: '0.45', texture: '', scale: '1', amount: '1', unlit: false },
        { id: 'flat paint', color: '#999900', roughness: '', texture: 'scan:jute', metric: true, scale: '0.3', amount: '1', unlit: true },
      ] });
      return reply({ project, timeline });
    }
    if (url === path + '/shots/intro/optics') {
      if (method === 'GET') return reply({ id: 'intro', source: 'camera-from-hall', animated: true, orthographic: false,
        ...(project.shots[0].scene?.camera?.fit ? { fitted: true, lens: '' } : { lens: '48' }), aperture: '2.8', focus: '2.85', exposure: '0' });
      return reply({ project, timeline });
    }
    if (url === path + '/shots/intro' && method === 'PUT') {
      Object.assign(project.shots[0], data);
      project.updated_at_ms++;
      return reply({ project, timeline });
    }
    if (url === path + '/motion-image') return reply({ path: '/tmp/projects/sample/assets/imported.png' });
    if (url === path + '/estimate') return reply(config.estimate);
    if (url === path + '/preview-film' && method === 'POST') {
      return reply({ ok: true, project, timeline, log: 'Local preview', master_mp4: '/tmp/projects/sample/exports/sample-local-preview.mp4' });
    }
    if (url === path + '/cinemify' && method === 'POST' && config.cinemify) return reply(await config.cinemify());
    if (url === path + '/cinemify-storyboard' && method === 'POST' && config.storyboard) {
      try { return reply(await config.storyboard(data)); }
      catch (e) { return { ok: false, text: async () => JSON.stringify({ error: e.message }) }; }
    }
    if (url === path + '/direction' && method === 'POST') {
      if (config.refuse) return { ok: false, text: async () => JSON.stringify({ error: config.refuse }) };
      if (data.updated_at_ms !== project.updated_at_ms) {
        return { ok: false, text: async () => JSON.stringify({ error: 'The project changed.' }) };
      }
      const { creative_direction, creative_bible, prefer_local_3d, render_3d } = data;
      if (data.worlds) project.worlds = data.worlds;
      Object.assign(project, { creative_direction, creative_bible: data.proposal?.bible ?? creative_bible, prefer_local_3d, render_3d, updated_at_ms: project.updated_at_ms + 1 });
      return reply({ project, timeline });
    }
    if (url === '/api/plan-info' && method === 'POST') {
      return reply(await config.planInfo(data));
    }
    if (url === path + '/provider-preview' && method === 'POST' && !data.approval) {
      const routed = data.via === 'opencode';
      return reply({
        provider: routed ? 'opencode' : project.provider.active,
        model: routed ? project.provider.opencode_model : project.provider.gemini_text_model,
        requests: 1, source: 'quote-source', updated_at_ms: project.updated_at_ms, ...config.quote,
      });
    }
    if ((url === path + '/make-local-preview' || url === path + '/provider-preview') && method === 'POST') {
      config.previewRevision = revision;
      if (config.writerError) return { ok: false, status: 409, text: async () => JSON.stringify({ error: config.writerError }) };
      Object.assign(project, { prefer_local_3d: true, story_length: data.story_length, brief: data.brief, updated_at_ms: project.updated_at_ms + 1 });
      return reply({ ok: true, project, timeline, master_mp4: '/tmp/exports/local-story.mp4', note: config.previewNote });
    }
    if (url === path + '/plan' && method === 'POST') {
      config.writingRequests = headers?.['x-crimson-writing-requests'];
      project.story_length = data.story_length;
      project.prefer_local_3d = data.prefer_local_3d;
      return reply({ ok: true, project, timeline });
    }
    if (url === path + '/assemble') {
      const files = ['/tmp/exports/version.mov', '/tmp/exports/graphics/frame-0000001.png', '/tmp/exports/version.mp4'];
      project.exports = { files, master_mp4: files[0] };
      return reply({ ok: true, project, ...project.exports });
    }
    if (url === path + '/preview') return reply({ sourceWidth: 1920, sourceHeight: 1080, dataURL: 'data:image/jpeg;base64,/9j/4AAQ' });
    if (url === path + '/opencode') return reply({ ok: true, output: 'Synthetic response' });
    if (url === path + '/budget') {
      const l = project.ledger;
      if (method === 'GET') return reply(spendView());
      if (config.budgetError) return { ok: false, status: 400, text: async () => JSON.stringify({ error: config.budgetError }) };
      if (data.action === 'set_limit') {
        if (data.limit_cents === null) l.limit_cents = null;
        else if (data.limit_cents != null) l.limit_cents = Number(data.limit_cents);
        else if (data.limit_usd != null) l.limit_cents = Math.round(Number(data.limit_usd) * 100);
        project.updated_at_ms++;
        return reply(spendView({ status: 'limit', message: 'Project limit saved.', changed: true }));
      }
      if (data.action === 'reserve') {
        const cents = Math.round(Number(data.amount_usd) * 100);
        const waiting = l.limit_cents != null && ledgerCommitted() + cents > l.limit_cents;
        const order = {
          id: `order-0${l.orders.length + 1}`, kind: data.kind, target: data.target || '',
          amount_cents: cents, known: data.known !== false, state: waiting ? 'waiting' : 'reserved',
          job_id: '', idempotency_key: data.key || '', actual_cents: 0, receipt_id: '', note: '',
        };
        l.orders.push(order);
        project.updated_at_ms++;
        return reply(spendView({ status: order.state, order: object(order), message: waiting ? 'The new order waits for budget.' : 'Order reserved.', changed: true }));
      }
      const order = l.orders.find(o => o.id === data.order_id);
      if (data.action === 'submit') {
        if (order && order.state === 'reserved') { order.state = 'submitted'; if (data.job_id) order.job_id = data.job_id; }
        project.updated_at_ms++;
        return reply(spendView({ status: 'submitted', changed: true }));
      }
      if (data.action === 'unresolved') {
        if (order && ['reserved', 'submitted'].includes(order.state)) {
          order.state = 'unresolved';
          if (data.note) order.note = data.note;
        }
        project.updated_at_ms++;
        return reply(spendView({ status: 'unresolved', changed: true, message: 'The full amount stays held until reconciled.' }));
      }
      if (data.action === 'reconcile') {
        if (order) {
          if (data.outcome === 'succeeded') {
            order.state = 'succeeded'; order.actual_cents = order.amount_cents;
            order.receipt_id = `receipt-0${l.receipts.length + 1}`;
            l.receipts.push({
              id: order.receipt_id, order_id: order.id, job_id: order.job_id || '',
              amount_cents: order.amount_cents, kind: order.kind, target: order.target, at_ms: 1, note: data.note || '',
            });
          } else if (['confirmed_unbilled', 'failed_unbilled'].includes(data.outcome)) {
            order.state = 'failed'; order.actual_cents = 0; order.receipt_id = '';
          } else order.state = 'unresolved';
        }
        project.updated_at_ms++;
        return reply(spendView({ status: 'succeeded', changed: true }));
      }
      if (data.action === 'retry') {
        if (order && order.state === 'waiting') {
          if (l.limit_cents == null || ledgerCommitted() + order.amount_cents <= l.limit_cents) order.state = 'reserved';
          else return reply(spendView({ status: 'waiting', order: object(order), message: 'The budget is still full.', changed: true }));
        }
        project.updated_at_ms++;
        return reply(spendView({ status: 'reserved', order: order ? object(order) : null, message: 'Order reserved.', changed: true }));
      }
      return reply(spendView());
    }
    if (url === path + '/rules') {
      const rules = (project.rules ||= []);
      const evidence = (project.evidence ||= []);
      if (method === 'GET') return reply(rulesView());
      if (config.rulesError) return { ok: false, status: 400, text: async () => JSON.stringify({ error: config.rulesError }) };
      const changes = typeof config.ruleChanges === 'function' ? config.ruleChanges(data) : object(config.ruleChanges || []);
      if (data.action === 'add') {
        const id = `rule-0${rules.length + 1}`;
        rules.push({
          id, text: data.text, pinned: Boolean(data.pinned), scope: data.scope || 'all',
          exceptions: data.exceptions || [], source: data.source || '', evidence: data.evidence || '', updated_ms: project.updated_at_ms,
        });
        project.updated_at_ms++;
        return reply(rulesView([], `Added ${id}.`));
      }
      if (data.action === 'edit') {
        const rule = rules.find(x => x.id === data.id);
        if (rule) rule.text = data.text;
        project.updated_at_ms++;
        return reply(rulesView([], `Edited ${data.id}.`));
      }
      if (data.action === 'pin' || data.action === 'unpin') {
        const rule = rules.find(x => x.id === data.id);
        if (rule) rule.pinned = data.action === 'pin';
        project.updated_at_ms++;
        return reply(rulesView([], data.action === 'pin' ? `Pinned ${data.id}.` : `Unpinned ${data.id}.`));
      }
      if (data.action === 'remove') {
        const at = rules.findIndex(x => x.id === data.id);
        if (at >= 0) rules.splice(at, 1);
        project.updated_at_ms++;
        return reply(rulesView([], `Removed ${data.id}.`));
      }
      if (data.action === 'evidence') {
        const id = `evidence-0${evidence.length + 1}`;
        evidence.push({
          id, kind: data.kind, value: data.value, source: data.source || '', quote: data.quote || '',
          shot_id: data.shot_id || '', updated_ms: project.updated_at_ms,
        });
        project.updated_at_ms++;
        return reply(rulesView([], `Saved ${id}.`));
      }
      if (data.action === 'propose' || data.action === 'apply') {
        const proposal = data.proposal || {};
        if (data.action === 'apply' && Array.isArray(proposal.rules)) {
          project.rules = object(proposal.rules);
          project.updated_at_ms++;
          return reply(rulesView(changes, `Applied ${changes.length} rule changes.`));
        }
        return reply(rulesView(changes, `Preview only. ${changes.length} rule changes; pass apply true to save.`));
      }
      return reply(rulesView());
    }
    const shaderMatch = url.match(/^\/api\/projects\/sample\/shots\/([^/]+)\/shader$/);
    if (shaderMatch) {
      const id = decodeURIComponent(shaderMatch[1]);
      const shot = project.shots.find(s => s.id === id) || {};
      if (method === 'GET') {
        return reply({ action: 'read', shot: id, bindings: object(shot.shader_bindings || []), revisions: shaderRevisions(), changed: false, ...config.shaderRead });
      }
      if (config.shaderRefuse) return { ok: false, status: 400, text: async () => JSON.stringify({ error: config.shaderRefuse }) };
      if (data.action === 'undo' || data.action === 'redo') {
        const changed = Boolean(data.action === 'undo' ? config.shaderUndo : config.shaderRedo);
        return reply({
          result: {
            action: data.action, shot: id, changed,
            message: changed ? (data.action === 'undo' ? 'Undid the last surface-rule change.' : 'Redid the surface-rule change.') : `Nothing to ${data.action}.`,
            revisions: shaderRevisions(),
          }, project, timeline,
        });
      }
      const supportStatus = config.shaderSupport || 'exact';
      const values = Object.fromEntries((data.controls || []).map(c => [c.id, c.value]));
      const bindings = data.action === 'apply'
        ? [{
            revision: data.use_revision || 'rev-wood', material: data.material || 'wood',
            targets: data.objects?.length ? data.objects.slice(0, 1) : ['lantern'],
            scope: data.scope || 'here', shots: [id],
          }]
        : object(shot.shader_bindings || []);
      const result = {
        action: data.action, shot: id, revision: data.use_revision || 'rev-wood',
        material: data.material || 'wood', name: 'Oiled walnut', version: 1, intent: 'oiled walnut',
        targets: data.objects?.length ? data.objects : (data.material ? ['lantern'] : ['lantern', 'lantern#2']),
        affected_shots: data.action === 'apply' ? [id, 'end'] : [],
        controls: shaderControls(values),
        support: {
          status: supportStatus,
          limitations: supportStatus === 'approximation' ? ['Coat approximated'] : [],
          operations: ['finish'],
        },
        limitations: supportStatus === 'approximation' ? ['Coat approximated'] : [],
        bindings, revisions: shaderRevisions(), patch: { material: { roughness: values.roughness ?? 0.3 } },
        preview: {
          before_key: 'before', after_key: 'after', affected_shots: [id, 'end'], unchanged_shots: ['other'],
          targets: data.objects || [], patch: { material: { roughness: 0.3 } },
        },
        changed: data.action === 'apply',
        message: data.action === 'preview' ? 'Preview only. Nothing was saved.' : 'Applied Oiled walnut.',
      };
      if (data.action === 'apply') {
        const saved = project.shots.find(s => s.id === id);
        if (saved) saved.shader_bindings = bindings;
        project.updated_at_ms++;
      }
      return reply({ result, project, timeline });
    }
    if (url === path + '/shader' && method === 'POST') {
      return reply({
        result: { action: data.action || 'read', shot: data.clip_id || '', bindings: [], revisions: shaderRevisions(), changed: false, message: '' },
        project, timeline,
      });
    }
    if (url === path + '/timeline' && method === 'POST') {
      if (config.timelineError) return { ok: false, status: 400, text: async () => JSON.stringify({ error: config.timelineError }) };
      project.updated_at_ms++;
      const created = data.action === 'split' ? 'shot-split' : '';
      const removed_frames = data.action === 'cut' ? 15 : 0;
      const note = config.timelineNote || `${data.action} applied.`;
      return reply({ project, timeline, created, removed_frames, note });
    }
    errors.push(Error('Unexpected ' + method + ' ' + url));
    return { ok: false, text: async () => '{"message":"Unexpected request"}' };
  };
  w.eval(read('app.js'));
  async function flush() {
    for (let i = 0; i < 12; i++) {
      await tick();
      if (errors.length) throw errors[0];
      if (!raf.size) return;
      // One display tick. Newly requested frames belong to the next tick.
      for (const id of [...raf.keys()]) {
        const next = raf.get(id);
        raf.delete(id);
        next?.(0);
      }
    }
    throw Error('Editor did not settle');
  }
  await flush();

  async function open(button, kind = 'output') {
    click('#btn-' + button);
    await flush();
    const frame = el('#dlg-editor iframe');
    assert.ok(frame.src.endsWith('/' + kind + '/index.html'));
    const child = frame.contentWindow;
    child.document.open();
    child.document.write(read(kind + '/index.html'));
    child.document.close();
    mockWindow(child);
    child.addEventListener('error', onError);
    // Browsers discard a document's callbacks when its iframe is removed.
    // The mock queue outlives the editor, even after jsdom destroys its globals.
    child.requestAnimationFrame = fn => {
      const id = nextFrame++;
      raf.set(id, time => {
        if (frame.isConnected && frame.contentWindow === child) fn(time);
      });
      return id;
    };
    child.cancelAnimationFrame = id => raf.delete(id);
    // jsdom does not provide MessageEvent.source for nested windows.
    w.postMessage = (data, origin) => {
      assert.equal(origin, w.location.origin);
      w.dispatchEvent(new w.MessageEvent('message', { source: child, origin, data: object(data) }));
    };
    const scripts = kind === 'motion' ? ['model.js', 'imports.js', 'editor.js'] : ['output.js'];
    child.eval(scripts.map(script => read(kind + '/' + script)).join('\n'));
    await flush();
    assert.equal(el('#panel-error').hidden, true, el('#panel-error').textContent);
    return { ...events(child), child };
  }
  return { ...win, w, calls, config, project, open, flush, last: suffix => calls.findLast(c => c.url.endsWith(suffix))?.data };
}

test('storyboard durations save independently and round-trip through the offline planner', { skip }, async t => {
  const app = await studio(t, p => { p.story_length = { min_ms: 90000, target_ms: 180000, max_ms: 300000 }; });
  const { click, el, change } = app;
  click('#btn-plan');
  assert.equal(el('#story-min').value, '1:30');
  assert.equal(el('#story-target').value, '3:00');
  assert.equal(el('#story-max').value, '5:00');
  assert.equal(el('#duration-presets [aria-pressed=true]').textContent, '3:00');
  assert.match(el('#plan-hint').textContent, /2 requests/);
  click('[data-ms=custom]');
  assert.equal(app.w.document.activeElement, el('#story-target'));
  change('#story-min', '90s');
  change('#story-target', '3m');
  change('#story-max', '1:00:00');
  click('#save-duration');
  await app.flush();
  assert.match(el('#plan-hint').textContent, /Duration saved/);
  assert.deepEqual(app.project.story_length, { min_ms: 90000, target_ms: 180000, max_ms: 3600000 });
  assert.equal(app.last('/plan'), undefined);
  click('#plan-form [data-close]');
  change('#project-select', 'sample', 'change');
  await app.flush();
  click('#btn-plan');
  assert.equal(el('#story-max').value, '1:00:00');
  change('#story-min', '90.125');
  change('#plan-form [name=brief]', 'A synthetic project');
  change('#plan-form [name=via]', 'template');
  assert.match(el('#plan-hint').textContent, /timed outline offline/);
  assert.doesNotMatch(el('#plan-hint').textContent, /charges/);
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.deepEqual(app.last('/plan'), {
    brief: 'A synthetic project', style: '', via: 'template', shot_count: 0, prefer_local_3d: false, creative_direction: '',
    story_length: { min_ms: 90125, target_ms: 180000, max_ms: 3600000 },
  });
  click('#btn-plan');
  assert.equal(el('#story-min').value, '1:30.125');
  change('#story-min', '120');
  click('#plan-form [data-close]');
  click('#btn-plan');
  assert.equal(el('#story-min').value, '1:30.125');
});

test('Cinemify reviews one saved-model suggestion and appends only the edited direction', { skip }, async t => {
  const app = await studio(t, p => {
    p.brief = 'Original';
    p.provider.director = 'openai';
  });
  const { click, el, change } = app;
  const original = '  A storm at sea.\nKeep the ending quiet.  ';
  app.config.cinemify = () => ({ direction: 'Hold on the horizon.', why: 'It reveals <em>scale</em>.' });
  change('#project-form [name=brief]', original);
  click('#btn-plan');
  change('#plan-form [name=style]', 'Natural light');
  click('[data-ms="90000"]');
  click('[name=prefer_local_3d]');
  assert.match(el('#cinemify-hint').textContent, /Google Gemini.*example.*1 text request.*charges/i);
  assert.ok(app.calls.every(c => c.method === 'GET'));
  click('#cinemify-request');
  click('#cinemify-request');
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.deepEqual(app.last('/cinemify'), {
    brief: original, style: 'Natural light', prefer_local_3d: true,
    story_length: { min_ms: 0, target_ms: 90000, max_ms: 0 },
  });
  assert.equal(el('#plan-form [name=brief]').value, original);
  assert.equal(el('#cinemify-direction').value, 'Hold on the horizon.');
  assert.equal(el('#cinemify-why').textContent, 'It reveals <em>scale</em>.');
  assert.equal(el('#cinemify-why').childElementCount, 0);
  change('#cinemify-direction', '  ');
  assert.ok(el('#cinemify-add').disabled);
  change('#cinemify-direction', '  Start close.\nPull back.  ');
  el('#plan-form').requestSubmit();
  click('#cinemify-add');
  assert.equal(el('#plan-form [name=brief]').value, original + '\n\nStart close.\nPull back.');
  assert.equal(app.project.brief, 'Original');
  assert.deepEqual(app.calls.filter(c => c.method !== 'GET').map(c => c.url), ['/api/projects/sample/cinemify']);
  assert.ok(el('#dlg-plan').open && el('#cinemify-review').hidden);
  click('#plan-shots');
  await app.flush();
  assert.deepEqual(app.last('/plan'), {
    brief: original + '\n\nStart close.\nPull back.', style: 'Natural light', prefer_local_3d: true,
    story_length: { min_ms: 0, target_ms: 90000, max_ms: 0 }, via: 'provider', shot_count: 0, creative_direction: '',
  });
});

test('Local 3D is independent of Cinemify, including with the offline template', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; p.brief = 'A crossing'; });
  const { click, el, change, w } = app;
  click('#btn-plan');
  assert.ok(el('[name=prefer_local_3d]').checked);
  change('#plan-form [name=via]', 'template');
  assert.ok(el('#cinemify-request').disabled);
  click('#cinemify-request');
  const enter = new w.KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true });
  el('#plan-form [name=style]').dispatchEvent(enter);
  assert.ok(enter.defaultPrevented);
  assert.ok(app.calls.every(c => c.method === 'GET'));
  click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/plan').prefer_local_3d, true);
  click('#btn-plan');
  click('[name=prefer_local_3d]');
  click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/plan').prefer_local_3d, false);
  assert.equal(app.last('/cinemify'), undefined);
});

test('Cinemify rejects invalid input and changed providers before a paid request', { skip }, async t => {
  const app = await studio(t);
  const { click, el, change } = app;
  click('#btn-plan');
  assert.ok(el('#cinemify-request').disabled);
  change('#plan-form [name=brief]', 'A river');
  change('#story-target', 'bad');
  click('#cinemify-request');
  assert.equal(el('#story-target').getAttribute('aria-invalid'), 'true');
  change('#story-target', '1m');
  Object.assign(app.project.provider, { active: 'zen', zen_model: 'new-model' });
  click('#cinemify-request');
  await app.flush();
  assert.match(el('#cinemify-error').textContent, /providers changed/);
  assert.match(el('#cinemify-hint').textContent, /OpenCode Zen.*new-model/);
  assert.equal(el('#plan-form [name=brief]').value, 'A river');
  app.project.provider.active = 'openai';
  click('#cinemify-request');
  await app.flush();
  assert.ok(el('#cinemify-request').disabled);
  assert.match(el('#cinemify-hint').textContent, /Connect OpenAI/);
  assert.ok(app.calls.every(c => c.method === 'GET'));
});

test('Cinemify uses the draft aspect and can stop before or after sending the request', { skip }, async t => {
  const app = await studio(t, p => { p.brief = 'A river'; });
  const { click, el, change } = app;
  change('[name="format.aspect"]', '9:16');
  click('#btn-plan');
  change('#plan-form [name=brief]', 'A waterfall');
  click('#cinemify-request');
  click('#cinemify-stop');
  await app.flush();
  assert.ok(app.calls.every(c => c.method === 'GET'));

  let finish;
  app.config.cinemify = () => new Promise(resolve => { finish = resolve; });
  click('#cinemify-request');
  await app.flush();
  assert.equal(app.last('/cinemify').aspect, '9:16');
  assert.ok(!el('#cinemify-stop').hidden && el('#plan-shots').disabled);
  click('#cinemify-stop');
  finish({ direction: 'Frame the falls vertically.', why: 'It shows height.' });
  await app.flush();
  assert.ok(el('#dlg-plan').open && el('#cinemify-review').hidden);
  assert.ok(!el('#plan-shots').disabled && !el('#plan-form [name=brief]').readOnly);
  assert.equal(el('#plan-form [name=brief]').value, 'A waterfall');
  assert.equal(el('[name="format.aspect"]').value, '9:16');
  assert.equal(app.project.format.aspect, '16:9');
  assert.deepEqual(app.calls.filter(c => c.method !== 'GET').map(c => c.url), ['/api/projects/sample/cinemify']);
});

test('Late replies, errors and discard leave the open brief and project untouched', { skip }, async t => {
  const app = await studio(t, p => { p.brief = 'A river'; });
  const { click, el, change } = app;
  let stale;
  app.config.cinemify = () => new Promise(resolve => { stale = resolve; });
  click('#btn-plan');
  click('#cinemify-request');
  await app.flush();
  click('#plan-form [data-close]');
  click('#btn-plan');
  change('#plan-form [name=brief]', 'The coast');
  app.config.cinemify = () => ({ direction: '  ', why: 'Missing suggestion' });
  click('#cinemify-request');
  await app.flush();
  assert.ok(!el('#cinemify-error').hidden && el('#cinemify-review').hidden);
  app.config.cinemify = () => ({ direction: 'The shore', why: 'New reason' });
  click('#cinemify-request');
  await app.flush();
  stale({ direction: 'Old river', why: 'Old reason' });
  await app.flush();
  assert.equal(el('#cinemify-direction').value, 'The shore');
  click('#cinemify-discard');
  assert.equal(el('#cinemify-direction').value, '');
  assert.equal(el('#cinemify-why').textContent, '');
  assert.equal(el('#plan-form [name=brief]').value, 'The coast');
  assert.equal(app.project.brief, 'A river');
  assert.ok(!el('#plan-shots').disabled && !el('[name=prefer_local_3d]').disabled);
  assert.ok(app.calls.every(c => c.method === 'GET' || c.url.endsWith('/cinemify')));
});

test('storyboard presets estimate provider requests and Auto clears the duration range', { skip }, async t => {
  const app = await studio(t);
  const { click, el, change } = app;
  click('#btn-plan');
  assert.equal(el('#duration-presets [aria-pressed=true]').textContent, 'Auto');
  change('#story-min', '1');
  change('#story-max', '1h');
  for (const [ms, label, count] of [[90000, '1:30', 1], [120000, '2:00', 1], [180000, '3:00', 2], [300000, '5:00', 3], [1800000, '30:00', 15]]) {
    click('[data-ms="' + ms + '"]');
    assert.equal(el('#story-target').value, label);
    assert.equal(el('#story-min').value, '1');
    assert.equal(el('#story-max').value, '1h');
    assert.equal(el('#plan-hint').classList.contains('warn'), count > 1);
    if (count > 1) assert.ok(el('#plan-hint').textContent.includes(count + ' requests. Provider charges may apply.'));
  }
  change('#story-target', '');
  change('#story-min', '2:00.001');
  assert.match(el('#plan-hint').textContent, /2 requests/);
  change('#story-min', 'auto');
  assert.doesNotMatch(el('#plan-hint').textContent, /requests/);
  click('[data-ms="0"]');
  for (const id of ['min', 'target', 'max']) assert.equal(el('#story-' + id).value, '');
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.deepEqual(app.last('/plan').story_length, { min_ms: 0, target_ms: 0, max_ms: 0 });
});

test('invalid storyboard constraints and excessive per-section counts never call the planner', { skip }, async t => {
  const app = await studio(t);
  const { el, change, click } = app;
  click('#btn-plan');
  const submitInvalid = selector => {
    el('#plan-form').requestSubmit();
    assert.ok(el('#dlg-plan').open && !el('#plan-error').hidden);
    assert.equal(el(selector).getAttribute('aria-invalid'), 'true');
    assert.equal(app.last('/plan'), undefined);
  };
  for (const value of ['0.999', '-3', '3:60', '2:60:00', '1:00:01', '1.5h', '1e3', '2.9999', '3xy']) {
    change('#story-target', value);
    submitInvalid('#story-target');
  }
  change('#story-min', '5m');
  change('#story-max', '3m');
  change('#story-target', '');
  submitInvalid('#story-max');
  click('#save-duration');
  assert.ok(!app.calls.some(c => c.method === 'PUT'));
  change('#story-min', '2m');
  for (const target of ['90', '3:01']) {
    change('#story-target', target);
    submitInvalid('#story-target');
  }
  change('#story-target', '3m');
  for (const count of ['14', '121']) {
    change('#plan-form [name=shot_count]', count);
    submitInvalid('#plan-form [name=shot_count]');
    assert.match(el('#plan-error').textContent, /between 15 and 120/);
  }
  change('#plan-form [name=shot_count]', '120');
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.equal(app.last('/plan').shot_count, 120);
  assert.deepEqual(app.last('/plan').story_length, { min_ms: 120000, target_ms: 180000, max_ms: 180000 });
});

test('manual storyboard counts keep the single-section allowance and scale to one hour', { skip }, async t => {
  const app = await studio(t);
  for (const [duration, count] of [['2m', 80], ['1h', 1800]]) {
    app.click('#btn-plan');
    app.change('#story-target', duration);
    app.change('#plan-form [name=shot_count]', count);
    app.el('#plan-form').requestSubmit();
    await app.flush();
    assert.equal(app.last('/plan').shot_count, count);
  }
});

test('Web Studio persists Bloodshot product settings and disables constraints on other renderers', { skip }, async t => {
  const app = await studio(t, p => Object.assign(p.shots[0], { kind: 'baku_3d', template: 'world' }));
  const { el, change, click } = app;
  const field = name => '#shot-form [name="bloodshot.' + name + '"]';
  assert.ok(el('#product-settings').hidden && el('#product-settings').disabled);
  change('#shot-form [name=kind]', 'bloodshot_3d');
  assert.ok(!el('#product-settings').hidden && !el('#product-settings').disabled);
  assert.equal(el(field('shape')).value, 'monolith');
  assert.equal(el(field('orbit')).value, '54');
  assert.ok(!el('#bloodshot-missing').hidden);
  app.config.tools = { bloodshot: { available: true } };
  click('#btn-doctor');
  await app.flush();
  assert.ok(el('#bloodshot-missing').hidden);
  const settings = { shape: 'perfume', orbit: -61, light: 143, roughness: 25, samples: 16 };
  for (const [name, value] of Object.entries(settings)) change(field(name), value);
  for (const invalid of ['', '65', '0']) {
    change(field('samples'), invalid);
    assert.equal(el('#shot-form').checkValidity(), false);
    el('#shot-form').requestSubmit();
    assert.equal(app.last('/shots/intro'), undefined);
  }
  change(field('samples'), '16');
  el('#shot-form').requestSubmit();
  await app.flush();
  const shot = app.last('/shots/intro');
  assert.equal(shot.kind, 'bloodshot_3d');
  assert.equal(shot.template, 'product_turntable');
  assert.deepEqual(shot.bloodshot, settings);
  assert.ok(!Object.keys(shot).some(k => k.startsWith('bloodshot.')));
  change('#shot-form [name=kind]', 'baku_3d');
  assert.ok(el('#product-settings').hidden && el('#product-settings').disabled);
  assert.ok(el('#shot-form').checkValidity());
  change('#shot-form [name=kind]', 'bloodshot_3d');
  assert.equal(el(field('orbit')).value, '-61');
});

test('a saved export note seeks its own batch video after the metadata loads', { skip }, async t => {
  const app = await studio(t, p => {
    const names = ['first.mov', 'second.mp4'];
    p.exports = { master_mp4: '/tmp/exports/first.mov', files: names.map(n => '/tmp/exports/' + n),
      reviews: names.map(name => ({ name, summary: 'Frame check', has_audio: true,
        notes: [{ at_ms: 1250, end_ms: 1750, text: 'Check this cut' }] })) };
  });
  const view = await app.open('assemble');
  assert.match(view.el('#reviewTitle').textContent, /2 moments/);
  assert.equal(view.el('#review').open, true);
  const notes = view.child.document.querySelectorAll('#reviewFiles .review-note');
  assert.equal(notes.length, 2);
  assert.match(notes[1].textContent, /00:01.250/);
  const message = { type: 'reviewAt', report: 'second.mp4', at_ms: 1250, project_id: 'sample' };
  for (const bad of [{ project_id: 'other' }, { report: 'elsewhere.mov' }, { at_ms: 1400 }]) {
    app.w.postMessage({ ...message, ...bad }, app.w.location.origin);
    await app.flush();
    assert.ok(app.el('#dlg-editor').open);
  }
  notes[1].click();
  await app.flush();
  assert.equal(app.el('#dlg-editor').open, false);
  assert.equal(app.el('#tab-master').getAttribute('aria-selected'), 'true');
  const media = app.el('#stage video');
  assert.match(media.src, /exports\/second\.mp4/);
  assert.equal(media.currentTime, 0);
  media.dispatchEvent(new app.w.Event('loadedmetadata'));
  assert.equal(media.currentTime, 1.25);
  assert.ok(!app.calls.some(c => c.method === 'PUT' || c.url.endsWith('/assemble')));
});

test('closing Motion discards pending frames and a new panel can render', { skip }, async t => {
  const app = await studio(t);
  const first = await app.open('motion', 'motion');
  let stale = false;
  first.child.requestAnimationFrame(() => { stale = true; });
  first.click('[data-op=cancel]');
  await app.flush();
  assert.equal(app.el('#dlg-editor').open, false);
  assert.equal(stale, false);

  const second = await app.open('motion', 'motion');
  const calls = [];
  const id = second.child.requestAnimationFrame(() => calls.push('cancelled'));
  second.child.cancelAnimationFrame(id);
  second.child.requestAnimationFrame(() => calls.push('active'));
  await app.flush();
  assert.deepEqual(calls, ['active']);
});

test('Studio embeds Canvas, preserves short edge and persists project size', { skip }, async t => {
  const app = await studio(t);
  app.change('[name="format.aspect"]', '9:16');
  const view = await app.open('canvas');
  assert.equal(app.project.format.width, 2160);
  assert.equal(app.project.format.height, 3840);
  assert.equal(view.el('#height').value, '3840');
  view.click('#swap');
  view.change('#rate', '60');
  view.click('#apply');
  await app.flush();
  assert.deepEqual(app.project.format, { width: 3840, height: 2160, fps: 60, aspect: '16:9' });
  assert.equal(app.el('#dlg-editor').open, false);
});

test('Studio saves settings before paid export, previews batch outputs and submits a separate draft', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('assemble');
  assert.match(view.el('#info').textContent, /\$1\.25/);
  assert.equal(view.el('#resolve').hidden, true);
  view.change('#preset', '1', 'change');
  assert.equal(view.el('#color').value, 'pq');
  view.click('#add');
  view.change('#codec', 'png', 'change');
  view.click('#add');
  view.click('#apply');
  await app.flush();
  const exportRequest = app.last('/assemble');
  assert.equal(exportRequest.make, true);
  assert.equal(exportRequest.preview, false);
  assert.deepEqual(exportRequest.deliveries.map(d => [d.codec, d.color]), [['hevc', 'pq'], ['png', 'sdr']]);
  assert.equal(app.calls.at(-3).method, 'PUT');
  assert.equal(app.project.delivery.codec, 'png');
  assert.match(app.el('#downloads a').href, /\/exports\/version.mov/);
  app.change('#downloads select', '1', 'change');
  assert.match(app.el('#downloads a').href, /\/exports\/graphics\/frame-0000001.png/);
  assert.match(app.el('#stage img').src, /frame-0000001\.png/);
  app.change('#downloads select', '2', 'change');
  assert.match(app.el('#downloads a').href, /\/exports\/version.mp4/);
  const draft = await app.open('assemble-variant');
  draft.change('#preset', '2', 'change');
  draft.click('#draft');
  await app.flush();
  assert.equal(app.last('/assemble').preview, true);
  assert.equal(app.last('/assemble').deliveries[0].height, 720);
  assert.equal(app.project.delivery.color, 'hlg');
});

test('Studio provider defaults and explicit CLI overrides survive the browser bridge', { skip }, async t => {
  const app = await studio(t);
  assert.match(app.el('#director-default').textContent, /Gemini/);
  const view = await app.open('providers');
  assert.equal(view.el('#directorModel').selectedOptions[0].textContent, 'example');
  view.change('#active', 'openai', 'change');
  assert.match(view.el('#keyHint').textContent, /OPENAI_API_KEY/);
  view.change('#model', 'demo', 'change');
  view.click('#apply');
  await app.flush();
  assert.equal(app.project.provider.active, 'openai');
  assert.match(app.el('#active-provider').textContent, /OpenAI · key needed/);
  for (const override of ['', 'provider/model']) {
    app.change('#director-form [name="model"]', override);
    app.change('#director-form [name="prompt"]', 'Describe the timeline');
    app.el('#director-form').requestSubmit();
    await app.flush();
    assert.equal(app.last('/opencode').model, override);
  }
});

test('Motion imports 1,001 cues in one undo step and applies both groups', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('motion', 'motion');
  const raw = '00:01.000 --> 00:02.000\nEarly\n\n'.repeat(1000) + '00:03.000 --> 00:03.500\nLast';
  const input = view.el('#file');
  Object.defineProperty(input, 'files', { value: [{ name: 'long.vtt', size: raw.length, text: async () => raw }] });
  input.dispatchEvent(new view.child.Event('change', { bubbles: true }));
  await app.flush();
  assert.equal(view.el('[data-op=undo]').disabled, false);
  view.click('[data-op=undo]');
  await app.flush();
  assert.equal(view.el('[data-op=undo]').disabled, true);
  assert.equal(app.last('/preview').layers.length, 0);
  view.click('[data-op=redo]');
  view.click('[data-op=apply]');
  await app.flush();
  assert.deepEqual(app.project.layers.map(g => [g.start_ms, g.layers.length]), [[1000, 1000], [3000, 1]]);
  assert.equal(app.project.layers[1].layers[0].text, 'Last');
});

test('Studio opens the Motion editor and applies only confirmed edits', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('motion', 'motion');
  assert.equal(app.last('/preview').localMS, 0);
  view.change('[data-number=x]', '20');
  view.click('[data-diamond=x]');
  view.click('[data-menu=text]');
  view.click('#menu [title="Title"]');
  view.change('#words', 'A <i>test</i>');
  view.change('[aria-label="Layout to edit"]', '9:16', 'change');
  view.change('[data-number=x]', '32');
  await app.flush();
  assert.equal(app.last('/preview').layers[0].x, 32);
  assert.equal(app.project.layers.length, 0);
  app.el('#dlg-editor').dispatchEvent(new app.w.Event('cancel', { cancelable: true }));
  assert.equal(view.el('#discard').open, true);
  view.click('#discard [data-op=closeDialog]');
  view.click('[data-op=apply]');
  await app.flush();
  assert.equal(app.project.layers[0].text, 'A <i>test</i>');
  assert.equal(app.project.layers[0].overrides['9:16'].x, 32);
  assert.equal(app.project.shots[0].motion.keyframes[0].time, 1000);
  assert.equal(app.el('#dlg-editor').open, false);
});

function motionKey(view, code, { target = '#tracks', type = 'keydown', ...mods } = {}) {
  const event = new view.child.KeyboardEvent(type, { code, bubbles: true, cancelable: true, ...mods });
  view.el(target).dispatchEvent(event);
  return event.defaultPrevented;
}

test('Motion nudges selected layers together by frame and undoes a held arrow once', { skip }, async t => {
  const app = await studio(t, p => {
    p.layers = ['A', 'B', 'Locked'].map((id, i) => ({
      id, type: 'text', text: id, start_ms: i * 200, duration_ms: 3000, locked: i === 2,
    }));
  });
  const view = await app.open('layers', 'motion');
  view.change('#time', '1.5', 'change');
  const starts = () => app.last('/preview').layers.map(l => l.start_ms);
  assert.equal(motionKey(view, 'ArrowRight', { metaKey: true }), false); // No layer selected.
  motionKey(view, 'KeyA', { ctrlKey: true });
  motionKey(view, 'ArrowLeft', { ctrlKey: true });
  assert.equal(view.el('[data-op=undo]').disabled, true); // A is already at frame zero.
  for (let i = 0; i < 3; i++) {
    assert.equal(motionKey(view, 'ArrowRight', { metaKey: true, repeat: i > 0 }), true);
  }
  motionKey(view, 'ArrowRight', { type: 'keyup' });
  await app.flush();
  assert.deepEqual(starts(), [100, 300, 400]); // At 30 fps, three nudges take exactly 100 ms.
  view.click('[data-op=undo]');
  await app.flush();
  assert.deepEqual(starts(), [0, 200, 400]);
  assert.equal(view.el('[data-op=undo]').disabled, true);
  motionKey(view, 'ArrowRight', { ctrlKey: true, shiftKey: true });
  motionKey(view, 'ArrowRight', { ctrlKey: true, shiftKey: true });
  view.click('[data-op=undo]'); // Distinct presses stay separate even without an intervening keyup.
  await app.flush();
  assert.deepEqual(starts(), [333, 533, 400]);
  motionKey(view, 'ArrowLeft', { metaKey: true });
  view.click('[data-op=apply]');
  await app.flush();
  assert.deepEqual(app.project.layers.map(l => [l.start_ms, l.duration_ms]), [[300, 3000], [500, 3000], [400, 3000]]);
});

test('Motion steps an imported cue from its displayed frame and stops at its group edge', { skip }, async t => {
  const app = await studio(t, p => {
    p.layers = [{ id: 'g', type: 'group', name: 'Subtitles', start_ms: 1000, duration_ms: 1000, layers: [
      { id: 'c', type: 'caption', text: 'Test cue', start_ms: 50, duration_ms: 800, wordTimes: [0, 300] },
    ] }];
  });
  const view = await app.open('layers', 'motion');
  view.click('[title="Open Subtitles"]');
  view.click('[data-row="c"] button.name');
  view.change('#time', '1.5', 'change');
  motionKey(view, 'ArrowRight', { ctrlKey: true });
  await app.flush();
  assert.equal(app.last('/preview').layers[0].layers[0].start_ms, 100); // Frame 32 to 33.
  motionKey(view, 'ArrowRight', { ctrlKey: true, shiftKey: true });
  view.click('[data-op=apply]');
  await app.flush();
  const [group] = app.project.layers;
  assert.equal(group.start_ms, 1000);
  assert.equal(group.layers[0].start_ms, 200);
  assert.deepEqual(group.layers[0].wordTimes, [0, 300]);
});

test('Motion keeps text navigation, spatial arrows and the existing Alt+Page shortcut', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('motion', 'motion');
  view.click('[data-menu=text]');
  view.click('#menu [title="Title"]');
  view.change('#time', '1.5', 'change');
  await app.flush();
  assert.match(view.el('#shortcuts').textContent, /Ctrl\+←/);
  assert.equal(motionKey(view, 'ArrowRight', { metaKey: true, target: '#words' }), false);
  assert.equal(motionKey(view, 'ArrowRight', { ctrlKey: true, target: '#time' }), false);
  assert.equal(motionKey(view, 'ArrowRight', { ctrlKey: true, altKey: true }), false);
  motionKey(view, 'ArrowRight');
  motionKey(view, 'PageDown', { altKey: true });
  view.click('[data-op=apply]');
  await app.flush();
  const [layer] = app.project.layers;
  assert.ok(Math.abs((layer.x - 50) * app.project.format.width / 100 - 1) < .001);
  assert.equal(layer.start_ms, 33);
});

test('Ctrl-click toggles a second Motion layer on Windows and Linux', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('motion', 'motion');
  for (let i = 0; i < 2; i++) {
    view.click('[data-menu=text]');
    view.click('#menu [title="Title"]');
  }
  const selected = () => view.child.document.querySelectorAll('#tracks .bar-clip.selected[data-layer]').length;
  assert.equal(selected(), 1);
  const first = view.el('#tracks .bar-clip[data-layer]:not(.selected)').dataset.layer;
  for (const n of [2, 1]) {
    view.el(`#tracks .bar-clip[data-layer="${first}"]`).dispatchEvent(new view.child.MouseEvent('pointerdown', {
      bubbles: true, button: 0, ctrlKey: true,
    }));
    assert.equal(selected(), n);
  }
  const keys = view.el('#shortcuts').textContent;
  assert.match(keys, /Ctrl\+Alt\+V/);
  assert.doesNotMatch(keys, /[⌘⌥⇧]/);
});

test('Motion rounds screen corners and edits positions in canvas pixels', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('layers', 'motion');
  view.click('[title="Inset screen"]');
  view.change('[aria-label="Position, size and type units"]', 'px', 'change');
  assert.equal(view.el('[data-number=x]').value, '1920');
  view.change('[data-number=x]', '1000');
  await app.flush();
  const spec = app.last('/preview').motion;
  assert.ok(Math.abs(spec.x * 3840 / 100 - 1000) < .001);
  assert.equal(spec.fit, 'fit');
  assert.equal(spec.mask, 'rect');
  assert.ok(spec.maskRadius > 0);
  view.click('[data-op=undo]');
  assert.equal(view.el('[data-number=x]').value, '1920');
});

test('Motion applies direct website stops once across aspect layouts and preserves existing takes', { skip }, async t => {
  const app = await studio(t);
  const shot = app.project.shots[0];
  Object.assign(shot, { kind: 'website', camera_motion: 'hold', video_path: '/tmp/renders/example.mov' });
  const view = await app.open('motion', 'motion');
  view.change('[aria-label="Layout to edit"]', '9:16', 'change');
  view.change('[aria-label="Website motion"]', 'section', 'change');
  view.click('[data-op=apply]');
  assert.ok(app.el('#dlg-editor').open);
  assert.match(view.el('#toast').textContent, /CSS selector/);
  view.change('#web-selector', '#pricing');
  view.change('[aria-label="Section alignment"]', '0', 'change');
  view.change('[aria-label="Website motion"]', 'stops', 'change');
  assert.equal(view.child.document.querySelectorAll('.web-stop').length, 2);
  view.change('[aria-label="Scroll easing"]', 'hold', 'change');
  view.change('#time', '1.50', 'change');
  view.click('[title="Add at playhead"]');
  view.change('#web-position', '55', 'change');
  view.click('[data-op=apply]');
  await app.flush();
  const current = app.project.shots[0];
  assert.equal(current.video_path, shot.video_path);
  assert.equal(current.camera_motion, 'hold');
  assert.equal(current.motion.overrides, undefined);
  assert.deepEqual(current.motion.web.stops.map(k => k.time), [1000, 2500, 4967]);
  assert.equal(current.motion.web.stops[0].selector, '#pricing');
  assert.equal(current.motion.web.stops[0].align, 0);
  assert.equal(current.motion.web.stops[0].easing, 'hold');
  assert.equal(current.motion.web.stops[1].position, 55);
  assert.equal(app.last('/assemble'), undefined);
});

test('Motion keyframes can be repositioned directly on canvas and undone', { skip }, async t => {
  const app = await studio(t);
  app.project.shots[0].motion = { keyframes: [
    { property: 'x', time: 1000, value: 20, easing: 'linear' },
    { property: 'x', time: 2000, value: 70, easing: 'linear' },
  ] };
  const view = await app.open('layers', 'motion');
  view.click('[data-op=animate]');
  view.change('[aria-label="Animated property"]', 'x', 'change');
  const target = view.el('[data-motion-time="2000"]');
  const startX = +target.getAttribute('cx'), startY = +target.getAttribute('cy');
  for (const name of ['pointerdown', 'pointermove', 'pointerup']) {
    const down = name === 'pointerdown';
    (down ? view.el('#stage') : view.child).dispatchEvent(new view.child.MouseEvent(name, {
      bubbles: true, clientX: startX + (down ? 0 : 30), clientY: startY + (down ? 0 : 30),
    }));
  }
  await app.flush();
  const moved = app.last('/preview');
  assert.equal(moved.timeMS, 1000);
  assert.ok(moved.motion.keyframes.find(k => k.property === 'x' && k.time === 2000).value > 70);
  assert.ok(moved.motion.keyframes.find(k => k.property === 'y' && k.time === 2000).value > 50);
  view.click('[data-op=undo]');
  await app.flush();
  assert.equal(app.last('/preview').motion.keyframes.length, 2);
});

test('Studio blocks a stale export estimate before any paid requests', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('assemble');
  app.project.updated_at_ms++;
  view.click('#apply');
  await app.flush();
  assert.equal(app.last('/assemble'), undefined);
  assert.equal(app.el('#dlg-editor').open, true);
  assert.match(app.el('#panel-error').textContent, /Reopen Export/);
  assert.equal(app.calls.some(c => c.method === 'PUT'), false);
});

test('Motion preserves concurrent clip framing during a layers-only edit and warns about a conflicting trim', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('motion', 'motion');
  view.click('[data-menu=text]');
  view.click('#menu [title="Title"]');
  app.project.shots[0].motion = { x: 27 };
  view.click('[data-op=apply]');
  await app.flush();
  assert.equal(app.project.shots[0].motion.x, 27);
  assert.equal(app.project.layers.length, 1);
  const edit = await app.open('motion', 'motion');
  edit.change('[data-number=x]', '10');
  app.project.shots[0].motion_offset_ms += 200;
  edit.click('[data-op=apply]');
  await app.flush();
  assert.equal(app.project.shots[0].motion.x, 27);
  assert.match(edit.el('#toast').textContent, /changed elsewhere/);
  assert.equal(edit.el('[data-op=apply]').disabled, false);
  assert.equal(app.el('#dlg-editor').open, true);
});

test('direct Gemini Director is distinct from a one-request CLI override', { skip }, async t => {
  const app = await studio(t);
  app.project.provider.director = 'gemini';
  const view = await app.open('providers');
  view.click('#cancel');
  await app.flush();
  assert.match(app.el('#director-default').textContent, /Google Gemini/);
  app.change('#director-form [name="model"]', 'provider/once');
  assert.match(app.el('#director-default').textContent, /CLI override/);
  app.change('#director-form [name="prompt"]', 'Describe the timeline');
  app.el('#director-form').requestSubmit();
  await app.flush();
  assert.equal(app.last('/opencode').model, 'provider/once');
  assert.equal(app.el('#director-form [name="model"]').value, '');
  assert.match(app.el('#director-default').textContent, /Google Gemini/);
});

test('model discovery is opt-in and sends neither project data nor a provider key', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('providers');
  assert.equal(app.last('/api/models'), undefined);
  let discovered;
  view.child.CrimsonOutput.onModels = (rows, error) => { discovered = { rows, error }; };
  app.w.postMessage({ type: 'models' }, app.w.location.origin);
  app.w.postMessage({ type: 'models' }, app.w.location.origin);
  await app.flush();
  assert.deepEqual(app.calls.filter(c => c.url === '/api/models'), [{ url: '/api/models', method: 'POST', data: null }]);
  assert.deepEqual(object(discovered), { rows: [{ id: 'gemini', models: ['gemini-synthetic'], error: '' }], error: '' });
});

test('first frames from project assets switch the active video provider without rendering', { skip }, async t => {
  const url = '/tmp/projects/sample/assets/reference.png';
  const app = await studio(t, project => {
    Object.assign(project.provider, {
      videos: 'gemini', gemini_video_model: 'gemini-omni-1.2-flash',
      image_video: 'zen', image_video_model: 'veo-3.1-fast', zen_caption_model: 'whisper-large-v3-turbo',
    });
    project.shots[0].kind = 'gemini_veo';
    project.layers = [{ type: 'group', layers: [
      { type: 'image', path: url, name: 'Cover image' },
      { type: 'image', path: '/tmp/projects/other/assets/private.png' },
    ] }];
  });
  assert.match(app.el('#shot-provider').textContent, /Text to video · Google Gemini/);
  assert.equal(app.el('#video-reference').options.length, 2);
  app.change('#video-reference', url, 'change');
  assert.equal(app.el('#shot-form [name=image_path]').value, url);
  assert.match(app.el('#shot-provider').textContent, /Image to video · OpenCode Zen · veo-3.1-fast/);
  assert.match(app.el('#active-provider').title, /Captions · OpenCode Zen · whisper-large-v3-turbo/);
  assert.equal(app.calls.some(c => c.method === 'POST'), false);
  app.el('#shot-form').requestSubmit();
  await app.flush();
  assert.equal(app.project.shots[0].image_path, url);
  app.change('#video-reference', '', 'change');
  assert.match(app.el('#shot-provider').textContent, /Text to video · Google Gemini/);
});

test('a film clip is saved with who is in it and what they say, and Render All names the price first', { skip }, async t => {
  const app = await studio(t, project => {
    project.cast = [{ name: 'Rosa', kind: 'person' }, { name: 'Tom', kind: 'person' }];
    Object.assign(project.shots[0], { kind: 'gemini_veo', cast: ['Rosa'], dialogue: 'Rosa: Hello.', volume: 80 });
  });
  const { cast, dialogue } = app.el('#shot-form').elements;
  assert.deepEqual([cast.value, cast.placeholder, dialogue.value], ['Rosa', 'Rosa, Tom', 'Rosa: Hello.']);
  app.change('#shot-form [name=headline]', 'Letter');
  app.el('#shot-form').requestSubmit();
  await app.flush();
  assert.deepEqual(app.last('/shots/intro').cast, ['Rosa']);
  app.change('#shot-form [name=cast]', 'Tom, ');
  assert.equal(cast.value, 'Tom, ', 'Typing goes on');
  app.change('#shot-form [name=cast]', 'Tom, Rosa');
  app.change('#shot-form [name=dialogue]', 'Tom: Read it.\nRosa: No.');
  app.el('#shot-form').requestSubmit();
  await app.flush();
  assert.deepEqual([app.project.shots[0].cast, app.project.shots[0].dialogue], [['Tom', 'Rosa'], 'Tom: Read it.\nRosa: No.']);

  app.config.estimate.making = 'Making it costs about $13.02.';
  let asked = '';
  app.w.confirm = text => { asked = text; return false; };
  app.click('#btn-render-all');
  await app.flush();
  assert.match(asked, /\$13\.02/);
  assert.equal(app.calls.some(c => c.url.endsWith('/render-all')), false);
  assert.equal(app.el('#btn-render-all').disabled, false);
});

test('browser image import uses only a normalized PNG and the server-owned project path', { skip }, async t => {
  const app = await studio(t, project => {
    project.shots[0].kind = 'gemini_veo';
    Object.assign(project.provider, { videos: 'zen', zen_video_model: 'seedance-2.5' });
  });
  app.w.URL.createObjectURL = () => 'blob:synthetic';
  app.w.URL.revokeObjectURL = () => {};
  app.w.Image = class {
    naturalWidth = 8192;
    naturalHeight = 4096;
    async decode() {}
  };
  let dimensions;
  app.w.HTMLCanvasElement.prototype.getContext = () => ({
    drawImage: (_, x, y, width, height) => { dimensions = [width, height]; },
  });
  app.w.HTMLCanvasElement.prototype.toDataURL = () => 'data:image/png;base64,cG5n';
  const field = app.el('#first-frame-file');
  Object.defineProperty(field, 'files', { value: [{ name: 'example.jpeg', size: 23 }] });
  field.dispatchEvent(new app.w.Event('change', { bubbles: true }));
  await app.flush();
  assert.deepEqual(dimensions, [4096, 2048]);
  assert.deepEqual(app.last('/motion-image'), { png: 'cG5n' });
  assert.equal(app.el('#video-reference').value, '/tmp/projects/sample/assets/imported.png');
  assert.match(app.el('#shot-provider').textContent, /Image to video · OpenCode Zen · seedance-2.5/);
  assert.equal(app.last('/assemble'), undefined);
});

test('one-time model input refuses keys before a request, and brand edits preserve newer settings', { skip }, async t => {
  const app = await studio(t);
  const model = '#director-form [name=model]';
  for (const invalid of ['oc_sk_example', 'sk_example', 'sk-example', 'provider/../name']) {
    app.change(model, invalid);
    assert.equal(app.el(model).validity.valid, false);
  }
  app.change(model, 'provider/demo');
  assert.equal(app.el(model).validity.valid, true);
  app.project.provider.active = 'zen';
  app.change('#project-form [name=name]', 'New name');
  app.el('#project-form').requestSubmit();
  await app.flush();
  assert.equal(app.project.provider.active, 'zen');
  assert.equal(app.project.name, 'New name');
  assert.equal(app.last('/opencode'), undefined);
});

test('Studio refetches model choices before a render can charge another provider', { skip }, async t => {
  const app = await studio(t, project => {
    project.shots[0].kind = 'gemini_veo';
    Object.assign(project.provider, { videos: 'gemini', gemini_video_model: 'gemini-omni-1.2-flash' });
  });
  assert.match(app.el('#shot-provider').textContent, /Google Gemini/);
  Object.assign(app.project.provider, { videos: 'zen', zen_video_model: 'veo-3.1' });
  app.click('#btn-render-shot');
  await app.flush();
  assert.equal(app.last('/render'), undefined);
  assert.match(app.el('#status-text').textContent, /providers changed/);
  assert.match(app.el('#shot-provider').textContent, /OpenCode Zen · veo-3.1/);
});

test('a second tab cannot turn an approved local render into a paid clip at the same provider', { skip }, async t => {
  const app = await studio(t, project => {
    project.prefer_local_3d = true;
    Object.assign(project.shots[0], { kind: 'bloodshot_3d', template: 'product', render_override: 'local' });
  });
  Object.assign(app.project.shots[0], { kind: 'gemini_veo', template: '', render_override: 'keep', prompt: 'New footage' });
  app.project.updated_at_ms++;
  app.click('#btn-render-shot');
  await app.flush();
  assert.equal(app.last('/render'), undefined);
  assert.match(app.el('#status-text').textContent, /another window/);
  assert.match(app.el('#shot-provider').textContent, /Provider charges/);
});

const options = (view, id) => [...view.el(id).options].map(o => o.value);
const select = (view, id, value) => {
  assert.ok(options(view, id).includes(value), 'Missing ' + id + ' choice ' + value);
  view.change(id, value, 'change');
  assert.equal(view.el(id).value, value);
};

test('one Zen key covers planner, Director, stills, both video routes, voice and captions while Gemini music stays separate', { skip }, async t => {
  const app = await studio(t, p => {
    p.shots[0].kind = 'gemini_veo';
    p.shots[0].video_path = '/tmp/projects/sample/renders/existing.mp4';
  });
  const view = await app.open('providers');
  assert.equal(view.el('#defaultsBox').hidden, true);
  view.click('#allZen');
  assert.match(view.el('#kitReason').textContent, /music/i);
  for (const key of ['active', 'director', 'images', 'videos', 'image_video', 'voices', 'captions']) {
    assert.equal(view.el('#' + key).value, 'zen', key);
  }
  for (const [id, value] of [
    ['#model', 'gpt-5.4-mini'], ['#directorModel', 'claude-sonnet-5-6'],
    ['#imagesModel', 'gpt-image-2.5-sunburst'], ['#videosModel', 'veo-3.1-fast'],
    ['#image_videoModel', 'seedance-2.5-flash'], ['#voicesModel', 'grok-voice-tts-1.0'],
    ['#captionsModel', 'whisper-large-v3'], ['#musicModel', 'lyria-4'],
  ]) select(view, id, value);
  assert.equal(view.el('#music').value, 'gemini');
  assert.equal(view.el('#apply').disabled, false);
  view.click('#apply');
  await app.flush();
  const p = app.project.provider;
  assert.equal(p.active, 'zen');
  assert.equal(p.zen_model, 'gpt-5.4-mini');
  assert.equal(p.director_model, 'claude-sonnet-5-6');
  assert.equal(p.zen_image_model, 'gpt-image-2.5-sunburst');
  assert.equal(p.zen_video_model, 'veo-3.1-fast');
  assert.equal(p.image_video_model, 'seedance-2.5-flash');
  assert.equal(p.zen_voice_model, 'grok-voice-tts-1.0');
  assert.equal(p.zen_caption_model, 'whisper-large-v3');
  assert.equal(p.gemini_music_model, 'lyria-4');
  assert.match(app.el('#shot-provider').textContent, /OpenCode Zen · veo-3.1-fast/);
  assert.match(app.el('#director-default').textContent, /OpenCode Zen/);
  assert.equal(app.project.shots[0].video_path, '/tmp/projects/sample/renders/existing.mp4');
  assert.equal(app.calls.filter(c => c.method === 'POST').length, 0);
});

test('cross-vendor task choices stay independent and automatic routes track their parent model', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('project-providers');
  select(view, '#active', 'anthropic');
  select(view, '#model', 'claude-opus-5-6');
  assert.equal(view.el('#directorModel').disabled, true);
  assert.match(view.el('#directorModel').textContent, /claude-opus-5-6/);
  select(view, '#director', 'opencode');
  select(view, '#directorModel', 'openai/gpt-6.3-astra');
  select(view, '#images', 'openai');
  select(view, '#voices', 'zen');
  select(view, '#videos', 'zen');
  select(view, '#videosModel', 'seedance-2.5');
  assert.equal(view.el('#image_videoModel').disabled, true);
  assert.match(view.el('#image_videoModel').textContent, /seedance-2.5/);
  select(view, '#image_video', 'gemini');
  assert.equal(view.el('#image_videoModel').value, 'gemini-omni-1.2-flash');
  assert.match(view.el('#keyHint').textContent, /ANTHROPIC_API_KEY/);
  assert.match(view.el('#keyHint').textContent, /OPENAI_API_KEY/);
  view.click('#apply');
  await app.flush();
  assert.equal(app.project.provider.anthropic_model, 'claude-opus-5-6');
  assert.equal(app.project.provider.director_model, 'openai/gpt-6.3-astra');
  assert.equal(app.project.provider.images, 'openai');
  assert.equal(app.project.provider.voices, 'zen');
  assert.equal(app.project.provider.videos, 'zen');
  assert.equal(app.project.provider.image_video, 'gemini');
  assert.match(app.el('#director-default').textContent, /OpenCode CLI/);
  const reopen = await app.open('providers');
  select(reopen, '#director', 'auto');
  select(reopen, '#image_video', 'auto');
  reopen.click('#apply');
  await app.flush();
  for (const key of ['director', 'director_model', 'image_video', 'image_video_model']) assert.equal(app.project.provider[key], '');
  assert.match(app.el('#director-default').textContent, /Anthropic/);
});

test('typed discovery limits media and text menus to their matching models and preserves a custom draft', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('providers');
  const catalog = { id: 'zen', error: '', images: ['seedream-5.5'], videos: ['veo-3.1-fast'],
    voices: ['kokoro-82m'], captions: ['whisper-large-v3'] };
  catalog.models = ['claude-sonnet-5-6', ...catalog.images, ...catalog.videos, ...catalog.voices, ...catalog.captions];
  app.config.models = [catalog, { id: 'gemini', models: ['gemini-4-neon', 'lyria-4'], error: '' }];
  view.click('#refreshModels');
  assert.equal(view.el('#refreshModels').disabled, true);
  await app.flush();
  assert.equal(view.el('#refreshModels').disabled, false);
  view.click('#allZen');
  for (const [id, allowed] of [
    ['#model', 'claude-sonnet-5-6'], ['#directorModel', 'claude-sonnet-5-6'], ['#imagesModel', 'seedream-5.5'],
    ['#videosModel', 'veo-3.1-fast'], ['#image_videoModel', 'veo-3.1-fast'],
    ['#voicesModel', 'kokoro-82m'], ['#captionsModel', 'whisper-large-v3'], ['#musicModel', 'lyria-4'],
  ]) assert.deepEqual(options(view, id).filter(Boolean), [allowed], id);
  select(view, '#directorModel', '');
  view.change('#directorCustom', 'oc_sk_synthetic');
  assert.equal(view.el('#apply').disabled, true);
  view.change('#directorCustom', 'demo-custom-model');
  assert.equal(view.el('#apply').disabled, false);
  app.config.models = [{ id: 'zen', error: 'Access denied', models: [] }];
  view.click('#refreshModels');
  await app.flush();
  assert.match(view.el('#catalogStatus').textContent, /Access denied/);
  assert.equal(view.el('#directorCustom').value, 'demo-custom-model');
  assert.equal(view.el('#videosModel').value, 'veo-3.1-fast');
  view.click('#apply');
  await app.flush();
  assert.equal(app.project.provider.director_model, 'demo-custom-model');
  assert.deepEqual(app.calls.filter(c => c.method === 'POST').map(c => c.url), ['/api/models', '/api/models']);
});

test('recommended kits, local custom kits and deletion survive a Web Studio panel reopen', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('providers');
  for (const [index, model] of ['grok-imagine-video-1.5-lite', 'gemini-omni-1.2-flash', 'seedance-2.5-flash', 'veo-3.1'].entries()) {
    select(view, '#kit', 'kit-' + index);
    assert.equal(view.el('#videosModel').value, model);
    assert.equal(view.el('#apply').disabled, false);
  }
  select(view, '#voicesModel', 'kokoro-82m');
  assert.equal(view.el('#kit').value, '');
  view.click('#saveKit');
  view.change('#kitName', 'Launch');
  view.click('#storeKit');
  assert.equal(view.el('#kit').value, 'saved-0');
  view.click('#apply');
  await app.flush();
  const stored = JSON.parse(app.w.localStorage.getItem('crimson.kits.v1'));
  assert.equal(stored.length, 1);
  assert.deepEqual(Object.keys(stored[0]).sort(), ['name', 'provider']);
  const back = await app.open('providers');
  select(back, '#kit', 'kit-0');
  select(back, '#kit', 'saved-0');
  assert.equal(back.el('#voicesModel').value, 'kokoro-82m');
  back.click('#removeKit');
  back.click('#apply');
  await app.flush();
  assert.deepEqual(JSON.parse(app.w.localStorage.getItem('crimson.kits.v1')), []);
  assert.ok(!app.project.kits);
});

test('Zen export replaces fixed prices with variable charges and invalidates a model change even with the same timestamp', { skip }, async t => {
  const app = await studio(t, p => {
    p.shots[0].kind = 'gemini_veo';
    Object.assign(p.provider, { videos: 'zen', zen_video_model: 'veo-3.1' });
  });
  app.config.estimate.variable = true;
  const view = await app.open('assemble');
  assert.match(view.el('#info').textContent, /charges vary/);
  assert.doesNotMatch(view.el('#info').textContent, /\$/);
  app.project.provider.zen_video_model = 'seedance-2.5';
  view.click('#apply');
  await app.flush();
  assert.equal(app.last('/assemble'), undefined);
  assert.match(app.el('#panel-error').textContent, /Reopen Export/);
});

test('custom text and video model names immediately update both inherited selections', { skip }, async t => {
  const app = await studio(t);
  const view = await app.open('providers');
  select(view, '#active', 'zen');
  select(view, '#model', '');
  view.change('#activeCustom', 'claude-demo');
  assert.equal(view.el('#directorModel').options[0].textContent, 'claude-demo');
  select(view, '#videos', 'zen');
  select(view, '#videosModel', '');
  view.change('#videosCustom', 'veo-demo');
  assert.equal(view.el('#image_videoModel').options[0].textContent, 'veo-demo');
  view.click('#refreshModels');
  await app.flush();
  assert.equal(view.el('#image_videoModel').options[0].textContent, 'veo-demo');
  view.click('#apply');
  await app.flush();
  assert.equal(app.project.provider.zen_model, 'claude-demo');
  assert.equal(app.project.provider.zen_video_model, 'veo-demo');
  assert.equal(app.project.provider.director_model, '');
  assert.equal(app.project.provider.image_video_model, '');
});

test('invalid custom IDs stay out of inherited labels, stored kits and project settings after switching providers', { skip }, async t => {
  const app = await studio(t, p => { p.provider.zen_model = 'gpt-5.4-mini'; });
  const view = await app.open('providers');
  const fake = 'oc_sk_synthetic';
  select(view, '#active', 'zen');
  select(view, '#model', '');
  view.change('#activeCustom', fake);
  assert.equal(view.el('#apply').disabled, true);
  assert.equal(view.el('#saveKit').disabled, true);
  assert.ok(!view.el('#directorModel').textContent.includes(fake));
  select(view, '#active', 'gemini');
  assert.equal(view.el('#apply').disabled, false);
  view.click('#saveKit');
  view.change('#kitName', 'Restored');
  view.click('#storeKit');
  view.click('#apply');
  await app.flush();
  assert.equal(app.project.provider.zen_model, 'gpt-5.4-mini');
  assert.ok(!app.w.localStorage.getItem('crimson.kits.v1').includes(fake));
  assert.ok(!JSON.stringify(app.calls).includes(fake));
});

const board = p => {
  p.creative_direction = 'A storm seen from inside the lighthouse.';
  p.creative_bible = 'Cold light.';
  Object.assign(p.shots[0], { kind: 'gemini_veo', prompt: 'The lamp turns.', direction: 'Stay low.' });
  p.shots.push({ id: 'end', name: 'End', kind: 'baku_3d', template: 'world', duration_ms: 2000, prompt: 'The sea settles.' });
};
const suggested = () => ({
  source: 'model', bible: 'Cold light, one warm lamp.', target: '', log: '', future: { keep: true },
  shots: [
    { id: 'intro', treatment: 'Low, close to the glass.', renderer: 'blender_3d', template: 'directed', world: 'tower',
      reset_world: false, scene: { version: 1, seed: 7 }, bloodshot: null, limitation: 'No rain on the lens.', future: 1 },
    { id: 'end', treatment: 'Pull back.', renderer: '', template: '', world: '', reset_world: false, scene: null, bloodshot: null, limitation: '' },
  ],
  worlds: [{ id: 'tower', renderer: 'blender_3d', scene: { version: 1 }, future: 2 }],
});
const posts = app => app.calls.filter(c => c.method !== 'GET').map(c => c.url.split('/').at(-1));

test('Cinemify Storyboard reviews the whole board and applies only the edited, unskipped shots', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el, change } = app;
  app.config.storyboard = suggested;
  click('#btn-direction');
  await app.flush();
  assert.ok(el('#dlg-direction').open);
  assert.deepEqual(posts(app), [], 'Opening sends nothing');
  assert.match(el('#direction-hint').textContent, /Google Gemini · example · One or more text requests, depending on board length\. Charges may apply\. No media/);
  assert.equal(el('#direction-references').checked, false);
  assert.match(el('#direction-references-label').textContent, /Google Gemini/);
  change('#direction-form [name=creative_direction]', 'Inside the lighthouse, waiting.');
  click('#direction-request');
  click('#direction-request');
  await app.flush();
  const asked = {
    updated_at_ms: 1, creative_direction: 'Inside the lighthouse, waiting.', creative_bible: 'Cold light.', prefer_local_3d: false,
    render_3d: { samples: 0, long_edge: 0, fps: 0, quality: 'auto', review: 0 }, include_references: false, include_frames: false, shot_id: '', instruction: '',
  };
  assert.deepEqual(app.last('/cinemify-storyboard'), asked);
  assert.deepEqual(posts(app), ['cinemify-storyboard']);
  const row = '#review-shots [data-id=intro] ';
  const text = el(row).textContent;
  assert.match(text, /The lamp turns\./);
  assert.match(text, /Your direction takes precedence: Stay low\./);
  assert.match(text, /Limitation: No rain/);
  assert.match(text, /Saved for when Prefer Local 3D is on.*charges may apply/);
  change('#direction-bible', 'One warm lamp.');
  change(row + 'textarea', 'Lower still.');
  change(row + 'details textarea', '[1]');
  click('#direction-apply');
  assert.match(el('#direction-error').textContent, /“Intro” must be a JSON object/);
  assert.deepEqual(posts(app), ['cinemify-storyboard']);
  change(row + 'details textarea', '{"version":1,"seed":9}');
  click('#review-shots [data-id=end] .review-head input');
  // jsdom, like a browser, reports the checkbox change on its own.
  assert.equal(el('#direction-apply').textContent, 'Apply to 1 shot');
  el('#direction-form').requestSubmit();
  assert.deepEqual(posts(app), ['cinemify-storyboard'], 'Enter does not apply a review');
  click('#direction-apply');
  await app.flush();
  const proposal = suggested();
  proposal.bible = 'One warm lamp.';
  Object.assign(proposal.shots[0], { treatment: 'Lower still.', scene: { version: 1, seed: 9 }, manual: true });
  assert.deepEqual(app.last('/direction'), { ...asked, proposal, skip: ['end'] });
  assert.equal(el('#dlg-direction').open, false);
  assert.equal(app.project.shots[0].prompt, 'The lamp turns.');
});

test('direction, local quality and shared worlds save without a provider or a text request', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    p.provider.active = 'openai';
    p.worlds = [{ id: 'tower', renderer: 'blender_3d', scene: { version: 1 } }];
  });
  const { click, el, change } = app;
  click('#btn-direction');
  await app.flush();
  assert.ok(el('#direction-request').disabled && !el('#direction-save').disabled);
  assert.match(el('#direction-hint').textContent, /Connect OpenAI/);
  assert.ok(el('#direction-custom').hidden);
  click('#direction-form [name=prefer_local_3d]');
  assert.match(el('#direction-local-help').textContent, /Shots without a local setup pause/);
  change('#direction-form [name="render_3d.quality"]', 'custom');
  change('#direction-form [name="render_3d.review"]', '2');
  const samples = '#direction-form [name="render_3d.samples"]', edge = '#direction-form [name="render_3d.long_edge"]';
  for (const [field, bad] of [[samples, '1025'], [samples, '1.5'], [edge, '63']]) {
    change(field, bad);
    el('#direction-form').requestSubmit();
    assert.equal(el(field).getAttribute('aria-invalid'), 'true', bad);
    assert.ok(el('#direction-quality').open);
    change(field, '');
  }
  change(samples, '256');
  change('#world-list textarea', '{');
  click('#direction-save');
  assert.match(el('#direction-error').textContent, /World “tower” is not valid JSON/);
  assert.deepEqual(posts(app), []);
  change('#world-list textarea', '{"version":1,"seed":4}');
  click('#direction-save');
  await app.flush();
  assert.deepEqual(posts(app), ['direction']);
  const sent = app.last('/direction');
  assert.deepEqual(sent.render_3d, { samples: 256, long_edge: 0, fps: 0, quality: 'custom', review: 2 });
  assert.equal(sent.prefer_local_3d, true);
  assert.ok(!('proposal' in sent) && !('skip' in sent));
  assert.deepEqual(app.project.worlds, [{ id: 'tower', renderer: 'blender_3d', scene: { version: 1, seed: 4 } }]);
  assert.equal(app.project.render_3d.samples, 256, 'The world save keeps the new settings');
  assert.equal(el('#dlg-direction').open, false);
});

test('a changed board or provider stops the paid storyboard request and keeps the edited vision', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el, change } = app;
  app.config.storyboard = suggested;
  click('#btn-direction');
  await app.flush();
  change('#direction-form [name=creative_direction]', 'My edit');
  Object.assign(app.project, { creative_bible: 'From the Mac app', updated_at_ms: 9 });
  click('#direction-request');
  await app.flush();
  assert.match(el('#direction-error').textContent, /changed in another window/);
  assert.equal(el('#direction-form [name=creative_direction]').value, 'My edit');
  assert.equal(el('#direction-form [name=creative_bible]').value, 'From the Mac app');
  app.project.provider.gemini_text_model = 'pricier';
  click('#direction-request');
  await app.flush();
  assert.match(el('#direction-hint').textContent, /pricier/);
  assert.deepEqual(posts(app), []);
  click('#direction-request');
  await app.flush();
  assert.equal(app.last('/cinemify-storyboard').updated_at_ms, 9);

  // A stale review must stay pinned to its own version, even on a second try.
  app.project.updated_at_ms = 12;
  for (let i = 0; i < 2; i++) {
    click('#direction-apply');
    await app.flush();
    assert.equal(app.last('/direction').updated_at_ms, 9);
    assert.match(el('#direction-error').textContent, /changed since this review/);
    assert.ok(!el('#direction-review').hidden);
  }
  click('#direction-discard');
  assert.ok(el('#direction-review').hidden && !el('#direction-request').disabled);
  assert.equal(el('#direction-form [name=creative_direction]').value, 'My edit');
  click('#direction-save');
  await app.flush();
  assert.equal(app.last('/direction').updated_at_ms, 12);
  assert.equal(app.project.creative_direction, 'My edit');
});

test('stopping, late replies, provider errors and closing never change the board', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el, change } = app;
  let late;
  app.config.storyboard = () => new Promise(resolve => { late = resolve; });
  click('#btn-direction');
  await app.flush();
  click('#direction-request');
  await app.flush();
  assert.ok(el('#direction-setup').disabled && el('#direction-save').disabled && !el('#direction-stop').hidden);
  assert.match(el('#direction-hint').textContent, /Charges may still apply/);
  click('#direction-stop');
  late(suggested());
  await app.flush();
  assert.ok(el('#direction-review').hidden && !el('#direction-setup').disabled);
  app.config.storyboard = () => { throw Error('Quota reached'); };
  click('#direction-request');
  await app.flush();
  assert.equal(el('#direction-error').textContent, 'Quota reached');
  app.config.storyboard = () => ({ bible: 'Only this' });
  click('#direction-request');
  await app.flush();
  assert.match(el('#direction-error').textContent, /no storyboard to review/);
  app.config.storyboard = suggested;
  click('#direction-request');
  await app.flush();
  const answers = [false, true];
  app.w.confirm = () => answers.shift();
  const escape = () => el('#dlg-direction').dispatchEvent(new app.w.Event('cancel', { cancelable: true }));
  escape();
  assert.ok(el('#dlg-direction').open && !el('#direction-review').hidden);
  escape();
  assert.equal(el('#dlg-direction').open, false);
  assert.deepEqual(answers, []);
  assert.ok(!posts(app).includes('direction'));
  click('#btn-direction');
  await app.flush();
  assert.ok(el('#direction-review').hidden);
  change('#direction-form [name=creative_direction]', ' ');
  assert.ok(el('#direction-request').disabled);
});

test('one shot can be changed by request without touching the shared look', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el, change } = app;
  app.config.storyboard = () => {
    const reply = suggested();
    return { ...reply, bible: 'Cold light.', target: 'intro', shots: [reply.shots[0]] };
  };
  click('#btn-shot-direction');
  await app.flush();
  assert.ok(el('#direction-board').hidden && el('#direction-save').hidden && el('#direction-request').disabled);
  el('#direction-form').requestSubmit();
  change('#direction-instruction', 'Let the fog clear first');
  click('#direction-references');
  click('#direction-request');
  await app.flush();
  const { shot_id, instruction, include_references, creative_direction } = app.last('/cinemify-storyboard');
  assert.deepEqual([shot_id, instruction, include_references], ['intro', 'Let the fog clear first', true]);
  assert.equal(creative_direction, app.project.creative_direction);
  assert.ok(el('#review-look').hidden);
  const renderer = '#review-shots [data-id=intro] select';
  change(renderer, 'bloodshot_3d', 'change');
  assert.match(el('#review-shots [data-id=intro]').textContent, /made for Saved 3D scene and will not be used/);
  const apply = '#review-shots [data-id=intro] .review-head input';
  click(apply);
  assert.ok(el('#direction-apply').disabled, 'Nothing is left to apply');
  click(apply);
  click('#direction-apply');
  await app.flush();
  const sent = app.last('/direction');
  assert.equal(sent.shot_id, 'intro');
  const { renderer: engine, template, scene, bloodshot, world } = sent.proposal.shots[0];
  assert.deepEqual([engine, template, scene, bloodshot, world], ['bloodshot_3d', 'product_turntable', null, { shape: 'monolith', orbit: 54, light: 100, roughness: 22, samples: 8 }, '']);
  assert.deepEqual(posts(app), ['cinemify-storyboard', 'direction']);
});

test('shot direction, scene JSON and Bloodshot designs save by hand, and a broken scene stays a draft', { skip }, async t => {
  const app = await studio(t, p => {
    p.prefer_local_3d = true;
    Object.assign(p.shots[0], { kind: 'gemini_veo', independent: true, reset_world: false, scene: { version: 1 }, local_issue: 'Needs a character rig.',
      bloodshot: { orbit: 10, design: { parts: [1] } } });
  });
  const { click, el, change, w } = app;
  const field = name => '#shot-form [name="' + name + '"]';
  assert.ok(el(field('independent')).checked && !el(field('reset_world')).checked);
  assert.deepEqual(JSON.parse(el(field('scene')).value), { version: 1 });
  assert.match(el('#shot-local-issue').textContent, /character rig/);
  assert.match(el('#shot-local-issue').textContent, /needs a local setup/);
  assert.match(el('#shot-method').textContent, /Local 3D/);
  assert.match(el('#btn-shot-direction').textContent, /Build scene/);
  assert.ok(el('#btn-render-shot').hidden);
  assert.ok(el('#convert-methods [data-to="video"]'));
  assert.equal(el('#shot-local-issue').closest('details'), null, 'The reason stays visible');
  assert.ok(el('#shot-provider').hidden, 'No charge applies while the shot waits for local 3D');
  change(field('render_override'), 'keep');
  assert.match(el('#shot-local-note').textContent, /charges may apply even with Prefer Local 3D on/);
  assert.ok(!el('#shot-provider').hidden);
  change(field('direction'), 'Hold the lamp.');
  click(field('reset_world'));
  change(field('scene'), '{"version":');
  assert.match(el('#scene-error').textContent, /not valid JSON/);
  w.dispatchEvent(new w.KeyboardEvent('keydown', { key: 's', metaKey: true, cancelable: true }));
  await app.flush();
  assert.deepEqual(posts(app), []);
  assert.match(el('#status-text').textContent, /Scene JSON for “Intro” is not valid JSON/);
  assert.equal(el(field('scene')).value, '{"version":');
  assert.equal(el(field('direction')).value, 'Hold the lamp.');
  change(field('scene'), '');
  click(field('reset_world'));
  el('#shot-form').requestSubmit();
  await app.flush();
  const shot = app.last('/shots/intro');
  assert.deepEqual([shot.scene, shot.independent, shot.reset_world, shot.render_override, shot.direction], [null, true, false, 'keep', 'Hold the lamp.'], 'Studio products cannot replay shared worlds');
  assert.equal(shot.kind, 'gemini_veo');
  assert.ok(el('#studio-method').hidden);
});

test('editing Bloodshot optics preserves an existing design and Baku still offers directed scenes', { skip }, async t => {
  const shotApp = await studio(t, p => Object.assign(p.shots[0], {
    kind: 'bloodshot_3d', template: 'product_turntable', bloodshot: { orbit: 10, design: { parts: [1] } },
  }));
  assert.equal(shotApp.el('#btn-optics').hidden, false);
  shotApp.click('#btn-optics');
  await shotApp.flush();
  const camera = shotApp.el('#optics-form');
  assert.equal(shotApp.el('#optics-focus-label').textContent, 'Focus offset (cm)');
  assert.equal(camera.elements.focus.min, '-15');
  assert.equal(camera.elements.lens.max, '180');
  assert.equal(camera.elements.exposure.min, '-4');
  shotApp.change('#optics-form [name=focus]', '-2.5');
  shotApp.click('#optics-apply');
  await shotApp.flush();
  assert.equal(shotApp.last('/optics').focus, '-2.5');
  shotApp.change('#shot-form [name="bloodshot.orbit"]', '40');
  shotApp.el('#shot-form').requestSubmit();
  await shotApp.flush();
  const shot = shotApp.last('/shots/intro');
  assert.deepEqual([shot.bloodshot.orbit, shot.bloodshot.design], [40, { parts: [1] }]);
  const { el } = await studio(t, p => Object.assign(p.shots[0], { kind: 'baku_3d', template: 'world' }));
  const field = name => '#shot-form [name="' + name + '"]';
  assert.ok([...el(field('template')).options].some(o => o.value === 'directed'));
});

test('a Bloodshot review edits its own settings, and follows the scene to another renderer only when rewritten', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el, change } = app;
  app.config.storyboard = () => ({ bible: '', worlds: [], shots: [{ id: 'intro', treatment: 'Metal', renderer: 'bloodshot_3d',
    template: 'product_turntable', world: '', reset_world: false, scene: null, bloodshot: { orbit: 20, design: { a: 1 } }, limitation: '' }] });
  const review = async () => {
    click('#btn-direction');
    await app.flush();
    click('#direction-request');
    await app.flush();
    assert.deepEqual(JSON.parse(el('#review-shots fieldset details textarea').value), { orbit: 20, design: { a: 1 } });
  };
  const apply = async () => {
    click('#direction-apply');
    await app.flush();
    const { renderer, template, scene, bloodshot } = app.last('/direction').proposal.shots[0];
    return { renderer, template, scene, bloodshot };
  };
  await review();
  change('#review-shots fieldset details textarea', '{"orbit":30}');
  assert.deepEqual(await apply(), { renderer: 'bloodshot_3d', template: 'product_turntable', scene: null, bloodshot: { orbit: 30 } });
  await review();
  change('#review-shots select', 'baku_3d', 'change');
  change('#review-shots fieldset details textarea', '{"version":1}');
  assert.deepEqual(await apply(), { renderer: 'baku_3d', template: 'directed', scene: { version: 1 }, bloodshot: null });
});

test('AI Plan sends an edited creative direction with the plan', { skip }, async t => {
  const app = await studio(t, p => { p.brief = 'A film'; p.creative_direction = 'Quiet.'; });
  app.click('#btn-plan');
  assert.equal(app.el('#plan-form [name=creative_direction]').value, 'Quiet.');
  app.change('#plan-form [name=creative_direction]', 'Quiet, then loud.');
  app.click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/plan').creative_direction, 'Quiet, then loud.');
});

test('visual review is one-shot consent and never added to board requests or media generation', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    p.shots[0].video_path = '/project/renders/lamp.mp4';
  });
  const { click, el } = app;
  app.config.storyboard = () => {
    const reply = suggested();
    return { ...reply, target: 'intro', shots: [reply.shots[0]] };
  };
  click('#btn-shot-direction');
  await app.flush();
  assert.ok(!el('#direction-take').hidden && !el('#direction-frames').checked);
  click('#direction-frames');
  assert.equal(el('#direction-request').textContent, 'Review this take');
  click('#direction-request');
  await app.flush();
  const body = app.last('/cinemify-storyboard');
  assert.equal(body.shot_id, 'intro');
  assert.equal(body.include_frames, true);
  assert.equal(body.include_references, false);
  assert.ok(!el('#direction-frames').checked);
  assert.equal(JSON.stringify(body).includes('/project/renders'), false);
});

test('a shot waiting for a local setup can request it without having to retype its brief', { skip }, async t => {
  const app = await studio(t, p => { board(p); p.prefer_local_3d = true; });
  app.click('#btn-shot-direction');
  await app.flush();
  assert.ok(app.el('#direction-take').hidden);
  assert.equal(app.el('#direction-request').textContent, 'Suggest local setup');
  assert.ok(!app.el('#direction-request').disabled);
});

test('a GLB with embedded surfaces opens Materials even without a scene palette', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    p.props = [{ id: 'rail' }];
    Object.assign(p.shots[0], { kind: 'baku_3d', template: 'directed', scene: { version: 1, camera: {},
      objects: [{ type: 'model', id: 'rail', asset: 'rail' }] } });
  });
  const { click, el, change } = app;
  assert.ok(!el('#btn-materials').hidden);
  click('#btn-materials');
  await app.flush();
  assert.equal(el('#materials-form [name=surface]').selectedOptions[0].textContent, 'Ash · rail · slot 0');
  assert.match(el('#material-hint').textContent, /replaces this finish/);
  change('#materials-form [name=texture]', 'scan:jute', 'change');
  click('#materials-apply');
  await app.flush();
  const patch = app.last('/materials').entries[0];
  assert.equal(patch.texture, 'scan:jute');
  assert.equal(patch.slot, 0);
  assert.equal(patch.model, 'rail');
});

test('local materials keep edits across selections and protect the next angle without a writing call', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    for (const shot of p.shots) Object.assign(shot, { kind: 'baku_3d', template: 'directed', world: 'hall' });
    p.surfaces = [{ id: 'wool', color: 'mapped.jpg' }, { id: 'ridge', normal: 'detail.png' }];
  });
  const { click, el, change } = app;
  assert.ok(!el('#btn-materials').hidden);
  click('#btn-materials');
  await app.flush();
  assert.ok(el('#dlg-materials').open);
  assert.ok(el('#material-map').hidden);
  assert.deepEqual(Array.from(el('#materials-form [name=surface]').options, o => o.textContent),
    ['wall · hall, stairwell', 'flat paint']);
  const rock = '#material-samples button[value=dark_rock]';
  assert.equal(el(rock + ' img').getAttribute('src'), '/surfaces/dark_rock.png');
  click(rock);
  assert.equal(el(rock).getAttribute('aria-pressed'), 'true');
  assert.equal(el('#materials-form [name=texture]').value, 'dark_rock');
  assert.ok(!el('#material-tint-match').hidden && el('#materials-form [name=match_color]').checked);
  change('#materials-form [name=texture]', 'wool', 'change');
  assert.equal(el(rock).getAttribute('aria-pressed'), 'false');
  assert.ok(el('#material-tint-match').hidden && !el('#materials-form [name=match_color]').checked);
  assert.ok(!el('#material-map').hidden);
  change('#materials-form [name=scale]', '1.75');
  change('#materials-form [name=roughness]', '0.27');
  change('#materials-form [name=surface]', '1', 'change');
  assert.ok(el('#material-roughness').hidden);
  assert.ok(!el('#materials-form [name=texture]').querySelector('[value=ridge]'));
  assert.equal(el('#materials-form [name=texture]').value, 'scan:jute');
  assert.equal(el('#material-samples [aria-pressed=true]').title, 'Woven jute');
  assert.equal(el('#material-samples [aria-pressed=true] img').getAttribute('src'), '/surfaces/scan-jute.png');
  assert.equal(el('#materials-form [name=texture]').selectedOptions[0].textContent, 'Woven jute');
  assert.equal(el('#map-scale-unit').textContent, 'Tile width (m)');
  click('#materials-form [name=match_color]');
  change('#materials-form [name=scale]', '0.42');
  change('#materials-form [name=color]', '#224466');
  change('#materials-form [name=surface]', '0', 'change');
  assert.equal(el('#materials-form [name=scale]').value, '1.75');
  click('#materials-form [name=only_here]');
  click('#materials-apply');
  await app.flush();
  const body = app.last('/materials');
  assert.equal(body.only_here, true);
  assert.equal(body.entries[0].texture, 'wool');
  assert.equal(body.entries[0].roughness, '0.27');
  assert.equal(body.entries[1].color, '#224466');
  assert.equal(body.entries[0].match_color, false);
  assert.equal(body.entries[1].match_color, true);
  assert.equal(body.entries[1].scale, '0.42');
  assert.equal(el('#map-scale-unit').textContent, 'Repeats');
  assert.ok(!el('#dlg-materials').open);
});

test('the lens panel reads the inherited camera and preserves fractional f-stops without a planner call', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    Object.assign(p.shots[0], { kind: 'blender_3d', template: 'directed', world: 'hall', scene: { camera: { roll: 0.25 } } });
    Object.assign(p.shots[1], { kind: 'blender_3d', template: 'directed', world: 'hall' });
  });
  const { click, el, change } = app;
  assert.ok(!el('#btn-optics').hidden);
  click('#btn-optics');
  await app.flush();
  const form = el('#optics-form');
  assert.ok(el('#dlg-optics').open);
  assert.equal(form.elements.lens.value, '48');
  assert.match(el('#optics-context').textContent, /Later keyframes/);
  assert.equal(el('#optics-scope').hidden, false);
  assert.equal(form.elements.only_here.checked, false);
  click('#optics-form [name=only_here]');
  change('#optics-form [name=aperture]', '1.8');
  change('#optics-form [name=exposure]', '-0.33');
  click('#optics-apply');
  await app.flush();
  const changeSet = app.last('/optics');
  assert.equal(changeSet.only_here, true);
  assert.deepEqual([changeSet.source, changeSet.lens, changeSet.aperture, changeSet.focus, changeSet.exposure],
    ['camera-from-hall', '48', '1.8', '2.85', '-0.33']);
  assert.ok(!el('#dlg-optics').open);
});

test('a fitted model keeps automatic framing until a focal length is entered', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    Object.assign(p.shots[0], { kind: 'baku_3d', template: 'directed', scene: { camera: { subject: 'vase', fit: .7 } } });
  });
  const { click, el, change } = app;
  click('#btn-optics');
  await app.flush();
  const lens = el('#optics-form [name=lens]');
  assert.equal(lens.placeholder, 'Fit subject');
  assert.equal(lens.required, false);
  assert.equal(lens.value, '');
  change('#optics-form [name=aperture]', '4');
  click('#optics-apply');
  await app.flush();
  assert.equal(app.last('/optics').lens, '');
  click('#btn-optics');
  await app.flush();
  change('#optics-form [name=lens]', '82.5');
  click('#optics-apply');
  await app.flush();
  assert.equal(app.last('/optics').lens, '82.5');
});

test('a stale shot form cannot replace an applied local setup with its old paid method', { skip }, async t => {
  const app = await studio(t, p => { p.shots[0].kind = 'gemini_veo'; });
  app.config.enforceVersions = true;
  const field = '#shot-form [name=name]';
  app.change(field, 'The moth');
  Object.assign(app.project.shots[0], { kind: 'blender_3d', template: 'directed', world: 'garden', scene: { camera: { lens: 50 } } });
  app.project.updated_at_ms++;
  app.click('#shot-form [type=submit]');
  await app.flush();
  assert.match(app.el('#status-text').textContent, /another window/);
  assert.equal(app.el(field).value, 'The moth');
  assert.equal(app.el('#shot-form [name=kind]').value, 'blender_3d');
  app.click('#shot-form [type=submit]');
  await app.flush();
  assert.equal(app.project.shots[0].kind, 'blender_3d');
  assert.equal(app.project.shots[0].name, 'The moth');
  assert.equal(app.project.shots[0].scene.camera.lens, 50);
  assert.equal(app.project.shots[0].world, 'garden');
});

test('a single-shot review can preserve the next visit and never leaks that choice into a new review', { skip }, async t => {
  const app = await studio(t, p => {
    board(p);
    for (const shot of p.shots) Object.assign(shot, { kind: 'blender_3d', template: 'directed', world: 'tower' });
  });
  app.config.storyboard = () => {
    const result = suggested();
    return { ...result, bible: 'Cold light.', target: 'intro', shots: [result.shots[0]], worlds: [] };
  };
  const { click, change, el } = app;
  click('#btn-shot-direction');
  await app.flush();
  change('#direction-instruction', 'Frame the windows tighter.');
  click('#direction-request');
  await app.flush();
  assert.ok(!el('#review-scope').hidden);
  click('#review-only-here');
  click('#direction-apply');
  await app.flush();
  assert.equal(app.last('/direction').proposal.only_here, true);
  app.config.storyboard = suggested;
  click('#btn-direction');
  await app.flush();
  click('#direction-request');
  await app.flush();
  assert.ok(el('#review-scope').hidden);
  assert.equal(el('#review-only-here').checked, false);
});

test('Cinemify shows the billed pass count and includes hand edits only for one review', { skip }, async t => {
  const app = await studio(t, board);
  const { click, el } = app;
  app.config.scope = { automatic: 0, manual: 2, requests: 1, with_manual: 1 };
  app.config.storyboard = body => ({ ...suggested(), include_manual: body.include_manual });
  click('#btn-direction');
  await app.flush();
  assert.match(el('#direction-hint').textContent, /Bible only · 1 writing request/);
  assert.equal(el('#direction-manual').checked, false);
  assert.equal(el('#direction-manual-row').hidden, false);
  click('#direction-manual');
  assert.match(el('#direction-hint').textContent, /2 shots · 1 writing request/);
  click('#direction-request');
  await app.flush();
  assert.equal(app.last('/cinemify-storyboard').include_manual, true);
  assert.equal(el('#direction-review').hidden, false);
  click('#direction-discard');
  assert.equal(el('#direction-manual').checked, false);
  assert.match(el('#direction-hint').textContent, /Bible only/);
  click('#direction-save');
  await app.flush();
  assert.equal(app.last('/direction').include_manual, undefined);
});

test('Convert shot saves edits first, restores the choice of website and offers a local build without a media call', { skip }, async t => {
  const app = await studio(t, p => Object.assign(p.shots[0], { kind: 'website', prompt: 'https://work.example', video_path: 'renders/site.mp4' }));
  const { el, change, click } = app;
  assert.ok(el('#studio-method').hidden);
  change('#shot-form [name=headline]', 'The foundry at dawn');
  click('#btn-convert');
  assert.equal(el('#btn-convert').getAttribute('aria-expanded'), 'true');
  assert.equal(el('#convert-methods').querySelector('[data-to=website], [data-to=media]'), null);
  click('#convert-methods [data-to=local]');
  await app.flush();
  assert.equal(app.last('/convert').to, 'local');
  assert.equal(el('#btn-convert').getAttribute('aria-expanded'), 'false');
  assert.ok(el('#convert-methods [data-to=website]'));
  assert.equal(el('#shot-form [name=prompt]').value, 'The foundry at dawn');
  assert.match(el('#btn-shot-direction').textContent, /Build scene/);
  assert.ok(el('#btn-render-shot').hidden);
  assert.equal(app.last('/cinemify-storyboard'), undefined);
  assert.equal(app.last('/render'), undefined);
});

test('link usage is an optional choice and resets for a different website', { skip }, async t => {
  const app = await studio(t);
  const { el, change, click } = app;
  click('#btn-plan');
  assert.ok(el('#site-mode').hidden);
  change('#plan-form [name=brief]', 'An ad for a.example');
  assert.ok(!el('#site-mode').hidden);
  assert.equal(el('#plan-form [name=site_use]').value, '');
  change('#plan-form [name=site_use]', 'show');
  change('#plan-form [name=brief]', 'An ad for a.example at noon');
  assert.equal(el('#plan-form [name=site_use]').value, 'show');
  change('#plan-form [name=brief]', 'An ad for b.example');
  assert.equal(el('#plan-form [name=site_use]').value, '');
  change('#plan-form [name=site_use]', 'story');
  change('#plan-form [name=via]', 'template');
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.equal(app.last('/plan').site_use, 'story');
});

test('Local 3D defaults to a whole-film preview endpoint that cannot use provider jobs', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; });
  assert.ok(app.el('#preview-quality').checked);
  assert.equal(app.el('#btn-render-all').textContent, 'Preview film');
  app.click('#btn-render-all');
  await app.flush();
  assert.deepEqual(app.last('/preview-film'), {});
  assert.equal(app.last('/render-all'), undefined);
  assert.equal(app.last('/estimate'), undefined);
  assert.match(app.el('#viewer-caption').textContent, /local-preview.mp4/);
  app.click('#preview-quality');
  assert.equal(app.el('#btn-render-all').textContent, 'Render All');
});

test('planning a two-minute local scene list quotes four provider requests and counts extra shots', { skip }, async t => {
  const app = await studio(t, p => { p.brief = 'The watchmaker'; });
  const { click, el, change } = app;
  click('#btn-plan');
  click('[name=prefer_local_3d]');
  assert.equal(el('#plan-form').querySelector('[value=device]'), null);
  assert.equal(el('#plan-shots').textContent, 'Board only');
  assert.ok(!el('#plan-preview').hidden);
  click('[data-ms="120000"]');
  assert.match(el('#plan-hint').textContent, /4 text requests. Writing may cost money/);
  change('[name=shot_count]', '33');
  assert.match(el('#plan-hint').textContent, /5 text requests/);
  change('#plan-form [name=via]', 'template');
  assert.doesNotMatch(el('#plan-hint').textContent, /charges/);
  assert.ok(el('#plan-preview').hidden);
  change('#plan-form [name=via]', 'provider');
  el('#plan-form').requestSubmit();
  await app.flush();
  assert.ok(el('#dlg-plan').open);
  assert.ok(app.calls.every(c => c.method === 'GET'));
  click('#plan-shots');
  await app.flush();
  assert.equal(app.config.writingRequests, '5');
  assert.equal(app.last('/plan').shot_count, 33);
  assert.equal(app.last('/make-local-preview'), undefined);
  assert.equal(app.last('/provider-preview'), undefined);
});

async function enableDeviceWriter(app) {
  app.config.deviceWriter = true;
  app.click('#btn-doctor');
  await app.flush();
}

test('a spoken brief turns into a local preview with no requests to a paid planner', { skip }, async t => {
  const app = await studio(t);
  await enableDeviceWriter(app);
  const { click, el, change } = app;
  click('#btn-plan');
  assert.equal(el('#plan-form').querySelector('[value=device]'), null);
  click('[name=prefer_local_3d]');
  assert.equal(el('#plan-form [name=via]').value, 'provider');
  assert.match(el('#local-3d-help').textContent, /On this Mac/);
  change('#plan-form [name=via]', 'device');
  assert.ok(el('#cinemify').hidden && el('#cinemify-request').disabled);
  assert.ok(el('#plan-preview').hidden && el('#plan-preview').disabled);
  assert.ok(!el('#plan-score').hidden && el('#plan-score-input').checked);
  assert.equal(el('#plan-shots').textContent, 'Make local preview');
  assert.ok(el('#plan-shots').disabled);
  const brief = 'Make a two minute brand film for watches.example';
  let noticed;
  const parsed = new Promise(resolve => { noticed = resolve; });
  app.config.planInfo = data => {
    noticed(data);
    return { story_length: { target_ms: 120000 } };
  };
  change('#plan-form [name=brief]', brief);
  assert.ok(el('#plan-shots').disabled);
  assert.deepEqual(await parsed, { brief });
  await app.flush();
  assert.equal(el('#story-target').value, '2:00');
  assert.equal(el('#duration-presets [aria-pressed=true]').textContent, '2:00');
  assert.equal(app.project.story_length, undefined);
  change('#plan-form [name=site_use]', 'show');
  assert.ok(el('#plan-shots').disabled);
  assert.match(el('#plan-hint').textContent, /Tell the story/);
  el('#plan-form').requestSubmit();
  assert.ok(el('#dlg-plan').open);
  change('#plan-form [name=site_use]', 'story');
  click('#plan-score-input');
  click('#cinemify-request');
  click('#plan-shots');
  await app.flush();
  assert.deepEqual(app.calls.filter(c => c.method !== 'GET').map(c => c.url),
    ['/api/plan-info', '/api/projects/sample/make-local-preview']);
  const body = app.last('/make-local-preview');
  assert.equal(body.via, 'device');
  assert.equal(body.prefer_local_3d, true);
  assert.equal(body.brief, brief);
  assert.equal(body.site_use, 'story');
  assert.ok(body.silent);
  assert.equal(body.story_length.target_ms, 120000);
  assert.equal(app.config.previewRevision, '1');
  assert.match(el('#viewer-caption').textContent, /local-story.mp4/);
  assert.equal(el('#btn-render-all').textContent, 'Preview film');
});

test('manual duration wins even if a spoken duration arrives later', { skip }, async t => {
  const app = await studio(t);
  const { click, el, change } = app;
  let begin, complete;
  const called = new Promise(resolve => { begin = resolve; });
  app.config.planInfo = () => new Promise(resolve => { complete = resolve; begin(); });
  click('#btn-plan');
  change('#plan-form [name=brief]', 'A two minute video');
  await called;
  click('[data-ms="90000"]');
  assert.ok(!el('#plan-shots').disabled);
  complete({ story_length: { target_ms: 120000 } });
  await app.flush();
  assert.equal(el('#story-target').value, '1:30');
  change('#plan-form [name=brief]', 'A three minute video');
  assert.ok(!el('#plan-shots').disabled);
  change('#plan-form [name=via]', 'template');
  click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/plan').story_length.target_ms, 90000);
  assert.equal(app.calls.filter(c => c.url === '/api/plan-info').length, 1);
});

test('device writer errors preserve the draft and local route, with imported audio left alone', { skip }, async t => {
  const app = await studio(t, p => {
    p.prefer_local_3d = true;
    p.audio_clips = [{ path: 'assets/voice.wav', track: 'voice', duration_ms: 5000 }];
  });
  await enableDeviceWriter(app);
  const { click, el, change } = app;
  click('#btn-plan');
  change('#plan-form [name=brief]', 'A gull takes off');
  change('#plan-form [name=via]', 'device');
  assert.ok(el('#plan-score').hidden);
  app.config.writerError = 'Apple Intelligence is unavailable on this Mac.';
  click('#plan-shots');
  await app.flush();
  assert.ok(el('#dlg-plan').open);
  assert.equal(el('#plan-error').textContent, app.config.writerError);
  assert.equal(el('#plan-form [name=brief]').value, 'A gull takes off');
  assert.equal(el('#plan-form [name=via]').value, 'device');
  assert.equal(app.last('/plan'), undefined);
  assert.equal(app.last('/cinemify'), undefined);
  change('#plan-form [name=via]', 'provider');
  assert.ok(!el('#cinemify').hidden && !el('[name=prefer_local_3d]').disabled);
  assert.equal(el('#plan-shots').textContent, 'Board only');
});

test('device limits are visible before writing, a missing optional score leaves a playable preview', { skip }, async t => {
  const app = await studio(t, p => {
    p.prefer_local_3d = true;
    p.brief = 'Fold a paper swan';
    p.audio_clips = [{ path: 'assets/draft.wav', track: 'music', duration_ms: 5000, local_draft: 'v1' }];
  });
  await enableDeviceWriter(app);
  const { click, el, change } = app;
  click('#btn-plan');
  change('#plan-form [name=via]', 'device');
  assert.ok(!el('#plan-score').hidden);
  assert.ok(el('[data-ms="180000"]').disabled);
  change('#story-target', '2:01');
  assert.ok(el('#plan-shots').disabled);
  assert.match(el('#plan-hint').textContent, /2:00 and 24 shots/);
  click('[data-ms="120000"]');
  change('[name=shot_count]', '12');
  assert.ok(el('#plan-shots').disabled);
  assert.match(el('#plan-hint').textContent, /2 to 8 seconds/);
  change('[name=shot_count]', '24');
  assert.ok(!el('#plan-shots').disabled);
  app.config.previewNote = 'No draft sound. Sound engine missing.';
  click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/make-local-preview').silent, false);
  assert.match(el('#status-text').textContent, /No draft sound/);
  assert.match(el('#viewer-caption').textContent, /local-story.mp4/);
});

test('a pending inspector edit cannot silently replace a newer film with a local plan', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; p.brief = 'Make a film about rain'; });
  await enableDeviceWriter(app);
  const { click, el, change } = app;
  change('[name="format.aspect"]', '9:16');
  click('#btn-plan');
  change('#plan-form [name=via]', 'device');
  app.project.updated_at_ms += 1;
  click('#plan-shots');
  await app.flush();
  assert.equal(app.last('/make-local-preview'), undefined);
  assert.ok(app.calls.every(c => c.method === 'GET'));
  assert.match(el('#status-text').textContent, /changed in another window/);
  assert.equal(el('[name="format.aspect"]').value, '9:16');
});

test('local 3D preview confirms the exact text writer and count, with no paid media actions', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; p.brief = 'A letter from a.example'; });
  const { click, el, change, w } = app;
  const decisions = [];
  w.confirm = message => { decisions.push(message); return decisions.length > 1; };
  app.config.quote = { requests: 4 };
  click('#btn-plan');
  click('[data-ms="120000"]');
  change('#plan-form [name=site_use]', 'story');
  change('#plan-form [name=creative_direction]', 'Warm paper and black ink');
  assert.equal(el('#plan-preview').textContent, 'Preview in local 3D');
  click('#plan-preview');
  await app.flush();
  assert.equal(decisions.length, 1);
  assert.match(decisions[0], /Google Gemini · example/);
  assert.match(decisions[0], /Up to 4 text requests/);
  assert.match(decisions[0], /No paid video, images or audio/);
  assert.ok(el('#dlg-plan').open);
  assert.equal(app.last('/provider-preview').approval, undefined);
  assert.equal(app.project.updated_at_ms, 1);
  assert.equal(el('#plan-form [name=brief]').value, 'A letter from a.example');
  click('#plan-score-input');
  click('#plan-preview');
  await app.flush();
  const posts = app.calls.filter(c => c.method === 'POST');
  assert.equal(posts.length, 3);
  assert.ok(posts.every(c => c.url.endsWith('/provider-preview')));
  const { approval, ...approved } = posts[2].data;
  assert.deepEqual(approved, posts[1].data);
  assert.deepEqual(approval, { provider: 'gemini', model: 'example', requests: 4, updated_at_ms: 1, source: 'quote-source' });
  assert.ok(approved.prefer_local_3d && approved.silent);
  assert.equal(approved.site_use, 'story');
  assert.equal(approved.creative_direction, 'Warm paper and black ink');
  assert.equal(approved.story_length.target_ms, 120000);
  assert.equal(app.config.previewRevision, '1');
  assert.match(el('#viewer-caption').textContent, /local-story.mp4/);
});

test('a changed model route or request count cannot silently authorize a local preview', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; p.brief = 'A moonrise'; });
  let approvals = 0;
  app.w.confirm = () => { approvals += 1; return true; };
  app.click('#btn-plan');
  for (const quote of [{ provider: 'openai' }, { requests: 2 }, { updated_at_ms: 2 }, { source: '' }]) {
    app.config.quote = quote;
    app.click('#plan-preview');
    await app.flush();
    assert.equal(approvals, 0);
    assert.ok(app.el('#dlg-plan').open);
    assert.match(app.el('#plan-error').textContent, /estimate changed/);
  }
  assert.ok(app.calls.filter(c => c.method === 'POST').every(c => c.url.endsWith('/provider-preview') && !c.data.approval));
});

test('missing text provider and failed local setup never fall back to a different route', { skip }, async t => {
  const app = await studio(t, p => { p.prefer_local_3d = true; p.brief = 'A scroll'; p.provider.active = 'openai'; });
  const { click, el, change, w } = app;
  app.config.tools.opencode = { available: true };
  click('#btn-doctor');
  await app.flush();
  click('#btn-plan');
  assert.ok(el('#plan-preview').disabled);
  assert.match(el('#plan-hint').textContent, /Connect OpenAI/);
  click('#plan-preview');
  assert.ok(app.calls.every(c => c.method === 'GET'));
  change('#plan-form [name=via]', 'opencode');
  assert.ok(!el('#plan-preview').disabled);
  let approval;
  w.confirm = message => { approval = message; return true; };
  app.config.writerError = 'Shot 2 needs a local setup. No media was ordered.';
  click('#plan-preview');
  await app.flush();
  assert.match(approval, /OpenCode CLI · example\/demo/);
  assert.ok(el('#dlg-plan').open);
  assert.equal(el('#plan-form [name=via]').value, 'opencode');
  assert.equal(el('#plan-error').textContent, app.config.writerError);
  assert.equal(app.last('/provider-preview').approval.provider, 'opencode');
  assert.equal(app.last('/provider-preview').via, 'opencode');
  assert.ok(app.calls.filter(c => c.method === 'POST').every(c => c.url.endsWith('/provider-preview')));
});

test('Budget opens the ledger, sets limits and reconciles or retries orders', { skip }, async t => {
  const app = await studio(t, p => {
    p.ledger = {
      limit_cents: 200,
      orders: [
        { id: 'order-01', kind: 'image', target: 'intro', amount_cents: 50, known: true, state: 'waiting', job_id: '', idempotency_key: 'k1', actual_cents: 0, receipt_id: '', note: '' },
        { id: 'order-02', kind: 'video', target: 'intro', amount_cents: 100, known: true, state: 'unresolved', job_id: 'job-1', idempotency_key: 'k2', actual_cents: 0, receipt_id: '', note: 'network failed' },
        { id: 'order-03', kind: 'voice', target: 'intro', amount_cents: 25, known: true, state: 'reserved', job_id: '', idempotency_key: 'k3', actual_cents: 0, receipt_id: '', note: '' },
      ],
      receipts: [], local: [{ id: 'local-01', shot_id: 'intro', kind: 'render', state: 'running', frames_done: 3, frames_total: 10, key: 'r1' }], seq: 3,
    };
  });
  const { click, el, change } = app;
  assert.equal(el('#budget-pill').hidden, false);
  assert.equal(el('#budget-pill').textContent, 'Budget $1.25 of $2.00');
  click('#btn-budget');
  await app.flush();
  assert.ok(app.calls.some(c => c.method === 'GET' && c.url === '/api/projects/sample/budget'));
  assert.ok(el('#dlg-budget').open);
  assert.match(el('#budget-summary').textContent, /Budget \$1\.25 of \$2\.00 · \$0\.75 left/);
  assert.equal(el('#budget-orders').querySelectorAll('.order-card').length, 3);
  assert.ok(el('#budget-orders [data-order-id=order-01] [data-order-act=retry]'));
  assert.ok(el('#budget-orders [data-order-id=order-02] [data-order-act=reconcile][data-outcome=succeeded]'));
  assert.ok(el('#budget-orders [data-order-id=order-02] [data-order-act=reconcile][data-outcome=confirmed_unbilled]'));
  assert.ok(el('#budget-orders [data-order-id=order-03] [data-order-act=submit]'));
  assert.match(el('#budget-local').textContent, /3\/10 frames/);

  change('#budget-form [name=limit_usd]', '5');
  click('#budget-set-limit');
  await app.flush();
  assert.deepEqual(app.last('/budget'), { action: 'set_limit', limit_usd: '5' });
  assert.match(el('#budget-summary').textContent, /Budget \$1\.25 of \$5\.00 · \$3\.75 left/);
  assert.equal(el('#budget-pill').textContent, 'Budget $1.25 of $5.00');
  assert.equal(el('#budget-status').textContent, 'Project limit saved.');

  click('#budget-orders [data-order-id=order-01] [data-order-act=retry]');
  await app.flush();
  assert.deepEqual(app.last('/budget'), { action: 'retry', order_id: 'order-01' });
  assert.equal(el('#budget-orders [data-order-id=order-01]').dataset.orderState, 'reserved');
  assert.match(el('#budget-summary').textContent, /Budget \$1\.75 of \$5\.00/);

  click('#budget-orders [data-order-id=order-02] [data-order-act=reconcile][data-outcome=succeeded]');
  await app.flush();
  assert.deepEqual(app.last('/budget'), { action: 'reconcile', order_id: 'order-02', outcome: 'succeeded' });
  assert.equal(el('#budget-orders [data-order-id=order-02]').dataset.orderState, 'succeeded');
  assert.match(el('#budget-receipts').textContent, /receipt-01/);
  assert.equal(app.project.ledger.orders.find(o => o.id === 'order-02').state, 'succeeded');

  change('#budget-form [name=limit_usd]', '3');
  click('#budget-set-limit');
  await app.flush();
  click('#budget-clear-limit');
  await app.flush();
  assert.deepEqual(app.last('/budget'), { action: 'set_limit', limit_cents: null });
  assert.equal(el('#budget-pill').hidden, true);
  assert.match(el('#budget-summary').textContent, /No limit/);

  app.config.budgetError = 'Use a limit in dollars, like 2 or 7.50.';
  click('#budget-clear-limit');
  await app.flush();
  assert.equal(el('#budget-error').hidden, false);
  assert.match(el('#budget-error').textContent, /limit in dollars/);
});

test('Rules & evidence lists rules, saves mutations and previews and applies proposals', { skip }, async t => {
  const app = await studio(t, p => {
    p.rules = [{ id: 'rule-01', text: 'Keep the palette warm.', pinned: false, scope: 'all', exceptions: ['intro'], source: 'brief', evidence: '', updated_ms: 1 }];
    p.evidence = [{ id: 'evidence-01', kind: 'brand_color', value: '#ff2e4c', source: 'brand guide', quote: 'Crimson red', shot_id: '' }];
  });
  const { click, el, change } = app;
  const changes = [{
    id: 'rule-01', kind: 'modify', before: 'Keep the palette warm.', after: 'Keep the palette warm and red.',
    affected_shots: ['intro', 'end'], exceptions: ['intro'], pinned: true, approved: true, reason: 'Brand update',
  }];
  app.config.ruleChanges = changes;
  click('#btn-rules');
  await app.flush();
  assert.ok(app.calls.some(c => c.method === 'GET' && c.url === '/api/projects/sample/rules'));
  assert.ok(el('#dlg-rules').open);
  assert.equal(el('#rules-list [data-rule-id=rule-01] [data-rule-text]').value, 'Keep the palette warm.');
  assert.match(el('#rules-list').textContent, /rule-01/);
  assert.match(el('#evidence-list').textContent, /#ff2e4c/);
  assert.match(el('#evidence-list').textContent, /Crimson red/);

  change('#rule-new-text', 'Use crisp serif headlines.');
  change('#rule-new-scope', 'all');
  change('#rule-new-exceptions', 'end, intro');
  change('#rule-new-source', 'brand guide');
  click('#rule-new-pinned');
  click('#rule-add');
  await app.flush();
  assert.deepEqual(app.last('/rules'), {
    action: 'add', text: 'Use crisp serif headlines.', pinned: true, scope: 'all',
    exceptions: ['end', 'intro'], source: 'brand guide', evidence: '',
  });
  assert.ok(app.project.rules.some(r => r.id === 'rule-02'));
  assert.equal(el('#rules-list [data-rule-id=rule-02] [data-rule-text]').value, 'Use crisp serif headlines.');
  assert.equal(el('#rule-new-text').value, '');

  click('#rules-list [data-rule-id=rule-01] [data-rule-pin]');
  await app.flush();
  assert.deepEqual(app.last('/rules'), { action: 'pin', id: 'rule-01' });
  assert.equal(app.project.rules.find(r => r.id === 'rule-01').pinned, true);

  change('#rules-list [data-rule-id=rule-01] [data-rule-text]', 'Keep the palette warm and red.');
  click('#rules-list [data-rule-id=rule-01] [data-rule-save]');
  await app.flush();
  assert.deepEqual(app.last('/rules'), { action: 'edit', id: 'rule-01', text: 'Keep the palette warm and red.' });
  assert.equal(app.project.rules.find(r => r.id === 'rule-01').text, 'Keep the palette warm and red.');

  change('#evidence-kind', 'claim');
  change('#evidence-value', 'Ships worldwide');
  change('#evidence-source', 'website');
  change('#evidence-quote', 'We ship everywhere');
  click('#evidence-add');
  await app.flush();
  assert.deepEqual(app.last('/rules'), {
    action: 'evidence', kind: 'claim', value: 'Ships worldwide', source: 'website',
    quote: 'We ship everywhere', shot_id: 'intro',
  });
  assert.ok(app.project.evidence.some(e => e.value === 'Ships worldwide'));
  assert.match(el('#evidence-list').textContent, /We ship everywhere/);

  const proposal = {
    rules: [{ id: 'rule-01', text: 'Keep the palette warm and red.', pinned: true, scope: 'all', exceptions: ['intro'] }],
    approved: ['rule-01'], reason: 'Brand update',
  };
  change('#rule-proposal-json', '{not json');
  click('#rule-propose');
  await app.flush();
  assert.equal(el('#rules-error').hidden, false);
  assert.match(el('#rules-error').textContent, /not valid JSON/);
  assert.equal(app.last('/rules').action, 'evidence');

  change('#rule-proposal-json', JSON.stringify(proposal));
  click('#rule-propose');
  await app.flush();
  assert.deepEqual(app.last('/rules'), { action: 'propose', proposal, apply: false });
  const changesText = el('#rule-changes').textContent;
  assert.match(changesText, /rule-01/);
  assert.match(changesText, /modify/);
  assert.match(changesText, /Keep the palette warm and red/);
  assert.match(changesText, /Affected shots: intro, end/);
  assert.match(changesText, /Exceptions: intro/);
  assert.match(changesText, /Approved/);
  assert.match(changesText, /Pinned/);
  assert.equal(app.project.rules.find(r => r.id === 'rule-01').text, 'Keep the palette warm and red.');

  click('#rule-apply');
  await app.flush();
  assert.deepEqual(app.last('/rules'), { action: 'apply', proposal });
  assert.deepEqual(app.project.rules, proposal.rules);
  assert.ok(app.calls.filter(c => c.method === 'GET' && c.url === '/api/projects/sample').length >= 2);

  app.config.rulesError = 'Pinned rule rule-01 needs approval.';
  click('#rule-apply');
  await app.flush();
  assert.equal(el('#rules-error').hidden, false);
  assert.match(el('#rules-error').textContent, /Pinned rule rule-01 needs approval/);
});

test('Surfaces in words previews without saving, applies, edits controls and uses revisions', { skip }, async t => {
  const app = await studio(t, p => {
    Object.assign(p.shots[0], { kind: 'baku_3d', template: 'directed', world: 'hall', scene: { version: 1, objects: [{ id: 'lantern', material: 'wood' }] } });
    p.shaders = [{
      id: 'rev-wood', name: 'Oiled walnut', version: 1, intent: 'oiled walnut', material_id: 'wood', base_material: 'wood',
      graph: { ops: [{ op: 'finish' }] },
      controls: [
        { id: 'roughness', label: 'Roughness', unit: '0-1', min: 0, max: 1, default: 0.45, value: 0.45, step: 0.01 },
        { id: 'grain', label: 'Grain', unit: '0-1', min: 0, max: 1, default: 0.3, value: 0.3, step: 0.01 },
      ],
    }];
    p.shots[0].shader_bindings = [{ revision: 'rev-wood', material: 'wood', targets: ['lantern'], scope: 'here', shots: ['intro'] }];
  });
  const { click, el, change } = app;
  const lastPost = suffix => app.calls.findLast(c => c.method === 'POST' && c.url.endsWith(suffix))?.data;
  app.config.shaderSupport = 'approximation';
  assert.equal(el('#btn-shader').hidden, false);
  click('#btn-shader');
  await app.flush();
  assert.ok(app.calls.some(c => c.method === 'GET' && c.url === '/api/projects/sample/shots/intro/shader'));
  assert.ok(el('#dlg-shader').open);
  assert.match(el('#shader-context').textContent, /Intro/);
  assert.ok([...el('#shader-revisions').options].some(o => o.value === 'rev-wood'));
  assert.match(el('#shader-bindings').textContent, /wood/);
  assert.equal(el('#shader-bindings input[data-control-id=roughness]').value, '0.45');

  const beforePreview = app.project.updated_at_ms;
  change('#shader-form [name=brief]', 'weathered copper with teal patina');
  change('#shader-form [name=objects]', 'lantern#2, glass');
  change('#shader-form [name=material]', 'copper');
  change('#shader-form [name=scope]', 'all', 'change');
  click('#shader-form [name=only_here]');
  click('#shader-form [name=accept_approximation]');
  click('#shader-form [name=fork]');
  click('#shader-preview');
  await app.flush();
  assert.deepEqual(lastPost('/shader'), {
    action: 'preview', brief: 'weathered copper with teal patina', objects: ['lantern#2', 'glass'],
    material: 'copper', scope: 'all', only_here: true, accept_approximation: true, fork: true,
  });
  assert.equal(app.project.updated_at_ms, beforePreview, 'preview must not accept or save the project');
  assert.ok(!el('#shader-review').hidden);
  assert.equal(el('#shader-review .shader-badge').dataset.status, 'approximation');
  assert.match(el('#shader-review').textContent, /Coat approximated/);
  assert.match(el('#shader-review').textContent, /Targets: lantern#2, glass/);
  assert.match(el('#shader-review').textContent, /Affected shots: intro, end/);
  assert.match(el('#shader-review').textContent, /Unchanged shots: other/);
  assert.match(el('#shader-review').textContent, /Roughness=0\.45 0-1/);
  assert.ok(el('#shader-review #shader-patch-wrap'));
  assert.match(el('#shader-review #shader-patch').textContent, /roughness/);

  change('#shader-form [name=brief]', 'oiled walnut');
  click('#shader-apply');
  await app.flush();
  assert.deepEqual(lastPost('/shader'), {
    action: 'apply', brief: 'oiled walnut', objects: ['lantern#2', 'glass'], material: 'copper',
    scope: 'all', only_here: true, accept_approximation: true, fork: true,
  });
  assert.ok(app.project.updated_at_ms > beforePreview, 'apply accepts the saved project');
  assert.equal(app.project.shots[0].shader_bindings[0].material, 'copper');
  assert.match(el('#shader-review').textContent, /Applied Oiled walnut/);

  const roughness = el('#shader-bindings [data-binding-material=copper] input[data-control-id=roughness]');
  const grain = el('#shader-bindings [data-binding-material=copper] input[data-control-id=grain]');
  roughness.value = '0.8';
  roughness.dispatchEvent(new app.w.Event('input', { bubbles: true }));
  grain.value = '0.6';
  grain.dispatchEvent(new app.w.Event('input', { bubbles: true }));
  click('#shader-bindings [data-apply-controls][data-binding-material=copper]');
  await app.flush();
  assert.deepEqual(lastPost('/shader'), {
    action: 'apply', material: 'copper',
    controls: [{ id: 'roughness', value: 0.8 }, { id: 'grain', value: 0.6 }], fork: true,
  });
  assert.match(el('#shader-review').textContent, /Roughness=0\.8 0-1/);
  assert.match(el('#shader-review').textContent, /Grain=0\.6 0-1/);

  el('#shader-revisions').value = 'rev-wood';
  click('#shader-use');
  await app.flush();
  assert.equal(lastPost('/shader').action, 'preview');
  assert.equal(lastPost('/shader').use_revision, 'rev-wood');
  assert.deepEqual(lastPost('/shader').objects, ['lantern#2', 'glass']);
  assert.equal(lastPost('/shader').material, 'copper');
  assert.equal(lastPost('/shader').scope, 'all');
  assert.equal(lastPost('/shader').only_here, true);
  assert.equal(lastPost('/shader').fork, true);

  app.config.shaderUndo = true;
  click('#shader-undo');
  await app.flush();
  assert.deepEqual(lastPost('/shader'), { action: 'undo' });
  assert.match(el('#shader-review').textContent, /Undid the last surface-rule change/);
  app.config.shaderRedo = true;
  click('#shader-redo');
  await app.flush();
  assert.deepEqual(lastPost('/shader'), { action: 'redo' });
  assert.match(el('#shader-review').textContent, /Redid the surface-rule change/);

  app.config.shaderRefuse = 'A missing operation cannot be applied.';
  click('#shader-preview');
  await app.flush();
  assert.equal(el('#shader-error').hidden, false);
  assert.match(el('#shader-error').textContent, /missing operation/);
});

test('Edit timeline sends trim, cut, fade, transition, anchor and pronounce edits and keeps the dialog open', { skip }, async t => {
  const app = await studio(t, p => {
    p.shots.push({ id: 'end', name: 'End', kind: 'title_card', duration_ms: 2000 });
    p.audio_clips = [{
      id: 'audio-01', name: 'Hit', kind: 'effect', duration_ms: 1000, start_ms: 0,
      volume: 100, fade_in_ms: 0, fade_out_ms: 0, anchor: null, pronunciation: [],
    }];
  });
  const { click, el, change } = app;
  click('#btn-timeline');
  assert.ok(el('#dlg-timeline').open);
  assert.deepEqual(Array.from(el('#timeline-clip').options, o => o.textContent),
    ['intro · Intro (shot)', 'end · End (shot)', 'audio-01 · Hit (effect)']);
  assert.equal(el('#timeline-action').value, 'trim');
  assert.equal(el('#timeline-form [data-tl-action=trim]').hidden, false);
  assert.equal(el('#timeline-form [data-tl-action=cut]').hidden, true);
  assert.match(el('#timeline-sounds').textContent, /anchor none/);

  const submit = async () => {
    el('#timeline-form').requestSubmit();
    await app.flush();
  };

  change('#timeline-clip', 'intro', 'change');
  change('#timeline-action', 'trim', 'change');
  change('#timeline-form [name=by_frames]', '6');
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'trim', clip_id: 'intro', by_frames: 6 });
  assert.equal(el('#timeline-result').textContent, 'trim applied.');
  assert.ok(el('#dlg-timeline').open);
  assert.equal(el('#timeline-form [name=by_frames]').value, '');
  assert.equal(app.project.updated_at_ms, 2);

  change('#timeline-action', 'cut', 'change');
  assert.equal(el('#timeline-form [data-tl-action=cut]').hidden, false);
  change('#timeline-form [name=from_ms]', '1000');
  change('#timeline-form [name=to_ms]', '1500');
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'cut', clip_id: 'intro', from_ms: 1000, to_ms: 1500 });
  assert.equal(el('#timeline-result').textContent, 'cut applied.');

  change('#timeline-clip', 'audio-01', 'change');
  change('#timeline-action', 'fade', 'change');
  change('#timeline-form [name=fade_in_ms]', '120');
  change('#timeline-form [name=fade_out_ms]', '300');
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'fade', clip_id: 'audio-01', fade_in_ms: 120, fade_out_ms: 300 });

  change('#timeline-clip', 'intro', 'change');
  change('#timeline-action', 'transition', 'change');
  change('#timeline-form [name=transition]', 'fade', 'change');
  change('#timeline-form [name=transition_ms]', '500');
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'transition', clip_id: 'intro', transition: 'fade', transition_ms: 500 });

  change('#timeline-clip', 'audio-01', 'change');
  change('#timeline-action', 'anchor', 'change');
  change('#timeline-form [name=anchor]', 'end:shot-02+150');
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'anchor', clip_id: 'audio-01', anchor: 'end:shot-02+150' });
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'anchor', clip_id: 'audio-01', anchor: '' });

  change('#timeline-action', 'pronounce', 'change');
  change('#timeline-form [name=pronunciation]', 'Crimson=KRIM-zun\nDXD=dee-ex-dee');
  await submit();
  assert.deepEqual(app.last('/timeline'), {
    action: 'pronounce', clip_id: 'audio-01',
    pronunciation: [{ word: 'Crimson', say: 'KRIM-zun' }, { word: 'DXD', say: 'dee-ex-dee' }],
  });
  await submit();
  assert.deepEqual(app.last('/timeline'), { action: 'pronounce', clip_id: 'audio-01', pronunciation: [] });

  change('#timeline-action', 'cut', 'change');
  change('#timeline-form [name=from_ms]', '0');
  change('#timeline-form [name=to_ms]', '100');
  app.config.timelineError = 'That range is empty or outside the video.';
  const beforeError = app.project.updated_at_ms;
  await submit();
  assert.equal(el('#timeline-error').hidden, false);
  assert.match(el('#timeline-error').textContent, /range is empty/);
  assert.equal(app.project.updated_at_ms, beforeError);
  assert.ok(el('#dlg-timeline').open);
});
