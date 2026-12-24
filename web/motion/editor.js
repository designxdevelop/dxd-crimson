'use strict';

// All editing takes place in a private draft. Apply is the only message that
// changes the project, so the Mac editor can undo a Motion session in one step.
((M, imports) => {
  const $ = id => document.getElementById(id);
  const op = name => document.querySelector('[data-op="' + name + '"]');
  const svgNS = 'http://www.w3.org/2000/svg';
  const icons = {
    motion: 'M1 7h8M3 12h3M1 17h8 M15 3l8 9-8 9-8-9z',
    undo: 'M9 4 3 10l6 6M3 10h12a6 6 0 0 1 0 12',
    redo: 'M15 4l6 6-6 6M21 10H9a6 6 0 0 0 0 12',
    help: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0 M9 9a3 3 0 1 1 4 2.83c-1 .4-1 1-1 2.17 M12 17h.1',
    text: 'M4 7V4h16v3M12 4v16M8 20h8',
    shape: 'M12 14H3V3h11v8 M22 16a6 6 0 1 1-12 0 6 6 0 0 1 12 0',
    image: 'M2 5h20v14H2zM2 16l6-6 5 5 3-3 6 6 M15 8h1',
    cursor: 'm4 3 17 9-7 2 4 7-4 1-4-7-4 5z',
    camera: 'M2 6h14v12H2zM16 10l6-3v10l-6-3z',
    shot: 'M3 4h18v16H3zM7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4',
    adjustment: 'M4 7h8M16 7h4M4 17h4M12 17h8M16 7a2 2 0 1 1-4 0 2 2 0 0 1 4 0M12 17a2 2 0 1 1-4 0 2 2 0 0 1 4 0',
    caption: 'M2 5h20v14H2zM6 11h4M13 11h4M6 15h2M11 15h6',
    callout: 'M3 4h18v12h-8l-5 5v-5H3zM7 10h10',
    rect: 'M3 4h18v16H3z', ellipse: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0',
    star: 'm12 2 3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z',
    arrow: 'M3 21 20 4 M8 4h12v12', line: 'M4 20 20 4', path: 'M3 17c8 0 9-10 17-10 M2 15h3v4H2zM19 5h3v4h-3z',
    group: 'M3 7V3h4M17 3h4v4M21 17v4h-4M7 21H3v-4M7 7h7v7H7zM11 14v3h6v-6h-3',
    mask: 'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 2v20M12 8l4-4M12 13l7-7M12 18l9-9M14 21l7-7',
    plus: 'M5 12h14M12 5v14', minus: 'M5 12h14',
    snap: 'M4 3v10a8 8 0 1 0 16 0V3h-5v10a3 3 0 1 1-6 0V3zM4 8h5M15 8h5',
    guides: 'M8 4H3v5M16 4h5v5M3 15v5h5M16 20h5v-5M7 8h10v8H7z',
    eye: 'M2 12Q12-3 22 12 12 27 2 12zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    eyeOff: 'M3 3l18 18M9 5a12 12 0 0 1 13 7l-3 4M5 8l-3 4a12 12 0 0 0 13 7',
    previous: 'M6 5v14M18 5 9 12l9 7z', next: 'M18 5v14M6 5l9 7-9 7z',
    play: 'M6 4v16l14-8z', pause: 'M6 5h4v14H6zM14 5h4v14h-4z',
    loop: 'M19 9l3-3-3-3M22 6H7a4 4 0 0 0-4 4v2M5 15l-3 3 3 3M2 18h15a4 4 0 0 0 4-4v-2',
    timeline: 'M3 5v14M21 5v14M6 12h12M9 9l-3 3 3 3M15 9l3 3-3 3',
    up: 'm6 15 6-6 6 6', down: 'm6 9 6 6 6-6', right: 'm9 6 6 6-6 6', left: 'm15 6-6 6 6 6',
    duplicate: 'M9 9h12v12H9zM6 15H3V3h12v3',
    remove: 'M3 6h18M5 6l1 15h12l1-15M9 6V3h6v3M10 10v7M14 10v7',
    reset: 'M4 10a8 8 0 1 1 1 7M4 4v6h6',
    lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2',
    unlock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0M12 15v2',
    key: 'M12 3 21 12l-9 9-9-9z', close: 'M6 6l12 12M6 18 18 6',
    alignLeft: 'M3 3v18M7 5h14v5H7zM7 14h8v5H7z',
    alignRight: 'M21 3v18M3 5h14v5H3zM9 14h8v5H9z',
    alignX: 'M12 2v20M3 5h18v5H3zM6 14h12v5H6z',
    alignTop: 'M3 3h18M5 7v14h5V7zM14 7v8h5V7z',
    alignBottom: 'M3 21h18M5 3v14h5V3zM14 9v8h5V9z',
    alignY: 'M2 12h20M5 3v18h5V3zM14 6v12h5V6z',
    import: 'M3 15v5h18v-5M12 3v12M7 10l5 5 5-5',
  };
  function svg(tag, values = {}) {
    const el = document.createElementNS(svgNS, tag);
    for (const [key, value] of Object.entries(values)) el.setAttribute(key, value);
    return el;
  }
  function icon(name) {
    const el = svg('svg', { class: 'icon', viewBox: '0 0 24 24', 'aria-hidden': 'true', fill: 'none',
      stroke: 'currentColor', 'stroke-width': 1.8, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
    el.append(svg('path', { d: icons[name] || icons.motion, fill: ['play', 'pause'].includes(name) ? 'currentColor' : 'none' }));
    return el;
  }
  function h(tag, props, ...children) {
    const el = document.createElement(tag);
    for (const [key, val] of Object.entries(props || {})) {
      if (val == null) continue;
      if (key in el && !key.startsWith('aria')) el[key] = val;
      else el.setAttribute(key, val);
    }
    el.append(...children.flat().filter(c => c != null && c !== false));
    return el;
  }
  const div = (className, ...children) => h('div', { className }, ...children);
  const span = (text, className) => h('span', { className }, text);
  const note = text => h('p', { className: 'muted' }, text);
  function button(label, action, className = '', glyph = '', text = !glyph) {
    const el = h('button', { type: 'button', title: label, 'aria-label': label, className }, glyph && icon(glyph), text && label);
    el.addEventListener('click', action);
    return el;
  }
  function select(label, pairs, value, pick) {
    const el = h('select', { 'aria-label': label, title: label }, pairs.map(pair => {
      const [key, title] = Array.isArray(pair) ? pair : [pair, pair];
      return h('option', { value: String(key) }, title);
    }));
    el.value = String(value);
    el.addEventListener('change', () => pick(el.value));
    return el;
  }
  for (const el of document.querySelectorAll('[data-icon]')) {
    if (!el.textContent && el.title) el.setAttribute('aria-label', el.title);
    el.prepend(icon(el.dataset.icon));
  }
  const pressed = (el, state) => el.setAttribute('aria-pressed', String(Boolean(state)));
  const hide = (id, state) => { $(id).hidden = state; };
  const menu = $('menu');
  let toastTimer = 0;
  function toast(text, error = false) {
    $('toast').textContent = text; $('toast').classList.toggle('error', error);
    hide('toast', false);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => hide('toast', true), error ? 6500 : 3100);
  }

  // Native and web hosts share this protocol. Only the host looks up local files.
  function send(message) {
    const bridge = window.webkit?.messageHandlers?.motion;
    if (bridge) bridge.postMessage(message);
    else if (window.parent !== window) window.parent.postMessage(message, location.origin);
  }

  const state = {
    clips: [], motions: {}, layers: [], format: {}, brand: {}, duration: 0, fps: 30, bpm: 120,
    head: 0, selected: null, history: new M.History(), initial: '', aspect: '',
    snap: true, safe: false, clean: false, loop: false, maskEditing: false, pixels: false, playing: false, tab: 'edit', property: 'scale',
    webFocus: new Map(), layouts: [], zoom: 1, offsetX: 0, offsetY: 0, timeZoom: 1, collapsed: new Set(), sections: new Set(), busy: false,
  };
  const s = state;
  let sources = new Map(), previewNumber = 0, inflight = null, previewQueued = false;
  let playFrame = 0, drag = null, spaceDown = false, stageW = 0, stageH = 0;
  let labelW = 170, laneW = 1, frame = 33, last = 0;
  const activeClip = () => s.clips.find(c => c.start_ms <= s.head && s.head < c.end_ms) || s.clips.at(-1);
  const ratio = () => s.aspect ? s.aspect.split(':').reduce((a, b) => +a / +b) : s.format.width / s.format.height;
  const projectShape = () => s.format.aspect || M.aspectKey(s.format.width, s.format.height);
  function canvasSize() {
    if (!s.aspect || s.aspect === projectShape()) return s.format;
    const edge = Math.min(s.format.width, s.format.height);
    const even = n => Math.round(n / 2) * 2;
    return { width: even(edge * Math.max(1, ratio())), height: even(edge * Math.max(1, 1 / ratio())) };
  }
  const clock = t => M.asTimecode(t, s.fps);
  const snapFrame = t => M.clamp(M.frameMS(t, s.fps), 0, last);
  function allLayers(includeCollapsed = true) {
    const result = [];
    function rows(stack, start, end, depth, disabled, parent) {
      for (let i = stack.length - 1; i >= 0; --i) {
        const item = stack[i];
        const at = start + (item.start_ms || 0);
        const until = item.duration_ms ? Math.min(end, at + item.duration_ms) : end;
        const entry = { item, stack, i, at, until, start, end, depth, disabled, parent };
        result.push(entry);
        if (Array.isArray(item.layers) && depth < 12 && (includeCollapsed || !s.collapsed.has(item.id))) {
          rows(item.layers, at, until, depth + 1, disabled || item.locked, entry);
        }
      }
    }
    rows(s.layers, 0, s.duration, 0, false, null);
    return result;
  }
  const byId = id => id ? allLayers().find(e => e.item.id === id) : null;
  function current() {
    const layer = byId(s.selected);
    if (layer) return layer;
    const clip = activeClip();
    return { item: s.motions[clip.id], at: clip.start_ms, until: clip.end_ms, shot: clip };
  }
  const subject = () => current().item;
  const effective = () => M.resolve(subject(), s.aspect);
  const locked = e => e.disabled || e.item.locked;
  const elapsed = (e = current()) => (e.shot?.offset || 0) + M.clamp(s.head - e.at, 0, Math.max(0, e.until - e.at - 1));
  const snapshot = () => JSON.stringify({ motions: s.motions, layers: s.layers, selected: s.selected, head: s.head, aspect: s.aspect });
  const changes = () => JSON.stringify([s.motions, s.layers]);
  function mark(key = '') {
    if (key && key === s.history.merge) return;
    s.history.begin(snapshot(), key);
    historyButtons();
  }
  function historyButtons() {
    op('undo').disabled = !s.history.undo.length;
    op('redo').disabled = !s.history.redo.length;
  }
  function restore(back) {
    pause();
    const snap = s.history.step(back, snapshot());
    if (snap) {
      Object.assign(s, JSON.parse(snap));
      s.maskEditing = false;
      revealSelection();
      redraw(true);
      historyButtons();
    }
  }

  function open({ project, selectedId, timeline, headMS }) {
    if (!project?.shots?.length) { toast('Add a clip to open Motion.', true); return; }
    pause();
    if (inflight) { clearTimeout(inflight.timer); clearTimeout(inflight.progress); }
    inflight = null;
    setTargeting(false);
    hide('preview', true); hide('preview-warning', true); hide('progress', true);
    const fps = project.format?.fps || 30;
    s.fps = fps;
    s.format = { width: 1920, height: 1080, ...project.format };
    s.brand = project.brand || {};
    const match = project.audio_clips?.find(c => c.track === 'music')?.prompt?.match(/(\d{2,3})\s*bpm\b/i);
    s.bpm = match ? M.clamp(+match[1], 20, 400) : 120;
    let cursor = 0;
    s.clips = project.shots.map(shot => {
      const timing = timeline?.shots?.find(c => c.id === shot.id);
      const start_ms = timing?.start_ms ?? cursor;
      const end_ms = timing?.end_ms ?? (start_ms + (shot.duration_ms || 1000));
      cursor = end_ms;
      return { id: shot.id, name: shot.name || 'Clip', offset: shot.motion_offset_ms || 0,
        website: M.websiteStyle(shot), start_ms, end_ms };
    }).filter(c => c.end_ms > c.start_ms);
    if (!s.clips.length) { toast('This project has no video frames.', true); return; }
    s.motions = Object.fromEntries(project.shots.map(c => [c.id, M.clone(c.motion || {})]));
    s.layers = M.clone(project.layers || []);
    const used = new Set();
    for (const { item } of allLayers()) {
      if (!item.id || used.has(item.id)) item.id = M.id();
      used.add(item.id);
    }
    s.duration = timeline?.total_ms || cursor;
    frame = Math.max(1, Math.floor(1000 / fps));
    last = Math.max(0, Math.floor(((timeline?.total_frames || Math.round(s.duration * fps / 1000)) - 1) * 1000 / fps));
    const clip = s.clips.find(c => c.id === selectedId);
    s.head = snapFrame(headMS ?? clip?.start_ms ?? 0);
    if (clip && activeClip() !== clip) s.head = clip.start_ms;
    s.selected = null;
    s.webFocus.clear();
    s.maskEditing = false;
    const layout = projectShape();
    const subjects = [...Object.values(s.motions), ...allLayers().map(e => e.item)];
    const formats = [project.delivery, ...(project.presets || [])].filter(d => d?.width > 0 && d.height > 0);
    s.layouts = [...new Set([layout, '16:9', '9:16', '1:1', '4:5', '3:2', '21:9',
      ...formats.map(d => M.aspectKey(d.width, d.height)), ...subjects.flatMap(item => Object.keys(item.overrides || {}))])]
      .filter(key => /^[1-9]\d{0,4}:[1-9]\d{0,4}$/.test(key));
    s.aspect = subjects.some(item => item.overrides?.[layout]) ? layout : '';
    s.history = new M.History();
    s.initial = changes();
    s.busy = false;
    s.tab = 'edit';
    s.collapsed = new Set(allLayers().filter(e => e.item.type === 'group').map(e => e.item.id));
    s.zoom = s.timeZoom = 1;
    s.offsetX = s.offsetY = 0;
    sources.clear();
    $('project').textContent = project.name || 'Untitled';
    $('clip').replaceChildren(...s.clips.map((c, i) => h('option', { value: c.id }, (i + 1) + '. ' + c.name)));
    $('end').textContent = '/ ' + clock(s.duration);
    op('apply').disabled = false;
    historyButtons();
    redraw(true);
  }

  function apply() {
    if (s.busy) return;
    pause();
    for (const clip of s.clips) if (clip.website) {
      const web = s.motions[clip.id].web;
      const error = M.webIssue(web);
      if (error) {
        s.head = clip.start_ms;
        const invalid = web.stops?.find(k => 'selector' in k && !k.selector?.trim());
        if (invalid) s.webFocus.set(clip.id, invalid.time);
        choose(null);
        $('inspector').scrollTop = 0;
        $('web-selector')?.focus();
        toast(error, true);
        return;
      }
    }
    s.busy = true; op('apply').disabled = true;
    const [initial] = JSON.parse(s.initial);
    const motions = Object.fromEntries(Object.entries(s.motions)
      .filter(([id, item]) => JSON.stringify(item) !== JSON.stringify(initial[id])));
    send({ type: 'apply', motions, layers: s.layers, headMS: s.head });
  }
  function cancel() {
    if (s.busy || $('discard').open) return;
    if ($('shortcuts').open) { $('shortcuts').close(); return; }
    pause();
    if (changes() !== s.initial) $('discard').showModal();
    else send({ type: 'cancel' });
  }

  // At most one native render at a time. Scrubbing or dragging replaces any
  // pending request; the latest playhead always wins when the decoder is free.
  function requestPreview() {
    if (previewQueued || !s.clips.length) return;
    previewQueued = true;
    requestAnimationFrame(renderPreview);
  }
  function renderPreview() {
    if (inflight || !previewQueued) return;
    previewQueued = false;
    const clip = activeClip();
    const id = ++previewNumber;
    const maxSide = s.playing || drag ? 960 : 2048;
    const long = M.clamp(Math.round(Math.max(stageW, stageH) * (window.devicePixelRatio || 1)), 240, maxSide);
    const width = Math.max(2, Math.round(long * Math.min(1, ratio()) / 2) * 2);
    const height = Math.max(2, Math.round(long * Math.min(1, 1 / ratio()) / 2) * 2);
    inflight = { id, shotId: clip.id, time: s.head,
      progress: setTimeout(() => hide('progress', false), 450),
      timer: setTimeout(() => receive({ type: 'preview', id, error: 'Preview timed out. Move the playhead to retry.' }), 15000) };
    send({ type: 'preview', id, shotId: clip.id, timeMS: s.head, localMS: s.head - clip.start_ms,
      motion: M.preview(s.motions[clip.id], s.aspect),
      layers: s.layers.map(layer => M.preview(layer, s.aspect, s.head)).filter(Boolean), width, height });
  }
  let picking = null;
  function receive(message) {
    if (message.type === 'preview') {
      if (!inflight || message.id !== inflight.id) return;
      const { progress, timer, shotId } = inflight;
      clearTimeout(progress); clearTimeout(timer);
      inflight = null;
      hide('progress', true);
      if (message.sourceWidth && message.sourceHeight) {
        sources.set(shotId, { width: message.sourceWidth, height: message.sourceHeight });
      }
      if (shotId === activeClip().id) {
        if (message.dataURL?.startsWith('data:image/jpeg;base64,')) {
          $('preview').src = message.dataURL; hide('preview', false);
        } else hide('preview', true);
        const warning = message.error || message.note;
        $('preview-warning').textContent = warning || '';
        hide('preview-warning', !warning);
        paintStage();
      }
      if (previewQueued) requestAnimationFrame(renderPreview);
    } else if (message.type === 'pickImage') {
      if (message.path) {
        if (picking && byId(picking)) {
          mark(); byId(picking).item.path = message.path; redraw();
        } else {
          const image = make('image');
          image.path = message.path;
          image.name = message.name || message.path.split('/').at(-1);
          if (message.width > 0 && message.height > 0) {
            const proportion = message.width / message.height / ratio();
            image.width = M.round(32 * Math.min(1, proportion));
            image.height = M.round(32 * Math.min(1, 1 / proportion));
          }
          add(image);
        }
      }
      picking = null;
    } else if (message.type === 'open') open(message);
    if (message.error && message.type !== 'preview') {
      s.busy = false; op('apply').disabled = false; toast(message.error, true);
    }
  }

  // ---- Layer stack and templates -------------------------------------------------------------
  const menus = {
    text: [['text', 'Title', 'text'], ['caption', 'Caption', 'caption'], ['callout', 'Callout', 'callout'],
      null, ['third', 'Lower third', 'alignLeft'], ['reveal', 'Type on', 'text'], ['subtitles', 'Import SRT or VTT…', 'import']],
    shape: [['rect', 'Rectangle'], ['ellipse', 'Ellipse'], ['line', 'Line'], ['arrow', 'Arrow'], ['star', 'Star'], ['path', 'Custom path']],
    pointer: [['cursor', 'Pointer', 'cursor'], ['click', 'Move and click', 'cursor'], ['ring', 'Click ring', 'ellipse'],
      ['label', 'Arrow and label', 'callout']],
    camera: [['camera', 'Camera', 'camera'], ['push', 'Slow push in', 'camera'], ['focus', 'Zoom and return', 'guides'],
      ['target', 'Focus on a point…', 'cursor']],
    effects: [['adjustment', 'Adjustment layer', 'adjustment'], ['blur', 'Blur a region', 'rect'],
      ['spotlight', 'Spotlight', 'ellipse'], ['film', 'Film grain', 'adjustment'], ['mask', 'Mask layers below', 'mask']],
    more: [['group', 'New group', 'group'], ['lottie', 'Import Lottie JSON…', 'import'],
      ['subtitles', 'Import SRT or VTT…', 'caption'], null, ['help', 'Keyboard shortcuts', 'help']],
  };
  function showMenu(el) {
    const items = menus[el.dataset.menu];
    const r = el.getBoundingClientRect();
    pause();
    menu.replaceChildren(...items.map(entry => {
      if (!entry) return h('hr');
      const [kind, name, glyph = kind] = entry;
      return button(name, () => { menu.hidePopover(); insert(kind); }, '', glyph, true);
    }));
    const topRail = window.innerWidth <= 525;
    menu.style.left = M.clamp(topRail ? r.left : r.right + 6, 8, window.innerWidth - 213) + 'px';
    menu.style.top = '0px';
    menu.showPopover();
    el.classList.add('open');
    menu.style.top = Math.max(8, Math.min(topRail ? r.bottom + 4 : r.top, window.innerHeight - menu.offsetHeight - 8)) + 'px';
  }
  menu.addEventListener('toggle', e => {
    if (e.newState === 'closed') document.querySelectorAll('#tools .open').forEach(el => el.classList.remove('open'));
  });
  function revealSelection() {
    for (let p = byId(s.selected)?.parent; p; p = p.parent) s.collapsed.delete(p.item.id);
  }
  function choose(id, jump = true) {
    pause();
    s.history.merge = '';
    s.maskEditing = false;
    const entry = byId(id);
    s.selected = entry ? id : null;
    if (entry && jump && (s.head < entry.at || s.head >= entry.until)) {
      s.head = M.clamp(entry.at, 0, last);
    }
    s.property = entry?.item.type === 'adjustment' ? 'contrast' : entry?.item.type === 'mask' ? 'maskWidth' : 'scale';
    s.tab = 'edit';
    revealSelection();
    redraw();
  }
  function make(kind) {
    const duration = Math.min(3000, s.duration - s.head);
    return M.newLayer(kind, s.head, duration, s.brand, ratio());
  }
  function add(...items) {
    if (!items.length) return;
    pause();
    mark();
    const selected = current();
    if (selected.item.type === 'group' && !locked(selected) && selected.depth < 9 &&
        items.every(layer => layer.start_ms >= selected.at && layer.start_ms < selected.until)) {
      for (const layer of items) {
        layer.duration_ms = Math.min(layer.duration_ms, selected.until - layer.start_ms);
        layer.start_ms -= selected.at;
      }
      (selected.item.layers ??= []).push(...items);
    } else s.layers.push(...items);
    choose(items[0].id);
    scrollSelected();
  }

  let targeting = false;
  function setTargeting(enabled) {
    targeting = enabled;
    $('stage').style.cursor = enabled ? 'crosshair' : 'default';
    if (enabled) toast('Click the point to magnify. Press Escape to cancel.');
    else hide('toast', true);
  }
  function insert(kind) {
    const accent = s.brand.primary_color || '#ff2e4c';
    let layer;
    if (kind === 'help') return $('shortcuts').showModal();
    if (kind === 'target') return setTargeting(true);
    if (kind === 'subtitles' || kind === 'lottie') {
      $('file').value = '';
      $('file').accept = kind === 'subtitles' ? '.srt,.vtt' : '.json';
      $('file').click(); return;
    }
    const preset = (obj, how) => M.applyPreset(obj, '', how, obj.duration_ms, frame);
    switch (kind) {
      case 'third':
        layer = Object.assign(make('callout'), { x: 7, y: 83, anchorX: 0, align: 'left', text: 'Your name', width: 38,
          height: 11, fontSize: 5, background: '#171719e8', radius: 5, padding: 22 });
        preset(layer, 'rise');
        break;
      case 'reveal':
        layer = make('text'); preset(layer, 'type'); break;
      case 'label': {
        layer = Object.assign(make('group'), { name: 'Arrow and label' });
        const arrow = M.newLayer('arrow', 0, layer.duration_ms, s.brand, ratio());
        Object.assign(arrow, { width: 14, height: 12, x: 45, y: 43, rotation: 20 });
        const text = M.newLayer('callout', 0, layer.duration_ms, s.brand, ratio());
        Object.assign(text, { x: 32, y: 56, text: 'Start here', width: 24 });
        layer.layers = [arrow, text];
        preset(layer, 'rise');
        break;
      }
      case 'click': {
        layer = make('cursor');
        const duration = Math.min(1200, layer.duration_ms - frame);
        const at = Math.max(frame, Math.floor(duration * .55));
        M.replaceKeys(layer, '', 'x', [[0, 32], [at, 50]]);
        M.replaceKeys(layer, '', 'y', [[0, 64], [at, 50]]);
        M.replaceKeys(layer, '', 'pulse', [[0, 0, 'hold'], [at, 1, 'easeOut'], [Math.max(at + 1, duration), 100]]);
        break;
      }
      case 'ring':
        layer = Object.assign(make('ellipse'), { name: 'Click ring', color: '#00000000', stroke: accent, strokeWidth: 6,
          height: 10, width: 10 / ratio(), duration_ms: Math.min(s.duration - s.head, 700) });
        M.replaceKeys(layer, '', 'scale', [[0, 20, 'easeOut'], [layer.duration_ms, 150]]);
        M.replaceKeys(layer, '', 'opacity', [[0, 100], [layer.duration_ms, 0]]);
        break;
      case 'push': case 'focus':
        layer = make('camera'); preset(layer, kind); break;
      case 'blur':
        layer = Object.assign(make('adjustment'), { name: 'Blur region', blur: 24, contrast: 100, mask: 'rect',
          maskWidth: 32, maskHeight: 20, maskRadius: 10, maskFeather: 3 }); break;
      case 'spotlight':
        layer = Object.assign(make('adjustment'), { name: 'Spotlight', exposure: -1.8, contrast: 100, mask: 'ellipse',
          maskWidth: 44 / ratio(), maskHeight: 44, maskInvert: true, maskFeather: 14 }); break;
      case 'film':
        layer = Object.assign(make('adjustment'), { name: 'Film grain', contrast: 105, grain: 24, vignette: 18 }); break;
      case 'mask': layer = Object.assign(make(kind), { mask: 'ellipse', maskWidth: 70 / ratio(), maskHeight: 70 }); break;
      default: layer = make(kind);
    }
    add(layer);
    if (['text', 'caption', 'callout', 'reveal', 'third'].includes(kind)) $('words')?.select();
  }
  function focusPoint(x, y) {
    setTargeting(false);
    const layer = Object.assign(make('camera'), { name: 'Focus' });
    M.applyPreset(layer, '', 'focus', layer.duration_ms, frame);
    for (const k of M.keys(layer, 'scale')) {
      M.put(layer, 'x', k.time, 50 + (50 - M.clamp(x, 0, 100)) * (k.value / 100 - 1), k.easing);
      M.put(layer, 'y', k.time, 50 + (50 - M.clamp(y, 0, 100)) * (k.value / 100 - 1), k.easing);
    }
    add(layer);
  }
  $('file').addEventListener('change', async () => {
    const file = $('file').files?.[0];
    if (!file) return;
    try {
      if (file.size > 2 * 1024 * 1024) throw Error('Choose a file under 2 MB.');
      const raw = await file.text();
      if (/\.json$/i.test(file.name)) {
        const { layer, warnings } = imports.lottie(raw, file.name, s.head, s.duration - s.head, ratio());
        s.collapsed.add(layer.id);
        add(layer);
        if (warnings.length) toast('Lottie import — ' + warnings.join(', ') + '.', true);
      } else {
        const items = imports.captions(raw, s.duration, s.brand);
        const group = { ...M.newLayer('group', 0, s.duration), name: file.name, layers: items };
        s.collapsed.add(group.id); add(group);
        toast('Imported ' + items.length + ' captions. Expand the group to edit cues.');
      }
    } catch (err) { toast(err.message, true); }
  });

  function layerOp(action, entry = current()) {
    const { item, stack, i } = entry;
    if (!stack || entry.disabled || (item.locked && action !== 'lock')) return;
    pause(); mark();
    s.maskEditing = false;
    switch (action) {
      case 'remove': stack.splice(i, 1); s.selected = entry.parent?.item.id || null; break;
      case 'duplicate': {
        const copy = M.copyLayer(item);
        copy.name = M.layerName(item) + ' copy';
        stack.splice(i + 1, 0, copy);
        s.selected = copy.id; break;
      }
      case 'up': case 'down': {
        const direction = action === 'up' ? 1 : -1;
        if (i + direction >= 0 && i + direction < stack.length) {
          stack.splice(i, 1); stack.splice(i + direction, 0, item);
        }
        break;
      }
      case 'lock': item.locked = !item.locked; break;
      case 'visibility': item.hidden = !item.hidden; break;
      case 'group': {
        const below = stack[i - 1];
        if (!below || below.locked) return;
        const at = Math.min(item.start_ms || 0, below.start_ms || 0);
        const end = Math.max(...[item, below].map(l => l.duration_ms > 0 ? (l.start_ms || 0) + l.duration_ms : entry.end - entry.start));
        const group = M.newLayer('group', at, end - at);
        for (const l of [below, item]) l.start_ms = (l.start_ms || 0) - at;
        group.layers = [below, item];
        stack.splice(i - 1, 2, group); s.selected = group.id; break;
      }
      case 'ungroup': {
        const list = item.layers || [];
        for (const child of list) {
          const t = child.start_ms || 0;
          if (item.duration_ms) child.duration_ms = Math.max(1, Math.min(item.duration_ms - t, child.duration_ms || Infinity));
          child.start_ms = (item.start_ms || 0) + t;
        }
        stack.splice(i, 1, ...list); s.selected = list.at(-1)?.id || null;
        break;
      }
    }
    if (action === 'remove') s.tab = 'edit';
    revealSelection();
    redraw();
    scrollSelected();
  }

  // ---- Inspector field builders ---------------------------------------------------------------
  const fields = {
    x: ['Position X', -500, 500], y: ['Position Y', -500, 500],
    width: ['Width', .01, 500], height: ['Height', .01, 500],
    scale: ['Scale', 0, 1600], rotation: ['Rotation', -36000, 36000, '°'],
    anchorX: ['Anchor X', -100, 200], anchorY: ['Anchor Y', -100, 200],
    opacity: ['Opacity', 0, 100], cropTop: ['Top', 0, 99], cropBottom: ['Bottom', 0, 99],
    cropLeft: ['Left', 0, 99], cropRight: ['Right', 0, 99],
    speed: ['Start speed', 0, 1600], endSpeed: ['End speed', 0, 1600],
    blur: ['Blur', 0, 100, ''], glow: ['Glow', 0, 100], grain: ['Grain', 0, 100],
    vignette: ['Vignette', 0, 100], brightness: ['Brightness', -100, 100],
    contrast: ['Contrast', 0, 400], saturation: ['Saturation', 0, 400], exposure: ['Exposure', -10, 10, 'EV', .1],
    fontSize: ['Size', .1, 100], tracking: ['Tracking', -100, 500], padding: ['Padding', 0, 50],
    radius: ['Radius', 0, 50], reveal: ['Reveal', 0, 100], activeWord: ['Active word', -1, 10000, '', 1],
    strokeWidth: ['Stroke', 0, 100], trim: ['Draw', 0, 100], pulse: ['Click', 0, 100],
    maskX: ['Mask X', -200, 300], maskY: ['Mask Y', -200, 300], maskWidth: ['Mask width', 0, 500],
    maskHeight: ['Mask height', 0, 500], maskRadius: ['Radius', 0, 50], maskFeather: ['Feather', 0, 100, ''],
  };
  const fx = ['blur', 'glow', 'exposure', 'brightness', 'contrast', 'saturation', 'vignette', 'grain'];
  const crops = ['cropLeft', 'cropRight', 'cropTop', 'cropBottom'];
  const transform = ['x', 'y', 'scale', 'rotation', 'anchorX', 'anchorY'];
  const maskProps = ['maskX', 'maskY', 'maskWidth', 'maskHeight', 'maskRadius', 'maskFeather'];
  const isWords = item => ['caption', 'text', 'callout'].includes(item.type);
  const flat = item => ['mask', 'adjustment'].includes(item.type);
  const hasBox = item => item.type && !flat(item) && item.type !== 'camera';
  function animatable(item) {
    const list = flat(item) ? [] : [...transform];
    if (hasBox(item)) list.push('width', 'height');
    list.push('opacity');
    if (isWords(item)) list.push('fontSize', 'tracking', 'padding', 'radius', 'reveal', 'activeWord');
    if (item.type === 'cursor') list.push('pulse');
    if (item.type === 'shape') list.push('radius', 'strokeWidth', 'trim');
    if (!item.type || ['image', 'camera'].includes(item.type)) list.push(...crops);
    if (item.type !== 'mask') list.push(...fx);
    if (item.mask) list.push(...maskProps);
    return list;
  }
  const activeField = prop => fields[prop] && animatable(effective()).includes(prop);
  const fieldValue = (prop, obj = effective(), time = elapsed()) => M.measurement(prop, M.value(obj, prop, time));
  // Stored positions stay normalized when the project or export is resized.
  // Inspector pixels are measured in the current parent, before its transform.
  const pixelProps = ['x', 'y', 'width', 'height', 'fontSize'];
  function unitScale(prop, e, time = s.head) {
    if (!s.pixels || !pixelProps.includes(prop)) return 1;
    const side = prop === 'x' || prop === 'width' ? 'width' : 'height';
    let px = canvasSize()[side];
    for (let parent = (e || current()).parent; parent; parent = parent.parent) {
      const obj = M.resolve(parent.item, s.aspect);
      px *= M.value(obj, side, Math.max(0, time - parent.at)) / 100;
    }
    return px > 0 ? px / 100 : 1;
  }
  function units() {
    const picker = select('Position, size and type units', [['%', '%'], ['px', 'px']], s.pixels ? 'px' : '%',
      units => { pause(); s.pixels = units === 'px'; redraw(); });
    picker.className = 'units';
    return picker;
  }
  function shown(prop, val, e, time) {
    const scale = unitScale(prop, e, time);
    return scale === 1 ? M.round(val) : Math.round(val * scale * 100) / 100;
  }
  function bounded(prop, value) {
    const [, min, max] = fields[prop];
    value = M.clamp(value, min, max);
    if (prop === 'activeWord') return Math.round(value);
    if (crops.includes(prop)) return Math.max(0, Math.min(value, 99 - fieldValue(crops[crops.indexOf(prop) ^ 1])));
    return value;
  }
  function write(prop, val) {
    const item = subject();
    if (prop === 'mask' && !val) s.maskEditing = false;
    // Retiming, names and placement describe the edit, not a crop of the same edit.
    if (['speed', 'endSpeed', 'reverse', 'name', 'path', 'start_ms', 'duration_ms'].includes(prop)) item[prop] = val;
    else M.edit(item, s.aspect, prop, elapsed(), val);
  }
  function modify(prop, val, live = false) {
    if (locked(current())) return;
    pause();
    mark(live ? prop : '');
    write(prop, val);
    if (live) refresh();
    else redraw();
  }
  function activate(prop) {
    if (!activeField(prop)) return;
    s.property = prop;
    for (const el of document.querySelectorAll('[data-prop]')) el.classList.toggle('live', el.dataset.prop === prop);
  }
  const pair = (a, b) => div('pair', a, b);
  const toolRow = (title, action) => div('tool-row', h('strong', {}, title), action);
  const section = (...content) => h('section', {}, div('stack', ...content));
  const field = (label, element) => h('label', { className: 'field' }, span(label), element);
  function fold(label, ...content) {
    const el = h('details', { open: s.sections.has(label) }, h('summary', {}, label), div('stack', ...content));
    el.addEventListener('toggle', () => {
      if (!el.isConnected) return;
      if (el.open) s.sections.add(label); else s.sections.delete(label);
    });
    return el;
  }
  function choice(prop, items, fallback) {
    const group = div('choice', ...items.map(([key, label]) => {
      const el = button(label, () => modify(prop, key));
      pressed(el, (effective()[prop] ?? fallback) === key);
      return el;
    }));
    return group;
  }
  function check(label, state, change) {
    const box = h('input', { type: 'checkbox', checked: Boolean(state) });
    box.addEventListener('change', () => change(box.checked));
    return h('label', { className: 'check' }, box, label);
  }
  function liveInput(input, save) {
    input.addEventListener('input', () => save(input.value));
    input.addEventListener('blur', () => { s.history.merge = ''; updateFields(); });
    input.addEventListener('keydown', e => {
      if (e.key === 'Enter' && input.tagName !== 'TEXTAREA') input.blur();
    });
    return input;
  }
  function textInput(prop, value, hint = '', multiline = false) {
    const input = h(multiline ? 'textarea' : 'input', { value: value || '', placeholder: hint, spellcheck: false });
    return liveInput(input, v => modify(prop, v, true));
  }
  function color(label, prop, fallback) {
    let val = effective()[prop] || fallback;
    const swatch = h('input', { type: 'color', value: val.slice(0, 7), 'aria-label': label });
    const hex = h('input', { type: 'text', maxLength: 9, value: val, spellcheck: false, 'aria-label': label + ' in hex' });
    liveInput(swatch, v => { hex.value = v; modify(prop, v, true); });
    hex.addEventListener('change', () => {
      const v = '#' + hex.value.trim().replace(/^#/, '');
      if (/^#[\da-f]{6}([\da-f]{2})?$/i.test(v)) modify(prop, v);
      else { hex.value = val; toast('Enter #RRGGBB or #RRGGBBAA for transparency.', true); }
    });
    return div('field', span(label), div('color-field', swatch, hex));
  }
  function diamond(prop) {
    const el = button('Toggle keyframe for ' + fields[prop][0], () => toggleKey(prop), 'diamond', 'key');
    el.dataset.diamond = prop;
    return el;
  }
  function numeric(prop, canKey = true) {
    const [label, min, max, unit = '%', step = 0.1] = fields[prop];
    const pixel = s.pixels && pixelProps.includes(prop);
    const input = h('input', { type: 'number', min: shown(prop, min), max: shown(prop, max), step: pixel ? 1 : step,
      'aria-label': label, value: shown(prop, fieldValue(prop)), 'data-number': prop });
    const caption = span(label);
    caption.dataset.scrub = prop; caption.title = 'Drag to adjust ' + label.toLowerCase();
    input.addEventListener('focus', () => { pause(); activate(prop); });
    liveInput(input, () => {
      if (Number.isFinite(input.valueAsNumber)) modify(prop, bounded(prop, input.valueAsNumber / unitScale(prop)), true);
    });
    return h('div', { className: 'field', 'data-prop': prop },
      div('row-label', caption, canKey && diamond(prop)), div('number', input, unit && h('small', {}, pixel ? 'px' : unit)));
  }
  function rows(props, canKey = true) {
    const fields = [];
    for (let i = 0; i < props.length; i += 2) fields.push(pair(numeric(props[i], canKey), props[i + 1] && numeric(props[i + 1], canKey)));
    return fields;
  }
  function updateFields() {
    if (!s.clips.length) return;
    const entry = current(), obj = M.resolve(entry.item, s.aspect), time = elapsed(entry);
    for (const input of document.querySelectorAll('[data-number]')) {
      const prop = input.dataset.number;
      if (input !== document.activeElement) input.value = shown(prop, fieldValue(prop, obj, time), entry);
    }
    for (const el of document.querySelectorAll('[data-diamond]')) {
      const prop = el.dataset.diamond;
      const keys = M.keys(obj, prop);
      const on = keys.some(k => k.time === time);
      pressed(el, on);
      el.classList.toggle('animated', keys.length > 0);
      el.title = (on ? 'Remove' : 'Add') + ' ' + fields[prop][0].toLowerCase() + ' keyframe at ' + clock(s.head);
      el.setAttribute('aria-label', el.title);
    }
    if (s.tab === 'animate' && $('curve')) drawCurve();
    activate(s.property);
  }

  function fitOptions(obj) {
    return choice('fit', [['fit', 'Fit'], ['fill', 'Fill'], ['stretch', 'Stretch']], obj.type === 'image' ? 'fit' : 'fill');
  }
  function screenInset(remove) {
    pause(); mark();
    const next = remove ? { scale: 100, mask: '' } : {
      fit: 'fit', scale: 88, mask: 'rect', maskX: 50, maskY: 50, maskWidth: 100, maskHeight: 100,
      maskRadius: 3, maskFeather: 0, maskInvert: false, background: effective().background || s.brand.bg_color || '#202024',
    };
    for (const [prop, val] of Object.entries(next)) write(prop, val);
    s.maskEditing = false;
    redraw();
  }
  function resetTransform() {
    const obj = effective();
    mark();
    const target = M.destination(subject(), s.aspect, true);
    const reset = [...transform, 'opacity', ...crops];
    target.keyframes = (target.keyframes || []).filter(k => !reset.includes(k.property));
    for (const prop of reset) target[prop] = M.defaults[prop];
    if (obj.type === 'cursor') target.anchorX = target.anchorY = 0;
    if (!obj.type || obj.type === 'camera') target.fit = 'fill';
    redraw();
  }
  function align(direction) {
    const box = geometry().get(s.selected);
    if (!box) return toast('Move the playhead inside this layer.');
    const matrix = M.compose(M.inverse(box.parent), box.matrix);
    const corners = vertices({ ...box, matrix });
    const axis = ['alignLeft', 'alignRight', 'alignX'].includes(direction) ? 'x' : 'y';
    const side = axis === 'x' ? box.parentW : box.parentH;
    const points = corners.map(p => p[axis]);
    const min = Math.min(...points), max = Math.max(...points);
    let offset;
    if (['alignLeft', 'alignTop'].includes(direction)) offset = -min;
    else if (['alignRight', 'alignBottom'].includes(direction)) offset = side - max;
    else offset = (side - min - max) / 2;
    modify(axis, fieldValue(axis) + 100 * offset / side);
  }
  function timing(entry) {
    const { item, start, end, at, until } = entry;
    function timeInput(label, ms, change) {
      const el = h('input', { className: 'mono', type: 'number', step: .001, min: 0, value: (ms / 1000).toFixed(3) });
      el.addEventListener('change', () => {
        if (!Number.isFinite(el.valueAsNumber)) { el.value = (ms / 1000).toFixed(3); return; }
        mark();
        change(Math.round(el.valueAsNumber * 1000));
        const now = current();
        s.head = M.clamp(s.head, now.at, Math.min(last, Math.max(now.at, now.until - frame)));
        redraw();
      });
      return field(label + ' (s)', el);
    }
    return section(toolRow('Timing', button('Match clip', () => {
      const clip = activeClip();
      mark();
      item.start_ms = M.clamp(clip.start_ms - start, 0, Math.max(0, end - start - frame));
      item.duration_ms = M.clamp(clip.end_ms - start - item.start_ms, frame, end - start - item.start_ms);
      redraw();
    }, 'small')),
    pair(timeInput('Start', at, ms => {
      item.start_ms = M.clamp(ms - start, 0, Math.max(0, end - start - (until - at)));
      item.duration_ms = Math.max(1, until - at);
    }), timeInput('Length', until - at, ms => { item.duration_ms = M.clamp(ms, Math.min(frame, end - at), end - at); })));
  }

  function contentFields(obj) {
    if (isWords(obj)) {
      const text = textInput('text', obj.text, 'Type your text', true); text.id = 'words'; text.setAttribute('aria-label', 'Text');
      return section(text,
        pair(field('Font', textInput('font', obj.font, 'System')),
          field('Weight', select('Weight', [100, 200, 300, 400, 500, 600, 700, 800, 900], obj.weight || 700, val => modify('weight', +val)))),
        pair(numeric('fontSize'), numeric('tracking')),
        choice('align', [['left', 'Left'], ['center', 'Center'], ['right', 'Right']], 'center'),
        pair(color('Text', 'color', '#ffffff'), color('Background', 'background', obj.type === 'text' ? '#00000000' : '#151518e6')));
    }
    if (obj.type === 'shape') {
      const style = select('Shape', menus.shape.map(row => row.slice(0, 2)), obj.shape || 'rect', shape => {
        mark();
        write('shape', shape);
        if (['path', 'arrow', 'line'].includes(shape) && !obj.strokeWidth) {
          write('strokeWidth', 5); write('stroke', obj.color || '#ffffff');
        }
        if (shape === 'path' && !obj.points) write('points', [[0, 50], [50, 0], [100, 75]]);
        redraw();
      });
      const path = h('textarea', { value: JSON.stringify(obj.points || []), spellcheck: false });
      path.addEventListener('change', () => {
        try {
          const pts = JSON.parse(path.value);
          if (!Array.isArray(pts) || pts.length < 2 || pts.length > 5000 ||
              !pts.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite))) throw Error();
          modify('points', pts);
        } catch {
          path.value = JSON.stringify(obj.points || []);
          toast('Use an array of points like [[0, 0], [100, 100]].', true);
        }
      });
      return section(style, pair(color('Fill', 'color', '#ffffff'), color('Outline', 'stroke', '#ffffff')),
        pair(numeric('strokeWidth'), obj.shape === 'rect' ? numeric('radius') : numeric('trim')),
        obj.shape === 'path' && field('Path points (%)', path),
        obj.shape === 'path' && check('Close path', obj.closed, v => modify('closed', v)));
    }
    if (obj.type === 'cursor') {
      return section(pair(color('Pointer', 'color', '#ffffff'), color('Click ring', 'highlight', '#ff2e4c')),
        pair(numeric('pulse'), button('Animate click', () => preset('pulse'), 'plain')));
    }
    if (obj.type === 'image') {
      return section(toolRow('Image', button('Replace…', () => pickImage(true), 'small')),
        span((obj.path || '').split('/').at(-1), 'muted truncate'), fitOptions(obj));
    }
    if (obj.type === 'group') {
      return section(toolRow('Group', button('Ungroup', () => layerOp('ungroup'), 'small')),
        note('Add layers with this group selected to place them inside. Ungrouping discards the group transform.'));
    }
    if (obj.type === 'mask') return section(note('This mask cuts through everything below it.'));
    if (obj.type === 'adjustment') return section(note('Effects apply to layers below. Add a mask to isolate one area.'));
    const inset = obj.fit === 'fit' && obj.mask === 'rect' && obj.maskRadius > 0 && fieldValue('scale') < 100;
    return section(toolRow(obj.type ? 'Camera framing' : 'Framing', !obj.type &&
      button(inset ? 'Remove inset' : 'Inset screen', () => screenInset(inset), 'small')),
      fitOptions(obj), !obj.type && color('Canvas background', 'background', '#000000'),
      obj.type === 'camera' && note('Everything below this camera moves together.'));
  }
  function wordTiming(obj, length) {
    const automatic = Boolean(obj.wordTimes?.length) && !Number.isFinite(obj.activeWord) && !M.keys(obj, 'activeWord').length;
    return fold('Text animation',
      rows(['padding', 'radius', 'reveal', 'activeWord']),
      color('Highlight', 'highlight', '#ff2e4c'),
      check('Highlight each word', automatic, enabled => {
        const words = (obj.text || '').match(/\S+/g) || [];
        if (enabled && !words.length) { toast('Type some text first.'); redraw(); return; }
        pause(); mark();
        M.wordTiming(subject(), s.aspect, enabled ? words.map((_, n) => Math.floor(length * n / words.length)) : []);
        redraw();
      }),
      note('Words count from zero. Keyframe Active word to set the exact timing, or use automatic spacing.'));
  }

  // These controls describe capture in Chrome. They always edit the source
  // motion, even when viewing a layout override. Reading or playing this draft
  // never loads the site, bills a service or replaces the project's take.
  function websiteControls(e) {
    const { shot, item } = e;
    const web = item.web || {};
    const stops = [...(web.stops || [])].sort((a, b) => a.time - b.time);
    const mode = stops.length ? 'stops' : Object.hasOwn(web, 'selector') ? 'section' : 'default';
    const style = shot.website === 'hold' ? 'Hold at top' : 'Automatic scroll';
    const selected = s.webFocus.get(shot.id) ?? elapsed(e);
    const stop = stops.findLast(k => k.time <= selected) || stops[0];
    function setWeb(next, focus) {
      pause(); mark();
      if (next) item.web = next;
      else delete item.web;
      if (focus != null) s.webFocus.set(shot.id, focus);
      else s.webFocus.delete(shot.id);
      redraw();
    }
    function editTarget(patch) {
      if (!stop) return setWeb({ ...web, ...patch });
      const updated = { ...stop, ...patch };
      if ('position' in patch) {
        delete updated.selector; delete updated.align; delete updated.offset;
      }
      if ('selector' in patch) delete updated.position;
      const list = stops.map(k => k === stop ? updated : k).sort((a, b) => a.time - b.time);
      setWeb({ ...web, stops: list }, updated.time);
    }
    function numericField(label, val, min, max, step, save) {
      const input = h('input', { type: 'number', 'aria-label': label, min, max, step, value: val });
      input.addEventListener('change', () => {
        if (!Number.isFinite(input.valueAsNumber)) { input.value = val; return; }
        save(M.clamp(input.valueAsNumber, min, max), input);
      });
      return field(label, input);
    }
    const pick = select('Website motion', [['default', style], ['section', 'Frame a section'], ['stops', 'Timed scroll stops']], mode, next => {
      if (next === 'default') setWeb(null);
      else if (next === 'section') setWeb({ selector: stop?.selector || web.selector || '',
        align: stop?.align ?? web.align ?? 50, offset: stop?.offset ?? web.offset ?? 0 });
      else setWeb(M.scrollPlan(web, shot.offset, e.until - e.at, frame));
      $('web-selector')?.focus();
    });
    const controls = [toolRow('Website'), pick];
    if (mode === 'default') return section(...controls);
    const target = stop || web;
    if (stop) {
      const label = k => ((k.time - shot.offset) / 1000).toFixed(3) + 's  ·  ' +
        ((k.selector ?? (k.position + '%')) || 'Choose a section');
      const list = select('Selected scroll stop', stops.map(k => [k.time, label(k)]), stop.time, value => {
        s.webFocus.set(shot.id, +value);
        seek(M.clamp(e.at + (+value - shot.offset), e.at, e.until - 1), true);
        renderInspector();
      });
      const remove = button('Delete scroll stop', () => {
        const left = stops.filter(k => k !== stop);
        setWeb(left.length ? { ...web, stops: left } : null, left.at(-1)?.time);
      }, 'danger', 'remove');
      const addStop = button('Add at playhead', () => {
        const time = elapsed(e);
        if (stops.some(k => k.time === time)) { toast('Move the playhead to another time first.'); return; }
        const list = [...stops, { time, position: stop.position ?? 50, easing: 'easeInOut' }].sort((a, b) => a.time - b.time);
        setWeb({ ...web, stops: list }, time);
        $('web-position')?.select();
      }, 'small', 'plus', true);
      addStop.disabled = stops.length >= 64;
      controls.push(toolRow('Stops · ' + stops.length, addStop), div('inline', list, remove));
      const at = numericField('Clip time (s)', (stop.time - shot.offset) / 1000, -shot.offset / 1000,
        (86400000 - shot.offset) / 1000, .001, (val, input) => {
          const time = Math.round(val * 1000) + shot.offset;
          if (stops.some(k => k.time === time && k !== stop)) {
            input.value = (stop.time - shot.offset) / 1000;
            toast('Another scroll stop is already here.', true);
            return;
          }
          s.head = M.clamp(e.at + time - shot.offset, e.at, e.until - 1);
          editTarget({ time });
        });
      const easing = select('Scroll easing', [['easeInOut', 'Ease in and out'], ['easeIn', 'Ease in'],
        ['easeOut', 'Ease out'], ['linear', 'Linear'], ['hold', 'Hold']], stop.easing || 'easeInOut',
        easing => editTarget({ easing }));
      easing.disabled = stop === stops.at(-1);
      controls.push(pair(at, field('To next stop', easing)));
      if (stop.time < shot.offset || stop.time >= shot.offset + e.until - e.at) controls.push(note('This stop is outside the current trim.'));
      controls.push(select('Scroll target', [['position', 'Page position'], ['selector', 'CSS selector']],
        'selector' in stop ? 'selector' : 'position', which => {
          editTarget(which === 'selector' ? { selector: '' } : { position: 50 });
          $('web-selector')?.focus();
        }));
    }
    if ('selector' in target) {
      const input = h('input', { id: 'web-selector', type: 'text', placeholder: '#pricing', maxLength: 512, spellcheck: false,
        value: target.selector || '', 'aria-label': 'CSS selector' });
      liveInput(input, val => {
        mark('selector');
        target.selector = val;
      });
      input.addEventListener('blur', () => {
        if (stop) {
          const option = Array.from(document.querySelector('[aria-label="Selected scroll stop"]')?.options || [])
            .find(o => +o.value === stop.time);
          if (option) option.textContent = ((stop.time - shot.offset) / 1000).toFixed(3) + 's  ·  ' + (target.selector || 'Choose a section');
        }
      });
      const alignment = target.align ?? web.align ?? 50;
      const choices = [[0, 'Top'], [50, 'Center'], [100, 'Bottom']];
      if (![0, 50, 100].includes(alignment)) choices.push([alignment, alignment + '%']);
      controls.push(field('CSS selector', input), pair(
        field('Align', select('Section alignment', choices, alignment, align => editTarget({ align: +align }))),
        numericField('Offset (px)', target.offset ?? web.offset ?? 0, -100000, 100000, 1, offset => editTarget({ offset }))));
    } else {
      const position = numericField('Page position (%)', target.position, 0, 100, .1, position => editTarget({ position }));
      position.querySelector('input').id = 'web-position';
      controls.push(position);
    }
    controls.push(note('Applies to all layouts. Make this clip again after Apply to see the new scroll.'));
    return section(...controls);
  }

  function speedControls(obj) {
    const retime = (speed, endSpeed = speed, reverse = false) => {
      mark(); Object.assign(subject(), { speed, endSpeed, reverse }); redraw();
    };
    return fold('Playback speed',
      rows(['speed', 'endSpeed'], false),
      check('Reverse', obj.reverse, v => modify('reverse', v)),
      pair(button('Freeze', () => retime(0), 'plain'), button('Normal speed', () => retime(100), 'plain')),
      note('Different speeds create a ramp. Retiming mutes clip audio and keeps the cut length.'));
  }
  function editTab(e, obj) {
    const blocks = [contentFields(obj)];
    if (e.shot?.website) blocks.unshift(websiteControls(e));
    if (!flat(obj)) {
      const alignment = [
        ['Left edge', 'alignLeft'], ['Center horizontally', 'alignX'], ['Right edge', 'alignRight'],
        ['Top edge', 'alignTop'], ['Center vertically', 'alignY'], ['Bottom edge', 'alignBottom'],
      ];
      blocks.push(section(toolRow('Transform', div('inline', units(), button('Reset', resetTransform, 'small'))),
        rows(['x', 'y', ...(hasBox(obj) ? ['width', 'height'] : []), 'scale', 'rotation']),
        div('alignment', ...alignment.map(([name, icon]) => button(name, () => align(icon), '', icon))),
        pair(numeric('opacity'), hasBox(obj) && field('Blend', select('Blend',
          [['normal', 'Normal'], ['multiply', 'Multiply'], ['screen', 'Screen'], ['overlay', 'Overlay'], ['add', 'Add'], ['difference', 'Difference']],
          obj.blend || 'normal', val => modify('blend', val))))));
      blocks.push(fold('Anchor', rows(['anchorX', 'anchorY']), note('The anchor is the point that stays in place when you scale or rotate.')));
    } else blocks.push(section(numeric('opacity')));
    if (!obj.type) blocks.push(speedControls(obj));
    if (obj.type) blocks.push(timing(e));
    if (isWords(obj)) blocks.push(wordTiming(obj, e.until - e.at));
    if (!obj.type || ['camera', 'image'].includes(obj.type)) blocks.push(fold('Crop', rows(crops), note('Crop percentages are measured before fitting.')));
    const masking = [
      choice('mask', [['', 'None'], ['rect', 'Rectangle'], ['ellipse', 'Ellipse']], ''),
      obj.mask && !flat(obj) && check('Edit mask on canvas', s.maskEditing, enabled => {
        s.maskEditing = enabled; paintStage();
      }),
      obj.mask && rows(maskProps), obj.mask && check('Invert mask', obj.maskInvert, v => modify('maskInvert', v)),
    ];
    if (obj.type === 'mask' || obj.type === 'adjustment') blocks.push(section(toolRow('Mask'), ...masking));
    else blocks.push(fold('Mask', ...masking));
    if (obj.type !== 'mask') {
      const effects = rows(fx);
      blocks.push(obj.type === 'adjustment' ? section(toolRow('Effects'), effects) : fold('Effects', effects));
    }
    if (obj.type) blocks.push(fold('Layer', field('Name', textInput('name', obj.name, M.layerName(obj))),
      e.i > 0 && !e.stack[e.i - 1].locked && button('Group with layer below', () => layerOp('group'), 'plain'),
      button('Delete layer', () => layerOp('remove'), 'danger')));
    return blocks;
  }

  function renderInspector(resetScroll = false) {
    const e = current(), obj = M.resolve(e.item, s.aspect);
    const head = div('panel-title', icon(obj.type || 'shot'),
      h('h2', { className: 'truncate' }, e.shot?.name || M.layerName(obj)));
    if (!e.shot) {
      const back = button('Move layer down', () => layerOp('down'), '', 'down');
      const front = button('Move layer up', () => layerOp('up'), '', 'up');
      back.disabled = locked(e) || e.i === 0;
      front.disabled = locked(e) || e.i === e.stack.length - 1;
      const duplicate = button('Duplicate layer', () => layerOp('duplicate'), '', 'duplicate');
      const remove = button('Delete layer', () => layerOp('remove'), 'danger', 'remove');
      duplicate.disabled = remove.disabled = locked(e);
      head.append(back, front, duplicate, remove);
    }
    const aspect = select('Layout to edit', [['', 'Default layout'], ...s.layouts.map(key => [key, 'Only ' + key + (e.item.overrides?.[key] ? ' •' : '')])], s.aspect,
      val => { pause(); s.aspect = val; s.maskEditing = false; s.zoom = 1; s.offsetX = s.offsetY = 0; redraw(true); });
    const reset = button('Clear this layout override', () => {
      mark(); delete e.item.overrides[s.aspect]; redraw();
    }, '', 'reset');
    reset.disabled = !s.aspect || !e.item.overrides?.[s.aspect] || locked(e);
    $('item').replaceChildren(head, div('layer-actions', aspect, s.aspect && reset));
    const before = $('inspector').scrollTop;
    pressed(op('edit'), s.tab === 'edit');
    pressed(op('animate'), s.tab === 'animate');
    if (!activeField(s.property)) s.property = animatable(obj)[0];
    if (locked(e)) {
      $('inspector').replaceChildren(section(note(e.disabled ? 'Unlock the enclosing group to edit this layer.' : 'This layer is locked.'),
        !e.disabled && button('Unlock layer', () => layerOp('lock'), 'plain')));
      return;
    }
    const blocks = s.tab === 'edit' ? editTab(e, obj) : animationTab(e, obj);
    if (obj.hidden) blocks.unshift(div('info warn', 'This layer is hidden.', button('Show', () => layerOp('visibility'))));
    if (e.at > s.head || e.until <= s.head) blocks.unshift(div('info', 'Outside layer range.', button('Go to layer', () => seek(e.at, true))));
    $('inspector').replaceChildren(...blocks);
    $('inspector').scrollTop = resetScroll ? 0 : before;
    updateFields();
  }

  // ---- Keyframes and easing -----------------------------------------------------------------
  function preset(name) {
    if (!name) return;
    const e = current();
    pause(); mark();
    M.applyPreset(e.item, s.aspect, name, e.until - e.at, frame, e.shot?.offset);
    s.property = ({ rise: 'y', left: 'x', fade: 'opacity', out: 'opacity',
      type: 'reveal', draw: 'trim', pulse: 'pulse' })[name] || 'scale';
    s.head = e.at;
    redraw();
  }
  function toggleKey(prop = s.property) {
    const e = current();
    if (locked(e)) return;
    pause(); mark();
    s.property = prop;
    M.toggleKey(e.item, s.aspect, prop, elapsed(e));
    redraw();
  }
  function keyTime(entry, k) {
    return entry.at + k.time - (entry.shot?.offset || 0);
  }
  function visibleKeys(e = current(), prop = s.property) {
    return M.keys(M.resolve(e.item, s.aspect), prop).filter(k => keyTime(e, k) >= e.at && keyTime(e, k) < e.until);
  }
  function jumpKey(direction) {
    const e = current();
    const keys = visibleKeys(e);
    const k = direction < 0 ? keys.reverse().find(k => k.time < elapsed(e)) : keys.find(k => k.time > elapsed(e));
    if (k) seek(keyTime(e, k), true);
  }
  function segment() {
    const keys = M.keys(effective(), s.property);
    let index = keys.findLastIndex(k => k.time <= elapsed());
    index = M.clamp(index, 0, Math.max(0, keys.length - 2));
    return [keys[index], keys[index + 1]];
  }
  function alterCurve(type, curve) {
    const [key] = segment();
    if (!key) return;
    const target = M.destination(subject(), s.aspect, true);
    M.put(target, s.property, key.time, key.value, type, curve);
  }
  const curveDefault = [0.25, 0.1, 0.25, 1];
  function drawCurve() {
    const graph = $('curve');
    const [k, next] = segment();
    if (!k || !next) return;
    const out = svg('svg', { viewBox: '0 0 240 138', preserveAspectRatio: 'none', 'aria-hidden': true });
    const X = t => 14 + 212 * t, Y = t => 114 - 90 * t;
    const line = (x1, y1, x2, y2, stroke) => svg('line', { x1, y1, x2, y2, stroke, 'stroke-width': 1 });
    for (let i = 0; i <= 4; i++) {
      out.append(line(X(i / 4), Y(0), X(i / 4), Y(1), '#2c2c2e'), line(X(0), Y(i / 4), X(1), Y(i / 4), '#2c2c2e'));
    }
    const low = k.easing === 'hold';
    const points = low ? [[X(0), Y(0)], [X(1), Y(0)], [X(1), Y(1)]] :
      Array.from({ length: 81 }, (_, i) => [X(i / 80), Y(M.ease(i / 80, k))]);
    out.append(svg('polyline', { points: points.map(p => p.join(',')).join(' '), stroke: '#f4f2ef', 'stroke-width': 2, fill: 'none' }));
    if (k.easing === 'bezier') {
      const c = k.curve || curveDefault;
      for (const i of [0, 1]) {
        const x = X(c[i * 2]), y = Y(c[i * 2 + 1]);
        out.append(line(X(i), Y(i), x, y, '#969398'),
          svg('circle', { cx: x, cy: y, r: 5, fill: '#ff2e4c', stroke: '#ffffff', 'data-knot': i }));
      }
    }
    const pos = M.clamp((elapsed() - k.time) / (next.time - k.time || 1), 0, 1);
    out.append(svg('circle', { cx: X(pos), cy: Y(M.ease(pos, k)), r: 3, fill: '#ff2e4c', 'pointer-events': 'none' }));
    graph.replaceChildren(out);
  }
  function animationTab(e, obj) {
    const props = animatable(obj);
    const prop = s.property;
    const presetChoices = [['', 'Choose an animation…'], ['fade', 'Fade in'], ['out', 'Fade out']];
    if (!flat(obj)) presetChoices.push(['rise', 'Rise'], ['left', 'Slide from left'], ['pop', 'Spring in'], ['push', 'Push in']);
    if (isWords(obj)) presetChoices.push(['type', 'Type on']);
    if (obj.type === 'shape') presetChoices.push(['draw', 'Draw on']);
    if (obj.type === 'cursor') presetChoices.push(['pulse', 'Click']);
    const picker = select('Animated property', props.map(p => {
      const count = M.keys(obj, p).length;
      return [p, fields[p][0] + (count ? ' · ' + count : '')];
    }), prop, v => { s.property = v; redraw(); });
    const keys = visibleKeys(e);
    const [key, next] = segment();
    const prevKey = button('Previous keyframe', () => jumpKey(-1), '', 'left');
    const nextKey = button('Next keyframe', () => jumpKey(1), '', 'right');
    prevKey.disabled = !keys.some(k => k.time < elapsed(e));
    nextKey.disabled = !keys.some(k => k.time > elapsed(e));
    const isKey = keys.some(k => k.time === elapsed(e));
    const keyButton = button(isKey ? 'Remove key' : 'Add key', () => toggleKey(), 'plain', 'key', true);
    const result = [section(field('Preset', select('Animation preset', presetChoices, '', preset)),
      div('inline', picker, pixelProps.includes(prop) && units()), numeric(prop, false), div('key-nav', prevKey, keyButton, nextKey),
      (!key || !next) && note('Add a key, move the playhead, then change the value to set the next one.'))];
    if (key && next) {
      const easing = select('Easing', [['linear', 'Linear'], ['easeIn', 'Ease in'], ['easeOut', 'Ease out'],
        ['easeInOut', 'Ease in and out'], ['spring', 'Spring'], ['hold', 'Hold'], ['bezier', 'Custom Bézier']],
      key.easing || 'linear', type => {
        mark(); alterCurve(type, type === 'bezier' ? key.curve || curveDefault : null); redraw();
      });
      const graph = h('div', { id: 'curve', title: 'Choose Custom Bézier to drag the curve handles.' });
      const controls = [];
      if (key.easing === 'bezier') {
        const c = key.curve || curveDefault;
        for (let i = 0; i < 4; i++) {
          const input = h('input', { type: 'number', step: .01, min: i % 2 ? -4 : 0, max: i % 2 ? 4 : 1, value: c[i] });
          input.addEventListener('change', () => {
            if (!Number.isFinite(input.valueAsNumber)) return;
            const nextCurve = [...c];
            nextCurve[i] = M.clamp(input.valueAsNumber, +input.min, +input.max);
            mark(); alterCurve('bezier', nextCurve); redraw();
          });
          controls.push(field((i % 2 ? 'Y' : 'X') + (Math.floor(i / 2) + 1), input));
        }
      }
      result.push(section(toolRow('Easing', span((keyTime(e, key) / 1000).toFixed(2) + ' → ' + (keyTime(e, next) / 1000).toFixed(2) + 's', 'muted')),
        easing, graph, controls.length > 0 && div('inline', ...controls)));
    }
    if (keys.length) {
      const keyList = div('key-table');
      for (const k of keys) {
        const jump = button((keyTime(e, k) / 1000).toFixed(3) + 's', () => seek(keyTime(e, k), true));
        const input = h('input', { type: 'number', 'aria-label': fields[prop][0] + ' at ' + jump.textContent,
          value: shown(prop, k.value, e, keyTime(e, k)), step: 0.1 });
        input.addEventListener('change', () => {
          if (!Number.isFinite(input.valueAsNumber)) return;
          mark(); M.put(M.destination(subject(), s.aspect, true), prop, k.time,
            bounded(prop, input.valueAsNumber / unitScale(prop, e, keyTime(e, k))));
          redraw();
        });
        const remove = button('Remove key at ' + jump.textContent, () => {
          mark(); M.toggleKey(subject(), s.aspect, prop, k.time); redraw();
        }, 'danger', 'close');
        keyList.append(div('key-row' + (k.time === elapsed(e) ? ' current' : ''), jump, input, remove));
      }
      result.push(section(toolRow('Keyframes', button('Clear track', () => {
        mark(); M.clearKeys(subject(), s.aspect, prop, elapsed()); redraw();
      }, 'small')), keyList));
    }
    const beat = obj.beat;
    const toggle = check('Pulse to a beat', beat?.bpm, on => modify('beat', on ?
      { bpm: s.bpm, property: flat(obj) ? 'opacity' : 'scale', amount: flat(obj) ? -18 : 8, offset: 0 } : null));
    if (beat?.bpm) {
      const beatField = (label, prop, min, max, fallback) => {
        const input = h('input', { type: 'number', value: beat[prop] ?? fallback, min, max, step: 1 });
        input.addEventListener('change', () => {
          if (Number.isFinite(input.valueAsNumber)) modify('beat', { ...beat, [prop]: M.clamp(input.valueAsNumber, min, max) });
        });
        return field(label, input);
      };
      result.push(section(toggle, field('Pulse property', select('Pulse property', props.map(p => [p, fields[p][0]]),
        beat.property || 'scale', p => modify('beat', { ...beat, property: p }))),
      pair(beatField('Tempo (BPM)', 'bpm', 10, 480, s.bpm), beatField('Amount', 'amount', -500, 500, 8)),
      beatField('First beat (ms)', 'offset', -3600000, 3600000, 0)));
    } else result.push(section(toggle));
    return result;
  }

  // A single pointer owner keeps drag cancellation and undo consistent across
  // the canvas, time ruler, trims, property scrubbers and Bézier handles.
  function beginDrag(event, move, finish = () => {}, editable = true) {
    if (drag) return;
    pause();
    const startX = event.clientX, startY = event.clientY;
    const saved = editable ? snapshot() : null;
    const pointer = event.pointerId;
    let changed = false;
    event.preventDefault();
    const update = ev => {
      if (ev.pointerId !== pointer) return;
      const dx = ev.clientX - startX, dy = ev.clientY - startY;
      if (!changed && Math.hypot(dx, dy) < 2) return;
      if (!changed && editable) { s.history.begin(saved); historyButtons(); }
      changed = true;
      move(ev, dx, dy);
    };
    const end = ev => {
      if (ev.pointerId !== pointer) return;
      window.removeEventListener('pointermove', update);
      window.removeEventListener('pointerup', end);
      window.removeEventListener('pointercancel', abort);
      window.removeEventListener('blur', abort);
      drag = null;
      document.body.style.cursor = '';
      hide('readout', true);
      if (ev.type === 'pointercancel' && changed && editable) {
        Object.assign(s, JSON.parse(saved)); s.history.undo.pop(); historyButtons(); redraw(true);
      } else finish(changed);
      requestPreview();
    };
    const abort = () => end({ pointerId: pointer, type: 'pointercancel' });
    drag = { abort };
    window.addEventListener('pointermove', update);
    window.addEventListener('pointerup', end);
    window.addEventListener('pointercancel', abort);
    window.addEventListener('blur', abort);
  }
  $('inspector').addEventListener('pointerdown', e => {
    if (e.button !== 0) return;
    const knot = e.target.closest('[data-knot]');
    if (knot) {
      const rect = $('curve').getBoundingClientRect(), n = +knot.dataset.knot;
      const c = [...(segment()[0].curve || curveDefault)];
      beginDrag(e, ev => {
        c[n * 2] = M.round(M.clamp(((ev.clientX - rect.left) * 240 / rect.width - 14) / 212, 0, 1));
        c[n * 2 + 1] = M.round(M.clamp((114 - (ev.clientY - rect.top) * 138 / rect.height) / 90, -.25, 1.25));
        alterCurve('bezier', c); drawCurve(); requestPreview(); paintStage();
      }, () => redraw());
    }
    const prop = e.target.dataset.scrub;
    if (prop) {
      activate(prop);
      const value = fieldValue(prop);
      beginDrag(e, (ev, dx) => {
        const factor = ev.shiftKey ? .1 : ev.altKey ? 5 : 1;
        const step = s.pixels && pixelProps.includes(prop) ? 1 / unitScale(prop) : prop === 'exposure' ? .02 : .25;
        write(prop, bounded(prop, value + dx * factor * step));
        refresh();
      }, () => redraw());
    }
  });

  // ---- Canvas --------------------------------------------------------------------------------
  function sizeStage() {
    if (!s.clips.length) return;
    const stage = $('stage');
    const margin = 30;
    const w = Math.max(48, stage.clientWidth - 2 * margin);
    const h = Math.max(48, stage.clientHeight - 2 * margin);
    stageW = Math.min(w, h * ratio()) * s.zoom;
    stageH = stageW / ratio();
    const left = (stage.clientWidth - stageW) / 2;
    const top = (stage.clientHeight - stageH) / 2;
    const limitX = s.zoom === 1 ? 0 : Math.max(0, (stage.clientWidth + stageW) / 2 - margin);
    const limitY = s.zoom === 1 ? 0 : Math.max(0, (stage.clientHeight + stageH) / 2 - margin);
    s.offsetX = M.clamp(s.offsetX, -limitX, limitX);
    s.offsetY = M.clamp(s.offsetY, -limitY, limitY);
    Object.assign($('canvas').style, { left: left + s.offsetX + 'px', top: top + s.offsetY + 'px',
      width: stageW + 'px', height: stageH + 'px' });
    op('zoomFit').textContent = s.zoom === 1 ? 'Fit' : Math.round(s.zoom * 100) + '%';
    op('zoomIn').disabled = s.zoom >= 8;
    op('zoomOut').disabled = s.zoom <= .25;
    $('format').textContent = s.aspect ? s.aspect + ' preview  ·  ' + canvasSize().width + ' × ' + canvasSize().height :
      s.format.width + ' × ' + s.format.height + '  ·  ' + s.fps + ' fps';
    paintStage(); requestPreview();
  }
  function zoom(factor) {
    s.zoom = factor ? M.clamp(s.zoom * factor, .25, 8) : 1;
    if (!factor || Math.abs(1 - s.zoom) < .01) s.zoom = 1;
    sizeStage();
  }
  function geometry() {
    const clip = activeClip();
    return M.layout(s.layers, s.motions[clip.id], s.aspect, s.head, s.head - clip.start_ms + clip.offset,
      stageW, stageH, sources.get(clip.id));
  }
  const vertices = box => [[0, 0], [box.width, 0], [box.width, box.height], [0, box.height]]
    .map(([x, y]) => M.point(box.matrix, x, y));
  const middle = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
  const coord = ev => {
    const r = $('canvas').getBoundingClientRect();
    return { x: ev.clientX - r.left, y: ev.clientY - r.top };
  };
  function localPoint(at, matrix) { return M.point(M.inverse(matrix), at.x, at.y); }
  function editingMask() {
    const obj = effective();
    return !!obj.mask && (flat(obj) || s.maskEditing);
  }
  function selectionBox(boxes = geometry()) {
    const box = boxes.get(s.selected);
    if (!box || (flat(effective()) && !editingMask())) return null;
    if (!editingMask()) return box;
    return M.boxFor({ x: fieldValue('maskX'), y: fieldValue('maskY'), width: fieldValue('maskWidth'),
      height: fieldValue('maskHeight') }, 0, box.width, box.height, null, box.matrix);
  }
  let waypoints = [];
  function paintTrajectory(out, box) {
    if (s.tab !== 'animate' || !['x', 'y'].includes(s.property) || editingMask()) return;
    const e = current();
    const from = e.shot?.offset || 0;
    const line = M.trajectory(effective(), from, from + e.until - e.at);
    if (!line) return;
    const project = p => M.point(box.parent, p.x * box.parentW / 100, p.y * box.parentH / 100);
    const points = line.points.map(project).map(p => p.x + ',' + p.y).join(' ');
    out.append(svg('polyline', { points, stroke: '#0008', 'stroke-width': 2.5, fill: 'none' }),
      svg('polyline', { points, stroke: '#ff8a98', 'stroke-width': 1.25, fill: 'none', 'stroke-dasharray': '5 3' }));
    waypoints = line.handles.map(p => ({ ...project(p), kind: 'waypoint', time: p.time, cursor: 'move' }));
  }
  function handles(box) {
    const corners = vertices(box);
    const top = middle(corners[0], corners[1]);
    const angle = Math.atan2(box.matrix[1], box.matrix[0]);
    const list = [...waypoints];
    if (effective().shape === 'path' && !editingMask()) {
      for (const [i, p] of (effective().points || []).entries()) {
        if (i >= 100) break;
        const pos = M.point(box.matrix, p[0] * box.width / 100, p[1] * box.height / 100);
        list.push({ ...pos, kind: 'point', index: i, cursor: 'crosshair' });
      }
    }
    if (!editingMask()) {
      if (!waypoints.length) list.push({ ...box.pivot, kind: 'anchor', cursor: 'crosshair' });
      list.push({ x: top.x + 20 * Math.sin(angle), y: top.y - 20 * Math.cos(angle),
        kind: 'rotate', cursor: 'grab', start: top });
    }
    for (const [i, p] of corners.entries()) {
      list.push({ ...p, kind: 'corner', index: i, cursor: i % 2 ? 'nesw-resize' : 'nwse-resize' });
      if (hasBox(effective()) || editingMask()) {
        list.push({ ...middle(p, corners[(i + 1) % 4]), kind: 'edge', index: i, cursor: i % 2 ? 'ew-resize' : 'ns-resize' });
      }
    }
    return list;
  }
  function pickHandle(box, p) {
    return box && handles(box).find(h => Math.hypot(h.x - p.x, h.y - p.y) < 7);
  }
  function paintStage(guides = {}) {
    const out = $('selection');
    waypoints = [];
    out.replaceChildren();
    if (!stageW || s.clean || s.playing || !s.clips.length) return;
    const line = (x1, y1, x2, y2, stroke, dash = '') => svg('line', { x1, x2, y1, y2, stroke, 'stroke-dasharray': dash });
    if (s.safe) {
      for (const inset of [.05, .10]) out.append(svg('rect', { x: inset * stageW, y: inset * stageH,
        width: (1 - 2 * inset) * stageW, height: (1 - 2 * inset) * stageH,
        stroke: '#ffffff9c', fill: 'none', 'stroke-dasharray': '4 4' }));
      out.append(line(stageW / 2 - 8, stageH / 2, stageW / 2 + 8, stageH / 2, 'white'),
        line(stageW / 2, stageH / 2 - 8, stageW / 2, stageH / 2 + 8, 'white'));
    }
    if (guides.x != null) out.append(line(guides.x, 0, guides.x, stageH, '#ff2e4c'));
    if (guides.y != null) out.append(line(0, guides.y, stageW, guides.y, '#ff2e4c'));
    const box = selectionBox();
    if (!box || locked(current())) return;
    const points = vertices(box).map(p => p.x + ',' + p.y).join(' ');
    out.append(svg('polygon', { points, fill: 'none', stroke: '#0008', 'stroke-width': 2.5 }),
      svg('polygon', { points, fill: 'none', stroke: editingMask() ? '#ff8a98' : '#ffffffdf' }));
    if (editingMask() && effective().mask === 'ellipse') {
      out.append(svg('ellipse', { cx: box.width / 2, cy: box.height / 2, rx: box.width / 2, ry: box.height / 2,
        transform: 'matrix(' + box.matrix.join(' ') + ')', fill: 'none', stroke: '#ff8a98', 'stroke-dasharray': '4 3' }));
    }
    paintTrajectory(out, box);
    for (const h of handles(box)) {
      if (h.kind === 'rotate') out.append(line(h.x, h.y, h.start.x, h.start.y, '#ffffffdf'));
      if (h.kind === 'waypoint') {
        out.append(svg('circle', { cx: h.x, cy: h.y, r: 5, fill: h.time === elapsed() ? '#ff2e4c' : '#242427',
          stroke: '#ffb0bd', 'stroke-width': 1.5, 'data-motion-time': h.time }));
      } else if (h.kind === 'anchor') {
        out.append(svg('circle', { cx: h.x, cy: h.y, r: 5, fill: '#0007', stroke: 'white' }),
          line(h.x - 7, h.y, h.x + 7, h.y, 'white'), line(h.x, h.y - 7, h.x, h.y + 7, 'white'));
      } else if (h.kind === 'point' || h.kind === 'rotate') {
        out.append(svg('circle', { cx: h.x, cy: h.y, r: 4, fill: h.kind === 'point' ? '#ff2e4c' : '#fff', stroke: '#29292a' }));
      } else {
        const r = h.kind === 'corner' ? 3.8 : 3;
        out.append(svg('rect', { x: h.x - r, y: h.y - r, width: 2 * r, height: 2 * r, rx: 1, fill: '#fff', stroke: '#29292a' }));
      }
    }
  }

  function snapAxis(points, delta, size, enabled) {
    if (!enabled) return { delta };
    const stops = s.safe ? [0, .05, .1, .5, .9, .95, 1] : [0, .5, 1];
    let best = 6, guide;
    for (const value of points) for (const f of stops) {
      const error = f * size - value - delta;
      if (Math.abs(error) < Math.abs(best)) { best = error; guide = f * size; }
    }
    return { delta: guide == null ? delta : delta + best, guide };
  }
  function moveBox(box, origin, pointer, ev) {
    let dx = pointer.x - origin.x, dy = pointer.y - origin.y;
    const horizontal = Math.abs(dx) >= Math.abs(dy);
    if (ev.shiftKey) { if (horizontal) dy = 0; else dx = 0; }
    const snap = s.snap && !ev.altKey;
    const corners = vertices(box);
    const center = middle(corners[0], corners[2]);
    const xs = snapAxis([center.x, ...corners.map(p => p.x)], dx, stageW, snap && (!ev.shiftKey || horizontal));
    const ys = snapAxis([center.y, ...corners.map(p => p.y)], dy, stageH, snap && (!ev.shiftKey || !horizontal));
    const p = localPoint({ x: box.pivot.x + xs.delta, y: box.pivot.y + ys.delta }, box.parent);
    const [xProp, yProp] = editingMask() ? ['maskX', 'maskY'] : ['x', 'y'];
    write(xProp, bounded(xProp, p.x * 100 / box.parentW));
    write(yProp, bounded(yProp, p.y * 100 / box.parentH));
    const unit = s.pixels && !editingMask() ? 'px' : '%';
    $('readout').textContent = 'X ' + shown(xProp, fieldValue(xProp)) + unit + '   Y ' + shown(yProp, fieldValue(yProp)) + unit;
    return { x: xs.guide, y: ys.guide };
  }
  function moveWaypoint(event, point, box) {
    const entry = current();
    if (locked(entry)) return;
    seek(keyTime(entry, point), true);
    beginDrag(event, (ev, dx, dy) => {
      const snap = s.snap && !ev.altKey;
      const horizontal = !ev.shiftKey || Math.abs(dx) >= Math.abs(dy);
      const vertical = !ev.shiftKey || !horizontal;
      const x = snapAxis([point.x], horizontal ? dx : 0, stageW, snap && horizontal);
      const y = snapAxis([point.y], vertical ? dy : 0, stageH, snap && vertical);
      const p = localPoint({ x: point.x + x.delta, y: point.y + y.delta }, box.parent);
      M.moveWaypoint(entry.item, s.aspect, point.time, bounded('x', p.x * 100 / box.parentW), bounded('y', p.y * 100 / box.parentH));
      updateFields(); paintStage({ x: x.guide, y: y.guide }); requestPreview();
      $('readout').textContent = 'Position key  ·  ' + clock(s.head);
      hide('readout', false);
    }, () => redraw());
  }
  function dragHandle(handle, box, origin, initial, p, ev) {
    if (handle.kind === 'anchor') {
      const local = localPoint(p, box.matrix);
      let x = local.x / box.width, y = local.y / box.height;
      if (s.snap && !ev.altKey) {
        for (const stop of [0, .5, 1]) {
          if (Math.abs(x - stop) < .03) x = stop;
          if (Math.abs(y - stop) < .03) y = stop;
        }
      }
      const canvas = M.point(box.matrix, x * box.width, y * box.height);
      const pos = localPoint(canvas, box.parent);
      write('x', pos.x * 100 / box.parentW); write('y', pos.y * 100 / box.parentH);
      write('anchorX', x * 100); write('anchorY', y * 100);
      $('readout').textContent = 'Anchor ' + fieldValue('anchorX') + '%, ' + fieldValue('anchorY') + '%';
    } else if (handle.kind === 'point') {
      const local = localPoint(p, box.matrix);
      const points = M.clone(effective().points);
      points[handle.index] = [M.round(M.clamp(local.x * 100 / box.width, 0, 100)), M.round(M.clamp(local.y * 100 / box.height, 0, 100))];
      write('points', points);
      $('readout').textContent = 'Point ' + (handle.index + 1);
    } else if (handle.kind === 'rotate') {
      const angle = at => Math.atan2(at.y - box.pivot.y, at.x - box.pivot.x);
      const delta = (angle(p) - angle(origin)) * 180 / Math.PI;
      const turn = initial.rotation + ((delta + 540) % 360) - 180;
      write('rotation', ev.shiftKey ? Math.round(turn / 15) * 15 : turn);
      $('readout').textContent = fieldValue('rotation') + '°';
    } else if (handle.kind === 'corner' && !editingMask()) {
      const radius = at => Math.hypot(at.x - box.pivot.x, at.y - box.pivot.y);
      const next = initial.scale * radius(p) / Math.max(1, radius(origin));
      write('scale', M.clamp(ev.shiftKey ? Math.round(next / 5) * 5 : next, 0.1, 1600));
      $('readout').textContent = 'Scale ' + fieldValue('scale') + '%';
    } else {
      const mask = editingMask();
      const a = localPoint(origin, box.matrix), b = localPoint(p, box.matrix);
      const horizontal = handle.kind === 'corner' || handle.index % 2;
      const vertical = handle.kind === 'corner' || !(handle.index % 2);
      const signX = handle.kind === 'corner' ? ([0, 3].includes(handle.index) ? -1 : 1) : (handle.index === 3 ? -1 : 1);
      const signY = handle.index === 0 || (handle.kind === 'corner' && handle.index === 1) ? -1 : 1;
      const width = horizontal ? Math.max(1, box.width + signX * (b.x - a.x)) : box.width;
      const height = vertical ? Math.max(1, box.height + signY * (b.y - a.y)) : box.height;
      const x = (signX < 0 ? box.width - width : 0) + (box.width ? box.anchorX / box.width : .5) * width;
      const y = (signY < 0 ? box.height - height : 0) + (box.height ? box.anchorY / box.height : .5) * height;
      const pivot = localPoint(M.point(box.matrix, x, y), box.parent);
      const [xp, yp, wp, hp] = mask ? ['maskX', 'maskY', 'maskWidth', 'maskHeight'] : ['x', 'y', 'width', 'height'];
      if (horizontal) write(wp, bounded(wp, 100 * width / box.parentW));
      if (vertical) write(hp, bounded(hp, 100 * height / box.parentH));
      write(xp, pivot.x * 100 / box.parentW); write(yp, pivot.y * 100 / box.parentH);
      const unit = s.pixels && !mask ? 'px' : '%';
      $('readout').textContent = shown(wp, fieldValue(wp)) + unit + ' × ' + shown(hp, fieldValue(hp)) + unit;
    }
  }

  $('stage').addEventListener('pointermove', e => {
    if (drag || !s.clips.length || targeting) return;
    const p = coord(e);
    const box = selectionBox();
    let cursor = 'default';
    if (spaceDown) cursor = 'grab';
    else if (box && !s.clean && !s.playing && !locked(current())) {
      cursor = pickHandle(box, p)?.cursor || (M.contains(box, p.x, p.y) ? 'move' : 'default');
    }
    $('stage').style.cursor = cursor;
  });
  $('stage').addEventListener('pointerdown', e => {
    if (!s.clips.length || e.button > 1) return;
    $('stage').focus();
    const origin = coord(e);
    if (spaceDown || e.button === 1) {
      const x = s.offsetX, y = s.offsetY;
      beginDrag(e, (_, dx, dy) => { spaceDown = 'pan'; s.offsetX = x + dx; s.offsetY = y + dy; sizeStage(); }, () => {}, false);
      return;
    }
    if (targeting) { focusPoint(origin.x / stageW * 100, origin.y / stageH * 100); return; }
    if (s.clean) { toggle('clean'); return; }
    const boxes = geometry();
    let box = selectionBox(boxes);
    const handle = pickHandle(box, origin);
    if (handle?.kind === 'waypoint') return moveWaypoint(e, handle, box);
    if (!handle && !((s.selected || editingMask()) && box && !locked(current()) && M.contains(box, origin.x, origin.y))) {
      const layer = allLayers(false).find(entry => {
        const bounds = boxes.get(entry.item.id);
        return bounds && !locked(entry) && !flat(entry.item) && entry.item.type !== 'camera' &&
          (entry.item.type !== 'group' || s.collapsed.has(entry.item.id)) &&
          M.contains(bounds, origin.x, origin.y);
      });
      if ((layer?.item.id || null) !== s.selected) choose(layer?.item.id, false);
      box = selectionBox(boxes);
    }
    if (!box || locked(current())) return;
    const initial = { rotation: fieldValue('rotation'), scale: fieldValue('scale') };
    beginDrag(e, ev => {
      const p = coord(ev);
      const guides = handle ? dragHandle(handle, box, origin, initial, p, ev) : moveBox(box, origin, p, ev);
      hide('readout', false);
      updateFields(); paintStage(guides); requestPreview();
    }, changed => { if (changed) redraw(); });
  });
  $('stage').addEventListener('dblclick', e => {
    if (!s.clips.length || s.clean) return;
    const pos = coord(e), scene = geometry();
    const text = allLayers().find(entry => {
      const box = scene.get(entry.item.id);
      return box && isWords(entry.item) && !locked(entry) && M.contains(box, pos.x, pos.y);
    });
    if (!text) return;
    choose(text.item.id, false);
    if (window.innerWidth <= 735) inspector(true);
    $('words')?.select();
  });
  $('stage').addEventListener('wheel', e => {
    if (e.ctrlKey || e.metaKey) { e.preventDefault(); zoom(Math.exp(-e.deltaY / 200)); }
    else if (s.zoom > 1) { e.preventDefault(); s.offsetX -= e.deltaX; s.offsetY -= e.deltaY; sizeStage(); }
  }, { passive: false });

  // ---- Layer timeline -----------------------------------------------------------------------
  const timeX = ms => labelW + laneW * ms / s.duration;
  function fromClient(x) {
    return (x - $('tracks').getBoundingClientRect().left - labelW) / laneW * s.duration;
  }
  function scrollSelected() {
    const row = $('rows').querySelector('.track.active');
    if (!row) return;
    const box = row.getBoundingClientRect(), scroll = $('scroller');
    const view = scroll.getBoundingClientRect();
    if (box.top < view.top + 28) scroll.scrollTop -= view.top + 28 - box.top;
    if (box.bottom > view.bottom) scroll.scrollTop += box.bottom - view.bottom;
  }
  function showHead(follow = false) {
    const at = timeX(s.head);
    const scroll = $('scroller');
    if (follow) {
      if (at > scroll.scrollLeft + scroll.clientWidth - 10) scroll.scrollLeft = at - labelW - 20;
      if (at < scroll.scrollLeft + labelW) scroll.scrollLeft = at - labelW - 20;
    }
    $('playhead').style.left = at + 'px';
    $('playhead').hidden = at - scroll.scrollLeft < labelW;
    if (document.activeElement !== $('time')) $('time').value = clock(s.head);
    $('clip').value = activeClip().id;
    for (const el of document.querySelectorAll('.key')) el.classList.toggle('hot', +el.dataset.at === s.head);
  }
  function ticks() {
    const ruler = $('ruler');
    const chip = button('Add a layer', () => showMenu(document.querySelector('[data-menu=text]')), '', 'plus');
    const title = div('groupbar', h('strong', {}, 'Layers'), div('flex'), chip);
    ruler.replaceChildren(title);
    const min = s.duration / laneW * 72;
    const period = [1, 2, 5, 10, 15, 30].map(n => n * 1000 / s.fps)
      .concat([1000, 2000, 5000, 10000, 15000, 30000, 60000, 120000, 300000, 600000, 1800000, 3600000])
      .sort((a, b) => a - b).find(t => t >= min) || min;
    const step = Math.max(period / 5, 1000 / s.fps);
    for (let n = 0; n * period < s.duration; n++) {
      const start = n * period;
      const label = period < 1000 ? clock(start).slice(3) :
        clock(start).slice(s.duration < 3600000 ? 3 : 0, -3);
      for (let i = 0; i * step < period - .0001; i++) {
        const t = start + i * step;
        const x = timeX(t);
        if (x > labelW + laneW - (i ? 0 : 42)) break;
        const tick = div(i ? 'tick' : 'tick major', !i && span(label));
        tick.style.left = x + 'px'; ruler.append(tick);
      }
    }
  }
  function positionBar(el, at, end) {
    el.style.left = (at * 100 / s.duration) + '%';
    el.style.width = (Math.max(0, end - at) * 100 / s.duration) + '%';
  }
  function clipBar(entry, selected) {
    const { item, shot, at, until } = entry;
    const title = shot ? shot.name : M.layerName(item);
    const el = div('bar-clip' + (shot ? ' shot' : '') + (selected ? ' selected' : '') + (locked(entry) ? ' locked' : ''),
      span(title, 'name truncate'));
    el.title = title + ' · ' + clock(at) + ' – ' + clock(until);
    if (shot) el.dataset.shot = shot.id;
    else el.dataset.layer = item.id;
    positionBar(el, at, until);
    if (!shot && !locked(entry)) {
      el.append(span('', 'handle left'), span('', 'handle right'));
    }
    const keys = M.resolve(item, s.aspect).keyframes || [];
    const unique = new Map();
    for (const k of keys) {
      if (!fields[k.property] || keyTime(entry, k) < at || keyTime(entry, k) >= until) continue;
      if (selected && s.tab === 'animate' && k.property !== s.property) continue;
      if (!unique.has(k.time) || k.property === s.property) unique.set(k.time, k);
    }
    for (const k of unique.values()) {
      const t = keyTime(entry, k);
      const marker = h('span', { className: 'key', 'data-at': t, 'data-prop-key': k.property, 'data-key': k.time,
        title: fields[k.property][0] + ' · ' + clock(t) });
      marker.style.left = (100 * (t - at) / Math.max(1, until - at)) + '%';
      el.append(marker);
    }
    if (shot?.website) for (const stop of item.web?.stops || []) {
      const time = keyTime(entry, stop);
      if (time < at || time >= until) continue;
      const marker = h('span', { className: 'web-stop', 'data-stop': stop.time,
        title: 'Scroll to ' + (stop.selector ?? (stop.position + '%')) + ' · ' + clock(time) });
      marker.style.left = (100 * (time - at) / Math.max(1, until - at)) + '%';
      el.append(marker);
    }
    return el;
  }
  function renderTimeline() {
    const scroll = $('scroller');
    labelW = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--labels')) || 170;
    laneW = Math.max(100, scroll.clientWidth - labelW - 16) * s.timeZoom;
    $('tracks').style.width = Math.ceil(labelW + laneW + 16) + 'px';
    ticks();
    const list = [];
    for (const e of allLayers(false)) {
      const { item, depth } = e;
      const on = s.selected === item.id;
      const title = M.layerName(item);
      const label = button(title, () => { choose(item.id); scrollSelected(); }, 'name', item.type);
      label.append(span(title, 'truncate'));
      const hide = button(item.hidden ? 'Show layer' : 'Hide layer', () => layerOp('visibility', e), '', item.hidden ? 'eyeOff' : 'eye');
      const lock = button(item.locked ? 'Unlock layer' : 'Lock layer', () => layerOp('lock', e), '', item.locked ? 'lock' : 'unlock');
      hide.disabled = locked(e); lock.disabled = e.disabled;
      const group = item.type === 'group' && button(s.collapsed.has(item.id) ? 'Expand group' : 'Collapse group', () => {
        if (s.collapsed.has(item.id)) s.collapsed.delete(item.id);
        else s.collapsed.add(item.id);
        renderTimeline();
      }, 'toggle', s.collapsed.has(item.id) ? 'right' : 'down');
      const heading = div('groupbar' + (on ? ' active' : ''), group, label, hide, lock);
      heading.style.paddingLeft = 10 + Math.min(4, depth) * 8 + 'px';
      const bar = e.at < e.until && clipBar(e, on);
      list.push(div('track' + (on ? ' active' : '') + (item.hidden ? ' dim' : ''), heading, div('lane', bar)));
    }
    const shots = s.clips.map(clip => clipBar({ item: s.motions[clip.id], shot: clip, at: clip.start_ms, until: clip.end_ms },
      !s.selected && clip.id === activeClip().id));
    list.push(div('track shots' + (s.selected ? '' : ' active'),
      div('groupbar' + (s.selected ? '' : ' active'), button('Select clip', () => choose(null), 'name', 'shot', true)), div('lane', ...shots)));
    $('rows').replaceChildren(...list);
    op('timeIn').disabled = s.timeZoom >= 64;
    op('timeOut').disabled = s.timeZoom <= 1;
    showHead();
  }
  function timeZoom(factor) {
    const scroll = $('scroller');
    const x = timeX(s.head) - scroll.scrollLeft;
    s.timeZoom = factor ? M.clamp(s.timeZoom * factor, 1, 64) : 1;
    renderTimeline();
    scroll.scrollLeft = timeX(s.head) - x;
    showHead(true);
  }
  function snapTime(ms, skip, enabled, fixedHead = s.head) {
    if (s.snap && enabled) {
      const threshold = Math.min(140, 7 * s.duration / laneW);
      const stops = [0, s.duration, ...s.clips.map(c => c.start_ms)];
      // Marker drags scrub as they move. Snapping to the moving playhead would
      // swallow slow drags, so snap to its position when the drag began.
      if (skip) stops.push(fixedHead);
      for (const e of allLayers()) if (e.item !== skip) stops.push(e.at, e.until);
      const closest = stops.reduce((best, t) => Math.abs(ms - t) < Math.abs(ms - best) ? t : best);
      if (Math.abs(closest - ms) <= threshold) return closest;
    }
    return M.frameMS(ms, s.fps);
  }
  function startStopDrag(event, marker) {
    const entry = current(), shot = entry.shot;
    const stops = entry.item.web.stops;
    const stop = stops.find(k => k.time === +marker.dataset.stop);
    if (!stop) return;
    const initial = keyTime(entry, stop);
    s.head = initial;
    s.webFocus.set(shot.id, stop.time);
    $('inspector').scrollTop = 0;
    beginDrag(event, (ev, dx) => {
      const absolute = snapTime(initial + dx / laneW * s.duration, entry.item, !ev.altKey, initial);
      const at = M.clamp(absolute, entry.at, Math.min(last, entry.until - 1));
      const time = at - entry.at + shot.offset;
      if (stops.some(k => k !== stop && k.time === time)) return;
      stop.time = time;
      s.webFocus.set(shot.id, time);
      s.head = at;
      marker.style.left = (100 * (at - entry.at) / (entry.until - entry.at)) + '%';
      showHead(); paintStage(); requestPreview();
      $('readout').textContent = 'Scroll stop  ·  ' + clock(at);
      hide('readout', false);
    }, changed => {
      if (changed) stops.sort((a, b) => a.time - b.time);
      redraw();
    });
    renderInspector(); paintStage(); showHead(); requestPreview();
  }
  function startKeyDrag(event, marker) {
    const entry = current();
    const prop = marker.dataset.propKey;
    const time = +marker.dataset.key;
    s.property = prop; s.tab = 'animate';
    s.head = +marker.dataset.at;
    const source = M.keys(effective(), prop).find(k => k.time === time);
    if (!source || locked(entry)) return redraw();
    const original = M.clone(source);
    const others = M.keys(effective(), prop).filter(k => k !== source);
    const initial = keyTime(entry, original);
    let lastTime = time;
    beginDrag(event, (ev, dx) => {
      const absolute = snapTime(initial + dx / laneW * s.duration, entry.item, !ev.altKey, initial);
      const next = M.clamp(absolute, entry.at, Math.min(last, entry.until - 1));
      const target = next - entry.at + (entry.shot?.offset || 0);
      if (others.some(k => k.time === target)) return;
      const dest = M.destination(entry.item, s.aspect, true);
      const key = dest.keyframes.find(k => k.property === prop && k.time === lastTime);
      if (!key) return;
      key.time = target;
      dest.keyframes.sort((a, b) => a.time - b.time);
      lastTime = target;
      s.head = next;
      marker.style.left = (100 * (next - entry.at) / (entry.until - entry.at)) + '%';
      showHead(); paintStage(); requestPreview();
    }, () => redraw());
    renderInspector(); paintStage(); showHead(); requestPreview();
  }
  $('tracks').addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || ev.target.closest('.groupbar')) return;
    const el = ev.target.closest('.bar-clip');
    const marker = ev.target.closest('.key');
    pause();
    if (el) {
      s.selected = el.dataset.layer || null;
      if (el.dataset.shot) {
        const clip = s.clips.find(c => c.id === el.dataset.shot);
        s.head = M.clamp(snapFrame(fromClient(ev.clientX)), clip.start_ms, Math.max(clip.start_ms, clip.end_ms - frame));
      }
      s.maskEditing = false;
      if (marker) return startKeyDrag(ev, marker);
      s.tab = 'edit';
      if (ev.target.closest('.web-stop')) return startStopDrag(ev, ev.target.closest('.web-stop'));
    }
    if (!el || el.dataset.shot) {
      const scrubbing = e => seek(Math.min(last, snapTime(fromClient(e.clientX), null, !e.altKey)), true, true);
      if (!el) scrubbing(ev);
      else redraw();
      beginDrag(ev, scrubbing, () => redraw(), false);
      return;
    }
    const e = current();
    if (s.head < e.at || s.head >= e.until) s.head = e.at;
    if (locked(e)) return redraw();
    const left = ev.target.classList.contains('left'), right = ev.target.classList.contains('right');
    const len = e.until - e.at, min = Math.min(frame, len);
    beginDrag(ev, (event, dx) => {
      const delta = dx / laneW * s.duration;
      const snap = t => snapTime(t + delta, e.item, !event.altKey);
      let from = e.at, to = e.until;
      if (left) from = M.clamp(snap(e.at), e.start, e.until - min);
      else if (right) to = M.clamp(snap(e.until), e.at + min, e.end);
      else {
        let anchor = snap(e.at);
        const alt = snap(e.until) - len;
        if (Math.abs(alt - e.at - delta) < Math.abs(anchor - e.at - delta)) anchor = alt;
        from = M.clamp(anchor, e.start, e.end - len); to = from + len;
      }
      e.item.start_ms = from - e.start;
      e.item.duration_ms = to - from;
      s.head = M.clamp(s.head, from, Math.max(from, to - frame));
      renderTimeline(); paintStage(); requestPreview();
      $('readout').textContent = clock(from) + ' – ' + clock(to);
      hide('readout', false);
    }, () => redraw());
    redraw();
  });
  $('scroller').addEventListener('scroll', () => { if (s.clips.length) showHead(); });
  function setHeight(h) {
    document.documentElement.style.setProperty('--timeline', M.clamp(h, 105, Math.max(120, window.innerHeight * .58)) + 'px');
  }
  $('grip').addEventListener('pointerdown', e => {
    const height = $('timeline').offsetHeight;
    beginDrag(e, (_, _dx, dy) => setHeight(height - dy), () => {}, false);
  });
  $('grip').addEventListener('keydown', e => {
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault(); e.stopPropagation(); setHeight($('timeline').offsetHeight + (e.key === 'ArrowUp' ? 20 : -20));
    }
  });

  // ---- Playback and host commands ------------------------------------------------------------
  function redraw(resize = false) {
    if (!s.clips.length) return;
    if (resize) sizeStage();
    renderInspector();
    renderTimeline();
    showHead(true);
    paintStage();
    requestPreview();
  }
  function refresh() {
    // A live inspector edit changes one bar. Preserve the other rows, including
    // expanded caption groups, while typing or scrubbing a property.
    const bar = $('rows').querySelector('.track.active .bar-clip.selected');
    if (bar) {
      const e = current();
      if (!e.shot) {
        const title = M.layerName(e.item);
        const label = bar.closest('.track').querySelector('button.name');
        label.querySelector('.truncate').textContent = title;
        label.setAttribute('aria-label', title);
        label.title = title;
        $('item').querySelector('h2').textContent = M.layerName(effective());
      }
      bar.replaceWith(clipBar(e, true));
      showHead();
    } else renderTimeline();
    updateFields(); paintStage(); requestPreview();
  }
  function seek(time, exact = false, scrub = false) {
    if (!s.clips.length) return;
    if (!scrub) pause();
    const before = activeClip();
    const range = current();
    const inside = s.head >= range.at && s.head < range.until;
    s.head = exact ? M.clamp(Math.round(time), 0, s.duration - 1) : snapFrame(time);
    const changed = before !== activeClip();
    const crossing = inside !== (s.head >= range.at && s.head < range.until);
    if (changed) { if (!s.selected) s.maskEditing = false; hide('preview', true); renderTimeline(); }
    if (changed || crossing || (s.tab === 'animate' && !scrub)) renderInspector();
    else updateFields();
    showHead(true); paintStage(); requestPreview();
  }
  function play() {
    if (s.playing) { pause(); return; }
    if (s.head >= last) seek(0, true);
    const start = performance.now() - s.head;
    s.playing = true; op('play').replaceChildren(icon('pause')); op('play').title = 'Pause (Space)';
    op('play').setAttribute('aria-label', 'Pause');
    const tick = now => {
      if (!s.playing) return;
      let t = now - start;
      if (t >= s.duration) {
        if (s.loop) t %= s.duration;
        else { seek(last); return; }
      }
      if (snapFrame(t) !== s.head) seek(t, false, true);
      playFrame = requestAnimationFrame(tick);
    };
    playFrame = requestAnimationFrame(tick);
  }
  function pause() {
    if (!s.playing) return;
    s.playing = false;
    cancelAnimationFrame(playFrame);
    op('play').replaceChildren(icon('play')); op('play').title = 'Play silent preview (Space)';
    op('play').setAttribute('aria-label', 'Play silent preview');
    redraw();
  }
  function toggle(name) {
    s[name] = !s[name];
    pressed(op(name), s[name]);
    paintStage();
  }
  function inspector(open) {
    document.body.classList.toggle('inspecting', open);
    op('inspector').setAttribute('aria-expanded', String(open));
  }
  function pickImage(replace = false) {
    pause(); picking = replace ? s.selected : null;
    send({ type: 'pickImage' });
  }
  function action(name) {
    if (name === 'cancel') return cancel();
    if (name === 'discard') return send({ type: 'cancel' });
    if (name === 'closeDialog') return document.querySelector('dialog[open]')?.close();
    if (name === 'help') { pause(); $('shortcuts').showModal(); return; }
    if (name === 'inspector') { inspector(!document.body.classList.contains('inspecting')); return; }
    if (!s.clips.length || s.busy) return;
    switch (name) {
      case 'undo': case 'redo': restore(name === 'undo'); break;
      case 'apply': apply(); break;
      case 'play': play(); break;
      case 'prev': seek(s.head - 1000 / s.fps); break;
      case 'next': seek(s.head + 1000 / s.fps); break;
      case 'snap': case 'safe': case 'clean': case 'loop': toggle(name); break;
      case 'edit': case 'animate': pause(); s.tab = name; renderInspector(true); renderTimeline(); break;
      case 'zoomFit': zoom(0); break;
      case 'zoomIn': zoom(Math.SQRT2); break;
      case 'zoomOut': zoom(1 / Math.SQRT2); break;
      case 'timeFit': timeZoom(0); break;
      case 'timeIn': timeZoom(2); break;
      case 'timeOut': timeZoom(.5); break;
      case 'pickImage': pickImage(); break;
    }
  }
  document.addEventListener('click', e => {
    const target = e.target.closest('[data-op],[data-menu]');
    if (!target) return;
    if (target.dataset.menu && s.clips.length) showMenu(target);
    else action(target.dataset.op);
  });
  document.addEventListener('pointerdown', e => {
    if (!e.target.closest('aside,[data-op=inspector],dialog,#menu')) inspector(false);
  }, true);
  $('clip').addEventListener('change', e => {
    const clip = s.clips.find(c => c.id === e.target.value);
    if (!clip) return;
    s.selected = null;
    s.maskEditing = false;
    seek(clip.start_ms, true);
    redraw();
  });
  $('time').addEventListener('focus', e => { pause(); e.target.select(); });
  $('time').addEventListener('keydown', e => { if (e.key === 'Enter') e.target.blur(); });
  $('time').addEventListener('change', e => {
    const parts = e.target.value.trim().split(':').map(Number);
    if (parts.every(Number.isFinite)) {
      if (parts.length === 1) seek(parts[0] * 1000);
      else if (parts.length <= 4) {
        const [f = 0, sec = 0, min = 0, h = 0] = parts.reverse();
        seek((h * 3600 + min * 60 + sec + f / s.fps) * 1000);
      }
    }
    e.target.value = clock(s.head);
  });
  function nudge(code, large) {
    const box = selectionBox();
    if (!box || locked(current())) return;
    const axis = code === 'ArrowLeft' || code === 'ArrowRight' ? 0 : 1;
    const sign = code === 'ArrowLeft' || code === 'ArrowUp' ? -1 : 1;
    const [x, y] = editingMask() ? ['maskX', 'maskY'] : ['x', 'y'];
    const pixels = canvasSize()[axis ? 'height' : 'width'];
    const delta = sign * (large ? 10 : 1) * (axis ? stageH : stageW) / pixels;
    const [a, b, c, d] = M.inverse(box.parent);
    const dx = delta * (axis ? c : a), dy = delta * (axis ? d : b);
    pause(); mark('nudge');
    if (Math.abs(dx) > 1e-9) write(x, bounded(x, fieldValue(x) + 100 * dx / box.parentW));
    if (Math.abs(dy) > 1e-9) write(y, bounded(y, fieldValue(y) + 100 * dy / box.parentH));
    refresh();
  }
  window.addEventListener('keydown', e => {
    if (!s.clips.length || document.querySelector('dialog[open]') || s.busy) return;
    const cmd = e.metaKey || e.ctrlKey;
    const code = e.code;
    if (cmd && code === 'Enter') { e.preventDefault(); document.activeElement.blur(); apply(); return; }
    if (e.target.closest('input,textarea,select,[contenteditable]')) {
      if (code === 'Escape') { e.preventDefault(); e.target.blur(); }
      return;
    }
    if (code === 'Escape') {
      e.preventDefault();
      if (drag) drag.abort();
      else if (targeting) setTargeting(false);
      else if (menu.matches(':popover-open')) menu.hidePopover();
      else if (document.body.classList.contains('inspecting')) inspector(false);
      else if (s.maskEditing) { s.maskEditing = false; redraw(); }
      else cancel();
      return;
    }
    if (drag) return;
    const bindings = { KeyG: 'safe', KeyH: 'clean', KeyS: 'snap', Digit0: 'zoomFit', Comma: 'prev', Period: 'next' };
    if (cmd) {
      if (code === 'KeyZ') restore(!e.shiftKey);
      else if (code === 'KeyD') layerOp('duplicate');
      else if (code === 'BracketRight') layerOp('up');
      else if (code === 'BracketLeft') layerOp('down');
      else return;
    } else if (code === 'Space') {
      if (e.target.closest('button') && e.target.matches(':focus-visible')) return;
      if (!e.repeat) spaceDown = true;
    } else if (bindings[code]) action(bindings[code]);
    else if (code === 'Home' || code === 'End') seek(code === 'Home' ? 0 : last);
    else if (code === 'KeyK') toggleKey();
    else if (code === 'BracketLeft' || code === 'BracketRight') jumpKey(code === 'BracketLeft' ? -1 : 1);
    else if (code === 'Backspace' || code === 'Delete') layerOp('remove');
    else if (code.startsWith('Arrow')) nudge(code, e.shiftKey);
    else if (e.key === '?') action('help');
    else return;
    e.preventDefault();
  });
  window.addEventListener('keyup', e => {
    if (e.code === 'Space' && spaceDown) {
      if (spaceDown === true) play();
      spaceDown = false;
    }
    if (e.code.startsWith('Arrow')) s.history.merge = '';
  });
  window.addEventListener('blur', () => { spaceDown = false; pause(); });
  const resize = new ResizeObserver(() => {
    if (s.clips.length) { sizeStage(); renderTimeline(); }
  });
  resize.observe($('stage'));
  resize.observe($('scroller'));
  // Other keyboards have other names for the keys.
  if (!navigator.platform.startsWith('Mac')) {
    const named = t => t.replace('⇧⌘', 'Ctrl+Shift+').replace(/⌘/g, 'Ctrl+').replace(/⇧ ?/, 'Shift+').replace('Return', 'Enter');
    document.querySelectorAll('[title*="⌘"]').forEach(el => { el.title = named(el.title); });
    document.querySelectorAll('#shortcuts dd').forEach(el => { el.textContent = named(el.textContent); });
  }
  window.CrimsonMotion = { open, receive, cancel, changed: () => changes() !== s.initial };
  window.addEventListener('message', e => {
    if (e.source === window.parent && e.origin === location.origin && e.data) receive(e.data);
  });
  send({ type: 'ready' });
})(MotionModel, MotionImports);
