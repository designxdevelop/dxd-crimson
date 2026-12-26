'use strict';

const DEFAULT_MODEL = ''; // Use the project's Director route unless a one-time CLI model is supplied.
const KIND_CODE = { website: 'WEBSITE', gemini_image: 'IMAGE', gemini_veo: 'VIDEO', bloodshot_3d: 'BLOODSHOT', baku_3d: 'BAKU', blender_3d: 'SAVED 3D', title_card: 'TITLE', media: 'MEDIA' };
const PRODUCT_DEFAULTS = { shape: 'monolith', orbit: 54, light: 100, roughness: 22, samples: 8 };
const TEMPLATES = {
  bloodshot_3d: ['product_turntable', 'title_monolith', 'device_showcase'],
  baku_3d: ['world', 'product_turntable', 'title_monolith', 'device_showcase', 'gold', 'molten', 'fog', 'directed'],
  blender_3d: ['product_hero', 'title_card', 'image_card_3d', 'directed'],
  title_card: ['title_card', 'title_accent', ...['soft', 'slam', 'stack', 'rows', 'quote'].flatMap((look) => [look, `${look}_accent`])],
};
const RENDERERS = { baku_3d: 'Baku 3D', blender_3d: 'Saved 3D scene', bloodshot_3d: 'Bloodshot 3D' };
const CHIPS = [
  ['Slow it down', 'Slow this video down: let every shot stand for three seconds or more, and fade softly from one to the next.'],
  ['Write a Baku 3D hero shot', 'Write a Baku 3D hero shot for this project: pick the best Baku template, or write a custom Psychoscript, then set its prompt, headline and camera motion.'],
  ['Write shorter headlines', 'Rewrite every headline and subheadline so that it says one thing plainly. Headlines of four words or fewer, one idea per shot.'],
];

const $ = (id) => document.getElementById(id);
const store = {
  projects: [], project: null, timeline: null, shotId: '', tab: 'shot',
  shotDrafts: {},   // shot id -> edited fields not saved yet
  projectDraft: {}, // dotted path -> value not saved yet
  outputs: {},      // newest export paths reported by the server
  shotOut: {},      // shot id -> output_path of the last render
  providers: [], opencodeReady: false, deviceWriter: false, batchIndex: 0, busy: null, rev: Date.now(), loadSeq: 0,
};

/* ---------- helpers ---------- */

function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k in el && k !== 'list') el[k] = v;
    else el.setAttribute(k, v);
  }
  el.append(...children.filter((c) => c !== null && c !== undefined && c !== ''));
  return el;
}

/** Turns any stored path holding assets/, renders/ or exports/ into a servable URL, or '' when it cannot be served. */
function mediaUrl(projectId, pathStr) {
  const frame = /(?:^|[\\/])exports[\\/]([^\\/]+)[\\/](frame-\d+\.png)$/.exec(pathStr || '');
  if (projectId && frame && !frame[1].includes('..')) {
    return projectPath(projectId, '/media/exports/' + encodeURIComponent(frame[1]) + '/' + frame[2] + '?t=' + store.rev);
  }
  const m = /(?:^|[\\/])(assets|renders|exports)[\\/]([^\\/]+)$/.exec(String(pathStr || '').trim());
  if (!projectId || !m || m[2].includes('..')) return '';
  return `/api/projects/${encodeURIComponent(projectId)}/media/${m[1]}/${encodeURIComponent(m[2])}?t=${store.rev}`;
}

const isVideo = (path) => /\.(mp4|mov|webm|m4v)$/i.test(path);
const isImage = (path) => /\.(png|jpe?g|webp|gif|avif)$/i.test(path);
const getPath = (obj, path) => path.split('.').reduce((o, k) => o?.[k], obj);
function setPath(obj, path, value) {
  const keys = path.split('.');
  const last = keys.pop();
  keys.reduce((o, k) => (o[k] ??= {}), obj)[last] = value;
}

/** `opencode run --format json` prints one event per line; plain text passes through unchanged. */
function readOpencode(output) {
  const text = [];
  const tools = [];
  for (const line of String(output || '').split('\n')) {
    if (!line.trim()) continue;
    let ev = null;
    try { ev = JSON.parse(line); } catch { /* plain text line */ }
    if (!ev || typeof ev !== 'object' || !ev.type) text.push(line);
    else if (ev.type === 'text') text.push(ev.part?.text || '');
    else if (ev.type === 'tool_use') tools.push(`${ev.part?.tool || 'tool'}: ${ev.part?.state?.status || 'called'}`);
    else if (ev.type === 'error') text.push(ev.error?.data?.message || ev.error?.message || JSON.stringify(ev.error ?? ev));
  }
  return { text: text.join('\n').trim(), tools };
}

const isCloud = (shot) => ['gemini_image', 'gemini_veo'].includes(shot?.kind);
/** Mirrors wants_local in render_profile.blood. */
const wantsLocal = (shot, prefer) => shot.render_override === 'local' || (prefer && shot.render_override !== 'keep');
const pretty = (json) => (json && typeof json === 'object' ? JSON.stringify(json, null, 2) : json || '');
/** Scene data is optional. Blank clears it, and only a JSON object is accepted. */
function readScene(text, label = 'Scene JSON') {
  if (text === null || typeof text === 'object') return text;
  if (!text.trim()) return null;
  let scene;
  try { scene = JSON.parse(text); } catch (e) { throw Error(`${label} is not valid JSON. ${e.message}`); }
  if (!scene || typeof scene !== 'object' || Array.isArray(scene)) throw Error(`${label} must be a JSON object, starting with {.`);
  return scene;
}

const shots = () => store.project?.shots || [];
const savedShot = (id) => shots().find((s) => s.id === id);
// A reset or a held pose already isolates that visit from this edit.
function affectsLaterShot(id, world) {
  const at = shots().findIndex(s => s.id === id);
  if (at < 0 || !world) return false;
  const next = shots().slice(at + 1).find(s => s.world === world);
  return Boolean(next && !next.reset_world && !next.world_pose);
}
const viewShot = (id) => { const s = savedShot(id); return s && { ...s, ...store.shotDrafts[id] }; };
const timing = (id) => store.timeline?.shots?.find((t) => t.id === id);
const exportsNow = () => ({ ...store.project?.exports, ...store.outputs });
function exportPaths() {
  const x = exportsNow();
  return [...new Set([x.master_mp4, ...(x.files || [])].filter(Boolean))];
}
function reshape(format, aspect) {
  const [a, b] = aspect.split(':').map(Number);
  const side = Math.min(format.width, format.height);
  const even = n => Math.round(n * side / Math.min(a, b) / 2) * 2;
  const width = even(a), height = even(b);
  if (!(a > 0 && b > 0) || Math.min(width, height) < 64 || Math.max(width, height) > 8192 || width * height > 35389440) {
    throw Error('That aspect would exceed the canvas limits. Choose a smaller canvas first.');
  }
  return { ...format, width, height, aspect };
}
const hasDrafts = () => Object.keys(store.shotDrafts).length + Object.keys(store.projectDraft).length > 0;

function shotState(shot) {
  if (store.busy?.shotId === shot.id) return ['busy', 'rendering'];
  if (store.shotDrafts[shot.id]) return ['unsaved', 'unsaved'];
  const s = String(shot.status || 'draft');
  if (shot.last_error || /fail|error/i.test(s)) return ['err', 'failed'];
  if (/rendered|ready|done|complete|^ok$/i.test(s)) return ['ok', s];
  if (/rendering|running|queued|pending/i.test(s)) return ['busy', s];
  return ['draft', s];
}

/* ---------- API ---------- */

async function api(method, path, body, signal) {
  const init = { method, signal };
  if ((method === 'POST' || method === 'PUT') && body !== undefined) {
    init.headers = { 'content-type': 'application/json' };
    init.body = JSON.stringify(body ?? {});
  }
  const changed = method === 'PUT' || method === 'DELETE' ||
    (method === 'POST' && /\/(shots|plan|make-local-preview|provider-preview|render|render-all|assemble|convert|preview-film|timeline|shader|budget|rules)$/.test(path));
  if (method === 'POST' && path.endsWith('/plan') && body && body.via !== 'template') {
    // Stop before billing if a newer server would split this brief differently.
    init.headers['x-crimson-writing-requests'] = String(writerParts(body.story_length, body.shot_count, body.prefer_local_3d));
  }
  if (changed && store.project) {
    const revision = method === 'PUT' && body?.shots ? body.updated_at_ms : store.project.updated_at_ms;
    if (revision != null) init.headers = { ...init.headers, 'x-crimson-revision': String(revision) };
  }
  let res;
  try { res = await fetch(path, init); } catch { throw new Error('Studio server is not reachable. Check that crimson is still running.'); }
  const text = await res.text();
  let data;
  try { data = text ? JSON.parse(text) : {}; } catch { data = { message: text.slice(0, 600) }; }
  if (!res.ok) {
    const e = data.error;
    throw Object.assign(new Error((typeof e === 'string' ? e : e?.message) || data.message || `${method} ${path} returned ${res.status}`), { log: data.log });
  }
  return data;
}

const projectPath = (pid, rest = '') => `/api/projects/${encodeURIComponent(pid)}${rest}`;
const shotPath = (pid, sid, rest = '') => projectPath(pid, `/shots/${encodeURIComponent(sid)}${rest}`);

/** Takes a server response into the store, unless the user has moved to another project meanwhile. */
function accept(pid, res) {
  if (store.project?.id !== pid || !res) return;
  if (res.project?.shots) { store.project = res.project; store.directionScope = res.direction_scope; store.outputs = {}; }
  if (res.timeline) store.timeline = res.timeline;
  for (const k of ['master_mp4', 'contact_sheet', 'fcpxml_path', 'edl_path']) if (res[k]) store.outputs[k] = res[k];
  for (const id of Object.keys(store.shotDrafts)) if (!savedShot(id)) delete store.shotDrafts[id];
  if (!savedShot(store.shotId)) store.shotId = shots()[0]?.id || '';
  paint();
}

/** Renders and exports answer 200 with ok:false when the job itself failed. */
function finish(pid, res, label, failure) {
  accept(pid, res);
  if (res.log) log(label, res.log, res.ok === false);
  if (res.ok === false) throw Object.assign(new Error(failure || `${label} failed. See the console for the output.`), { logged: Boolean(res.log) });
}

const refetch = async (pid) => accept(pid, await api('GET', projectPath(pid)));

/** Saves pending edits so every job runs on what the inspector shows. */
async function flush(pid, requireCurrent = false) {
  for (const id of Object.keys(store.shotDrafts)) {
    const draft = store.shotDrafts[id];
    const body = { ...savedShot(id), ...draft };
    if (typeof body.cast === 'string') body.cast = body.cast.split(',').map((n) => n.trim()).filter(Boolean);
    if ('scene' in draft) body.scene = readScene(draft.scene, `Scene JSON for “${body.name}”`); // a bad scene stays a draft
    else delete body.scene;
    if (!('bloodshot' in draft)) delete body.bloodshot;
    delete store.shotDrafts[id];
    try { accept(pid, await api('PUT', shotPath(pid, id), body)); } catch (e) {
      store.shotDrafts[id] = { ...draft, ...store.shotDrafts[id] };
      throw e;
    }
  }
  if (!Object.keys(store.projectDraft).length) return;
  const draft = store.projectDraft;
  // Preserve settings and rendered assets changed by the Mac app or Director
  // since this form was opened. Apply only the fields this form edited.
  const { project: body } = await api('GET', projectPath(pid));
  if (requireCurrent && body.updated_at_ms !== store.project.updated_at_ms) {
    throw Error('The film changed in another window. Review the current storyboard before replacing it.');
  }
  const oldAspect = body.format.aspect;
  for (const [path, value] of Object.entries(draft)) setPath(body, path, value);
  if (draft['format.aspect'] && draft['format.aspect'] !== oldAspect) {
    body.format = reshape(body.format, draft['format.aspect']);
  }
  store.projectDraft = {};
  try {
    accept(pid, await api('PUT', projectPath(pid), body));
    loadProjects().catch(() => {});
  } catch (e) {
    store.projectDraft = { ...draft, ...store.projectDraft };
    throw e;
  }
}

// Rendering, planning and the built-in Director use the provider saved on the
// server. Do not charge a different account than the one the user just saw.
function reviewedMethods() {
  return JSON.stringify([
    Boolean(store.project.prefer_local_3d), store.project.takes_each || 1,
    shots().map(({ id }) => {
      const shot = viewShot(id);
      return [id, shot.kind, shot.render_override || '', shot.template || '', shot.transition === 'flow',
        shot.duration_ms, shot.image_path || '', shot.after || '', shot.script_path || ''];
    }),
  ]);
}

async function beforeGeneration(pid, requireCurrent = false) {
  const providers = JSON.stringify(store.project.provider);
  const methods = reviewedMethods();
  await flush(pid, requireCurrent);
  const revision = store.project?.updated_at_ms;
  await refetch(pid);
  if (JSON.stringify(store.project.provider) !== providers) {
    throw Error('The providers changed in another window. Review the updated models before retrying.');
  }
  if (store.project.id !== pid || revision !== store.project.updated_at_ms || methods !== reviewedMethods()) {
    throw Error('The film changed in another window. Review the current shots and costs before retrying.');
  }
}

/** Runs one server job at a time. The server saves the whole project after a job, so overlapping writes would be lost. */
async function job(label, fn, { shotId = '', poll = false } = {}) {
  if (store.busy) return false;
  const pid = store.project?.id;
  const focused = document.activeElement; // disabling the pressed button drops keyboard focus
  store.busy = { label, since: Date.now(), shotId };
  paint();
  const clock = setInterval(paintClock, 1000);
  let polling = false;
  const poller = poll && setInterval(async () => {
    if (polling) return;
    polling = true;
    try {
      const res = await api('GET', projectPath(pid));
      if (store.busy && res.project?.updated_at_ms >= store.project?.updated_at_ms) accept(pid, res);
    } catch { /* the job reports its own failure */ }
    polling = false;
  }, 4000);
  try {
    await fn(pid);
    setStatus(`${label}: done`, 'ok');
    return true;
  } catch (e) {
    // A failed job may still have saved renders or edits. Without this, the next whole-project save would erase them.
    if (pid && store.project?.id === pid) { newMedia(pid); await refetch(pid).catch(() => {}); }
    if (!e.logged) log(label, [e.message, e.log].filter(Boolean).join('\n'), true);
    setStatus(e.message, 'err');
    return false;
  } finally {
    clearInterval(clock);
    clearInterval(poller);
    store.busy = null;
    paint();
    if (document.activeElement === document.body && focused.isConnected) focused.focus();
  }
}

/* ---------- status and console ---------- */

function setStatus(text, state = '') {
  $('status-text').textContent = String(text).split('\n')[0]; // tool errors can run to pages; the console has them in full
  $('status').className = `status mono ${state}`;
}

function paintClock() {
  const s = store.busy ? Math.floor((Date.now() - store.busy.since) / 1000) : 0;
  $('status-clock').textContent = store.busy ? `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}` : '';
}

function log(source, text, isError = false) {
  const box = $('log');
  const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
  box.append(h('div', { className: `log-entry${isError ? ' err' : ''}` },
    h('time', {}, new Date().toTimeString().slice(0, 8)),
    h('pre', {}, h('b', {}, source), `\n${String(text).trim()}`)));
  while (box.childElementCount > 300) box.firstElementChild.remove();
  if (atEnd) box.scrollTop = box.scrollHeight;
  if (isError && store.tab !== 'console') $('tab-console').classList.add('alert');
}

/* ---------- painting ---------- */

function paint() {
  paintControls();
  paintProjectForm();
  paintShots();
  paintInspector();
  paintViewer();
  paintTimeline();
  paintProvider();
}

function paintControls() {
  const busy = Boolean(store.busy);
  for (const el of document.querySelectorAll('[data-op]')) {
    el.disabled = busy || ('needsProject' in el.dataset && !store.project) || ('needsShots' in el.dataset && !shots().length);
  }
  if (busy) setStatus(store.busy.label, 'busy');
  paintClock();
  const preview = $('preview-quality');
  if (store.project && (preview.dataset.project !== store.project.id || preview.dataset.local !== String(Boolean(store.project.prefer_local_3d)))) {
    preview.dataset.project = store.project.id;
    preview.dataset.local = String(Boolean(store.project.prefer_local_3d));
    preview.checked = Boolean(store.project.prefer_local_3d);
  }
  const local = localPreviewSelected();
  $('btn-render-all').textContent = local ? 'Preview film' : 'Render All';
  $('btn-render-all').title = local ? 'Render moving local clips and play the cut. No model or media requests.' : 'Render missing shots and audio. Generated media may incur provider charges.';
  const select = $('project-select');
  select.replaceChildren(...store.projects.map((p) => h('option', { value: p.id }, p.name || p.id)));
  if (!store.projects.length) select.append(h('option', { value: '' }, 'No projects'));
  select.disabled = busy || !store.projects.length;
  $('btn-new').disabled = busy;
  select.value = store.project?.id || '';
  paintBudgetPill();
}

const usd = (cents) => '$' + ((Number(cents) || 0) / 100).toFixed(2);
const ledgerCommitted = (ledger) => {
  if (!ledger) return 0;
  let total = (ledger.receipts || []).reduce((sum, r) => sum + (Number(r.amount_cents) || 0), 0);
  for (const order of ledger.orders || []) {
    if (['reserved', 'submitted', 'unresolved'].includes(order.state)) total += Number(order.amount_cents) || 0;
  }
  return total;
};

function paintBudgetPill() {
  const pill = $('budget-pill');
  if (!pill) return;
  const ledger = store.project?.ledger;
  const limit = ledger?.limit_cents;
  if (!ledger || limit === null || limit === undefined) { pill.hidden = true; pill.textContent = ''; return; }
  const used = ledgerCommitted(ledger);
  pill.hidden = false;
  pill.className = 'pill ' + (used > limit ? 'warn' : 'ok');
  pill.textContent = `Budget ${usd(used)} of ${usd(limit)}`;
  pill.title = `Committed ${usd(used)} of ${usd(limit)} · ${usd(Math.max(0, limit - used))} left`;
}

function fill(form, valueOf) {
  for (const el of form.elements) {
    if (!el.name) continue;
    const value = String(valueOf(el.name) ?? '');
    if (el.type === 'checkbox') { el.checked = value === 'true'; continue; }
    if (el.tagName === 'SELECT' && value && ![...el.options].some((o) => o.value === value)) el.append(h('option', { value }, value));
    if (el.value !== value) el.value = value;
  }
}

function paintProjectForm() {
  const p = store.project;
  $('format-readout').textContent = p ? `${p.format.width}×${p.format.height} · ${p.format.fps}fps` : '';
  $('btn-canvas').textContent = p ? `Canvas · ${p.format.width} × ${p.format.height}` : 'Canvas…';
  const count = p?.layers?.length || 0;
  $('btn-layers').textContent = count ? `Motion · ${count} layer${count === 1 ? '' : 's'}` : 'Motion & layers…';
  $('brand-panel').hidden = !p;
  if (p) fill($('project-form'), (name) => (name in store.projectDraft ? store.projectDraft[name] : getPath(p, name)));
}

