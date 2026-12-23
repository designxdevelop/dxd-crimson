'use strict';

const DEFAULT_MODEL = 'anthropic/claude-sonnet-5-6';
const KIND_CODE = { gemini_image: 'IMAGE', gemini_veo: 'VIDEO', baku_3d: 'BAKU', blender_3d: 'BLENDER', title_card: 'TITLE', media: 'MEDIA' };
const BAKU_TEMPLATES = ['product_turntable', 'title_monolith', 'device_showcase'];
const BLENDER_TEMPLATES = ['product_hero', 'title_card', 'image_card_3d'];
const TEMPLATES = { baku_3d: BAKU_TEMPLATES, blender_3d: BLENDER_TEMPLATES, title_card: ['title_card'] };
const SIZES = { '16:9': [1920, 1080], '9:16': [1080, 1920], '1:1': [1080, 1080] };
const CHIPS = [
  ['Tighten pacing for 9:16 Reels', 'Tighten the pacing for 9:16 Reels: open on the strongest visual, keep every shot under two seconds, and cut anything that repeats.'],
  ['Write a Baku 3D hero shot', 'Write a Baku 3D hero shot for this project: pick the best Baku template, or write a custom Psychoscript, then set its prompt, headline and camera motion.'],
  ['Generate punchier marketing copy', 'Rewrite every headline and subheadline to be punchier. Headlines of four words or fewer, one idea per shot.'],
];

