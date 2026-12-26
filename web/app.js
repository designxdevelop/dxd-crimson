'use strict';

const DEFAULT_MODEL = ''; // Use the project's Director route unless a one-time CLI model is supplied.
const KIND_CODE = { website: 'WEBSITE', gemini_image: 'IMAGE', gemini_veo: 'VIDEO', bloodshot_3d: 'BLOODSHOT', baku_3d: 'BAKU', blender_3d: 'BLENDER', title_card: 'TITLE', media: 'MEDIA' };
const PRODUCT_DEFAULTS = { shape: 'monolith', orbit: 54, light: 100, roughness: 22, samples: 8 };
const TEMPLATES = {
  bloodshot_3d: ['product_turntable', 'title_monolith', 'device_showcase'],
  baku_3d: ['world', 'product_turntable', 'title_monolith', 'device_showcase', 'gold', 'molten', 'fog'],
  blender_3d: ['product_hero', 'title_card', 'image_card_3d'],
  title_card: ['title_card', 'title_accent', ...['soft', 'slam', 'stack', 'rows', 'quote'].flatMap((look) => [look, `${look}_accent`])],
};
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
  providers: [], opencodeReady: false, batchIndex: 0, busy: null, rev: Date.now(), loadSeq: 0,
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

const shots = () => store.project?.shots || [];
const savedShot = (id) => shots().find((s) => s.id === id);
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
  if (res.project?.shots) { store.project = res.project; store.outputs = {}; }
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
    if (typeof body.cast === 'string') body.cast = body.cast.split(',').map((n) => n.trim()).filter(Boolean);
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
async function beforeGeneration(pid) {
  const reviewed = JSON.stringify(store.project.provider);
  await flush(pid);
  await refetch(pid);
  if (JSON.stringify(store.project.provider) !== reviewed) {
    throw Error('The providers changed in another window. Review the updated models before retrying.');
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
  const select = $('project-select');
  select.replaceChildren(...store.projects.map((p) => h('option', { value: p.id }, p.name || p.id)));
  if (!store.projects.length) select.append(h('option', { value: '' }, 'No projects'));
  select.disabled = busy || !store.projects.length;
  $('btn-new').disabled = busy;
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

function paintInspector() {
  const shot = viewShot(store.shotId);
  $('shot-form').hidden = !shot;
  $('inspector-empty').hidden = Boolean(shot);
  if (!shot) return;
  const form = $('shot-form');
  form.elements.template.replaceChildren(...(TEMPLATES[shot.kind] || []).map((t) => new Option(t.replaceAll('_', ' '), t)));
  form.elements.cast.placeholder = (store.project.cast || []).map((m) => m.name).join(', ') || 'This video has no cast';
  const product = { ...PRODUCT_DEFAULTS, ...shot.bloodshot };
  fill(form, (name) => name.startsWith('bloodshot.') ? product[name.slice(10)] : (Array.isArray(shot[name]) ? shot[name].join(', ') : shot[name]));
  for (const el of form.querySelectorAll('[data-for]')) el.hidden = !el.dataset.for.split(' ').includes(shot.kind);
  $('product-settings').disabled = shot.kind !== 'bloodshot_3d';
  $('product-shape').hidden = shot.template !== 'product_turntable';
  if (shot.kind === 'gemini_veo') paintFirstFrame(shot);
  const [state, label] = shotState(shot);
  $('inspector-id').textContent = shot.id;
  $('inspector-status').textContent = label;
  $('inspector-status').dataset.state = state;
  $('shot-error').hidden = !shot.last_error;
  $('shot-error').textContent = shot.last_error || '';
  const t = timing(shot.id);
  $('shot-tc').textContent = t ? `${t.start_tc} to ${t.end_tc}, ${t.frames} frames` : '';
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
  Object.assign(store, { project: res.project, timeline: res.timeline || null, shotId: res.project.shots?.[0]?.id || '', shotDrafts: {}, projectDraft: {}, outputs: {}, shotOut: {}, batchIndex: 0, rev: Date.now() });
  history.replaceState(null, '', `#${encodeURIComponent(res.project.id)}`);
  $('director-form').reset();
  $('director-form').elements.model.setCustomValidity('');
  $('plan-form').elements.via.value = 'provider';
  $('plan-form').elements.shot_count.value = '0';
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
      $('plan-form').elements.via.value = 'provider';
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
function showLength(length = {}) {
  for (const [key, id] of Object.entries(storyFields)) $(id).value = storyClock(length?.[key]);
  readLength();
}

function readLength(report = false, savingOnly = false) {
  const { via, shot_count } = $('plan-form').elements;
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
  const offline = via.value === 'template';
  hint.classList.toggle('warn', !offline && sections > 1);
  hint.textContent = (offline ? 'The free template creates a timed outline offline. ' :
    sections > 1 ? 'This plan uses ' + sections + ' requests. Provider charges may apply. ' : '') +
    'Aim for at least 5 seconds per shot.';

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

function paintCinemify() {
  const { brief, style, via, prefer_local_3d } = $('plan-form').elements;
  const settings = store.project?.provider || {};
  const id = settings.active || 'gemini';
  const model = settings[id === 'gemini' ? 'gemini_text_model' : id + '_model'];
  const provider = [providerName(id), model].filter(Boolean).join(' · ');
  const info = store.providers.find(p => p.id === id);
  const missing = info && info.status !== 'ready';
  const offline = via.value === 'template';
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
  via.disabled = prefer_local_3d.disabled = $('story-length').disabled = Boolean(suggestion);
  $('save-duration').disabled = $('plan-shots').disabled = Boolean(store.busy || suggestion);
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
  if (!dialog.open || !pid || suggestion || store.busy || via.value === 'template' || $('cinemify-request').disabled) return;
  const story_length = readLength(true, true);
  if (!story_length || !brief.value.trim()) return;
  const body = { brief: brief.value, style: style.value, story_length, prefer_local_3d: prefer_local_3d.checked };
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

const plan = (body) => job('AI Plan', async (pid) => {
  if (body.via === 'template') await flush(pid);
  else await beforeGeneration(pid);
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
  note.hidden = !['gemini_veo', 'gemini_image'].includes(shot?.kind);
  if (note.hidden) return;
  // A clip with a cast begins with a picture of it.
  const still = shot.image_path || shot.cast?.length;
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
    const { tools = {}, providers = [] } = await api('GET', '/api/health');
    const names = { chrome: 'Google Chrome', opencode: 'OpenCode', bloodshot: 'Bloodshot', baku: 'Baku', blender: 'Blender', resolve: 'Resolve', ffmpeg: 'FFmpeg' };
    $('doctor').replaceChildren(
      ...Object.entries(names).map(([id, label]) => {
        const t = tools[id] || {};
        return pill(t.available ? label : `${label} missing`, t.available ? 'ok' : 'warn', [t.detail, t.path].filter(Boolean).join('\n') || 'Not found');
      }));
    $('bloodshot-missing').hidden = Boolean(tools.bloodshot?.available);
    store.providers = providers;
    store.opencodeReady = Boolean(tools.opencode?.available);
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
  if (target.type === 'number' && !target.validity.valid) return; // keep the last valid number
  const draft = (store.shotDrafts[store.shotId] ??= {});
  if (target.name.startsWith('bloodshot.')) {
    draft.bloodshot = { ...PRODUCT_DEFAULTS, ...viewShot(store.shotId).bloodshot, [target.name.slice(10)]: value(target) };
  } else draft[target.name] = value(target);
  if (target.name === 'kind') {
    const allowed = TEMPLATES[draft.kind];
    if (allowed && !allowed.includes(viewShot(store.shotId).template)) draft.template = allowed[0];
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
    $('plan-form').elements.prefer_local_3d.checked = store.project.prefer_local_3d === true;
    clearSuggestion();
    showLength(store.projectDraft.story_length ?? store.project.story_length);
    $('dlg-plan').showModal();
  };
  $('dlg-plan').onclose = () => { if (!$('dlg-plan').open) clearSuggestion(); };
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
    if (preset === 'custom') {
      for (const button of $('duration-presets').children) button.setAttribute('aria-pressed', String(button === target));
      $('story-target').focus();
      $('story-target').select();
    } else {
      $('story-target').value = storyClock(Number(preset));
      readLength();
    }
  };
  $('plan-form').oninput = ({ target }) => {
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
  $('btn-render-all').onclick = renderAll;
  wirePanels();
  $('btn-resolve').onclick = () => $('dlg-resolve').showModal();
  $('btn-render-shot').onclick = renderShot;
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
      const res = await api('POST', '/api/projects', body);
      await loadProjects();
      openProject(res);
    });
    const note = form.querySelector('[data-error]');
    note.hidden = made;
    if (made) { form.reset(); $('dlg-new').close(); } else note.textContent = $('status-text').textContent;
  };
  $('plan-form').onsubmit = (e) => {
    e.preventDefault();
    if (suggestion || store.busy || !$('dlg-plan').open) return;
    const story_length = readLength(true);
    if (!story_length) return;
    $('dlg-plan').close();
    plan({ ...formBody(e.target), story_length });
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
  addEventListener('beforeunload', (e) => { if (hasDrafts() || store.busy || panel) e.preventDefault(); });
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