function paintShots() {
  const all = shots();
  $('shot-count').textContent = all.length || '';
  const list = $('shot-list');
  const focusKey = list.contains(document.activeElement) ? document.activeElement.dataset.key : '';
  list.replaceChildren(...all.map((saved, i) => {
    const shot = viewShot(saved.id);
    const [state, label] = shotState(shot);
    const current = shot.id === store.shotId;
    const tool = (name, text, disabled, run) => h('button', { type: 'button', className: 'quiet', disabled: disabled || Boolean(store.busy), onclick: run, 'data-key': `${shot.id}:${name}`, 'aria-label': `${name} ${shot.name}` }, text);
    return h('li', { className: 'shot', 'data-kind': shot.kind, 'aria-current': String(current) },
      h('button', { type: 'button', className: 'shot-main', 'data-key': shot.id, onclick: () => select(shot.id) },
        h('span', { className: 'mono dim' }, String(i + 1).padStart(2, '0')),
        h('span', { className: 'name' }, shot.name || shot.id),
        h('span', { className: 'mono dim' }, `${(shot.duration_ms / 1000).toFixed(2)}s`),
        h('span', { className: 'sub-line' },
          h('span', { className: 'kind' }, KIND_CODE[shot.kind] || shot.kind),
          h('span', { className: 'state', 'data-state': state }, label))),
      current ? h('div', { className: 'shot-tools' },
        tool('Move up', 'Up', i === 0, () => moveShot(shot.id, -1)),
        tool('Move down', 'Down', i === all.length - 1, () => moveShot(shot.id, 1)),
        tool('Duplicate', 'Duplicate', false, () => duplicateShot(shot.id)),
        tool('Delete', 'Delete', false, () => deleteShot(shot.id))) : '');
  }));
  if (!all.length) list.append(h('li', { className: 'empty' }, store.project ? 'No shots yet. Add one, or let AI Plan write a storyboard.' : 'Create a project to start.'));
  if (focusKey) [...list.querySelectorAll('[data-key]')].find((el) => el.dataset.key === focusKey)?.focus();
}

const MEDIUMS = { local: 'Local 3D', video: 'AI video', image: 'AI image', website: 'Website', title: 'Title', media: 'Original media' };
function mediumOf(shot) {
  if (shot.kind === 'baku_3d' && ['gold', 'molten', 'fog'].includes(shot.template)) return 'title';
  return ({ website: 'website', gemini_image: 'image', gemini_veo: 'video', title_card: 'title', media: 'media' })[shot.kind] || 'local';
}
function needsScene(shot) {
  return wantsLocal(shot, store.project.prefer_local_3d) && (isCloud(shot) ||
    (shot.kind === 'baku_3d' && shot.template === 'world' && !shot.script_path && !shot.world && !shot.scene));
}

function paintConversion(shot) {
  const now = mediumOf(shot);
  const panel = $('shot-convert');
  const blank = needsScene(shot);
  const key = [store.project.id, shot.id, now, blank].join('/');
  if (panel.dataset.forShot !== key) {
    panel.hidden = true;
    panel.dataset.forShot = key;
    $('btn-convert').setAttribute('aria-expanded', 'false');
    $('btn-convert').textContent = 'Convert shot';
  }
  const choices = Object.entries(MEDIUMS).filter(([kind]) =>
    (kind !== now || (blank && isCloud(shot))) &&
    (kind !== 'local' || !blank || shot.alternatives?.some(alt => mediumOf(alt) === 'local')) &&
    (kind !== 'media' || shot.alternatives?.some(alt => mediumOf(alt) === kind)));
  const list = $('convert-methods');
  const version = choices.map(([key]) => key).join('/');
  if (list.dataset.version !== version) {
    list.dataset.version = version;
    list.replaceChildren(...choices.map(([to, label]) => {
      const btn = h('button', { type: 'button' }, label);
      btn.dataset.to = to;
      btn.dataset.op = '';
      btn.disabled = Boolean(store.busy);
      return btn;
    }));
  }
  $('shot-method').textContent = blank ? 'Local 3D · Needs setup' : now === 'local' ? RENDERERS[shot.kind] : MEDIUMS[now];
  $('btn-shot-direction').textContent = blank ? 'Build scene…' : 'Cinemify this shot…';
  $('btn-render-shot').hidden = blank;
  // Direct controls stay available for unrendered studio templates. Switching
  // a finished shot or directed set always goes through the conversion API.
  const method = $('shot-form').elements.kind;
  $('studio-method').hidden = !['baku_3d', 'bloodshot_3d'].includes(shot.kind) ||
    now !== 'local' || Boolean(shot.scene || shot.world || shot.video_path || shot.script_path || shot.bloodshot?.design);
  if (method.dataset.forShot !== key) {
    method.replaceChildren(new Option('Baku', 'baku_3d'), new Option('Bloodshot', 'bloodshot_3d'));
    method.dataset.forShot = key;
  }
}

function paintInspector() {
  const shot = viewShot(store.shotId);
  $('shot-form').hidden = !shot;
  $('inspector-empty').hidden = Boolean(shot);
  if (!shot) return;
  const form = $('shot-form');
  paintConversion(shot);
  form.elements.template.replaceChildren(...(TEMPLATES[shot.kind] || []).map((t) => new Option(t.replaceAll('_', ' '), t)));
  form.elements.cast.placeholder = (store.project.cast || []).map((m) => m.name).join(', ') || 'This video has no cast';
  const product = { ...PRODUCT_DEFAULTS, ...shot.bloodshot };
  fill(form, (name) => name.startsWith('bloodshot.') ? product[name.slice(10)] : name === 'scene' ? pretty(shot.scene) : (Array.isArray(shot[name]) ? shot[name].join(', ') : shot[name]));
  for (const el of form.querySelectorAll('[data-for]')) el.hidden = !el.dataset.for.split(' ').includes(shot.kind);
  $('product-settings').disabled = shot.kind !== 'bloodshot_3d';
  $('product-shape').hidden = shot.template !== 'product_turntable';
  if (shot.kind === 'gemini_veo') paintFirstFrame(shot);
  paintShotDirection(shot);
  const [state, label] = shotState(shot);
  $('inspector-id').textContent = shot.id;
  $('inspector-status').textContent = label;
  $('inspector-status').dataset.state = state;
  $('shot-error').hidden = !shot.last_error;
  $('shot-error').textContent = shot.last_error || '';
  const t = timing(shot.id);
  $('shot-tc').textContent = t ? `${t.start_tc} to ${t.end_tc}, ${t.frames} frames` : '';
}

function paintShotDirection(shot) {
  // Say why Render Shot will refuse without making the user open the shot controls.
  const local = wantsLocal(shot, store.project.prefer_local_3d);
  const studioLens = shot.kind === 'bloodshot_3d' && shot.bloodshot?.design;
  $('btn-optics').hidden = !studioLens && (!['baku_3d', 'blender_3d'].includes(shot.kind) || !(shot.world || shot.scene));
  $('btn-materials').hidden = $('btn-optics').hidden || shot.kind !== 'baku_3d' || !(shot.world || shot.scene?.materials?.length || shot.scene?.objects?.some(obj => obj.type === "model"));
  const shaderReady = (shot.kind === 'baku_3d' && Boolean(shot.world || shot.scene)) ||
    (shot.kind === 'bloodshot_3d' && Boolean(shot.bloodshot?.design || shot.world || shot.scene));
  $('btn-shader').hidden = !shaderReady;
  $('scene-controls').hidden = $('btn-optics').hidden && $('btn-materials').hidden && $('btn-shader').hidden;
  $('shot-scene-hint').hidden = !shot.world && !shot.scene && !shot.bloodshot;
  $('rejoin-set').hidden = !shot.world_pose;
  const issue = $('shot-local-issue');
  issue.textContent = [shot.local_issue, shot.world_pose && !shot.rejoin_world && !shot.reset_world && 'The previous edit preserved this shot’s starting pose. Rejoin the current set under Shared world & scene.', isCloud(shot) && local &&
    'This shot needs a local setup. Choose Build scene or Convert shot.'].filter(Boolean).join(' ');
  issue.hidden = !issue.textContent;
  const report = $('shot-render-notes');
  report.textContent = shot.render_notes && shot.kind.endsWith('_3d') ? 'Last render · ' + shot.render_notes : '';
  if (shot.video_path && isCloud(shot) && (shot.treatment || shot.direction ||
      (!shot.independent && (store.project.creative_direction || store.project.creative_bible)))) {
    report.textContent = 'Editing direction keeps your existing take. Render this shot again to use the latest notes.';
  }
  report.hidden = !report.textContent;
  const note = $('shot-local-note');
  note.classList.toggle('warn', isCloud(shot) && !local);
  note.textContent = !isCloud(shot) || local ? '' : 'This shot uses its provider, and charges may apply' + (shot.render_override === 'keep' && store.project.prefer_local_3d ? ' even with Prefer Local 3D on.' : '.');
  $('world-ids').replaceChildren(...(store.project.worlds || []).map((w) => h('option', { value: w.id })));
  let problem = '';
  try { readScene(shot.scene ?? null); } catch (e) { problem = e.message; }
  $('scene-error').textContent = problem;
  $('shot-form').elements.scene.setAttribute('aria-invalid', String(Boolean(problem)));
}

function paintFirstFrame(shot) {
  const select = $('video-reference');
  const refs = new Map([['', 'None · Text to video']]);
  const asset = (path, name) => {
    if (!/\.(png|jpe?g|webp)$/i.test(path || '') || refs.has(path)) return;
    const local = path.replaceAll('\\', '/');
    if (!/^(assets|renders)\//.test(local) && !local.includes('/' + store.project.id + '/assets/') &&
        !local.includes('/' + store.project.id + '/renders/')) return;
    refs.set(path, name || local.split('/').at(-1));
  };
  for (const clip of shots()) if (clip.id !== shot.id) asset(viewShot(clip.id).image_path, clip.name);
  function images(layers) {
    for (const layer of layers || []) {
      if (layer.type === 'image') asset(layer.path, layer.name);
      if (Array.isArray(layer.layers)) images(layer.layers);
    }
  }
  images(store.project.layers);
  asset(savedShot(shot.id).image_path);
  if (shot.image_path && !refs.has(shot.image_path)) refs.set(shot.image_path, shot.image_path.split(/[\\/]/).at(-1));
  const signature = JSON.stringify([...refs]);
  if (select.dataset.options !== signature) {
    select.replaceChildren(...[...refs].map(([path, name]) => h('option', { value: path, title: path }, name)));
    select.dataset.options = signature;
  }
  select.value = shot.image_path || '';
}

function slate(shot, note) {
  const brand = store.project.brand || {};
  const el = h('div', { className: 'slate' },
    h('p', { className: 'note' }, note),
    h('i'), h('strong', {}, shot.headline || shot.name || ''), h('span', {}, shot.subheadline || ''));
  el.style.setProperty('--slate-bg', brand.bg_color || '');
  el.style.setProperty('--slate-fg', brand.accent_color || '');
  el.style.setProperty('--slate-key', brand.primary_color || '');
  return el;
}

/** What the stage shows: candidate paths, newest first, and the text used when none can be played. */
function stageContent() {
  if (store.tab === 'master') return { paths: [exportPaths()[store.batchIndex] || exportsNow().master_mp4], empty: 'Use Export to make your first video or image sequence.' };
  if (store.tab === 'sheet') return { paths: [exportsNow().contact_sheet], empty: 'Your contact sheet will appear after export.' };
  const shot = viewShot(store.shotId);
  if (!shot) return { paths: [], empty: 'Add a shot to see it here.' };
  return { shot, paths: [store.shotOut[shot.id], shot.video_path, shot.image_path] };
}

function paintViewer() {
  const isConsole = store.tab === 'console';
  $('viewer').hidden = isConsole;
  $('console-panel').hidden = !isConsole;
  for (const tab of document.querySelectorAll('[role=tab]')) {
    const on = tab.dataset.tab === store.tab;
    tab.setAttribute('aria-selected', String(on));
    tab.tabIndex = on ? 0 : -1;
    if (on && !isConsole) $('viewer').setAttribute('aria-labelledby', tab.id);
  }
  if (isConsole) return;

  const pid = store.project?.id;
  const stage = $('stage');
  const f = store.project?.format;
  stage.style.setProperty('--ar', f?.width && f?.height ? String(f.width / f.height) : '');
  $('master-tools').hidden = store.tab !== 'master' || !store.project;
  if (store.tab === 'master' && store.project) paintDownloads(pid);

  if (!store.project) {
    stage.dataset.key = '';
    stage.replaceChildren(h('div', { className: 'empty' }, h('p', {}, 'No project open.'), h('button', { type: 'button', onclick: openNewProject }, 'New Project')));
    $('viewer-caption').textContent = '';
    return;
  }

  const { shot, paths, empty } = stageContent();
  const path = paths.find((p) => p && (isVideo(p) || isImage(p)) && mediaUrl(pid, p)) || '';
  const unservable = !path && paths.find(Boolean);
  const url = path && mediaUrl(pid, path);
  $('viewer-caption').textContent = path ? path.split(/[\\/]/).pop() : unservable ? `Outside the project folder, no preview: ${unservable}` : '';

  const fallback = (note) => (shot ? slate(shot, note) : h('p', { className: 'empty' }, empty || note));
  const key = url || JSON.stringify([store.tab, shot?.id, shot?.headline, shot?.subheadline, shot?.name, store.project.brand]);
  if (stage.dataset.key === key) return; // keeps a playing video running through repaints
  stage.dataset.key = key;
  if (!url) { stage.replaceChildren(fallback('Not rendered yet')); return; }
  const onerror = () => stage.replaceChildren(shot ? slate(shot, 'File could not be loaded') : h('p', { className: 'empty' }, 'This browser could not preview the file. Download it to open it on your computer.'));
  stage.replaceChildren(isVideo(path)
    ? loadVideo(h('video', { controls: true, playsInline: true, onerror, ontimeupdate: paintPlayhead }), url)
    : h('img', { src: url, alt: shot ? `Render of ${shot.name}` : store.tab === 'master' ? 'First frame of PNG sequence' : 'Contact sheet', onerror }));
}

function loadVideo(video, url) {
  video.src = url;
  return video;
}

function paintDownloads(pid) {
  const x = exportsNow();
  const files = exportPaths();
  if (store.batchIndex >= files.length) store.batchIndex = 0;
  const path = files[store.batchIndex] || '';
  const sequence = isImage(path);
  const format = sequence ? 'First PNG' : /\.mov$/i.test(path) ? 'MOV' : 'MP4';
  const links = [[format, path], ['FCPXML', x.fcpxml_path], ['EDL', x.edl_path]]
    .map(([label, path]) => [label, path, mediaUrl(pid, path)]).filter(([, , url]) => url)
    .map(([label, path, url]) => h('a', { href: url, download: path.split(/[\\/]/).pop() }, label));
  if (files.length > 1) {
    const picker = h('select', { 'aria-label': 'Export to preview and download' },
      ...files.map((file, i) => h('option', { value: String(i) }, (i + 1) + '. ' +
        (isImage(file) ? file.split('/').at(-2) + ' (PNG)' : file.split('/').at(-1)))));
    picker.value = String(store.batchIndex);
    picker.onchange = () => { store.batchIndex = Number(picker.value); paintViewer(); };
    links.unshift(picker);
  }
  if (sequence) links.push(h('span', { className: 'sequence' }, 'PNG sequence on this computer', h('code', {}, path.slice(0, path.lastIndexOf('/')))));
  $('downloads').replaceChildren(...links);
}

function paintTimeline() {
  const tl = store.timeline;
  const track = $('track');
  const total = tl?.total_frames || 0;
  $('tl-timecode').textContent = tl?.timecode || '00:00:00:00';
  $('tl-meta').textContent = total ? `${total} frames, ${(tl.total_ms / 1000).toFixed(2)}s at ${tl.fps} fps` : '';
  if (!total) { track.style.width = ''; track.replaceChildren(h('p', { className: 'empty' }, 'Shots appear here in sequence.')); return; }

  // Blocks stay proportional; the whole track widens until the shortest shot is readable.
  const room = $('track-scroll').clientWidth - 28;
  const shortest = Math.min(...tl.shots.map((t) => t.frames || total));
  const zoom = Math.min(8, Math.max(1, (92 * total) / (shortest * Math.max(room, 1))));
  track.style.width = `${zoom * 100}%`;
  const pct = (frame) => `${(frame / total) * 100}%`;

  const seconds = total / tl.fps;
  const step = [1, 2, 5, 10, 15, 30, 60, 300].find((s) => (room * zoom * s) / seconds >= 64) || 600;
  const nodes = [];
  for (let s = 0; s < seconds; s += step) {
    const tick = h('span', { className: 'tick' }, `${s}s`);
    tick.style.left = pct(s * tl.fps);
    nodes.push(tick);
  }
  const focused = track.contains(document.activeElement) ? document.activeElement.dataset.id : '';
  tl.shots.forEach((t, i) => {
    const shot = viewShot(t.id);
    if (!shot) return;
    const clip = h('button', { type: 'button', className: 'clip', 'data-id': t.id, 'data-kind': shot.kind, 'aria-pressed': String(t.id === store.shotId), title: `${shot.name}\n${t.start_tc} to ${t.end_tc}\n${t.frames} frames`, onclick: () => select(t.id) },
      h('span', { className: 'name' }, shot.name || t.id),
      h('span', { className: 'mono' }, t.start_tc),
      h('span', { className: 'mono' }, t.end_tc),
      h('span', { className: 'mono' }, `${t.frames}f`));
    clip.style.left = pct(t.start_frame);
    clip.style.width = pct(t.end_frame - t.start_frame);
    nodes.push(clip);
    if (i < tl.shots.length - 1) {
      const enters = viewShot(tl.shots[i + 1].id)?.transition;
      const cut = !['fade', 'punch', 'flash', 'through', 'flow'].includes(enters);
      const badge = h('span', { className: `xfade${cut ? ' cut' : ''}` }, cut ? 'cut' : enters);
      badge.style.left = pct(t.end_frame);
      nodes.push(badge);
    }
  });
  nodes.push(h('i', { className: 'playhead', id: 'playhead' }));
  track.replaceChildren(...nodes);
  if (focused) [...track.querySelectorAll('.clip')].find((c) => c.dataset.id === focused)?.focus();
  paintPlayhead();
}

function paintPlayhead() {
  const tl = store.timeline;
  const head = $('playhead');
  if (!head || !tl?.total_frames) return;
  const now = $('stage').querySelector('video')?.currentTime || 0;
  const t = timing(store.shotId);
  const frame = store.tab === 'master' ? now * tl.fps : (t?.start_frame || 0) + Math.min(now * tl.fps, t?.frames || 0);
  head.style.left = `${Math.min(1, frame / tl.total_frames) * 100}%`;
}

/* ---------- projects ---------- */

async function loadProjects() {
  store.projects = (await api('GET', '/api/projects')).projects || [];
  paintControls();
}

function openProject(res) {
  if ($('dlg-plan').open) $('dlg-plan').close();
  closeDirection(true);
  Object.assign(store, { project: res.project, directionScope: res.direction_scope, timeline: res.timeline || null, shotId: res.project.shots?.[0]?.id || '', shotDrafts: {}, projectDraft: {}, outputs: {}, shotOut: {}, batchIndex: 0, rev: Date.now() });
  history.replaceState(null, '', `#${encodeURIComponent(res.project.id)}`);
  $('director-form').reset();
  $('director-form').elements.model.setCustomValidity('');
  $('plan-form').elements.via.value = 'provider';
  $('plan-form').elements.shot_count.value = '0';
  $('plan-score-input').checked = true;
  $('transcript').replaceChildren(h('p', { className: 'dim' }, 'Ask for changes to pacing, copy, or shots. The Director works on the open project.'));
  if (store.tab !== 'console') store.tab = 'shot';
  paint();
}