const $ = (id) => document.getElementById(id);
const store = {
  projects: [], project: null, timeline: null, shotId: '', tab: 'shot',
  shotDrafts: {},   // shot id -> edited fields not saved yet
  projectDraft: {}, // dotted path -> value not saved yet
  outputs: {},      // newest export paths reported by the server
  shotOut: {},      // shot id -> output_path of the last render
  videoUrl: '', busy: null, rev: Date.now(), loadSeq: 0,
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

const shots = () => store.project?.shots || [];
const savedShot = (id) => shots().find((s) => s.id === id);
const viewShot = (id) => { const s = savedShot(id); return s && { ...s, ...store.shotDrafts[id] }; };
const timing = (id) => store.timeline?.shots?.find((t) => t.id === id);
const exportsNow = () => ({ ...store.project?.exports, ...store.outputs });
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

async function api(method, path, body) {
  const init = { method };
  if (method === 'POST' || method === 'PUT') {
    init.headers = { 'content-type': 'application/json' };
    init.body = JSON.stringify(body ?? {});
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
  if (res.project?.shots) store.project = res.project;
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
async function flush(pid) {
  for (const id of Object.keys(store.shotDrafts)) {
    const draft = store.shotDrafts[id];
    const body = { ...savedShot(id), ...draft };
    delete store.shotDrafts[id];
    try { accept(pid, await api('PUT', shotPath(pid, id), body)); } catch (e) {
      store.shotDrafts[id] = { ...draft, ...store.shotDrafts[id] };
      throw e;
    }
  }
  if (!Object.keys(store.projectDraft).length) return;
  const draft = store.projectDraft;
  const body = structuredClone(store.project);
  for (const [path, value] of Object.entries(draft)) setPath(body, path, value);
  if (draft['format.aspect']) [body.format.width, body.format.height] = SIZES[draft['format.aspect']];
  store.projectDraft = {};
  try {
    accept(pid, await api('PUT', projectPath(pid), body));
    loadProjects().catch(() => {});
  } catch (e) {
    store.projectDraft = { ...draft, ...store.projectDraft };
    throw e;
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
}

function paintControls() {
  const busy = Boolean(store.busy);
  for (const el of document.querySelectorAll('[data-op]')) {
    el.disabled = busy || ('needsProject' in el.dataset && !store.project) || ('needsShots' in el.dataset && !shots().length);
  }
  if (busy) setStatus(store.busy.label, 'busy');
  paintClock();
  const select = $('project-select');
  select.replaceChildren(...store.projects.map((p) => h('option', { value: p.id }, p.name || p.id)));
  if (!store.projects.length) select.append(h('option', { value: '' }, 'No projects'));
  select.disabled = !store.projects.length;
  select.value = store.project?.id || '';
}

function fill(form, valueOf) {
  for (const el of form.elements) {
    if (!el.name) continue;
    const value = String(valueOf(el.name) ?? '');
    if (el.tagName === 'SELECT' && value && ![...el.options].some((o) => o.value === value)) el.append(h('option', { value }, value));
    if (el.value !== value) el.value = value;
  }
}

function paintProjectForm() {
  const p = store.project;
  $('format-readout').textContent = p ? `${p.format.aspect} ${p.format.fps}fps` : '';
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

function paintInspector() {
  const shot = viewShot(store.shotId);
  $('shot-form').hidden = !shot;
  $('inspector-empty').hidden = Boolean(shot);
  if (!shot) return;
  const form = $('shot-form');
  fill(form, (name) => shot[name]);
  for (const el of form.querySelectorAll('[data-for]')) el.hidden = !el.dataset.for.split(' ').includes(shot.kind);
  const [state, label] = shotState(shot);
  $('inspector-id').textContent = shot.id;
  $('inspector-status').textContent = label;
  $('inspector-status').dataset.state = state;
  $('shot-error').hidden = !shot.last_error;
  $('shot-error').textContent = shot.last_error || '';
  const t = timing(shot.id);
  $('shot-tc').textContent = t ? `${t.start_tc} to ${t.end_tc}, ${t.frames} frames` : '';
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
  if (store.tab === 'master') return { paths: [exportsNow().master_mp4], empty: 'No master yet. Assemble MP4 joins the rendered shots.' };
  if (store.tab === 'sheet') return { paths: [exportsNow().contact_sheet], empty: 'No contact sheet yet. Assemble MP4 creates one.' };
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
  const onerror = () => stage.replaceChildren(shot ? slate(shot, 'File could not be loaded') : h('p', { className: 'empty' }, 'File could not be loaded. Assemble again to replace it.'));
  stage.replaceChildren(isVideo(path)
    ? loadVideo(h('video', { controls: true, playsInline: true, onerror, ontimeupdate: paintPlayhead }), url)
    : h('img', { src: url, alt: shot ? `Render of ${shot.name}` : 'Contact sheet', onerror }));
}

function loadVideo(video, url) {
  video.src = url;
  return video;
}

function paintDownloads(pid) {
  const x = exportsNow();
  const links = [['MP4', x.master_mp4], ['FCPXML', x.fcpxml_path], ['EDL', x.edl_path]]
    .map(([label, path]) => [label, path, mediaUrl(pid, path)]).filter(([, , url]) => url)
    .map(([label, path, url]) => h('a', { href: url, download: path.split(/[\\/]/).pop() }, label));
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
      const cut = !shot.transition || shot.transition === 'cut';
      const badge = h('span', { className: `xfade${cut ? ' cut' : ''}` }, cut ? 'cut' : `${shot.transition === 'crossfade' ? 'xfade' : shot.transition} ${shot.transition_ms}`);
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
  Object.assign(store, { project: res.project, timeline: res.timeline || null, shotId: res.project.shots?.[0]?.id || '', shotDrafts: {}, projectDraft: {}, outputs: {}, shotOut: {}, rev: Date.now() });
  history.replaceState(null, '', `#${encodeURIComponent(res.project.id)}`);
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
  if (copy.kind === 'gemini_image') copy.image_path = '';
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
    await flush(pid);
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
  store.shotOut = {};
}

const renderAll = () => job('Render all shots', async (pid) => {
  await flush(pid);
  const res = await api('POST', projectPath(pid, '/render-all'), { preview: $('preview-quality').checked });
  newMedia(pid);
  if (res.master_mp4 && store.project?.id === pid) store.tab = 'master';
  finish(pid, res, 'Render all', res.master_mp4 && 'Some shots failed to render, so the master is incomplete.');
}, { poll: true });

const assemble = (aspect) => job('Assemble MP4', async (pid) => {
  await flush(pid);
  const res = await api('POST', projectPath(pid, '/assemble'), aspect ? { aspect } : {});
  newMedia(pid);
  if (res.ok !== false && res.master_mp4 && store.project?.id === pid) store.tab = 'master';
  finish(pid, res, 'Assemble');
  await refetch(pid);
});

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

const plan = (body) => job('AI Plan', async (pid) => {
  await flush(pid);
  const res = await api('POST', projectPath(pid, '/plan'), body);
  newMedia(pid);
  finish(pid, res, 'AI Plan');
});

function turn(who, text, { log: detail, error } = {}) {
  const el = h('div', { className: `turn ${who === 'You' ? 'you' : ''} ${error ? 'err' : ''}` }, h('span', {}, who), h('pre', {}, text));
  if (detail) el.append(h('details', {}, h('summary', {}, 'Run details'), h('pre', {}, detail)));
  $('transcript').append(el);
  el.scrollIntoView({ block: 'nearest' });
}

async function direct(prompt, model) {
  turn('You', prompt);
  let answered = false;
  const done = await job('OpenCode Director', async (pid) => {
    await flush(pid);
    const res = await api('POST', projectPath(pid, '/opencode'), { prompt, model });
    const { text, tools } = readOpencode(res.output);
    const failed = res.ok === false;
    if (store.project?.id === pid) {
      turn(model, text || (failed ? 'OpenCode failed without output.' : 'Finished without a written reply.'), { log: [...tools, res.log].filter(Boolean).join('\n'), error: failed });
      answered = true;
    }
    log('OpenCode Director', [text, ...tools, res.log].filter(Boolean).join('\n'), failed);
    newMedia(pid);
    await refetch(pid); // the Director may have edited shots through MCP
    if (failed) throw Object.assign(new Error('OpenCode Director failed. See the console for the output.'), { logged: true });
  });
  if (!done && !answered) turn(model, $('status-text').textContent, { error: true });
  return done;
}

/* ---------- doctor ---------- */

async function loadHealth() {
  const pill = (label, state, title) => h('li', { className: `pill ${state}`, title }, label);
  try {
    const { tools = {}, providers = [] } = await api('GET', '/api/health');
    const names = { blood: 'Blood', opencode: 'OpenCode', baku: 'Baku', blender: 'Blender', resolve: 'Resolve', ffmpeg: 'FFmpeg' };
    $('doctor').replaceChildren(
      ...Object.entries(names).map(([id, label]) => {
        const t = tools[id] || {};
        return pill(t.available ? label : `${label} missing`, t.available ? 'ok' : 'warn', [t.detail, t.path].filter(Boolean).join('\n') || 'Not found');
      }),
      pill(tools.gemini_configured ? 'Gemini key' : 'Gemini key missing', tools.gemini_configured ? 'ok' : 'warn', tools.gemini_configured ? 'Gemini API key found' : 'Set a Gemini API key and restart Crimson'));
    const gemini = providers.find((p) => p.id === 'gemini');
    const active = gemini?.status === 'ready';
    $('provider-gemini').className = `pill ${active ? 'ok' : 'warn'}`;
    $('provider-gemini').textContent = active ? 'Google Gemini active' : 'Google Gemini needs a key';
    $('provider-gemini').title = gemini?.name || '';
  } catch (e) {
    $('doctor').replaceChildren(pill('Server offline', 'warn', e.message));
    log('Doctor', e.message, true);
  }
}

/* ---------- wiring ---------- */

const value = (el) => (el.type === 'number' ? Math.round(Number(el.value)) : el.value);
const formBody = (form) => Object.fromEntries([...form.elements].filter((el) => el.name).map((el) => [el.name, value(el)]));

function onShotInput({ target }) {
  if (!target.name || !store.shotId) return;
  if (target.type === 'number' && !target.validity.valid) return; // keep the last valid number
  const draft = (store.shotDrafts[store.shotId] ??= {});
  draft[target.name] = value(target);
  if (target.name === 'kind') {
    const allowed = TEMPLATES[draft.kind];
    if (allowed && !allowed.includes(viewShot(store.shotId).template)) draft.template = allowed[0];
  }
  if (target.name === 'template') { // a template belongs to one engine
    const { kind, template } = viewShot(store.shotId);
    if (!TEMPLATES[kind]?.includes(template)) draft.kind = BAKU_TEMPLATES.includes(template) ? 'baku_3d' : 'blender_3d';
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
    $('dlg-plan').showModal();
  };
  $('btn-render-all').onclick = renderAll;
  $('btn-assemble').onclick = () => assemble();
  $('btn-assemble-variant').onclick = () => assemble($('assemble-aspect').value);
  $('btn-resolve').onclick = () => $('dlg-resolve').showModal();
  $('btn-render-shot').onclick = renderShot;
  $('btn-add-shot').onclick = () => job('Add shot', async (pid) => {
    await flush(pid);
    await createShot(pid, { name: `Shot ${shots().length + 1}`, kind: 'title_card', template: 'title_card', duration_ms: 2000, headline: store.project.brand?.name || '', transition: 'crossfade', transition_ms: 350, camera_motion: 'zoom_in' });
  });

  $('project-form').oninput = ({ target }) => {
    if (target.name && target.validity.valid) { store.projectDraft[target.name] = value(target); setStatus('Project has unsaved edits'); }
  };
  $('project-form').onsubmit = (e) => { e.preventDefault(); job('Save project', flush); };
  $('shot-form').oninput = onShotInput;
  $('shot-form').onsubmit = (e) => { e.preventDefault(); job('Save shot', flush); };

  $('new-form').onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target;
    const body = formBody(form);
    if (!(await leaveProject())) return;
    const made = await job('Create project', async () => {
      const res = await api('POST', '/api/projects', body);
      await loadProjects();
      openProject(res);
    });
    const note = form.querySelector('[data-error]');
    note.hidden = made;
    if (made) { form.reset(); $('dlg-new').close(); } else note.textContent = $('status-text').textContent;
  };
  $('plan-form').onsubmit = (e) => { e.preventDefault(); $('dlg-plan').close(); plan(formBody(e.target)); };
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
  directorForm.elements.model.value = DEFAULT_MODEL;
  $('chips').append(...CHIPS.map(([label, prompt]) => h('button', { type: 'button', onclick: () => { directorForm.elements.prompt.value = prompt; directorForm.elements.prompt.focus(); } }, label)));
  directorForm.onsubmit = async (e) => {
    e.preventDefault();
    const { prompt, model } = formBody(directorForm);
    directorForm.reset(); // also clears the required-field error state
    directorForm.elements.model.value = model;
    if (!(await direct(prompt, model.trim())) && !directorForm.elements.prompt.value) directorForm.elements.prompt.value = prompt;
  };
  directorForm.elements.prompt.onkeydown = (e) => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); if (!store.busy) directorForm.requestSubmit(); } };

  addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !drawer.inert && !document.querySelector('dialog[open]')) toggleDirector(false);
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') { e.preventDefault(); if (hasDrafts()) job('Save edits', flush); }
  });
  addEventListener('resize', paintTimeline);
  addEventListener('beforeunload', (e) => { if (hasDrafts() || store.busy) e.preventDefault(); });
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