async function loadProject(id) {
  const seq = ++store.loadSeq;
  const res = await api('GET', projectPath(id));
  if (seq === store.loadSeq) openProject(res);
}

/** Pending edits belong to the open project, so they are saved before it closes. */
async function leaveProject() {
  if (!hasDrafts()) return true;
  if (!store.busy && await job('Save edits', flush)) return true;
  return confirm('Your unsaved edits could not be saved right now. Discard them and continue?');
}

function openNewProject() {
  $('new-form').querySelector('[data-error]').hidden = true;
  $('dlg-new').showModal();
}

/* ---------- shots ---------- */

function select(id) {
  store.shotId = id;
  if (store.tab !== 'console') store.tab = 'shot';
  paint();
}

const putOrder = async (pid, order) => accept(pid, await api('PUT', projectPath(pid), { ...store.project, shots: order }));

const moveShot = (id, by) => job('Reorder shots', async (pid) => {
  await flush(pid);
  const order = [...shots()];
  const from = order.findIndex((s) => s.id === id);
  order.splice(from + by, 0, ...order.splice(from, 1));
  await putOrder(pid, order);
});

async function createShot(pid, body, afterId = '') {
  const before = new Set(shots().map((s) => s.id));
  accept(pid, await api('POST', projectPath(pid, '/shots'), body));
  if (store.project?.id !== pid) return;
  const made = shots().find((s) => !before.has(s.id));
  if (!made) return;
  store.shotId = made.id;
  const order = shots().filter((s) => s !== made);
  const at = order.findIndex((s) => s.id === afterId) + 1;
  if (at > 0 && at < order.length) { order.splice(at, 0, made); await putOrder(pid, order); }
}

const duplicateShot = (id) => job('Duplicate shot', async (pid) => {
  await flush(pid);
  const { id: _id, status, last_error, ...copy } = savedShot(id);
  // The copy keeps source files but must not point at the original's own output.
  if (copy.kind !== 'media') copy.video_path = '';
  if (copy.kind === 'gemini_image' || /first-frame-[^\\/]+$/.test(copy.image_path)) copy.image_path = '';
  if (/[\\/]renders[\\/][^\\/]+$/.test(copy.blend_path)) copy.blend_path = '';
  await createShot(pid, { ...copy, name: `${copy.name} copy` }, id);
});

const deleteShot = (id) => {
  if (!confirm(`Delete "${viewShot(id).name}"? This cannot be undone.`)) return;
  job('Delete shot', async (pid) => {
    const i = shots().findIndex((s) => s.id === id);
    const next = shots()[i + 1]?.id || shots()[i - 1]?.id || '';
    const res = await api('DELETE', shotPath(pid, id));
    if (store.shotId === id) store.shotId = next;
    accept(pid, res);
  });
};

const renderShot = () => {
  const id = store.shotId;
  const form = $('shot-form');
  if (!form.reportValidity()) return;
  return job(`Render ${viewShot(id).name}`, async (pid) => {
    await beforeGeneration(pid);
    const res = await api('POST', shotPath(pid, id, '/render'), { preview: $('preview-quality').checked });
    if (store.project?.id === pid) {
      store.rev = Date.now();
      if (res.ok !== false && res.output_path) store.shotOut[id] = res.output_path;
    }
    finish(pid, res, `Render ${id}`);
  }, { shotId: id });
};

/* ---------- jobs ---------- */

function newMedia(pid) {
  if (store.project?.id !== pid) return;
  store.rev = Date.now();
  store.batchIndex = 0;
  store.shotOut = {};
}

function localPreviewSelected() {
  return Boolean(store.project?.prefer_local_3d && $('preview-quality').checked);
}

const previewFilm = () => job('Local preview', async pid => {
  await flush(pid);
  const res = await api('POST', projectPath(pid, '/preview-film'), {});
  newMedia(pid);
  if (res.master_mp4 && store.project?.id === pid) store.tab = 'master';
  finish(pid, res, 'Local preview');
}, { poll: true });

const renderAll = () => job('Render all shots', async (pid) => {
  await beforeGeneration(pid);
  const { making } = await api('GET', projectPath(pid, '/estimate'));
  if (making && !confirm(`${making} Make everything now?`)) return;
  const res = await api('POST', projectPath(pid, '/render-all'), { preview: $('preview-quality').checked });
  newMedia(pid);
  if (res.master_mp4 && store.project?.id === pid) store.tab = 'master';
  finish(pid, res, 'Render all', res.master_mp4 && 'Some shots failed to render, so the master is incomplete.');
}, { poll: true });

/* ---------- shared Motion, output, canvas and provider panels ---------- */

// The browser hosts the Mac editor's local panels in same-origin iframes. A
// preview asks for a project clip by ID, never an arbitrary filesystem path.
let panel = null;
function closePanel() {
  if (!panel) return;
  clearTimeout(panel.timeout);
  panel.frame.remove();
  panel = null;
  $('dlg-editor').close();
}

function showPanel(kind) {
  if (panel || store.busy || !store.project) return;
  const motion = kind === 'motion';
  const name = { canvas: 'Canvas size', output: 'Export', providers: 'Providers', motion: 'Motion & layers' }[kind];
  const video = $('stage').querySelector('video');
  const cursorMS = Math.round((video?.currentTime || 0) * 1000);
  if (video && !video.paused) video.pause();
  return job(name, async pid => {
    await flush(pid);
    const fresh = await api('GET', projectPath(pid));
    accept(pid, fresh);
    const estimate = kind === 'output' ? await api('GET', projectPath(pid, '/estimate')) : {};
    if (store.project?.id !== pid) return;
    const { project, timeline } = fresh;
    const master = store.tab === 'master' && video;
    const clip = master
      ? timeline?.shots.find(t => t.start_ms <= cursorMS && t.end_ms > cursorMS) || timeline?.shots.at(-1)
      : timing(store.shotId);
    const headMS = master ? cursorMS : (clip?.start_ms || 0) + (store.tab === 'shot' ? cursorMS : 0);
    const frame = h('iframe', { src: motion ? '/motion/index.html' : '/output/index.html', title: name });
    const dialog = $('dlg-editor');
    dialog.className = kind;
    dialog.setAttribute('aria-label', name);
    $('panel-error').hidden = true;
    const p = panel = { pid, frame, kind, payload: { project, timeline, kind, selectedId: clip?.id || store.shotId, headMS,
      native: false, busy: false, providers: store.providers, opencodeReady: store.opencodeReady, ...estimate } };
    p.timeout = setTimeout(() => panelError(p, 'This editor did not load. Press Escape to close it and try again.'), 8000);
    dialog.append(frame);
    dialog.showModal();
    frame.focus();
  });
}

function editorAPI(p) {
  const child = p.frame.contentWindow;
  return p.kind === 'motion' ? child.CrimsonMotion : child.CrimsonOutput;
}
function panelError(p, message) {
  if (p !== panel) return;
  if (p.ready && editorAPI(p)?.receive) editorAPI(p).receive({ type: 'error', error: message });
  else {
    $('panel-error').replaceChildren(h('button', {
      type: 'button', onclick: () => { if (p.ready) $('panel-error').hidden = true; else closePanel(); },
    }, p.ready ? 'Dismiss' : 'Close'), message);
    $('panel-error').hidden = false;
  }
}

async function importImage(file) {
  if (file.size > 24 * 1024 * 1024) throw Error('Choose an image under 24 MB.');
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const canvas = document.createElement('canvas');
    const width = image.naturalWidth, height = image.naturalHeight;
    if (!width || !height) throw Error('The image has no dimensions.');
    const scale = Math.min(1, 4096 / Math.max(width, height));
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height);
    const png = canvas.toDataURL('image/png').split(',')[1];
    if (!png || png.length > 12000000) throw Error('Choose a smaller image. The PNG must be under 9 MB.');
    return { png, width: canvas.width, height: canvas.height, name: file.name };
  } finally { URL.revokeObjectURL(url); }
}

async function panelMessage(event) {
  const p = panel;
  if (!p || event.origin !== location.origin || event.source !== p.frame.contentWindow) return;
  const msg = event.data;
  if (!msg || p.pid !== store.project?.id) return;
  const host = editorAPI(p);
  if (msg.type === 'ready') {
    if (p.ready) return;
    clearTimeout(p.timeout);
    $('panel-error').hidden = true;
    host.open(structuredClone(p.payload));
    p.ready = true;
    return;
  }
  if (msg.type === 'cancel') { if (!store.busy) closePanel(); return; }
  if (!p.ready) return;
  // Model discovery may contact external providers. Run only on demand, and
  // keep both the requested model list and its errors in this panel instance.
  if (p.kind === 'providers' && msg.type === 'models') {
    if (p.findingModels) return;
    p.findingModels = true;
    let rows = [], error = '';
    try {
      const result = await api('POST', '/api/models');
      if (!Array.isArray(result)) throw Error('The server did not return a model list.');
      rows = result;
    } catch (e) { error = e.message; }
    finally { p.findingModels = false; }
    if (p === panel) host.onModels(rows, error);
    return;
  }
  if (p.kind === 'motion' && msg.type === 'preview') {
    let result;
    try { result = await api('POST', projectPath(p.pid, '/preview'), msg); }
    catch (e) { result = { error: e.message }; }
    if (p === panel) host.receive({ ...result, type: 'preview', id: msg.id });
    return;
  }
  if (p.kind === 'motion' && msg.type === 'pickImage') {
    $('motion-image').value = '';
    $('motion-image').click();
    return;
  }

  // Persist only the fields owned by this panel. A concurrently finished
  // render or a change in another panel stays on disk.
  if (store.busy) return;
  if (p.kind === 'output' && msg.type === 'resolve') { closePanel(); $('dlg-resolve').showModal(); return; }
  if (p.kind === 'output' && msg.type === 'reviewAt') {
    if (msg.project_id !== p.pid || !Number.isSafeInteger(msg.at_ms) || msg.at_ms < 0) return;
    const report = p.payload.project.exports?.reviews?.find(r =>
      (!msg.report || r.name === msg.report) && r.notes.some(n => n.at_ms === msg.at_ms));
    if (!report) return;
    // Two deliveries can have a note at the same time. Match the saved report
    // to its own video, even if the last thing previewed was a PNG sequence.
    const index = exportPaths().findIndex(path => isVideo(path) && mediaUrl(p.pid, path) && path.split(/[\\/]/).at(-1) === report.name);
    if (index < 0) { panelError(p, 'This movie is unavailable. Export the project again to review it.'); return; }
    store.batchIndex = index;
    closePanel();
    $('tab-master').click();
    const video = $('stage').querySelector('video');
    if (video) {
      const seek = () => { if (video.isConnected) video.currentTime = msg.at_ms / 1000; };
      if (video.readyState) seek();
      else video.addEventListener('loadedmetadata', seek, { once: true });
    }
    return;
  }
  if (p.kind === 'output' && ['last', 'sheet'].includes(msg.type)) {
    closePanel();
    $(msg.type === 'last' ? 'tab-master' : 'tab-sheet').click();
    return;
  }
  const exporting = p.kind === 'output' && ['export', 'draft'].includes(msg.type);
  const saved = await job(exporting ? 'Export' : 'Save changes', async pid => {
    const { project } = await api('GET', projectPath(pid));
    if (p.kind === 'motion' && msg.type === 'apply') {
      const old = p.payload.project;
      const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
      if (!same(project.layers, old.layers)) throw Error('The layers changed elsewhere. Reopen Motion to edit the latest version.');
      project.layers = msg.layers;
      for (const [id, edit] of Object.entries(msg.motions || {})) {
        const before = old.shots.find(c => c.id === id);
        const shot = project.shots.find(c => c.id === id);
        if (!before || !shot || !same(shot.motion, before.motion) || shot.motion_offset_ms !== before.motion_offset_ms) {
          throw Error('The clip changed elsewhere. Reopen Motion to edit the latest version.');
        }
        shot.motion = edit;
      }
    } else if (p.kind === 'canvas' && msg.type === 'canvas') {
      const { width, height, fps } = msg;
      if (![width, height].every(n => Number.isInteger(n) && n >= 64 && n <= 8192 && n % 2 === 0) ||
          width * height > 35389440 || !Number.isInteger(fps) || fps < 1 || fps > 240) {
        throw Error('Choose even dimensions up to 8192 × 4320 and 1–240 frames per second.');
      }
      const gcd = (a, b) => b ? gcd(b, a % b) : a;
      const n = gcd(width, height);
      const aspect = width * 9 === height * 21 ? '21:9' : (width / n) + ':' + (height / n);
      project.format = { ...project.format, width, height, fps, aspect };
    } else if (p.kind === 'providers' && msg.type === 'providers') {
      if (JSON.stringify(project.provider) !== JSON.stringify(p.payload.project.provider)) {
        throw Error('The models changed elsewhere. Reopen Providers to review the new settings.');
      }
      project.provider = msg.provider;
    } else if (p.kind === 'output' && (msg.type === 'save' || exporting)) {
      if (exporting && (project.updated_at_ms !== p.payload.project.updated_at_ms ||
          JSON.stringify(project.provider) !== JSON.stringify(p.payload.project.provider))) {
        throw Error('The project changed elsewhere. Reopen Export to review the new estimate.');
      }
      project.delivery = msg.delivery;
      project.presets = msg.presets;
    } else throw Error('Unrecognized editor action.');
    accept(pid, await api('PUT', projectPath(pid), project));
    closePanel();
    if (p.kind === 'providers') {
      const override = $('director-form').elements.model;
      override.value = '';
      override.setCustomValidity('');
      if ($('plan-form').elements.via.value !== 'device') $('plan-form').elements.via.value = 'provider';
      paintProvider();
    }
    if (p.kind === 'motion') {
      const clip = store.timeline?.shots?.find(t => msg.headMS >= t.start_ms && msg.headMS < t.end_ms);
      if (clip) select(clip.id);
    }
    if (p.kind === 'canvas') await loadProjects();
    if (exporting) {
      const deliveries = msg.deliveries?.length ? msg.deliveries : [msg.delivery];
      const res = await api('POST', projectPath(pid, '/assemble'), { deliveries, preview: msg.type === 'draft', make: true });
      newMedia(pid);
      if (res.ok !== false && res.master_mp4) store.tab = 'master';
      finish(pid, res, 'Export');
      await refetch(pid);
    }
  });
  if (!saved && p === panel) panelError(p, $('status-text').textContent);
}

function wirePanels() {
  addEventListener('message', event => {
    const p = panel;
    panelMessage(event).catch(err => { if (p) panelError(p, err.message); });
  });
  $('dlg-editor').addEventListener('cancel', e => {
    e.preventDefault();
    if (!panel || store.busy) return;
    const api = editorAPI(panel);
    if (panel.ready && api?.cancel) api.cancel();
    else closePanel();
  });
  $('motion-image').addEventListener('cancel', () => {
    if (panel?.kind === 'motion') editorAPI(panel).receive({ type: 'pickImage', path: '' });
  });
  $('motion-image').addEventListener('change', async e => {
    const p = panel;
    const file = e.target.files?.[0];
    if (p?.kind !== 'motion' || !file) return;
    try {
      const { png, width, height, name } = await importImage(file);
      if (panel !== p) return;
      const image = await api('POST', projectPath(p.pid, '/motion-image'), { png });
      if (panel === p) editorAPI(p).receive({ type: 'pickImage', path: image.path, width, height, name });
    } catch (err) { panelError(p, err.message); }
  });
  $('btn-assemble').onclick = $('btn-assemble-variant').onclick = () => showPanel('output');
  $('btn-motion').onclick = $('btn-layers').onclick = () => showPanel('motion');
  $('btn-canvas').onclick = $('btn-resize').onclick = () => showPanel('canvas');
  $('btn-providers').onclick = $('btn-project-providers').onclick = () => showPanel('providers');
}

const syncResolve = (body) => job('Sync Resolve', async (pid) => {
  await flush(pid);
  const res = await api('POST', projectPath(pid, '/resolve/sync'), body);
  finish(pid, res, 'Resolve');
  await refetch(pid);
  if (body.mode !== 'fcpxml' && res.resolve_connected === false) {
    log('Resolve', `Resolve is not connected, so nothing was synced. The timeline is ready to import by hand:\n${res.fcpxml_path || ''}\n${res.edl_path || ''}`, true);
    throw Object.assign(new Error('Resolve is not connected. FCPXML and EDL were exported.'), { logged: true });
  }
});

// As in story_length.blood, zero leaves a constraint to the planner.
function storyTime(value) {
  const text = value.trim().toLowerCase();
  if (!text || text === 'auto') return 0;
  const unit = /^(\d+(?:\.\d{1,3})?)\s*([hms]?)$/.exec(text);
  let seconds;
  if (unit) seconds = Number(unit[1]) * (unit[2] === 'h' ? 3600 : unit[2] === 'm' ? 60 : 1);
  else if (/^\d+:(?:[0-5]\d:)?[0-5]\d(?:\.\d{1,3})?$/.test(text)) {
    seconds = text.split(':').reduce((n, part) => n * 60 + Number(part), 0);
  } else return NaN;
  const ms = Math.round(seconds * 1000);
  return ms === 0 || (ms >= 1000 && ms <= 3600000) ? ms : NaN;
}

function storyClock(ms) {
  if (!ms) return '';
  const minutes = Math.floor(ms / 60000);
  const two = n => String(n).padStart(2, '0');
  const left = minutes < 60 ? minutes : Math.floor(minutes / 60) + ':' + two(minutes % 60);
  return left + ':' + two(Math.floor(ms / 1000) % 60) + (ms % 1000 ? '.' + String(ms % 1000).padStart(3, '0') : '');
}

const storyFields = { min_ms: 'story-min', target_ms: 'story-target', max_ms: 'story-max' };
// Mirror writer_parts. The server checks the quoted number again before
// starting any paid writing, including when a newer brief parser is running.
function writerParts(length = {}, count = 0, local = false) {
  const goal = length.target_ms || length.min_ms || 0;
  return local ? Math.max(1, Math.ceil(goal / 30000), Math.ceil((count || 0) / 8))
    : Math.max(1, Math.ceil(goal / 120000));
}

let durationRequest, inferredDuration = false;
function clearDurationRequest() {
  if (durationRequest) {
    clearTimeout(durationRequest.timer);
    durationRequest.controller.abort();
    durationRequest = null;
  }
  inferredDuration = false;
}

// Use the native parser for spoken time, without saving the form or sending
// it to a writer. A manually edited field always wins over an earlier reply.
function suggestDuration() {
  if (inferredDuration) $('story-target').value = '';
  clearDurationRequest();
  const brief = $('plan-form').elements.brief.value;
  if (!/\b(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)\b|\d\s*[smh:]/i.test(brief) ||
      Object.values(storyFields).some(id => storyTime($(id).value) !== 0)) return;
  const request = durationRequest = { controller: new AbortController() };
  request.timer = setTimeout(async () => {
    try {
      const info = await api('POST', '/api/plan-info', { brief }, request.controller.signal);
      if (durationRequest !== request || !$('dlg-plan').open) return;
      if (info.story_length?.target_ms) {
        inferredDuration = true;
        $('story-target').value = storyClock(info.story_length.target_ms);
      }
    } catch { /* Auto still works on submit. The server checks the request count. */ }
    finally {
      if (durationRequest === request) {
        durationRequest = null;
        readLength();
        paintCinemify();
      }
    }
  }, 180);
}

function showLength(length = {}) {
  clearDurationRequest();
  for (const [key, id] of Object.entries(storyFields)) $(id).value = storyClock(length?.[key]);
  suggestDuration();
  readLength();
  paintCinemify();
}

function deviceProblem() {
  const { site_use, brief, shot_count } = $('plan-form').elements;
  if (!store.deviceWriter) return 'The writer on this Mac is unavailable. Check Apple Intelligence and try again.';
  if (!brief.value.trim()) return 'Describe the film to make a local preview.';
  if (site_use.value === 'show') return 'Choose Tell the story for a local film. For a page tour, choose another planner.';
  const count = shot_count.valueAsNumber || 0;
  const target = storyTime($('story-target').value) || (count ? count * 5000 : 30000);
  const goal = Math.min(storyTime($('story-max').value) || 3600000, Math.max(storyTime($('story-min').value), target));
  if (goal > 120000 || count > 24) {
    return 'Write up to 2:00 and 24 shots at a time on this Mac. Choose a shorter section.';
  }
  if (goal < 2000 || (count && (goal < count * 2000 || goal > count * 8000))) {
    return 'Allow 2 to 8 seconds per local shot. Adjust the duration or use Auto for shots.';
  }
  return '';
}

function providerPreviewSelected() {
  const { via, prefer_local_3d } = $('plan-form').elements;
  return prefer_local_3d.checked && ['provider', 'opencode'].includes(via.value);
}

function previewWriterProblem() {
  const { via } = $('plan-form').elements;
  if (via.value === 'opencode') return store.opencodeReady ? '' : 'Connect OpenCode to write a preview.';
  const planner = textPlanner();
  return planner.missing ? 'Connect ' + providerName(planner.id) + ' in Providers to write a preview.' : '';
}

function readLength(report = false, savingOnly = false) {
  const { via, shot_count, prefer_local_3d } = $('plan-form').elements;
  const error = $('plan-error'), hint = $('plan-hint');
  error.hidden = true;
  for (const input of $('plan-form').querySelectorAll('[aria-invalid]')) input.removeAttribute('aria-invalid');
  const length = {};
  for (const [key, id] of Object.entries(storyFields)) length[key] = storyTime($(id).value);
  const { min_ms, target_ms, max_ms } = length;
  const auto = Object.values(length).every(n => n === 0);
  const presets = [...$('duration-presets').children];
  const match = target_ms && presets.find(button => Number(button.dataset.ms) === target_ms);
  const preset = auto ? '0' : match ? match.dataset.ms : 'custom';
  for (const button of presets) button.setAttribute('aria-pressed', String(button.dataset.ms === preset));

  // Match story_parts and check_story_request. A maximum alone is just a ceiling.
  const goal = target_ms || min_ms || 0;
  const sections = Math.max(1, Math.ceil(goal / 120000));
  const requests = writerParts(length, shot_count.valueAsNumber, prefer_local_3d.checked);
  const device = via.value === 'device', offline = via.value === 'template';
  const preview = providerPreviewSelected();
  const problem = device ? deviceProblem() : preview && previewWriterProblem();
  hint.classList.toggle('warn', Boolean(problem || (!offline && !device && requests > 1)));
  hint.textContent = problem || (durationRequest ? 'Checking the running time…' :
    device ? 'Write and render a preview MP4 on this Mac. No provider charges.' :
    offline ? 'The free template creates a timed outline offline.' :
    preview ? 'Up to ' + requests + ' text request' + (requests === 1 ? '' : 's') + '. Writing may cost money. Video renders here.' :
    requests > 1 ? 'This plan uses ' + requests + ' requests. Provider charges may apply.' :
    'Aim for at least 5 seconds per shot.');

  function invalid(input, message) {
    if (report) {
      error.textContent = message;
      error.hidden = false;
      input.setAttribute('aria-invalid', 'true');
      input.focus();
    }
    return null;
  }
  for (const [key, id] of Object.entries(storyFields)) {
    if (!Number.isFinite(length[key])) return invalid($(id), 'Use a duration from 1 second to 1 hour, or leave it blank.');
  }
  if (max_ms && min_ms > max_ms) return invalid($('story-max'), 'Maximum must be at least as long as minimum.');
  if (target_ms && (target_ms < min_ms || (max_ms && target_ms > max_ms))) {
    return invalid($('story-target'), 'Choose a target within the duration range.');
  }
  const low = Math.max(sections, Math.ceil(goal / 12000)), high = Math.max(80, sections * 60);
  const count = shot_count.valueAsNumber;
  if (!savingOnly && count && (count < low || count > high)) {
    return invalid(shot_count, 'Choose between ' + low + ' and ' + high + ' shots for this duration, or enter 0 for Auto.');
  }
  return length;
}

// A suggestion belongs only to this open dialog. Neither previewing it nor
// adding it to the text field should save drafts or replace any shots.
let suggestion = null;

function textPlanner() {
  const settings = store.project?.provider || {};
  const id = settings.active || 'gemini';
  const model = settings[id === 'gemini' ? 'gemini_text_model' : id + '_model'];
  const info = store.providers.find(p => p.id === id);
  return { id, provider: [providerName(id), model].filter(Boolean).join(' · '), missing: Boolean(info && info.status !== 'ready') };
}

function refreshSiteChoice(edited = false) {
  const { brief, site_use } = $('plan-form').elements;
  const row = $('site-mode');
  // Only a disclosure hint. The server owns URL parsing and tour intent.
  const link = brief.value.match(/\b(?:https?:\/\/[^\s]+|(?:[\w-]+\.)+[a-z]{2,}(?:\/\S*)?)/i)?.[0] || '';
  if (!link || (edited && row.dataset.link !== link)) site_use.value = '';
  row.dataset.link = link;
  row.hidden = !link;
  $('site-help').textContent = site_use.value === 'show' ? 'Allow shots of the linked pages.'
    : site_use.value === 'story' ? 'Use the site for research. Keep the pages off screen.'
      : 'Ads and stories use the content. Ask for a page tour to show the website.';
}

function paintCinemify() {
  const { brief, style, via, prefer_local_3d } = $('plan-form').elements;
  const { id, provider, missing } = textPlanner();
  const device = via.value === 'device';
  const showDevice = store.deviceWriter && prefer_local_3d.checked;
  const option = via.querySelector('[value=device]');
  if (showDevice && !option) via.add(new Option('On this Mac · $0', 'device'));
  if (!showDevice && !device) option?.remove();
  const preview = providerPreviewSelected();
  $('cinemify').hidden = device;
  $('plan-shots').textContent = device ? 'Make local preview' : preview ? 'Board only' : 'Plan Shots';
  $('plan-shots').classList.toggle('primary', !preview);
  $('plan-preview').hidden = !preview;
  for (const button of $('duration-presets').children) button.disabled = device && Number(button.dataset.ms) > 120000;
  const imported = store.project?.audio_track || store.project?.audio_clips?.some(c => c.path && !c.render_key && !c.local_draft);
  $('plan-score').hidden = !(device || preview) || Boolean(imported);
  $('local-3d-help').textContent = device
    ? ($('site-mode').hidden ? '' : 'Links are read online for research. ') + 'Choose another planner to turn off local 3D.'
    : showDevice ? 'Choose On this Mac in Planner for a $0 film preview.'
    : 'Use local renders where possible. Generated shots in the plan wait for a local setup, or for you to choose Keep current method.';
  const offline = via.value === 'template' || device;
  const action = $('cinemify-request');
  const reviewing = Boolean(suggestion?.ready);
  const pending = suggestion && !reviewing;
  action.hidden = Boolean(suggestion);
  $('cinemify-stop').hidden = !pending;
  action.disabled = Boolean(store.busy || suggestion || offline || missing || !brief.value.trim());
  const hint = $('cinemify-hint');
  const message = reviewing ? 'Review and edit the suggestion before adding it.' :
    pending ? 'Waiting for ' + providerName(id) + '. Charges may still apply if you stop waiting.' :
    offline ? 'Cinemify is unavailable with the offline template.' :
    missing ? 'Connect ' + providerName(id) + ' in Providers to use Cinemify.' :
    provider + ' · 1 text request. Charges may apply.';
  if (hint.textContent !== message) hint.textContent = message;
  $('cinemify-review').hidden = !reviewing;
  $('cinemify-add').disabled = !reviewing || !$('cinemify-direction').value.trim();
  // Keep the source intact until the user accepts or discards the addition.
  brief.readOnly = style.readOnly = Boolean(suggestion);
  via.disabled = $('story-length').disabled = Boolean(suggestion);
  prefer_local_3d.disabled = Boolean(suggestion || device);
  $('save-duration').disabled = Boolean(store.busy || suggestion || durationRequest);
  $('plan-shots').disabled = $('save-duration').disabled || Boolean(device && deviceProblem());
  $('plan-preview').disabled = !preview || $('save-duration').disabled || !brief.value.trim() || Boolean(previewWriterProblem());
}

function clearSuggestion() {
  suggestion?.controller.abort();
  suggestion = null;
  $('cinemify-direction').value = '';
  $('cinemify-why').textContent = '';
  $('cinemify-error').hidden = true;
  paintCinemify();
}

async function cinemifyBrief() {
  const dialog = $('dlg-plan');
  const { brief, style, via, prefer_local_3d } = $('plan-form').elements;
  const pid = store.project?.id;
  if (!dialog.open || !pid || suggestion || store.busy || via.value === 'template' || via.value === 'device' || $('cinemify-request').disabled) return;
  const story_length = readLength(true, true);
  if (!story_length || !brief.value.trim()) return;
  const body = { brief: brief.value, style: style.value, story_length, prefer_local_3d: prefer_local_3d.checked };
  if ($('plan-form').elements.site_use.value || store.project.site_use) body.site_use = $('plan-form').elements.site_use.value;
  const aspect = store.projectDraft['format.aspect'];
  const reviewed = JSON.stringify(store.project.provider);
  const request = { controller: new AbortController() };
  const active = () => suggestion === request && dialog.open && store.project?.id === pid;
  suggestion = request;
  $('cinemify-error').hidden = true;
  paintCinemify();
  try {
    // Check the saved route before the one billable request. beforeGeneration
    // also flushes drafts, which a read-only preview must leave alone.
    const fresh = await api('GET', projectPath(pid), undefined, request.controller.signal);
    if (!active()) return;
    if (JSON.stringify(fresh.project.provider) !== reviewed) {
      accept(pid, fresh);
      throw Error('The providers changed in another window. Review the updated model before retrying.');
    }
    if (aspect && aspect !== fresh.project.format.aspect) {
      body.aspect = reshape(fresh.project.format, aspect).aspect;
    }
    const { direction, why } = await api('POST', projectPath(pid, '/cinemify'), body, request.controller.signal);
    if (!active()) return;
    if (typeof direction !== 'string' || !direction.trim()) throw Error('The provider returned no suggestion.');
    $('cinemify-direction').value = direction.trim();
    $('cinemify-why').textContent = typeof why === 'string' ? why.trim() : '';
    request.ready = true;
    paintCinemify();
    $('cinemify-direction').focus();
  } catch (err) {
    if (!active()) return;
    clearSuggestion();
    $('cinemify-error').textContent = err.message;
    $('cinemify-error').hidden = false;
  }
}

/* ---------- Cinemify Storyboard ---------- */

// One open dialog: { project, shotId, worlds, request }. `project` is the version
// the form was filled from, so a save or review never lands on newer edits unseen.
// `request` holds the preview call, then its reply while the user reviews it.
let direction = null;

const directionFields = () => [...$('direction-form').elements].filter(el => el.name);
const fieldText = el => el.type === 'checkbox' ? String(el.checked) : el.value;
function savedText(project, el) {
  const saved = getPath(project, el.name);
  return el.type === 'checkbox' ? String(saved === true) : String(saved || (el.name === 'render_3d.quality' ? 'auto' : ''));
}
const isEdited = el => fieldText(el) !== savedText(direction.project, el);

/** Loads the newest project into the form. Fields the user has edited keep their text. */
function rebaseDirection() {
  const kept = new Map(directionFields().filter(isEdited).map(el => [el.name, fieldText(el)]));
  const worlds = new Map(direction.worlds.filter(w => w.edited()).map(w => [w.world.id, w.input.value]));
  fillDirection(kept, worlds);
}

function fillDirection(kept = new Map(), worldText = new Map()) {
  const project = direction.project = store.project;
  direction.scope = store.directionScope;
  $('direction-manual').checked = false;
  const fields = new Map(directionFields().map(el => [el.name, el]));
  fill($('direction-form'), name => kept.get(name) ?? savedText(project, fields.get(name)));
  direction.worlds = worldEditors($('world-list'), project.worlds);
  for (const w of direction.worlds) if (worldText.has(w.world.id)) w.input.value = worldText.get(w.world.id);
  $('direction-worlds').hidden = !direction.worlds.length;
}

function worldEditors(box, worlds) {
  const rows = (Array.isArray(worlds) ? worlds : []).map(world => {
    const input = h('textarea', { className: 'mono', rows: 6, spellcheck: false, value: pretty(world.scene) });
    const original = input.value;
    const edited = () => input.value !== original;
    return { world, input, edited, read: () => edited() ? { ...world, scene: readScene(input.value, `World “${world.id}”`) } : world };
  });
  box.replaceChildren(...rows.map(({ world, input }) =>
    h('label', {}, [world.id, RENDERERS[world.renderer] || world.renderer].filter(Boolean).join(' · '), input)));
  return rows;
}

/** Everything both endpoints take. Throws with the field to fix. */
function directionBody() {
  const { project, shotId } = direction;
  const { elements } = $('direction-form');
  const render_3d = { samples: 0, long_edge: 0, fps: 0, ...project.render_3d,
    quality: elements['render_3d.quality'].value, review: Number(elements['render_3d.review'].value) };
  if (render_3d.quality === 'custom') {
    for (const [key, low, high, label] of [['samples', 1, 1024, 'samples'], ['long_edge', 64, 8192, 'pixels on the long edge'], ['fps', 1, 120, 'frames per second']]) {
      const input = elements['render_3d.' + key];
      const n = Number(input.value);
      if (input.validity.badInput || !Number.isInteger(n) || (n !== 0 && (n < low || n > high))) {
        throw Object.assign(Error(`Use ${low} to ${high} ${label}, or leave it blank for Auto.`), { input });
      }
      render_3d[key] = n;
    }
  }
  return {
    updated_at_ms: project.updated_at_ms, creative_direction: elements.creative_direction.value,
    creative_bible: elements.creative_bible.value, prefer_local_3d: elements.prefer_local_3d.checked, render_3d,
    include_references: $('direction-references').checked, include_frames: Boolean(shotId && $('direction-frames').checked), shot_id: shotId, instruction: shotId ? $('direction-instruction').value.trim() : '',
  };
}

function directionError(err) {
  for (const el of $('direction-form').querySelectorAll('[aria-invalid]')) el.removeAttribute('aria-invalid');
  $('direction-error').hidden = !err;
  $('direction-error').textContent = err?.message || '';
  if (!err?.input) return;
  for (let el = err.input.closest('details'); el; el = el.parentElement.closest('details')) el.open = true;
  err.input.setAttribute('aria-invalid', 'true');
  err.input.focus();
}

function paintDirection() {
  if (!direction) return;
  const { shotId, request } = direction;
  const { elements } = $('direction-form');
  const { id, provider, missing } = textPlanner();
  const busy = Boolean(store.busy);
  const reviewing = Boolean(request?.preview);
  const pending = Boolean(request && !reviewing);
  const shot = shotId && savedShot(shotId);
  $('direction-title').textContent = shotId ? `Cinemify ${shot?.name || 'shot'}` : 'Cinemify Storyboard';
  $('direction-intro').textContent = reviewing ? 'Edit anything below. Nothing changes until you apply it, and your original prompts stay.' :
    shotId ? 'Describe a change to this shot. Shared set changes can carry into later angles.' :
    'Describe the film. Review its creative bible and each shot before applying changes. Your original prompts stay.';
  $('direction-setup').hidden = $('direction-actions').hidden = reviewing;
  $('direction-setup').disabled = pending || busy;
  const scope = !shotId && direction.scope;
  $('direction-manual-row').hidden = !scope?.manual;
  $('direction-manual-label').textContent = scope?.manual ?
    `Include ${scope.manual} hand-edited shot${scope.manual === 1 ? '' : 's'} this time` : '';
  const manual = scope?.manual && $('direction-manual').checked;
  const total = scope && scope.automatic + (manual ? scope.manual : 0);
  const passes = scope && (manual ? scope.with_manual : scope.requests);
  const plan = passes ? `${total ? total === 1 ? '1 shot' : total + ' shots' : 'Bible only'} · ${passes} writing request${passes === 1 ? '' : 's'}` :
    'One or more text requests, depending on board length';
  $('direction-board').hidden = Boolean(shotId);
  $('direction-change').hidden = !shotId;
  const custom = elements['render_3d.quality'].value === 'custom';
  $('direction-custom').hidden = $('direction-custom').disabled = !custom;
  const quality = elements['render_3d.quality'].value;
  const mode = {
    auto: 'Full-size export with fewer samples on generated scenes. Choose Final for finer detail.',
    draft: 'Check timing and composition at up to 640 px and 8 fps.',
    preview: 'Review lighting and motion at up to 1280 px and 24 fps.',
    final: 'Use the full canvas and project frame rate. Allow extra render time.',
    custom: 'Leave fields blank for Auto. Bloodshot supports up to 64 samples.'
  }[quality];
  const review = Number(elements['render_3d.review'].value);
  const check = review === 2 ? 'Refine can adjust framing or exposure once when requested.' :
    review === 1 ? 'Inspect reports local scene checks without changing the shot.' : 'Checks run on this computer.';
  const draft = $('preview-quality').checked && !['draft', 'preview'].includes(quality);
  $('direction-quality-hint').textContent = [mode, check, draft && 'Preview quality is on in the toolbar. Turn it off for these settings.'].filter(Boolean).join(' ');
  $('direction-local-help').textContent = elements.prefer_local_3d.checked
    ? 'Shots without a local setup pause. Choose “Keep current method” on a shot to allow its provider. Generate audio separately.'
    : 'Generated shots keep using their provider. Accepted local setups are saved for when you turn this on.';
  const canReview = Boolean(shot?.video_path);
  $('direction-take').hidden = !canReview;
  $('direction-frames').disabled = !canReview;
  $('direction-frames-label').textContent = `Share 3 frames of this take with ${providerName(id)} for a visual review`;
  const reviewTake = canReview && $('direction-frames').checked;
  const needsSetup = shot && wantsLocal(shot, elements.prefer_local_3d.checked) && (isCloud(shot) || shot.local_issue);
  $('direction-references-label').textContent = `Share reference images with ${providerName(id)}`;

  const action = $('direction-request');
  action.textContent = reviewTake ? 'Review this take' : needsSetup ? 'Suggest local setup' : shotId ? 'Suggest this change' : 'Cinemify Storyboard';
  action.hidden = pending;
  $('direction-stop').hidden = !pending;
  const wanting = shotId ? !reviewTake && !needsSetup && !$('direction-instruction').value.trim() && 'Describe the change first.' :
    !elements.creative_direction.value.trim() && 'Describe your vision first.';
  action.disabled = Boolean(busy || request || missing || wanting);
  const hint = pending ? `Waiting for ${providerName(id)}. Charges may still apply if you stop waiting.` :
    missing ? `Connect ${providerName(id)} in Providers to use Cinemify. You can still edit and save by hand.` :
    wanting || (reviewTake ? `${provider} · One request with 3 frames. Charges may apply. You review the changes first.` :
      `${provider} · ${shotId ? 'One writing request' : plan}. Charges may apply. No media is made.`);
  if ($('direction-hint').textContent !== hint) $('direction-hint').textContent = hint;

  $('direction-review').hidden = $('direction-discard').hidden = $('direction-apply').hidden = !reviewing;
  $('direction-cancel').hidden = reviewing;
  $('direction-save').hidden = reviewing || Boolean(shotId);
  $('direction-cancel').disabled = $('direction-discard').disabled = $('direction-apply').disabled = busy;
  $('direction-save').disabled = busy || pending;
  if (reviewing) {
    const count = request.rows.filter(row => row.apply.checked).length;
    $('direction-review').disabled = busy;
    $('direction-apply').disabled = busy || (!count && $('review-look').hidden);
    $('direction-apply').textContent = count ? `Apply to ${count} shot${count === 1 ? '' : 's'}` : 'Apply shared look only';
  }
}

async function openDirection(shotId = '') {
  if (direction || store.busy || !store.project) return;
  let pid;
  // Review the saved board, including edits still pending in the inspector.
  const ready = await job('Open Cinemify', async id => {
    pid = id;
    await flush(id);
    await refetch(id);
  });
  if (!ready || direction || store.project?.id !== pid || (shotId && !savedShot(shotId))) return;
  direction = { project: store.project, shotId, worlds: [], request: null };
  $('direction-instruction').value = '';
  $('direction-references').checked = false;
  $('direction-frames').checked = false;
  directionError();
  fillDirection();
  paintDirection();
  $('dlg-direction').showModal();
  (shotId ? $('direction-instruction') : $('direction-form').elements.creative_direction).focus();
}

function closeDirection(force = false) {
  if (!direction) return;
  if (!force) {
    if (store.busy) return;
    const edited = directionFields().some(isEdited) || direction.worlds.some(w => w.edited()) || $('direction-instruction').value.trim();
    if (direction.request?.preview ? !confirm('Discard this review? Its text requests have already been sent.')
      : edited && !confirm('Discard your unsaved direction?')) return;
  }
  direction.request?.controller.abort();
  direction = null;
  $('dlg-direction').close();
}

function clearReview() {
  if (!direction) return;
  direction.request?.controller.abort();
  direction.request = null;
  $('review-shots').replaceChildren();
  rebaseDirection();
  paintDirection();
}

/** One proposed shot. `read` returns the whole proposal with only the edited fields replaced. */
function reviewShot(item, prefer) {
  const shot = savedShot(item.id) || {};
  const index = shots().indexOf(shot);
  const name = shot.name || item.id;
  const apply = h('input', { type: 'checkbox', checked: true, 'aria-label': `Apply to ${name}` });
  const treatment = h('textarea', { rows: 3, value: item.treatment || '' });
  const proposed = item.renderer || '';
  const renderer = h('select', {}, h('option', { value: '' }, `Unchanged (${RENDERERS[shot.kind] || KIND_CODE[shot.kind] || 'current method'})`),
    ...Object.entries(RENDERERS).filter(([id]) => id !== 'blender_3d' || shot.kind === id || proposed === id).map(([value, label]) => h('option', { value }, label)));
  if (proposed && !RENDERERS[proposed]) renderer.append(h('option', { value: proposed }, proposed));
  renderer.value = proposed;
  const world = h('input', { className: 'mono', value: item.world || '', spellcheck: false });
  const reset = h('input', { type: 'checkbox', checked: item.reset_world === true });
  // Bloodshot keeps its scene in its own settings. The other two share one format.
  const engine = proposed || shot.kind;
  const slot = kind => kind === 'bloodshot_3d' ? 'bloodshot' : 'scene';
  const scene = h('textarea', { className: 'mono', rows: 8, spellcheck: false, value: pretty(item[slot(engine)]) });
  const sceneText = scene.value;
  const note = h('p', { className: 'hint' });
  const fields = h('fieldset', { className: 'plain', 'aria-label': name },
    h('label', {}, 'Treatment', treatment),
    shot.direction ? h('p', { className: 'hint' }, `Your direction takes precedence: ${shot.direction}`) : '',
    h('label', {}, 'Renderer', renderer), note,
    item.limitation ? h('p', { className: 'hint warn' }, `Limitation: ${item.limitation}`) : '',
    h('details', { className: 'more' }, h('summary', {}, 'Shared world & scene'),
      h('label', {}, 'Shared world ID', world),
      h('label', { className: 'check' }, reset, ' Start the world fresh here'),
      h('label', {}, 'Scene JSON', scene)));
  function paintRow() {
    fields.disabled = !apply.checked;
    const keep = shot.render_override === 'keep';
    const cloud = isCloud(shot);
    const local = wantsLocal(shot, prefer);
    const swapped = renderer.value !== proposed;
    const route = !apply.checked ? (cloud && local ? 'Skipped. This shot will not render until it has a local setup or you choose Keep current method.' : '') :
      keep ? 'Set to Keep current method, so its renderer stays.' + (cloud ? ' Provider charges may apply.' : '') :
      !cloud ? '' :
      !local ? (renderer.value ? 'Saved for when Prefer Local 3D is on. ' : '') + 'This shot uses its provider for now, and charges may apply.' :
      renderer.value ? 'Replaces the generated shot with a local render.' : 'Without a local renderer, this shot will not render while local 3D is on.';
    note.textContent = [route, apply.checked && swapped && (item.scene || item.bloodshot || item.world) &&
      `The suggested scene was made for ${RENDERERS[engine] || 'another renderer'} and will not be used.`].filter(Boolean).join(' ');
    note.classList.toggle('warn', swapped || (cloud && (keep || !local || !renderer.value || !apply.checked)));
  }
  apply.onchange = () => { paintRow(); paintDirection(); };
  renderer.onchange = paintRow;
  paintRow();
  const row = h('li', { 'data-id': item.id },
    h('div', { className: 'review-head' }, index < 0 ? '' : h('span', { className: 'mono dim' }, String(index + 1).padStart(2, '0')),
      h('strong', {}, name), h('label', { className: 'check' }, apply, ' Apply')),
    shot.prompt ? h('details', { className: 'more' }, h('summary', {}, 'Original prompt'), h('p', { className: 'review-prompt' }, shot.prompt)) : '', fields);
  function read() {
    if (!apply.checked) return item;
    const next = { ...item, treatment: treatment.value, world: world.value.trim(), reset_world: reset.checked };
    let edited;
    if (scene.value !== sceneText) {
      try { edited = readScene(scene.value, `Scene JSON for “${name}”`); } catch (e) { throw Object.assign(e, { input: scene }); }
    }
    next.renderer = renderer.value;
    if (next.treatment !== (item.treatment || '') || next.world !== (item.world || '') ||
        next.reset_world !== Boolean(item.reset_world) || next.renderer !== proposed || edited !== undefined) next.manual = true;
    const chosen = renderer.value;
    if (!chosen) return Object.assign(next, { template: '', world: '', reset_world: false, scene: null, bloodshot: null });
    if (chosen !== engine) {
      // Scenes and worlds belong to one renderer. Carry over only what the user rewrote.
      Object.assign(next, { scene: null, bloodshot: null, world: next.world === (item.world || '') ? '' : next.world });
    }
    if (edited !== undefined) next[slot(chosen)] = edited;
    if (chosen !== engine) {
      const templates = TEMPLATES[renderer.value] || [''];
      next.template = templates.includes('directed') ? 'directed' : templates[0];
      if (chosen === 'bloodshot_3d') {
        next.bloodshot ??= { ...PRODUCT_DEFAULTS };
        next.world = '';
        next.reset_world = false;
      } else if (!next.scene && !next.world) {
        throw Object.assign(Error('Give “' + name + '” a scene or shared world for ' + RENDERERS[chosen] + '.'), { input: scene });
      }
      next.limitation = '';
    }
    return next;
  }
  return { id: item.id, apply, row, treatment, read };
}

function showReview(request, preview) {
  const { body } = request;
  const bible = typeof preview.bible === 'string' ? preview.bible : body.creative_bible;
  $('direction-bible').value = bible;
  // A single-shot change normally keeps the shared look. Show it only if it moved.
  $('review-look').hidden = Boolean(body.shot_id) && bible === body.creative_bible;
  request.rows = preview.shots.map(item => reviewShot(item, body.prefer_local_3d));
  $('review-shots').replaceChildren(...request.rows.map(r => r.row));
  const current = body.shot_id && savedShot(body.shot_id);
  $('review-scope').hidden = !current || !(affectsLaterShot(current.id, current.world) ||
    (wantsLocal(current, body.prefer_local_3d) && affectsLaterShot(current.id, preview.shots[0]?.world)));
  $('review-only-here').checked = Boolean(preview.only_here);
  request.worlds = worldEditors($('review-world-list'), preview.worlds);
  $('review-worlds').hidden = !request.worlds.length;
  const left = body.shot_id ? 0 : Math.max(0, shots().length - preview.shots.length);
  $('review-note').textContent = [!preview.shots.length && 'No shot changes were suggested.',
    left && `${left} shot${left === 1 ? ' is' : 's are'} kept out of whole-board changes.`].filter(Boolean).join(' ');
  request.preview = preview;
  if (preview.log) log('Cinemify', preview.log);
  paintDirection();
  $('dlg-direction').scrollTop = 0;
  ($('review-look').hidden ? request.rows[0]?.treatment : $('direction-bible'))?.focus();
}

async function requestDirection() {
  paintDirection();
  if (!direction || $('direction-request').disabled) return;
  const opened = direction;
  const pid = opened.project.id;
  directionError();
  let body;
  try {
    body = directionBody();
    const world = opened.worlds.find(w => w.edited());
    if (world) throw Object.assign(Error('Save your shared world edits before asking for a review.'), { input: world.input });
  } catch (err) { directionError(err); return; }
  if (!opened.shotId && opened.scope?.manual && $('direction-manual').checked) body.include_manual = true;
  $('direction-manual').checked = false;
  const request = opened.request = { controller: new AbortController(), body };
  // Sharing a take is consent for one request, even if it fails or is discarded.
  $('direction-frames').checked = false;
  const active = () => direction === opened && opened.request === request && store.project?.id === pid;
  paintDirection();
  try {
    // The review must describe the board and provider the user is looking at.
    const fresh = await api('GET', projectPath(pid), undefined, request.controller.signal);
    if (!active()) return;
    if (fresh.project.updated_at_ms !== body.updated_at_ms || JSON.stringify(fresh.project.provider) !== JSON.stringify(opened.project.provider)) {
      accept(pid, fresh);
      throw Error('The project or its providers changed in another window. The latest version is loaded and your edits are still here. Review them, then try again.');
    }
    const preview = await api('POST', projectPath(pid, '/cinemify-storyboard'), body, request.controller.signal);
    if (!active()) return;
    if (Boolean(preview.include_manual) !== Boolean(body.include_manual)) throw Error('The returned review has a different scope. Request a new review.');
    if (!Array.isArray(preview.shots) || !preview.shots.every(s => typeof s?.id === 'string')) throw Error('The provider returned no storyboard to review.');
    showReview(request, preview);
  } catch (err) {
    if (!active()) return;
    if (err.log) log('Cinemify', err.log, true);
    clearReview();
    directionError(err);
  }
}

async function sendDirection(label, body, worlds) {
  const opened = direction;
  directionError();
  const saved = await job(label, async pid => {
    const res = await api('POST', projectPath(pid, '/direction'), worlds ? { ...body, worlds } : body);
    finish(pid, res, label);
  });
  if (direction !== opened) return;
  if (saved) { closeDirection(true); return; }
  const err = Error($('status-text').textContent);
  // A review stays pinned to the version it was written for. Resending it
  // against a newer one could undo somebody else's edit.
  if (store.project.updated_at_ms !== opened.project.updated_at_ms) {
    if (opened.request) err.message += ' The project has changed since this review. Copy anything you need, discard it and ask for a new one.';
    else { rebaseDirection(); err.message += ' The latest version is loaded and your edits are still here. Review them, then save again.'; }
  }
  directionError(err);
  paintDirection();
}

function saveDirection() {
  if (!direction || direction.request || direction.shotId || store.busy) return;
  let body, worlds;
  try {
    body = { ...directionBody(), include_references: false, include_frames: false };
    worlds = direction.worlds.some(w => w.edited()) && direction.worlds.map(w => {
      try { return w.read(); } catch (e) { throw Object.assign(e, { input: w.input }); }
    });
  } catch (err) { directionError(err); return; }
  return sendDirection('Save direction', body, worlds);
}

function applyDirection() {
  const request = direction?.request;
  if (!request?.preview || store.busy) return;
  const bible = $('direction-bible').value;
  let proposal;
  try {
    proposal = { ...request.preview, bible, shots: request.rows.map(r => r.read()) };
    if (!$('review-scope').hidden) proposal.only_here = $('review-only-here').checked;
    if (request.worlds.length) {
      proposal.worlds = request.worlds.map(w => { try { return w.read(); } catch (e) { throw Object.assign(e, { input: w.input }); } });
    }
  } catch (err) { directionError(err); return; }
  return sendDirection('Apply direction', { ...request.body, include_frames: false, include_references: false, proposal,
    skip: request.rows.filter(r => !r.apply.checked).map(r => r.id) });
}

// Read the inherited camera on the server, using the same pose and cut
// semantics as the renderers. An older form can never update a newer edit.
function wireMaterials() {
  const dialog = $('dlg-materials');
  const form = $('materials-form');
  const fields = form.elements;
  const error = $('materials-error');
  let edit, entry;
  const samples = $('material-samples');
  const stock = () => (edit.scans || []).some(item => item.id === fields.texture.value);
  const refresh = () => {
    const mapped = Boolean(fields.texture.value);
    for (const sample of samples.children) sample.setAttribute('aria-pressed', String(sample.value === fields.texture.value));
    $('material-tint-match').hidden = !stock() || (!fields.color.value && !fields.match_color.checked);
    $('material-map').hidden = $('material-map').disabled = !mapped;
    fields.color.placeholder = mapped ? '#ffffff' : '#bbbbbb';
    $('material-hint').textContent = [
      mapped && !fields.match_color.checked && 'White (#ffffff) keeps the image colors. A new texture uses only its available channels.',
      entry.imported && 'Changing a setting replaces this finish. The original model stays intact.',
      entry.animated && 'Later material keys stay in place.',
      'Preview the shot to see changes.'
    ].filter(Boolean).join(' ');
  };
  const remember = () => {
    for (const key of ['color', 'roughness', 'texture', 'scale', 'amount']) entry[key] = fields[key].value;
    entry.match_color = stock() && fields.match_color.checked;
  };
  const show = () => {
    entry = edit.entries[Number(fields.surface.value)];
    const options = [new Option('From scene', '')];
    if (savedShot(edit.id).image_path) options.push(new Option('Clip image', 'artwork'));
    for (const asset of store.project.surfaces || []) {
      if (!entry.unlit || asset.color) options.push(new Option(asset.id, asset.id));
    }
    for (const scan of edit.scans || [{ id: 'dark_rock', label: 'Scanned rock' }]) {
      options.push(new Option(scan.label, scan.id));
    }
    $('map-scale-unit').textContent = entry.metric ? 'Tile width (m)' : 'Repeats';
    fields.scale.max = entry.metric ? '10000' : '1000';
    if (!options.some(o => o.value === entry.texture)) options.push(new Option(entry.texture + ' (missing)', entry.texture));
    fields.texture.replaceChildren(...options);
    for (const key of ['color', 'roughness', 'texture', 'scale', 'amount']) fields[key].value = entry[key];
    fields.match_color.checked = Boolean(entry.match_color);
    $('material-roughness').hidden = fields.roughness.disabled = entry.unlit;
    refresh();
  };
  fields.texture.onchange = () => {
    const tint = fields.color.value.trim().toLowerCase();
    if (!stock()) fields.match_color.checked = false;
    else if (!entry.texture && tint && tint !== '#ffffff') fields.match_color.checked = true;
    refresh();
  };
  fields.color.oninput = fields.match_color.onchange = refresh;
  fields.surface.onchange = () => {
    if (!form.reportValidity()) {
      fields.surface.value = String(edit.entries.indexOf(entry));
      return;
    }
    remember();
    show();
  };
  $('btn-materials').onclick = async () => {
    const id = store.shotId;
    const ok = await job('Read materials', async pid => {
      await flush(pid);
      edit = await api('GET', shotPath(pid, id, '/materials'));
    });
    if (!ok || !edit?.entries?.length || store.shotId !== id || edit.id !== id) return;
    const shot = savedShot(id);
    $('materials-context').textContent = shot.name + ' · Objects using a material change together.';
    // The select also includes imported maps and remains usable without thumbnails.
    const scans = (edit.scans || []).filter(({id}) => /^(dark_rock|scan:[a-z0-9_-]+)$/.test(id));
    samples.hidden = !scans.length;
    samples.replaceChildren(...scans.map(({id, label}) => h('button', {
      type: 'button', title: label, 'aria-label': label, value: id,
      onclick() {
        if (fields.texture.value === id) return;
        fields.texture.value = id;
        fields.texture.dispatchEvent(new Event('change'));
      }
    }, h('img', { alt: '', src: '/surfaces/' + id.replace(':', '-') + '.png',
      onerror() {
        this.parentElement.remove();
        samples.hidden = !samples.childElementCount;
      }
    }))));
    $('materials-scope').hidden = !affectsLaterShot(id, shot.world);
    fields.only_here.checked = false;
    fields.surface.replaceChildren(...edit.entries.map((m, i) => new Option([m.imported || m.part_name || m.id, m.usage].filter(Boolean).join(' · '), String(i))));
    fields.surface.value = String(Math.max(0, edit.entries.findIndex(m => m.imported || m.part_name)));
    error.hidden = true;
    show();
    dialog.showModal();
  };
  dialog.oncancel = e => { if (store.busy) e.preventDefault(); };
  form.onsubmit = async e => {
    e.preventDefault();
    if (!edit || !dialog.open || store.shotId !== edit.id || store.busy) return;
    error.hidden = true;
    remember();
    const body = { ...edit, only_here: !$('materials-scope').hidden && fields.only_here.checked };
    const controls = [...form.querySelectorAll('button,input,select')].filter(el => !el.disabled);
    for (const el of controls) el.disabled = true;
    const ok = await job('Apply materials', async pid => {
      const result = await api('POST', shotPath(pid, edit.id, '/materials'), body);
      accept(pid, result);
    });
    for (const el of controls) el.disabled = false;
    if (ok) { dialog.close(); edit = entry = null; }
    else { error.textContent = $('status-text').textContent; error.hidden = false; }
  };
}

function wireOptics() {
  const dialog = $('dlg-optics');
  const form = $('optics-form');
  const error = $('optics-error');
  let edit;
  $('btn-optics').onclick = async () => {
    const id = store.shotId;
    const ok = await job('Read lens settings', async pid => {
      await flush(pid);
      edit = await api('GET', shotPath(pid, id, '/optics'));
    });
    if (!ok || !edit || store.shotId !== id || edit.id !== id) return;
    const shot = savedShot(id);
    const baku = shot.kind === 'baku_3d';
    const studio = shot.kind === 'bloodshot_3d';
    $('optics-camera').hidden = $('optics-camera').disabled = edit.orthographic;
    $('optics-focus-label').textContent = studio ? 'Focus offset (cm)' : 'Focus (metres)';
    form.elements.focus.placeholder = studio ? 'At front' : 'At target';
    $('optics-context').textContent = [shot.name,
      edit.orthographic && 'Orthographic camera. Change its width in Scene JSON.',
      studio && 'Positive offsets focus behind the front face.',
      edit.animated && (studio ? 'The focus pull keeps its travel.' : 'The starting values change. Later keyframes stay in place.'),
      affectsLaterShot(id, shot.world) && 'Later angles inherit these settings by default.'
    ].filter(Boolean).join(' · ');
    $('optics-scope').hidden = !affectsLaterShot(id, shot.world);
    form.elements.only_here.checked = Boolean(edit.only_here);
    form.elements.lens.required = !edit.fitted;
    form.elements.lens.placeholder = edit.fitted ? 'Fit subject' : '';
    form.elements.lens.min = studio ? 20 : baku ? 4 : 1;
    form.elements.lens.max = studio ? 180 : baku ? 400 : 5000;
    form.elements.aperture.min = studio ? 1 : 0.1;
    form.elements.aperture.max = studio ? 32 : baku ? 128 : 1024;
    form.elements.focus.max = studio ? 15 : baku ? 10000 : 100000;
    form.elements.focus.min = studio ? -15 : baku ? 0.0001 : 0.001;
    form.elements.exposure.min = studio ? -4 : -20;
    form.elements.exposure.max = studio ? 4 : 20;
    for (const key of ['lens', 'aperture', 'focus', 'exposure']) form.elements[key].value = edit[key];
    error.hidden = true;
    dialog.showModal();
  };
  dialog.oncancel = e => { if (store.busy) e.preventDefault(); };
  form.onsubmit = async e => {
    e.preventDefault();
    if (!edit || !dialog.open || store.shotId !== edit.id || store.busy) return;
    error.hidden = true;
    const body = { ...edit, only_here: !$('optics-scope').hidden && form.elements.only_here.checked };
    for (const key of ['lens', 'aperture', 'focus', 'exposure']) body[key] = form.elements[key].value;
    const buttons = form.querySelectorAll('button');
    for (const button of buttons) button.disabled = true;
    const ok = await job('Set lens and exposure', async pid => {
      const result = await api('POST', shotPath(pid, edit.id, '/optics'), body);
      accept(pid, result);
    });
    for (const button of buttons) button.disabled = false;
    if (ok) { dialog.close(); edit = null; }
    else { error.textContent = $('status-text').textContent; error.hidden = false; }
  };
}

const parseCsvList = (text) => String(text || '').split(',').map(s => s.trim()).filter(Boolean);

function wireShader() {
  const dialog = $('dlg-shader');
  const form = $('shader-form');
  const f = form.elements;
  const error = $('shader-error');
  const review = $('shader-review');
  const bindingsBox = $('shader-bindings');
  const revisionsSelect = $('shader-revisions');
  const graphNote = $('shader-graph-note');
  let shotId = '', state = null, graph = null;

  const fail = (msg) => { error.textContent = msg; error.hidden = false; };
  const clearError = () => { error.hidden = true; error.textContent = ''; };
  const revisionFor = (id) => (state?.revisions || []).find(r => r.id === id);

  function paintRevisions(selected = '') {
    const revisions = state?.revisions || [];
    revisionsSelect.replaceChildren(
      new Option('New from brief or graph', ''),
      ...revisions.map(r => new Option([r.name || r.id, 'v' + (r.version ?? 1), r.intent].filter(Boolean).join(' · '), r.id)));
    revisionsSelect.value = revisions.some(r => r.id === selected) ? selected : '';
    $('shader-use').disabled = !revisions.length;
  }

  function controlRow(control) {
    const value = control.value ?? control.default ?? 0;
    const step = control.step ?? 'any';
    const range = h('input', { type: 'range', min: control.min, max: control.max, step, value, 'aria-label': `${control.label || control.id} slider` });
    const number = h('input', { type: 'number', min: control.min, max: control.max, step, value, 'data-control-id': control.id, 'aria-label': control.label || control.id });
    range.addEventListener('input', () => { number.value = range.value; });
    number.addEventListener('input', () => { if (number.value !== '') range.value = number.value; });
    return h('div', { className: 'control-row' },
      h('label', { title: control.id }, (control.label || control.id) + (control.unit ? ` (${control.unit})` : '')),
      range, number);
  }

  function paintBindings(bindings) {
    bindingsBox.replaceChildren(...(bindings || []).map(binding => {
      const revision = revisionFor(binding.revision);
      const controls = revision?.controls || [];
      const card = h('article', { className: 'shader-binding', 'data-binding-material': binding.material || '' },
        h('div', { className: 'card-head' },
          h('strong', { className: 'mono' }, binding.material || binding.revision || 'Surface'),
          h('span', { className: 'meta' }, [revision?.name || binding.revision, ...(binding.targets || [])].filter(Boolean).join(' · '))),
        h('p', { className: 'hint' }, [`Shots: ${(binding.shots || []).join(', ') || '—'}`, `Scope: ${binding.scope || 'here'}`].join(' · ')));
      if (!controls.length) {
        card.append(h('p', { className: 'hint' }, revision ? 'No adjustable controls on this revision.' : 'Saved revision is missing its controls.'));
      } else {
        for (const control of controls) card.append(controlRow(control));
        const apply = h('button', { type: 'button', 'data-apply-controls': '', 'data-binding-material': binding.material || '' }, 'Apply controls');
        apply.onclick = () => {
          if (store.busy || !dialog.open) return;
          const values = [...card.querySelectorAll('input[type=number][data-control-id]')]
            .map(el => ({ id: el.dataset.controlId, value: Number(el.value) }));
          runShader('apply', { material: binding.material, controls: values, fork: f.fork.checked }, 'Apply controls');
        };
        card.append(h('div', { className: 'order-actions' }, apply));
      }
      return card;
    }));
  }

  function renderShader(result) {
    if (!result) return;
    const support = result.support || {};
    const status = support.status || 'exact';
    const limitations = [...new Set([...(support.limitations || []), ...(result.limitations || [])].filter(Boolean))];
    const affected = result.preview?.affected_shots || result.affected_shots || [];
    const unchanged = result.preview?.unchanged_shots || [];
    const targets = result.targets?.length ? result.targets : (result.preview?.targets || []);
    const controls = result.controls || [];
    const patch = result.patch ?? result.preview?.patch ?? null;
    const badge = h('span', { className: 'shader-badge', 'data-status': status },
      status === 'exact' ? 'Exact' : status === 'approximation' ? 'Approximation' : status === 'missing' ? 'Missing' : status);
    const nodes = [
      h('div', { className: 'badge-row' }, badge,
        result.name ? h('strong', {}, result.name + (result.version ? ` v${result.version}` : '')) : null,
        result.revision ? h('span', { className: 'mono dim' }, result.revision) : null),
      result.message ? h('p', { className: 'shader-message' }, result.message) : null,
      h('p', { className: 'review-line' }, h('b', {}, 'Targets: '), targets.length ? targets.join(', ') : '—'),
      h('p', { className: 'review-line' }, h('b', {}, 'Affected shots: '), affected.length ? affected.join(', ') : 'None'),
      h('p', { className: 'review-line' }, h('b', {}, 'Unchanged shots: '), unchanged.length ? unchanged.join(', ') : 'None'),
      h('p', { className: 'review-line' }, h('b', {}, 'Controls: '), controls.length
        ? controls.map(c => `${c.label || c.id}=${c.value}${c.unit ? ' ' + c.unit : ''}`).join(' · ')
        : 'None'),
    ];
    if (support.operations?.length) nodes.push(h('p', { className: 'review-line' }, h('b', {}, 'Operations: '), support.operations.join(', ')));
    if (limitations.length) {
      nodes.push(h('div', {}, h('p', { className: 'review-line' }, h('b', {}, 'Limitations:')),
        h('ul', {}, ...limitations.map(item => h('li', {}, item)))));
    }
    const hasPatch = patch !== null && patch !== undefined && !(typeof patch === 'object' && !Object.keys(patch).length);
    if (hasPatch) {
      nodes.push(h('details', { className: 'more', id: 'shader-patch-wrap' },
        h('summary', {}, 'Typed patch'),
        h('pre', { id: 'shader-patch', className: 'mono' }, pretty(patch))));
    }
    review.replaceChildren(...nodes.filter(n => n !== null));
    review.hidden = false;
  }

  function shaderBody(action, extra = {}) {
    const body = {
      action,
      brief: f.brief.value.trim(),
      objects: parseCsvList(f.objects.value),
      material: f.material.value.trim(),
      scope: f.scope.value || 'here',
      only_here: f.only_here.checked,
      accept_approximation: f.accept_approximation.checked,
      fork: f.fork.checked,
    };
    if (graph !== null) body.graph = graph;
    for (const [key, val] of Object.entries(extra)) if (val !== undefined) body[key] = val;
    return body;
  }

  async function runShader(action, extra = {}, label = 'Surfaces') {
    if (!shotId || store.busy) return;
    clearError();
    const body = extra.controls
      ? { action, material: extra.material, controls: extra.controls, fork: Boolean(extra.fork) }
      : shaderBody(action, extra);
    let envelope = null;
    const ok = await job(label, async pid => {
      const res = await api('POST', shotPath(pid, shotId, '/shader'), body);
      if (action !== 'preview' && res.result?.changed) accept(pid, res);
      envelope = res;
    });
    if (!ok) { fail($('status-text').textContent); return; }
    if (!envelope || !envelope.result || store.shotId !== shotId) return;
    const result = envelope.result;
    state = {
      ...(state || {}),
      ...result,
      bindings: result.bindings || state?.bindings || [],
      revisions: result.revisions || state?.revisions || [],
    };
    if (result.action !== 'preview') {
      paintRevisions(revisionsSelect.value);
      paintBindings(state.bindings);
    }
    renderShader(result);
  }

  async function historyShader(action) {
    if (!shotId || store.busy) return;
    clearError();
    let result = null, fresh = null;
    const ok = await job(action === 'undo' ? 'Undo surface' : 'Redo surface', async pid => {
      const res = await api('POST', shotPath(pid, shotId, '/shader'), { action });
      if (res.result?.changed) accept(pid, res);
      result = res.result;
      fresh = await api('GET', shotPath(pid, shotId, '/shader'));
    });
    if (!ok) { fail($('status-text').textContent); return; }
    if (store.shotId !== shotId) return;
    if (fresh) {
      state = { ...(state || {}), ...fresh, revisions: fresh.revisions || result?.revisions || state?.revisions || [] };
      paintRevisions(revisionsSelect.value);
      paintBindings(state.bindings || []);
    }
    if (result) renderShader(result);
  }

  $('btn-shader').onclick = async () => {
    const id = store.shotId;
    if (!id || store.busy) return;
    let result = null;
    const ok = await job('Read surfaces', async pid => {
      await flush(pid);
      result = await api('GET', shotPath(pid, id, '/shader'));
    });
    if (!ok || !result || store.shotId !== id) return;
    shotId = id;
    state = result;
    graph = null;
    clearError();
    form.reset();
    $('shader-graph-file').value = '';
    graphNote.textContent = '';
    f.scope.value = 'here';
    const shot = savedShot(id);
    $('shader-context').textContent = [shot?.name, result.message || 'Describe a surface change in words or load a typed graph, then preview.'].filter(Boolean).join(' · ');
    paintRevisions();
    paintBindings(result.bindings || []);
    review.hidden = true;
    review.replaceChildren();
    dialog.showModal();
  };

  $('shader-preview').onclick = () => {
    if (!dialog.open || store.busy) return;
    runShader('preview', {}, 'Preview surface');
  };
  form.onsubmit = (e) => {
    e.preventDefault();
    if (!dialog.open || store.busy) return;
    runShader('apply', {}, 'Apply surface');
  };
  $('shader-undo').onclick = () => { if (dialog.open && !store.busy) historyShader('undo'); };
  $('shader-redo').onclick = () => { if (dialog.open && !store.busy) historyShader('redo'); };

  const useRevision = async () => {
    if (!dialog.open || store.busy) return;
    const id = revisionsSelect.value;
    if (!id) { fail('Choose a saved revision first.'); return; }
    await runShader('preview', { use_revision: id }, 'Preview revision');
  };
  $('shader-use').onclick = useRevision;
  revisionsSelect.onchange = () => { if (revisionsSelect.value) useRevision(); };

  $('shader-graph-file').onchange = async (e) => {
    const file = e.target.files?.[0];
    graph = null;
    graphNote.textContent = '';
    if (!file) return;
    clearError();
    try {
      const text = typeof file.text === 'function' ? await file.text() : await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || ''));
        reader.onerror = () => reject(reader.error || Error('Could not read the graph file.'));
        reader.readAsText(file);
      });
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== 'object') throw Error('Graph JSON must be an object or array.');
      graph = parsed;
      graphNote.textContent = `Loaded graph from ${file.name}.`;
    } catch (err) {
      e.target.value = '';
      fail('Graph file is not valid JSON. ' + err.message);
    }
  };
  dialog.addEventListener('cancel', e => { if (store.busy) e.preventDefault(); });
}

function wireBudget() {
  const dialog = $('dlg-budget');
  const form = $('budget-form');
  const error = $('budget-error');
  const status = $('budget-status');
  let view = null;

  const fail = (msg) => { error.textContent = msg; error.hidden = false; };
  const clearError = () => { error.hidden = true; error.textContent = ''; };
  const note = (msg) => { status.textContent = msg || ''; };

  function orderCard(order) {
    const state = order.state || 'reserved';
    const card = h('li', { className: 'order-card', 'data-order-id': order.id, 'data-order-state': state },
      h('div', { className: 'order-line' },
        h('strong', { className: 'mono' }, order.id || 'order'),
        h('span', { className: 'order-state', 'data-state': state }, state),
        h('span', {}, [order.kind, order.target].filter(Boolean).join(' · ')),
        h('span', { className: 'mono' }, usd(order.amount_cents))),
      order.known === false ? h('span', { className: 'hint' }, 'Unknown price') : null,
      order.job_id ? h('span', { className: 'mono dim' }, 'job ' + order.job_id) : null,
      order.idempotency_key ? h('span', { className: 'mono dim' }, 'key ' + order.idempotency_key) : null,
      order.note ? h('span', { className: 'hint' }, order.note) : null);
    const actions = h('div', { className: 'order-actions' });
    const act = (label, action, body) => {
      const button = h('button', { type: 'button', 'data-order-act': action }, label);
      button.onclick = () => send(body, label + ' order');
      return button;
    };
    if (state === 'waiting') actions.append(act('Retry', 'retry', { action: 'retry', order_id: order.id }));
    if (state === 'unresolved') {
      for (const [label, outcome] of [['Reconcile succeeded', 'succeeded'], ['Confirm unbilled', 'confirmed_unbilled']]) {
        const button = h('button', { type: 'button', 'data-order-act': 'reconcile', 'data-outcome': outcome }, label);
        button.onclick = () => send({ action: 'reconcile', order_id: order.id, outcome }, label + ' order');
        actions.append(button);
      }
      const keep = h('button', { type: 'button', className: 'quiet', 'data-order-act': 'keep' }, 'Keep unresolved');
      keep.onclick = () => note(`Order ${order.id} stays unresolved; its full amount remains held.`);
      actions.append(keep);
    }
    if (state === 'reserved') {
      const submit = h('button', { type: 'button', 'data-order-act': 'submit' }, 'Mark submitted');
      submit.onclick = () => send({ action: 'submit', order_id: order.id, job_id: order.job_id || `job-${order.id}` }, 'Mark order submitted');
      actions.append(submit);
    }
    if (state === 'reserved' || state === 'submitted') {
      const unresolved = h('button', { type: 'button', 'data-order-act': 'unresolved' }, 'Mark unresolved');
      unresolved.onclick = () => send({ action: 'unresolved', order_id: order.id }, 'Mark order unresolved');
      actions.append(unresolved);
    }
    if (actions.childElementCount) card.append(actions);
    return card;
  }

  function render(v) {
    view = v;
    const limit = v.limit_cents;
    const committed = v.committed_cents ?? ledgerCommitted({ orders: v.orders, receipts: v.receipts });
    const parts = [limit == null
      ? `No limit · ${usd(committed)} committed`
      : `Budget ${usd(committed)} of ${usd(limit)} · ${usd(v.remaining_cents ?? Math.max(0, limit - committed))} left`];
    if (v.waiting?.length) parts.push(`${v.waiting.length} waiting`);
    if (v.active?.length) parts.push(`${v.active.length} active`);
    $('budget-summary').textContent = parts.join(' · ');
    if (document.activeElement !== form.elements.limit_usd) {
      form.elements.limit_usd.value = limit == null ? '' : String(limit / 100);
    }
    form.elements.limit_usd.placeholder = limit == null ? 'No limit' : '';
    if (v.message) note(v.message);

    const orders = $('budget-orders');
    orders.replaceChildren(...(v.orders || []).map(orderCard));
    if (!orders.childElementCount) orders.append(h('li', { className: 'hint' }, 'No paid orders yet.'));

    const receipts = $('budget-receipts');
    receipts.replaceChildren(...(v.receipts || []).map(receipt => h('li', { className: 'receipt-card', 'data-receipt-id': receipt.id },
      h('div', { className: 'order-line' },
        h('strong', { className: 'mono' }, receipt.id || 'receipt'),
        h('span', {}, [receipt.kind, receipt.target].filter(Boolean).join(' · ')),
        h('span', { className: 'mono' }, usd(receipt.amount_cents))),
      receipt.order_id ? h('span', { className: 'mono dim' }, `order ${receipt.order_id}${receipt.job_id ? ' · job ' + receipt.job_id : ''}`) : null,
      receipt.note ? h('span', { className: 'hint' }, receipt.note) : null)));
    if (!receipts.childElementCount) receipts.append(h('li', { className: 'hint' }, 'No receipts yet.'));

    const local = $('budget-local');
    local.replaceChildren(...(v.local || []).map(item => h('li', { className: 'local-card', 'data-local-id': item.id },
      h('div', { className: 'order-line' },
        h('strong', { className: 'mono' }, item.id || 'local'),
        h('span', {}, [item.shot_id, item.kind, item.state].filter(Boolean).join(' · ')),
        h('span', { className: 'mono' }, `${item.frames_done ?? 0}/${item.frames_total ?? 0} frames`)),
      item.key ? h('span', { className: 'mono dim' }, 'key ' + item.key) : null)));
    if (!local.childElementCount) local.append(h('li', { className: 'hint' }, 'No local renders tracked yet.'));
  }

  async function send(body, label) {
    if (store.busy) return false;
    clearError();
    note('');
    let res = null;
    const ok = await job(label, async pid => {
      res = await api('POST', projectPath(pid, '/budget'), body);
      if (store.project?.id !== pid) return;
      render(res);
      await refetch(pid);
    });
    if (!ok) { fail($('status-text').textContent); return false; }
    if (res) {
      render(res);
      if (res.message) note(res.message);
    }
    return true;
  }

  $('btn-budget').onclick = async () => {
    if (store.busy || !store.project) return;
    let fresh = null;
    const ok = await job('Read budget', async pid => {
      await flush(pid);
      fresh = await api('GET', projectPath(pid, '/budget'));
    });
    if (!ok || !fresh) return;
    clearError();
    note('');
    render(fresh);
    dialog.showModal();
  };
  $('budget-set-limit').onclick = () => {
    const raw = form.elements.limit_usd.value.trim();
    if (!raw) { fail('Enter a limit in dollars, like 2 or 7.50.'); return; }
    send({ action: 'set_limit', limit_usd: raw }, 'Set budget limit');
  };
  $('budget-clear-limit').onclick = () => send({ action: 'set_limit', limit_cents: null }, 'Clear budget limit');
  $('budget-reserve').onclick = () => {
    const kind = $('reserve-kind').value.trim();
    const target = $('reserve-target').value.trim();
    const amount = $('reserve-amount').value.trim();
    const key = $('reserve-key').value.trim();
    if (!kind) { fail('Give the order a kind, such as image, video, writing, voice or music.'); return; }
    if (!amount) { fail('Give the order amount in dollars.'); return; }
    send({ action: 'reserve', kind, target, amount_usd: amount, known: true, key }, 'Reserve order');
  };
  dialog.addEventListener('cancel', e => { if (store.busy) e.preventDefault(); });
}

function wireRules() {
  const dialog = $('dlg-rules');
  const error = $('rules-error');
  let view = { rules: [], evidence: [], changes: [], note: '' };

  const fail = (msg) => { error.textContent = msg; error.hidden = false; };
  const clearError = () => { error.hidden = true; error.textContent = ''; };

  function render(v) {
    view = v || { rules: [], evidence: [], changes: [], note: '' };
    $('rules-note').textContent = view.note || '';
    const list = $('rules-list');
    const rules = view.rules || [];
    list.replaceChildren(...rules.map(rule => h('article', { className: 'rule-card', 'data-rule-id': rule.id },
      h('div', { className: 'card-head' },
        h('label', { className: 'check' }, h('input', { type: 'checkbox', checked: Boolean(rule.pinned), 'data-rule-pin': '' }), 'Pinned'),
        h('strong', { className: 'mono' }, rule.id || 'rule'),
        rule.source ? h('span', { className: 'meta' }, rule.source) : null),
      h('textarea', { rows: 3, 'data-rule-text': '', value: rule.text || '', 'aria-label': `Rule ${rule.id} text` }),
      h('div', { className: 'rule-fields' },
        h('label', {}, 'Scope', h('input', { value: rule.scope || 'all', 'data-rule-scope': '', 'aria-label': `Rule ${rule.id} scope` })),
        h('label', {}, 'Exceptions', h('input', { value: (rule.exceptions || []).join(', '), 'data-rule-exceptions': '', 'aria-label': `Rule ${rule.id} exceptions` }))),
      h('div', { className: 'card-actions' },
        h('button', { type: 'button', 'data-rule-remove': '' }, 'Remove'),
        h('button', { type: 'button', 'data-rule-save': '' }, 'Save')))));
    if (!rules.length) list.append(h('p', { className: 'hint' }, 'No rules yet. Add one below or propose a full list.'));

    const evidenceList = $('evidence-list');
    const evidence = view.evidence || [];
    evidenceList.replaceChildren(...evidence.map(item => h('li', { className: 'evidence-card', 'data-evidence-id': item.id },
      h('div', { className: 'card-head' },
        h('span', { className: 'evidence-kind' }, item.kind || 'fact'),
        h('strong', {}, item.value || ''),
        item.shot_id ? h('span', { className: 'meta' }, item.shot_id) : null),
      item.source ? h('p', { className: 'hint' }, 'Source: ' + item.source) : null,
      item.quote ? h('p', { className: 'quote' }, item.quote) : null)));
    if (!evidence.length) evidenceList.append(h('li', { className: 'hint' }, 'No source evidence saved yet.'));

    const changeList = $('rule-changes');
    const changes = view.changes || [];
    changeList.replaceChildren(...changes.map(change => h('li', { className: 'change-card', 'data-change-id': change.id || '', 'data-change-kind': change.kind || '' },
      h('div', { className: 'card-head' },
        h('span', { className: 'change-kind' }, change.kind || 'change'),
        h('strong', { className: 'mono' }, change.id || '')),
      h('p', { className: 'change-text' }, h('del', {}, change.before || '(new)'), ' → ', h('ins', {}, change.after || '(removed)')),
      h('div', { className: 'change-flags' },
        h('span', { className: change.approved ? 'on' : '' }, change.approved ? 'Approved' : 'Not approved'),
        h('span', { className: change.pinned ? 'on' : '' }, change.pinned ? 'Pinned' : 'Unpinned'),
        h('span', {}, 'Affected shots: ' + ((change.affected_shots || []).join(', ') || 'None')),
        h('span', {}, 'Exceptions: ' + ((change.exceptions || []).join(', ') || 'None'))),
      change.reason ? h('p', { className: 'hint' }, 'Reason: ' + change.reason) : null)));
    if (!changes.length) changeList.append(h('li', { className: 'hint' }, 'Preview or apply a proposal to see its changes here.'));
  }

  async function post(body, label) {
    if (store.busy) return null;
    clearError();
    let result = null;
    const ok = await job(label, async pid => {
      result = await api('POST', projectPath(pid, '/rules'), body);
      if (store.project?.id !== pid) return;
      render(result);
      await refetch(pid);
    });
    if (!ok) { fail($('status-text').textContent); return null; }
    if (result) render(result);
    return result;
  }

  $('btn-rules').onclick = async () => {
    if (store.busy || !store.project) return;
    let fresh = null;
    const ok = await job('Read rules', async pid => {
      fresh = await api('GET', projectPath(pid, '/rules'));
    });
    if (!ok || !fresh) return;
    clearError();
    render(fresh);
    dialog.showModal();
  };

  $('rule-add').onclick = async () => {
    const text = $('rule-new-text').value.trim();
    if (!text) { fail('Give the rule text.'); return; }
    const result = await post({
      action: 'add', text,
      pinned: $('rule-new-pinned').checked,
      scope: $('rule-new-scope').value.trim() || 'all',
      exceptions: parseCsvList($('rule-new-exceptions').value),
      source: $('rule-new-source').value.trim(),
      evidence: '',
    }, 'Add rule');
    if (result) {
      $('rule-new-text').value = '';
      $('rule-new-pinned').checked = false;
      $('rule-new-scope').value = '';
      $('rule-new-exceptions').value = '';
      $('rule-new-source').value = '';
    }
  };

  $('rules-list').onclick = async ({ target }) => {
    const button = target.closest('button[data-rule-save], button[data-rule-remove]');
    if (!button) return;
    const card = button.closest('[data-rule-id]');
    if (!card) return;
    const id = card.dataset.ruleId;
    if (button.hasAttribute('data-rule-save')) {
      const text = card.querySelector('[data-rule-text]').value.trim();
      if (!text) { fail('Rule text cannot be empty.'); return; }
      await post({ action: 'edit', id, text }, 'Edit rule');
    } else {
      await post({ action: 'remove', id }, 'Remove rule');
    }
  };
  $('rules-list').onchange = async ({ target }) => {
    if (!target.matches?.('[data-rule-pin]')) return;
    const card = target.closest('[data-rule-id]');
    if (!card) return;
    const result = await post({ action: target.checked ? 'pin' : 'unpin', id: card.dataset.ruleId }, target.checked ? 'Pin rule' : 'Unpin rule');
    if (!result) render(view);
  };

  $('evidence-add').onclick = async () => {
    const value = $('evidence-value').value.trim();
    if (!value) { fail('Give the evidence value, such as a brand color or a claim.'); return; }
    const result = await post({
      action: 'evidence',
      kind: $('evidence-kind').value,
      value,
      source: $('evidence-source').value.trim(),
      quote: $('evidence-quote').value.trim(),
      shot_id: store.shotId || '',
    }, 'Add evidence');
    if (result) {
      $('evidence-value').value = '';
      $('evidence-source').value = '';
      $('evidence-quote').value = '';
    }
  };

  function readProposal() {
    const raw = $('rule-proposal-json').value.trim();
    if (!raw) throw Error('Paste a RuleProposal JSON object first.');
    let proposal;
    try { proposal = JSON.parse(raw); } catch (err) { throw Error('Proposal is not valid JSON. ' + err.message); }
    if (!proposal || typeof proposal !== 'object' || Array.isArray(proposal) || !Array.isArray(proposal.rules)) {
      throw Error('A RuleProposal needs a rules array.');
    }
    return proposal;
  }
  $('rule-propose').onclick = async () => {
    clearError();
    let proposal;
    try { proposal = readProposal(); } catch (err) { fail(err.message); return; }
    await post({ action: 'propose', proposal, apply: false }, 'Preview rule proposal');
  };
  $('rule-apply').onclick = async () => {
    clearError();
    let proposal;
    try { proposal = readProposal(); } catch (err) { fail(err.message); return; }
    await post({ action: 'apply', proposal }, 'Apply rule proposal');
  };
  dialog.addEventListener('cancel', e => { if (store.busy) e.preventDefault(); });
}

function wireTimeline() {
  const dialog = $('dlg-timeline');
  const form = $('timeline-form');
  const error = $('timeline-error');
  const resultNote = $('timeline-result');
  const actionSelect = $('timeline-action');
  const clipSelect = $('timeline-clip');

  const fail = (msg) => { error.textContent = msg; error.hidden = false; };
  const clearError = () => { error.hidden = true; error.textContent = ''; };

  function syncFields() {
    const active = new Set((actionSelect.value || 'trim').split(/\s+/));
    for (const el of form.querySelectorAll('[data-tl-action]')) {
      el.hidden = !el.dataset.tlAction.split(/\s+/).some(action => active.has(action));
    }
  }

  function paintClips(selected = '') {
    const p = store.project;
    if (!p) return;
    const options = [
      ...(p.shots || []).map(s => new Option(`${s.id} · ${s.name || s.id} (shot)`, s.id)),
      ...(p.audio_clips || []).map(a => new Option(`${a.id} · ${a.name || a.id} (${a.kind || 'sound'})`, a.id)),
    ];
    clipSelect.replaceChildren(...options);
    if (selected && options.some(o => o.value === selected)) clipSelect.value = selected;
    else if (store.shotId && options.some(o => o.value === store.shotId)) clipSelect.value = store.shotId;
    else if (clipSelect.options.length) clipSelect.selectedIndex = 0;
  }

  function paintSounds() {
    const box = $('timeline-sounds');
    const clips = store.project?.audio_clips || [];
    if (!clips.length) { box.replaceChildren(h('p', { className: 'hint' }, 'No sound clips in this project yet.')); return; }
    box.replaceChildren(...clips.map(clip => {
      const anchor = clip.anchor ? (typeof clip.anchor === 'string' ? clip.anchor : JSON.stringify(clip.anchor)) : 'none';
      const parts = [
        clip.duration_ms != null ? `${clip.duration_ms} ms` : '',
        clip.start_ms != null ? `at ${clip.start_ms} ms` : '',
        `anchor ${anchor}`,
        `fade in ${clip.fade_in_ms ?? 0} ms`,
        `fade out ${clip.fade_out_ms ?? 0} ms`,
        `volume ${clip.volume ?? 100}%`,
      ];
      if (clip.pronunciation?.length) parts.push('pronounce ' + clip.pronunciation.map(p => `${p.word}=${p.say}`).join(', '));
      return h('div', { className: 'sound-row', 'data-sound-id': clip.id },
        h('strong', {}, `${clip.id} · ${clip.name || clip.id}`),
        h('span', {}, `(${clip.kind || 'sound'})`),
        h('span', { className: 'mono' }, parts.filter(Boolean).join(' · ')));
    }));
  }

  function parsePronunciation(text) {
    return String(text || '')
      .split(/[\n,]+/).map(part => part.trim()).filter(Boolean).map(part => {
        const at = part.indexOf('=');
        if (at < 1 || at === part.length - 1) throw Error('Write each pronunciation as word=say.');
        return { word: part.slice(0, at).trim(), say: part.slice(at + 1).trim() };
      }).filter(rule => rule.word && rule.say);
  }

  function timelineBody() {
    const action = actionSelect.value;
    const clipId = clipSelect.value;
    if (!clipId) throw Error('Choose a clip first.');
    const body = { action, clip_id: clipId };
    const text = (name) => form.elements[name].value.trim();
    const num = (name) => {
      const raw = text(name);
      if (raw === '') return undefined;
      const n = Number(raw);
      if (!Number.isFinite(n)) throw Error(`Enter a number for ${name.replaceAll('_', ' ')}.`);
      return n;
    };
    if (action === 'trim') {
      const by = num('by_frames'), duration = num('duration_ms');
      if (by === undefined && duration === undefined) throw Error('Give by_frames or duration_ms to trim.');
      if (by !== undefined) body.by_frames = Math.round(by);
      if (duration !== undefined) body.duration_ms = Math.round(duration);
    } else if (action === 'split') {
      const at = num('at_ms'); if (at === undefined) throw Error('Give at_ms to split.');
      body.at_ms = Math.round(at);
    } else if (action === 'cut') {
      const from = num('from_ms'), to = num('to_ms');
      if (from === undefined || to === undefined) throw Error('Give from_ms and to_ms to cut a range.');
      body.from_ms = Math.round(from); body.to_ms = Math.round(to);
    } else if (action === 'move') {
      const position = num('position'), at = num('at_ms');
      if (position === undefined && at === undefined) throw Error('Give position for a shot or at_ms for a sound.');
      if (position !== undefined) body.position = Math.round(position);
      if (at !== undefined) body.at_ms = Math.round(at);
    } else if (action === 'transition') {
      const transition = text('transition');
      if (!transition) throw Error('Choose a transition.');
      body.transition = transition;
      const ms = num('transition_ms'); if (ms !== undefined) body.transition_ms = Math.round(ms);
    } else if (action === 'fade') {
      const fadeIn = num('fade_in_ms'), fadeOut = num('fade_out_ms');
      if (fadeIn === undefined && fadeOut === undefined) throw Error('Give fade_in_ms or fade_out_ms (use 0 to remove a fade).');
      if (fadeIn !== undefined) body.fade_in_ms = Math.round(fadeIn);
      if (fadeOut !== undefined) body.fade_out_ms = Math.round(fadeOut);
    } else if (action === 'volume') {
      const volume = num('volume'); if (volume === undefined) throw Error('Give a volume (0–150).');
      body.volume = Math.round(volume);
    } else if (action === 'anchor') {
      body.anchor = text('anchor'); // blank clears the anchor
    } else if (action === 'pronounce') {
      body.pronunciation = parsePronunciation(text('pronunciation')); // blank clears pronunciation rules
    }
    return body;
  }

  $('btn-timeline').onclick = async () => {
    if (store.busy || !store.project) return;
    if (hasDrafts() && !(await job('Save edits', flush))) return;
    clearError();
    resultNote.textContent = '';
    paintClips();
    actionSelect.value = 'trim';
    syncFields();
    paintSounds();
    dialog.showModal();
  };

  actionSelect.onchange = syncFields;
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!dialog.open || store.busy) return;
    clearError();
    resultNote.textContent = '';
    let body;
    try { body = timelineBody(); } catch (err) { fail(err.message); return; }
    let res = null;
    const ok = await job('Edit timeline', async pid => {
      res = await api('POST', projectPath(pid, '/timeline'), body);
      if (store.project?.id !== pid) return;
      accept(pid, res);
    });
    if (!ok) { fail($('status-text').textContent); return; }
    if (!res) return;
    paintClips(res.created || clipSelect.value);
    paintSounds();
    resultNote.textContent = res.note || (res.created ? `Created ${res.created}.` : 'Timeline updated.');
    for (const name of ['by_frames', 'duration_ms', 'at_ms', 'from_ms', 'to_ms', 'position', 'transition_ms', 'fade_in_ms', 'fade_out_ms', 'volume', 'anchor', 'pronunciation']) {
      if (form.elements[name]) form.elements[name].value = '';
    }
  };
  dialog.addEventListener('cancel', e => { if (store.busy) e.preventDefault(); });
}

function wireDirection() {
  $('btn-direction').onclick = () => openDirection();
  $('btn-shot-direction').onclick = () => openDirection(store.shotId);
  $('direction-request').onclick = requestDirection;
  $('direction-stop').onclick = $('direction-discard').onclick = () => {
    directionError();
    clearReview();
    $('direction-request').focus();
  };
  $('direction-apply').onclick = applyDirection;
  $('direction-cancel').onclick = () => closeDirection();
  $('direction-form').onsubmit = e => { e.preventDefault(); saveDirection(); }; // Enter never sends a paid request
  $('direction-form').oninput = () => { directionError(); paintDirection(); };
  $('dlg-direction').addEventListener('cancel', e => { e.preventDefault(); closeDirection(); });
  $('dlg-direction').onclose = () => { if (!$('dlg-direction').open) closeDirection(true); };
}

async function approvePreview(pid, body) {
  const quote = await api('POST', projectPath(pid, '/provider-preview'), body);
  const provider = body.via === 'opencode' ? 'opencode' : textPlanner().id;
  if (quote.provider !== provider || !quote.model || !quote.source ||
      quote.updated_at_ms !== store.project.updated_at_ms ||
      quote.requests !== writerParts(body.story_length, body.shot_count, true)) {
    throw Error('The storyboard or writing estimate changed. Review the updated settings before continuing.');
  }
  const writer = provider === 'opencode' ? 'OpenCode CLI' : providerName(provider);
  const count = quote.requests + ' text request' + (quote.requests === 1 ? '' : 's');
  const message = writer + ' · ' + quote.model + '\nUp to ' + count + '. Writing charges may apply.\n\n' +
    'Replace the storyboard and render the preview here? No paid video, images or audio will be ordered.';
  return confirm(message) ? quote : null;
}

async function plan(body, providerPreview = false) {
  const device = body.via === 'device';
  const preview = device || providerPreview;
  const label = device ? 'Writing and rendering on this Mac' : providerPreview ? 'Writing shots and rendering local 3D' : 'AI Plan';
  const original = store.project;
  let revision = original.updated_at_ms;
  let note, cancelled = false;
  const ok = await job(label, async pid => {
    if (device || body.via === 'template') await flush(pid, device);
    else await beforeGeneration(pid, providerPreview);
    revision = store.project.updated_at_ms;
    if (providerPreview) {
      const approval = await approvePreview(pid, body);
      if (!approval) { cancelled = true; return; }
      body.approval = approval;
    }
    const route = device ? '/make-local-preview' : providerPreview ? '/provider-preview' : '/plan';
    const res = await api('POST', projectPath(pid, route), body);
    if (preview && res.ok !== false && !res.master_mp4) throw Error('The local preview returned no film. Check the saved shots before retrying.');
    note = res.note;
    newMedia(pid);
    if (preview && res.master_mp4 && store.project?.id === pid) store.tab = 'master';
    finish(pid, res, label);
  }, { poll: preview });
  if (ok && preview && note) setStatus('Preview ready. ' + note, 'warn');
  // An unavailable writer should leave the brief ready for correction. A
  // saved board with a failed render instead stays on screen for Preview film.
  if ((cancelled || !ok) && preview && store.project?.id === original.id && store.project.updated_at_ms === revision) {
    $('dlg-plan').showModal();
    paintCinemify();
    if (cancelled) {
      setStatus('Preview cancelled. No writing requests sent.');
      $('plan-preview').focus();
      return;
    }
    $('plan-error').textContent = $('status-text').textContent;
    $('plan-error').hidden = false;
  }
}

function turn(who, text, { log: detail, error } = {}) {
  const el = h('div', { className: `turn ${who === 'You' ? 'you' : ''} ${error ? 'err' : ''}` }, h('span', {}, who), h('pre', {}, text));
  if (detail) el.append(h('details', {}, h('summary', {}, 'Run details'), h('pre', {}, detail)));
  $('transcript').append(el);
  el.scrollIntoView({ block: 'nearest' });
}

async function direct(prompt, model) {
  turn('You', prompt);
  const label = model || directorName();
  let answered = false;
  const done = await job('Director', async (pid) => {
    if (model) await flush(pid);
    else await beforeGeneration(pid);
    const res = await api('POST', projectPath(pid, '/opencode'), { prompt, model });
    const { text, tools } = readOpencode(res.output);
    const failed = res.ok === false;
    if (store.project?.id === pid) {
      turn(res.model || label, text || (failed ? 'The Director failed without output.' : 'Finished without a written reply.'), { log: [...tools, res.log].filter(Boolean).join('\n'), error: failed });
      answered = true;
    }
    log('Director', [text, ...tools, res.log].filter(Boolean).join('\n'), failed);
    newMedia(pid);
    await refetch(pid); // the Director may have edited shots through MCP
    if (failed) throw Object.assign(new Error('Director failed. See the console for the output.'), { logged: true });
  });
  if (!done && !answered) turn(label, $('status-text').textContent, { error: true });
  return done;
}

/* ---------- doctor ---------- */

function directorRoute() {
  const settings = store.project?.provider || {};
  return settings.director?.trim() || settings.active || 'gemini';
}
const providerName = id => store.providers.find(p => p.id === id)?.name ||
  ({ zen: 'OpenCode Zen', gemini: 'Google Gemini', openai: 'OpenAI', anthropic: 'Anthropic', opencode: 'OpenCode CLI' })[id] || id;
function directorName() {
  return providerName(directorRoute());
}

function mediaProvider(kind, image, settings) {
  const video = kind === 'gemini_veo';
  const id = (video ? (image && settings.image_video) || settings.videos : settings.images) || 'gemini';
  const selected = video && image && settings.image_video ? settings.image_video_model : '';
  const name = selected || settings[id + (video ? '_video_model' : '_image_model')];
  return { id, name, label: providerName(id) + (name ? ' · ' + name : '') };
}

function paintMediaProvider() {
  const shot = viewShot(store.shotId);
  const note = $('shot-provider');
  // A shot held for local 3D never reaches its provider. The local note explains why.
  note.hidden = !isCloud(shot) || wantsLocal(shot, store.project.prefer_local_3d);
  if (note.hidden) return;
  // A clip with a cast begins with a picture of it.
  const flow = shot.transition === 'flow' && shots()[0]?.id !== shot.id;
  const generated = shot.image_key && /(?:^|[\\/])first-frame-[^\\/]+$/.test(shot.image_path);
  const still = flow || (!generated && shot.image_path) || shot.cast?.length || shot.after;
  const route = mediaProvider(shot.kind, still, store.project.provider || {});
  const info = store.providers.find(provider => provider.id === route.id);
  const missing = info && info.status !== 'ready';
  const use = shot.kind === 'gemini_image' ? 'Image' : still ? 'Image to video' : 'Text to video';
  note.classList.toggle('warn', Boolean(missing));
  note.textContent = use + ' · ' + route.label + '. ' + (missing
    ? 'Add this key in Crimson’s Settings or configure it on the Studio server.'
    : 'Provider charges may apply, even at preview quality.');
}

function paintProvider() {
  if ($('dlg-plan').open) paintCinemify();
  paintDirection();
  const settings = store.project?.provider || {};
  const id = settings.active || 'gemini';
  const info = store.providers.find(provider => provider.id === id);
  const el = $('active-provider');
  el.hidden = !store.project;
  el.className = 'pill ' + (info?.status === 'ready' ? 'ok' : 'warn');
  el.textContent = 'Planner · ' + providerName(id) + (!info || info.status === 'ready' ? '' : ' · key needed');
  el.title = ['Planner · ' + providerName(id), 'Director · ' + directorName(),
    'Images · ' + mediaProvider('gemini_image', false, settings).label,
    'Text to video · ' + mediaProvider('gemini_veo', false, settings).label,
    'Image to video · ' + mediaProvider('gemini_veo', true, settings).label,
    'Voices · ' + providerName(settings.voices || 'gemini'),
    settings.zen_caption_model && 'Captions · OpenCode Zen · ' + settings.zen_caption_model].filter(Boolean).join('\n');
  paintMediaProvider();
  $('plan-form').elements.via.options[0].textContent = info?.name || 'Selected provider';
  const override = $('director-form').elements.model;
  override.placeholder = 'Use ' + directorName();
  $('director-default').textContent = override.value.trim()
    ? 'This request will use the OpenCode CLI override.'
    : directorRoute() === 'opencode' ? 'Director uses the project’s OpenCode CLI model.'
      : 'Director uses ' + directorName() + '. Provider charges may apply.';
}

async function loadHealth() {
  const pill = (label, state, title) => h('li', { className: `pill ${state}`, title }, label);
  try {
    const { tools = {}, providers = [], on_device_writer } = await api('GET', '/api/health');
    const names = { chrome: 'Google Chrome', opencode: 'OpenCode', bloodshot: 'Bloodshot', baku: 'Baku', resolve: 'Resolve', ffmpeg: 'FFmpeg' };
    $('doctor').replaceChildren(
      ...Object.entries(names).map(([id, label]) => {
        const t = tools[id] || {};
        return pill(t.available ? label : `${label} missing`, t.available ? 'ok' : 'warn', [t.detail, t.path].filter(Boolean).join('\n') || 'Not found');
      }));
    $('bloodshot-missing').hidden = Boolean(tools.bloodshot?.available);
    store.providers = providers;
    store.opencodeReady = Boolean(tools.opencode?.available);
    store.deviceWriter = on_device_writer === true;
    if ($('dlg-plan').open) readLength();
    paintProvider();
  } catch (e) {
    $('doctor').replaceChildren(pill('Server offline', 'warn', e.message));
    log('Doctor', e.message, true);
  }
}

/* ---------- wiring ---------- */

const value = (el) => el.type === 'checkbox' ? el.checked : el.type === 'number' ? Math.round(Number(el.value)) : el.value;
const formBody = (form) => Object.fromEntries([...form.elements].filter((el) => el.name).map((el) => [el.name, value(el)]));

function onShotInput({ target }) {
  if (!target.name || !store.shotId) return;
  if (target.name === 'kind' && ($('studio-method').hidden || !['baku_3d', 'bloodshot_3d'].includes(target.value))) return;
  if (target.type === 'number' && !target.validity.valid) return; // keep the last valid number
  const draft = (store.shotDrafts[store.shotId] ??= {});
  if (target.name.startsWith('bloodshot.')) {
    draft.bloodshot = { ...PRODUCT_DEFAULTS, ...viewShot(store.shotId).bloodshot, [target.name.slice(10)]: value(target) };
  } else draft[target.name] = value(target);
  if (target.name === 'kind') {
    const allowed = TEMPLATES[draft.kind];
    if (allowed && !allowed.includes(viewShot(store.shotId).template)) draft.template = allowed[0];
    if (draft.kind !== savedShot(store.shotId).kind && (savedShot(store.shotId).scene || savedShot(store.shotId).world)) {
      Object.assign(draft, { scene: null, world: '', reset_world: false, template: allowed?.[0] || '' });
    }
  } else if (target.name === 'template' && draft.template !== 'directed' && (viewShot(store.shotId).scene || viewShot(store.shotId).world)) {
    Object.assign(draft, { scene: null, world: '', reset_world: false });
  }
  paint();
}

function wire() {
  $('project-select').onchange = async (e) => {
    const id = e.target.value;
    if (!(await leaveProject())) { paintControls(); return; }
    try { await loadProject(id); } catch (err) { setStatus(err.message, 'err'); log('Open project', err.message, true); paintControls(); }
  };
  $('btn-new').onclick = openNewProject;
  $('btn-delete-project').onclick = () => {
    if (!confirm(`Delete "${store.project.name}" with all its renders and exports? This cannot be undone.`)) return;
    job('Delete project', async (pid) => {
      await api('DELETE', projectPath(pid));
      Object.assign(store, { project: null, timeline: null, shotId: '', shotDrafts: {}, projectDraft: {} });
      history.replaceState(null, '', location.pathname);
      await loadProjects();
      if (store.projects[0]) await loadProject(store.projects[0].id);
    });
  };

  $('btn-plan').onclick = () => {
    $('plan-form').elements.brief.value = store.projectDraft.brief ?? store.project.brief ?? '';
    $('plan-form').elements.style.value = store.project.style || '';
    $('plan-form').elements.creative_direction.value = store.project.creative_direction || '';
    $('plan-form').elements.prefer_local_3d.checked = store.project.prefer_local_3d === true || $('plan-form').elements.via.value === 'device';
    $('plan-form').elements.site_use.value = store.project.site_use || '';
    refreshSiteChoice();
    clearSuggestion();
    showLength(store.projectDraft.story_length ?? store.project.story_length);
    $('dlg-plan').showModal();
  };
  $('dlg-plan').onclose = () => {
    if (!$('dlg-plan').open) { clearDurationRequest(); clearSuggestion(); }
  };
  $('cinemify-request').onclick = cinemifyBrief;
  $('cinemify-stop').onclick = $('cinemify-discard').onclick = () => {
    clearSuggestion();
    $('cinemify-request').focus();
  };
  $('cinemify-add').onclick = () => {
    const direction = $('cinemify-direction').value.trim();
    if (!suggestion?.ready || !direction || !$('dlg-plan').open) return;
    const brief = $('plan-form').elements.brief;
    brief.value += '\n\n' + direction;
    suggestDuration();
    readLength();
    clearSuggestion();
    brief.focus();
    brief.setSelectionRange(brief.value.length, brief.value.length);
  };
  $('plan-form').onkeydown = e => {
    if (e.key === 'Enter' && e.target.tagName === 'INPUT' && !e.isComposing) e.preventDefault();
  };
  $('duration-presets').onclick = ({ target }) => {
    const preset = target.dataset.ms;
    if (!preset) return;
    if (preset === '0') { showLength(); return; }
    clearDurationRequest();
    if (preset === 'custom') {
      for (const button of $('duration-presets').children) button.setAttribute('aria-pressed', String(button === target));
      $('story-target').focus();
      $('story-target').select();
    } else {
      $('story-target').value = storyClock(Number(preset));
    }
    readLength();
    paintCinemify();
  };
  $('plan-form').oninput = ({ target }) => {
    if (target.name === 'brief') suggestDuration();
    if (Object.values(storyFields).includes(target.id)) {
      if (inferredDuration && target.id !== 'story-target') $('story-target').value = '';
      clearDurationRequest();
    }
    refreshSiteChoice(target.name === 'brief');
    if (target !== $('cinemify-direction')) {
      $('cinemify-error').hidden = true;
      readLength();
    }
    paintCinemify();
  };
  $('save-duration').onclick = async () => {
    const length = readLength(true, true);
    if (!length) return;
    store.projectDraft.story_length = length;
    if (await job('Save duration', flush)) {
      $('plan-hint').textContent = 'Duration saved. ' + $('plan-hint').textContent;
    } else {
      $('plan-error').textContent = $('status-text').textContent;
      $('plan-error').hidden = false;
    }
  };
  $('preview-quality').onchange = paintControls;
  $('btn-render-all').onclick = () => localPreviewSelected() ? previewFilm() : renderAll();
  wirePanels();
  wireDirection();
  wireOptics();
  wireMaterials();
  wireShader();
  wireBudget();
  wireRules();
  wireTimeline();
  $('btn-resolve').onclick = () => $('dlg-resolve').showModal();
  $('btn-render-shot').onclick = renderShot;
  $('btn-convert').onclick = () => {
    const wasOpen = !$('shot-convert').hidden;
    $('shot-convert').hidden = wasOpen;
    $('btn-convert').setAttribute('aria-expanded', String(!wasOpen));
    $('btn-convert').textContent = wasOpen ? 'Convert shot' : 'Cancel';
    if (!wasOpen) $('convert-methods').querySelector('button')?.focus();
  };
  $('convert-methods').onclick = async ({ target }) => {
    const to = target.dataset.to;
    const id = store.shotId;
    if (!to || !id || !$('shot-form').reportValidity()) return;
    const ok = await job('Convert shot', async pid => {
      await flush(pid);
      const response = await api('POST', shotPath(pid, id, '/convert'), { to, updated_at_ms: store.project.updated_at_ms });
      delete store.shotOut[id];
      accept(pid, response);
    }, { shotId: id });
    if (ok && store.shotId === id) {
      $('btn-convert').focus();
      if (to === 'local' && needsScene(savedShot(id))) $('shot-form').elements.prompt.focus();
    }
  };
  $('btn-add-shot').onclick = () => job('Add shot', async (pid) => {
    await flush(pid);
    await createShot(pid, { name: `Shot ${shots().length + 1}`, kind: 'title_card', template: 'title_card', duration_ms: 2000, headline: store.project.brand?.name || '', camera_motion: 'zoom_in' });
  });

  $('project-form').oninput = ({ target }) => {
    if (target.name && target.validity.valid) { store.projectDraft[target.name] = value(target); setStatus('Project has unsaved edits'); }
  };
  $('project-form').onsubmit = (e) => { e.preventDefault(); job('Save project', flush); };
  $('shot-form').oninput = onShotInput;
  $('shot-form').onsubmit = (e) => { e.preventDefault(); job('Save shot', flush); };
  $('video-reference').onchange = e => {
    const input = $('shot-form').elements.image_path;
    input.value = e.target.value;
    onShotInput({ target: input });
  };
  $('btn-first-frame').onclick = () => {
    $('first-frame-file').value = '';
    $('first-frame-file').click();
  };
  $('first-frame-file').onchange = e => {
    const file = e.target.files?.[0];
    const id = store.shotId;
    if (!file || viewShot(id)?.kind !== 'gemini_veo') return;
    job('Import first frame', async pid => {
      const { png } = await importImage(file);
      const image = await api('POST', projectPath(pid, '/motion-image'), { png });
      if (pid !== store.project?.id || viewShot(id)?.kind !== 'gemini_veo') return;
      (store.shotDrafts[id] ??= {}).image_path = image.path;
    });
  };

  $('new-form').onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target;
    const body = formBody(form);
    if (!(await leaveProject())) return;
    const made = await job('Create project', async () => {
      const res = await api('POST', '/api/projects', { ...body, device_defaults: true });
      await loadProjects();
      openProject(res);
    });
    const note = form.querySelector('[data-error]');
    note.hidden = made;
    if (made) { form.reset(); $('dlg-new').close(); } else note.textContent = $('status-text').textContent;
  };
  $('plan-form').onsubmit = (e) => {
    e.preventDefault();
    if (suggestion || store.busy || durationRequest || !$('dlg-plan').open) return;
    const story_length = readLength(true);
    if (!story_length) return;
    const body = { ...formBody(e.target), story_length };
    const providerPreview = e.submitter === $('plan-preview');
    // With two actions in the form an implicit submit must not choose a
    // chargeable board write when the user intended to preview the film.
    if (providerPreviewSelected() && !providerPreview && e.submitter !== $('plan-shots')) return;
    if (providerPreview && (!providerPreviewSelected() || $('plan-preview').disabled)) return;
    if (body.via === 'device' || providerPreview) {
      if (!body.prefer_local_3d || (body.via === 'device' && deviceProblem())) return;
      body.silent = !$('plan-score-input').checked;
    }
    $('dlg-plan').close();
    if (!body.site_use && !store.project.site_use) delete body.site_use;
    plan(body, providerPreview);
  };
  $('resolve-form').onsubmit = (e) => {
    e.preventDefault();
    $('dlg-resolve').close();
    const { mode, lut } = formBody(e.target);
    syncResolve(lut.trim() ? { mode, lut: lut.trim() } : { mode });
  };
  for (const el of document.querySelectorAll('[data-close]')) el.onclick = () => el.closest('dialog').close();

  const tabs = [...document.querySelectorAll('[role=tab]')];
  const showTab = (tab) => {
    store.tab = tab.dataset.tab;
    if (store.tab === 'console') $('tab-console').classList.remove('alert');
    paintViewer();
    paintPlayhead();
    if (store.tab === 'console') $('log').scrollTop = $('log').scrollHeight;
  };
  for (const tab of tabs) {
    tab.onclick = () => showTab(tab);
    tab.onkeydown = (e) => {
      const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (!by) return;
      const next = tabs[(tabs.indexOf(tab) + by + tabs.length) % tabs.length];
      showTab(next);
      next.focus();
    };
  }
  $('status').onclick = () => showTab($('tab-console'));
  $('btn-clear-log').onclick = () => $('log').replaceChildren();
  $('btn-doctor').onclick = loadHealth;

  const drawer = $('director');
  const toggleDirector = (open) => {
    drawer.inert = !open;
    $('btn-director').setAttribute('aria-expanded', String(open));
    (open ? $('director-form').elements.prompt : $('btn-director')).focus();
  };
  $('btn-director').onclick = () => toggleDirector(drawer.inert);
  $('btn-director-close').onclick = () => toggleDirector(false);
  const directorForm = $('director-form');
  directorForm.elements.model.addEventListener('input', paintProvider);
  const input = directorForm.elements.model;
  input.autocomplete = 'off';
  input.spellcheck = false;
  input.addEventListener('input', () => {
    const value = input.value.trim();
    const segments = value.split(/[\/:#]/);
    const valid = !value || (value.length <= 192 && !value.includes('sk-') &&
      segments.every(s => !['.', '..'].includes(s) && /^(?!oc_|sk_|AIza|-)[\w.-]{1,160}$/.test(s)));
    input.setCustomValidity(valid ? '' : 'Enter a model ID. Manage credentials in Crimson’s Settings.');
  });
  directorForm.elements.model.value = DEFAULT_MODEL;
  $('chips').append(...CHIPS.map(([label, prompt]) => h('button', { type: 'button', onclick: () => { directorForm.elements.prompt.value = prompt; directorForm.elements.prompt.focus(); } }, label)));
  directorForm.onsubmit = async (e) => {
    e.preventDefault();
    const { prompt, model } = formBody(directorForm);
    directorForm.reset();
    if (!(await direct(prompt, model.trim())) && !directorForm.elements.prompt.value) {
      directorForm.elements.prompt.value = prompt;
      directorForm.elements.model.value = model;
      paintProvider();
    }
  };
  directorForm.elements.prompt.onkeydown = (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); if (!store.busy) directorForm.requestSubmit(); } };

  addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !drawer.inert && !document.querySelector('dialog[open]')) toggleDirector(false);
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (hasDrafts()) job('Save edits', flush); }
  });
  addEventListener('resize', paintTimeline);
  addEventListener('beforeunload', (e) => { if (hasDrafts() || store.busy || panel || direction) e.preventDefault(); });
}

async function boot() {
  wire();
  paint();
  loadHealth();
  try {
    await loadProjects();
    let wanted = '';
    try { wanted = decodeURIComponent(location.hash.slice(1)); } catch { /* malformed hash */ }
    const first = store.projects.find((p) => p.id === wanted) || store.projects[0];
    if (first) await loadProject(first.id);
  } catch (e) {
    setStatus(e.message, 'err');
    log('Studio', e.message, true);
  }
}

boot();
