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
    video: 'M2 5h20v14H2zM10 9v6l5-3z', null: 'M3 7V3h4M17 3h4v4M21 17v4h-4M7 21H3v-4M12 8v8M8 12h8',
    watch: 'M20 13a8 8 0 1 1-16 0 8 8 0 0 1 16 0M12 9v4l2 2M9 2h6', graph: 'M3 3v18h18M6 17c7 0 5-11 14-11',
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
    // The other chosen layers, the chosen keys as "owner|property|time" and the
    // tracks in the graph as "owner|property". Plain lists, so undo brings them back.
    more: [], keys: [], tracks: [],
    open: new Map(), graph: false, speed: false, phase: 'in',
    webFocus: new Map(), layouts: [], zoom: 1, offsetX: 0, offsetY: 0, timeZoom: 1, every: false, collapsed: new Set(), sections: new Set(), busy: false,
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
  // From the front to the back, until a visit returns something.
  function visit(each, includeCollapsed = true) {
    function rows(stack, start, end, depth, disabled, parent) {
      for (let i = stack.length - 1; i >= 0; --i) {
        const item = stack[i];
        const at = start + (item.start_ms || 0);
        const until = item.duration_ms ? Math.min(end, at + item.duration_ms) : end;
        const entry = { item, stack, i, at, until, start, end, depth, disabled, parent };
        const found = each(entry) || (Array.isArray(item.layers) && depth < 12 && (includeCollapsed || !s.collapsed.has(item.id)) &&
          rows(item.layers, at, until, depth + 1, disabled || item.locked, entry));
        if (found) return found;
      }
    }
    return rows(s.layers, 0, s.duration, 0, false, null);
  }
  function allLayers(includeCollapsed = true) {
    const result = [];
    visit(entry => { result.push(entry); }, includeCollapsed);
    return result;
  }
  // The layers in the list: those of the clip at the playhead and the chosen ones, until somebody wants to see them all.
  const FEW = 8;
  let listClip = null;
  function listed() {
    const all = allLayers(false);
    if (s.every || all.length <= FEW) return all;
    if (!s.playing || !listClip) listClip = activeClip();
    const ids = new Set(chosenIds()), root = e => e.parent ? root(e.parent) : e;
    const chosen = new Set(all.filter(e => ids.has(e.item.id)).map(e => root(e).item.id));
    return all.filter(e => (e = root(e)) && (chosen.has(e.item.id) || (e.at < listClip.end_ms && e.until > listClip.start_ms)));
  }
  const byId = id => id ? visit(e => e.item.id === id && e) : null;
  const shotEntry = clip => ({ item: s.motions[clip.id], at: clip.start_ms, until: clip.end_ms, shot: clip });
  const current = () => byId(s.selected) || shotEntry(activeClip());
  const subject = () => current().item;
  const effective = () => M.resolve(subject(), s.aspect);
  const locked = e => e.disabled || e.item.locked;
  const elapsed = (e = current()) => (e.shot?.offset || 0) + M.clamp(s.head - e.at, 0, Math.max(0, e.until - e.at - 1));
  const snapshot = () => JSON.stringify({ motions: s.motions, layers: s.layers, selected: s.selected, head: s.head, aspect: s.aspect,
    more: s.more, keys: s.keys, tracks: s.tracks });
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
    Object.assign(s, { selected: null, more: [], keys: [], tracks: [] });
    s.open.clear();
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
      layers: M.previewStack(s.layers, s.aspect, s.head), width, height });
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
    more: [['group', 'New group', 'group'], ['null', 'Null to move other layers', 'null'], ['lottie', 'Import Lottie JSON…', 'import'],
      ['subtitles', 'Import SRT or VTT…', 'caption'], null, ['help', 'Keyboard shortcuts', 'help']],
  };
  function popup(items, place) {
    pause();
    menu.replaceChildren(...items);
    menu.style.left = menu.style.top = '0px';
    menu.showPopover();
    const [left, top] = place();
    menu.style.left = M.clamp(left, 8, Math.max(8, window.innerWidth - 213)) + 'px';
    menu.style.top = Math.max(8, Math.min(top, window.innerHeight - menu.offsetHeight - 8)) + 'px';
  }
  function showMenu(el) {
    const r = el.getBoundingClientRect(), topRail = window.innerWidth <= 525;
    popup(menus[el.dataset.menu].map(entry => {
      if (!entry) return h('hr');
      const [kind, name, glyph = kind] = entry;
      return button(name, () => { menu.hidePopover(); insert(kind); }, '', glyph, true);
    }), () => topRail ? [r.left, r.bottom + 4] : [r.right + 6, r.top]);
    el.classList.add('open');
  }
  menu.addEventListener('toggle', e => {
    if (e.newState === 'closed') menu.classList.remove('eases');
    if (e.newState === 'closed') document.querySelectorAll('#tools .open').forEach(el => el.classList.remove('open'));
  });
  function revealSelection() {
    for (let p = byId(s.selected)?.parent; p; p = p.parent) s.collapsed.delete(p.item.id);
  }
  const chosenIds = () => [s.selected, ...s.more].filter(Boolean);
  // The chosen layers from front to back, without those that move inside a chosen group.
  function picked() {
    const ids = new Set(chosenIds());
    const inside = e => e && (ids.has(e.item.id) || inside(e.parent));
    return ids.size ? allLayers().filter(e => ids.has(e.item.id) && !inside(e.parent) && !locked(e)) : [];
  }
  function choose(id, jump = true, how = '') {
    pause();
    s.history.merge = '';
    s.maskEditing = false;
    s.keys = []; s.tracks = [];
    const entry = byId(id), ids = chosenIds();
    if (entry && how && s.selected) {
      if (how === 'range') {
        const order = listed().map(e => e.item.id);
        const [a, b] = [order.indexOf(s.selected), order.indexOf(id)].sort((a, b) => a - b);
        s.more = order.slice(Math.max(0, a), b + 1).filter(other => other !== s.selected);
      } else if (ids.includes(id)) [s.selected = null, ...s.more] = ids.filter(other => other !== id);
      else s.more.push(id);
      redraw();
      return;
    }
    s.selected = entry ? id : null;
    s.more = [];
    if (entry && jump && (s.head < entry.at || s.head >= entry.until)) {
      s.head = M.clamp(entry.at, 0, last);
    }
    if (!activeField(s.property) || ['x', 'y'].includes(s.property)) {
      s.property = entry?.item.type === 'adjustment' ? 'contrast' : entry?.item.type === 'mask' ? 'maskWidth' : 'scale';
    }
    revealSelection();
    redraw();
  }
  function chooseAll(list) {
    choose(list[0]?.id, false);
    s.more = list.slice(1).map(l => l.id);
    redraw();
    scrollSelected();
  }
  function make(kind) {
    const duration = Math.min(3000, s.duration - s.head);
    return M.newLayer(kind, s.head, duration, s.brand, ratio());
  }
  function add(item) { insertLayers([item], true); }
  function insertLayers(items, nest) {
    if (!items.length) return;
    pause();
    mark();
    const selected = current();
    if (nest && selected.item.type === 'group' && !locked(selected) && selected.depth < 9 &&
        items.every(layer => layer.start_ms >= selected.at && layer.start_ms < selected.until)) {
      for (const layer of items) {
        layer.duration_ms = Math.min(layer.duration_ms, selected.until - layer.start_ms);
        layer.start_ms -= selected.at;
      }
      (selected.item.layers ??= []).push(...items);
    } else s.layers.push(...items);
    s.tab = 'edit';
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
        const groups = imports.captionGroups(items, file.name, s.duration);
        for (const group of groups) s.collapsed.add(group.id);
        // A selected group may be shorter than the imported subtitles.
        insertLayers(groups, false);
        toast('Imported ' + items.length + ' captions. ' + (groups.length > 1
          ? 'Expand any of the ' + groups.length + ' groups to edit cues.' : 'Expand the group to edit cues.'));
      }
    } catch (err) { toast(err.message, true); }
  });

  // The width of a layer's canvas for a height of one, in every layout.
  function shapes(e) {
    return Object.fromEntries(['', ...s.layouts].map(key => {
      let shape = key ? key.split(':').reduce((a, b) => +a / +b) : s.format.width / s.format.height;
      for (let parent = e.parent; parent; parent = parent.parent) {
        const obj = M.resolve(parent.item, key), time = Math.max(0, s.head - parent.at);
        shape *= M.value(obj, 'width', time) / Math.max(.01, M.value(obj, 'height', time));
      }
      return [key, shape];
    }));
  }
  // Some layers are about to leave their list. The others let go of them without a jump.
  function letGo(e, leaving) {
    const gone = new Set(leaving.map(l => l.id));
    for (const item of e.stack) {
      const stays = !gone.has(item.id);
      if (item.parent && gone.has(item.parent) === stays) M.relink(item, null, e.stack, s.head - e.start, shapes(e));
      if (item.matte && gone.has(item.matte.layer) === stays) delete item.matte;
    }
  }
  function layerOp(action, entry = current()) {
    const { item, stack } = entry;
    if (!stack || entry.disabled || (item.locked && !['lock', 'remove', 'duplicate'].includes(action))) return;
    const all = chosenIds().includes(item.id) && action !== 'ungroup' ? picked() : [];
    const together = all.some(e => e.item === item) || (all.length > 0 && action !== 'lock' && item.id === s.selected);
    const targets = together ? all : locked(entry) && action !== 'lock' ? [] : [entry];
    if (!targets.length) return;
    pause(); mark();
    s.maskEditing = false; s.keys = [];
    const stacks = new Map(), made = [];
    for (const e of targets) stacks.set(e.stack, [...(stacks.get(e.stack) || []), e]);
    switch (action) {
      case 'remove':
        for (const list of stacks.values()) {
          letGo(list[0], list.map(e => e.item));
          for (const e of list) e.stack.splice(e.stack.indexOf(e.item), 1);
        }
        s.selected = entry.parent?.item.id || null; s.more = [];
        break;
      case 'duplicate':
        for (const list of stacks.values()) {
          const copies = M.copyLayers(list.map(e => e.item));
          for (const [n, e] of list.entries()) {
            copies[n].name = M.layerName(e.item) + ' copy';
            e.stack.splice(e.stack.indexOf(e.item) + 1, 0, copies[n]);
          }
          made.push(...copies);
        }
        break;
      case 'up': case 'down': {
        const by = action === 'up' ? 1 : -1, moving = new Set(targets.map(e => e.item));
        for (const e of by > 0 ? targets : targets.reverse()) {
          const i = e.stack.indexOf(e.item), next = e.stack[i + by];
          if (next && !moving.has(next)) { e.stack[i + by] = e.item; e.stack[i] = next; }
        }
        break;
      }
      case 'lock': { const to = !item.locked; for (const e of targets) e.item.locked = to; break; }
      case 'visibility': { const to = !item.hidden; for (const e of targets) e.item.hidden = to; break; }
      case 'group': {
        const list = stacks.get(stack)?.map(e => e.item).reverse() || [];
        const below = stack[stack.indexOf(item) - 1];
        if (list.length < 2) {
          if (!below || below.locked) return;
          list.unshift(below);
        }
        const at = Math.min(...list.map(l => l.start_ms || 0));
        const end = Math.max(...list.map(l => l.duration_ms > 0 ? (l.start_ms || 0) + l.duration_ms : entry.end - entry.start));
        const group = M.newLayer('group', at, end - at);
        letGo(entry, list);
        stack.splice(stack.indexOf(list.at(-1)), 1, group);
        for (const l of list) {
          if (stack.includes(l)) stack.splice(stack.indexOf(l), 1);
          l.start_ms = (l.start_ms || 0) - at;
        }
        group.layers = list;
        made.push(group);
        break;
      }
      case 'ungroup': {
        const list = item.layers || [];
        letGo(entry, [item]);
        for (const child of list) {
          const t = child.start_ms || 0;
          if (item.duration_ms) child.duration_ms = Math.max(1, Math.min(item.duration_ms - t, child.duration_ms || Infinity));
          child.start_ms = (item.start_ms || 0) + t;
        }
        stack.splice(stack.indexOf(item), 1, ...list); s.selected = list.at(-1)?.id || null; s.more = [];
        break;
      }
      case 'split':
        for (const e of targets) if (e.at < s.head && s.head < e.until) {
          const rest = M.splitLayer(e.item, s.head - e.at, e.until - s.head);
          e.stack.splice(e.stack.indexOf(e.item) + 1, 0, rest);
          made.push(rest);
        }
        if (!made.length) toast('Move the playhead inside the layer to split it.');
        break;
    }
    if (made.length) return chooseAll(made);
    revealSelection();
    redraw();
    scrollSelected();
  }
  // Move the start or the end of the chosen layers to the playhead, or trim them there.
  function toHead(side, trim) {
    const list = picked(), after = M.frameMS(s.head + 1000 / s.fps, s.fps);
    if (!list.length) return;
    pause(); mark();
    for (const e of list) {
      const len = e.until - e.at, min = Math.min(frame, len);
      if (!trim) {
        const from = M.clamp(side === 'in' ? s.head : after - len, e.start, e.end - len);
        Object.assign(e.item, { start_ms: from - e.start, duration_ms: len });
      } else if (side === 'in' && s.head < e.until) {
        M.trimStart(e.item, M.clamp(s.head - e.at, room(e, 'left')[0], len - min));
      } else if (side === 'out' && s.head >= e.at) e.item.duration_ms = M.clamp(after, e.at + min, e.end) - e.at;
    }
    redraw();
  }
  // How far a layer, or one of its ends, can move to either side.
  function room(e, part) {
    const len = e.until - e.at, min = Math.min(frame, len);
    if (part === 'left') return [Math.max(e.start - e.at, e.item.type === 'video' ? -(e.item.trim_in_ms || 0) : -Infinity), len - min];
    return part === 'right' ? [min - len, e.end - e.until] : [e.start - e.at, e.end - e.until];
  }
  const common = rooms => [Math.max(...rooms.map(r => r[0])), Math.min(...rooms.map(r => r[1]))];
  function slide(by, repeat) {
    const list = picked();
    if (!list.length) return;
    // Step from the displayed frame, even when an imported cue starts between frames.
    // Apply one offset so the layers keep their spacing.
    const at = (list.find(e => e.item.id === s.selected) || list[0]).at;
    const from = M.frameMS(at, s.fps);
    const [lo, hi] = common(list.map(e => room(e)));
    by = M.clamp(M.frameMS(from + by, s.fps) - at, lo, hi);
    if (!by) return;
    // A new press starts a new undo step even if Command swallowed the last keyup.
    if (!repeat) s.history.merge = '';
    pause(); mark('slide');
    for (const e of list) Object.assign(e.item, { start_ms: e.at - e.start + by, duration_ms: e.until - e.at });
    redraw();
  }

  // Copies stay in this window. The keys or layers of the last copy, with
  // times from the first of them.
  let copied = null;
  function copy() {
    const groups = chosenKeys(), many = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');
    if (groups.length) {
      const list = groups.map(({ e, names }) => ({ id: owner(e), e,
        keys: (M.resolve(e.item, s.aspect).keyframes || []).filter(k => k && names.has(M.keyName(k))) }));
      const first = Math.min(...list.flatMap(g => g.keys.map(k => keyTime(g.e, k))));
      copied = { keys: list.map(({ id, e, keys }) => ({ id, keys: keys.map(k => ({ ...k, time: keyTime(e, k) - first })) })) };
      toast('Copied ' + many(s.keys.length, 'key') + '.');
    } else {
      const list = picked().reverse();
      if (!list.length) return false;
      copied = { layers: list.map(e => ({ ...M.clone(e.item), start_ms: e.at, duration_ms: e.until - e.at })) };
      toast('Copied ' + many(list.length, 'layer') + '.');
    }
    return true;
  }
  function paste(atHead = false) {
    if (!copied) return;
    pause();
    if (copied.layers) {
      const { stack = s.layers, i = stack.length - 1, start = 0, end = s.duration, disabled } = current();
      if (disabled) return;
      mark();
      const list = M.copyLayers(copied.layers), first = Math.min(...list.map(l => l.start_ms));
      for (const l of list) {
        if (atHead) l.start_ms += s.head - first;
        l.start_ms = M.clamp(l.start_ms - start, 0, Math.max(0, end - start - frame));
        l.duration_ms = Math.min(l.duration_ms, end - start - l.start_ms);
      }
      stack.splice(i + 1, 0, ...list);
      const here = M.siblings(stack);
      for (const l of list) {
        if (!here.has(l.parent)) delete l.parent;
        if (!here.has(l.matte?.layer)) delete l.matte;
      }
      return chooseAll(list);
    }
    // Keys of one layer go to every chosen layer, keys of several back to their own.
    const [one, several] = copied.keys, ids = chosenIds();
    const targets = several ? copied.keys.map(g => [ownedBy(g.id), g.keys]) :
      (ids.length ? ids.map(byId) : [current()]).map(e => [e, one.keys]);
    mark();
    s.keys = [];
    for (const [e, keys] of targets) {
      if (!e || locked(e)) continue;
      const can = animatable(M.resolve(e.item, s.aspect)), dest = M.destination(e.item, s.aspect, true);
      for (const k of keys) if (can.includes(k.property)) {
        const key = { ...k, time: M.frameMS(s.head + k.time, s.fps) - zero(e) };
        dest.keyframes = (dest.keyframes || []).filter(old => old && M.keyName(old) !== M.keyName(key)).concat(key);
        s.keys.push(owner(e) + '|' + M.keyName(key));
      }
      dest.keyframes?.sort((a, b) => a.time - b.time);
    }
    adopt();
    redraw();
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
    if (item.type === 'null') return transform;
    const list = flat(item) ? [] : [...transform];
    if (hasBox(item)) list.push('width', 'height');
    list.push('opacity');
    if (isWords(item)) list.push('fontSize', 'tracking', 'padding', 'radius', 'reveal', 'activeWord');
    if (item.type === 'cursor') list.push('pulse');
    if (item.type === 'shape') list.push('radius', 'strokeWidth', 'trim');
    if (!item.type || ['image', 'video', 'camera'].includes(item.type)) list.push(...crops);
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
  function bounded(prop, value, e = current()) {
    const [, min, max] = fields[prop];
    value = M.clamp(value, min, max);
    if (prop === 'activeWord') return Math.round(value);
    if (crops.includes(prop)) return Math.max(0, Math.min(value, 99 - fieldValue(crops[crops.indexOf(prop) ^ 1], M.resolve(e.item, s.aspect), elapsed(e))));
    return value;
  }
  const writeTo = (e, prop, val) => M.edit(e.item, s.aspect, prop, elapsed(e), val);
  function write(prop, val) {
    const item = subject();
    if (prop === 'mask' && !val) s.maskEditing = false;
    // Retiming, names and placement describe the edit, not a crop of the same edit.
    if (['speed', 'endSpeed', 'reverse', 'name', 'path', 'start_ms', 'duration_ms'].includes(prop)) item[prop] = val;
    else writeTo(current(), prop, val);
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
  function numericField(label, val, min, max, step, save) {
    const input = h('input', { type: 'number', 'aria-label': label, min, max, step, value: val });
    input.addEventListener('change', () => {
      if (!Number.isFinite(input.valueAsNumber)) { input.value = val; return; }
      save(M.clamp(input.valueAsNumber, min, max), input);
    });
    return field(label, input);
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
    updateRows();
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
    const list = movers(geometry());
    if (!list.length) return toast('Move the playhead inside this layer.');
    pause(); mark();
    const x = ['alignLeft', 'alignRight', 'alignX'].includes(direction);
    for (const { e, box } of list) {
      // Edges are those of the canvas, wherever a parent has moved the layer.
      const canvas = M.inverse(box.canvas || box.parent);
      const points = vertices({ ...box, matrix: M.compose(canvas, box.matrix) }).map(p => x ? p.x : p.y);
      const side = x ? box.parentW : box.parentH, min = Math.min(...points), max = Math.max(...points);
      const offset = ['alignLeft', 'alignTop'].includes(direction) ? -min :
        ['alignRight', 'alignBottom'].includes(direction) ? side - max : (side - min - max) / 2;
      const pivot = M.point(canvas, box.pivot.x, box.pivot.y);
      const to = M.point(box.canvas || box.parent, pivot.x + (x ? offset : 0), pivot.y + (x ? 0 : offset));
      moveTo(e, box, to);
    }
    redraw();
  }
  // Which layers move when the chosen ones do. Those that follow a chosen parent come along by themselves.
  function movers(boxes) {
    const ids = new Set(chosenIds());
    if (!ids.size) return locked(current()) ? [] : [{ e: current(), box: boxes.get(null) }];
    return picked().filter(e => boxes.has(e.item.id) && !flat(e.item) &&
      !M.lineage(e.item, M.siblings(e.stack)).some(p => ids.has(p.id))).map(e => ({ e, box: boxes.get(e.item.id) }));
  }
  function moveTo(e, box, at, [xProp, yProp] = ['x', 'y']) {
    const p = localPoint(at, box.parent), was = localPoint(box.pivot, box.parent);
    // A parent that is turned mixes both axes. Otherwise the still one keeps its number.
    if (Math.abs(p.x - was.x) > 1e-9) writeTo(e, xProp, bounded(xProp, p.x * 100 / box.parentW, e));
    if (Math.abs(p.y - was.y) > 1e-9) writeTo(e, yProp, bounded(yProp, p.y * 100 / box.parentH, e));
  }
  function links(e, obj) {
    const { item, stack } = e, here = M.siblings(stack);
    const named = list => [['', 'None'], ...list.reverse().map(l => [l.id, M.layerName(M.resolve(l, s.aspect)).slice(0, 60)])];
    const parents = !flat(obj) && stack.filter(l => l !== item && !flat(l) && l.type !== 'camera' && !M.lineage(l, here).includes(item));
    const mattes = !['null', 'camera'].includes(obj.type) && stack.filter(l => l !== item && M.draws(l) && l.matte?.layer !== item.id);
    const matte = M.matteOf(item, here);
    return section(toolRow('Follow and cut out'), pair(
      parents && field('Parent', select('Parent', named(parents), M.lineage(item, here)[0]?.id || '', id => {
        pause(); mark(); M.relink(item, id || null, stack, s.head - e.start, shapes(e)); redraw();
      })),
      mattes && field('Matte', select('Matte', named(mattes), matte?.id || '', id => {
        pause(); mark();
        if (id) item.matte = { layer: id, mode: item.matte?.mode || 'alpha' }; else delete item.matte;
        redraw();
      }))),
    matte && field('Matte uses', select('Matte uses', M.matteModes, item.matte.mode || 'alpha', mode => {
      pause(); mark(); item.matte = { ...item.matte, mode }; redraw();
    })),
    matte && note('Shows only where “' + M.layerName(matte).slice(0, 40) + '” is. That layer is no longer drawn itself.'));
  }
  function motionBlur(obj) {
    if (obj.type === 'null') return false;
    const on = Boolean(obj.motionBlur);
    return div('pair', check('Motion blur', on, v => modify('motionBlur', v)),
      on && numericField('Shutter (°)', obj.shutter ?? 180, 0, 720, 1, v => modify('shutter', v)));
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
    if (obj.type === 'null') return section(note('A null is never drawn. Make it the parent of other layers to move, turn and scale them together.'));
    if (['image', 'video'].includes(obj.type)) {
      return section(toolRow(M.labelFor[obj.type], obj.type === 'image' && button('Replace…', () => pickImage(true), 'small')),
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
    return fold('Words and box',
      rows(['padding', 'radius', 'reveal', 'activeWord']),
      check('Box fits the words', obj.hug, v => modify('hug', v)),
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
        rows(['x', 'y', ...(hasBox(obj) && obj.type !== 'null' ? ['width', 'height'] : []), 'scale', 'rotation']),
        div('alignment', ...alignment.map(([name, icon]) => button(name, () => align(icon), '', icon))),
        obj.type !== 'null' && pair(numeric('opacity'), hasBox(obj) && field('Blend', select('Blend',
          [['normal', 'Normal'], ['multiply', 'Multiply'], ['screen', 'Screen'], ['overlay', 'Overlay'], ['add', 'Add'], ['difference', 'Difference']],
          obj.blend || 'normal', val => modify('blend', val)))), obj.type && flat(obj) ? false : motionBlur(obj)));
      blocks.push(fold('Anchor', rows(['anchorX', 'anchorY']), note('The anchor is the point that stays in place when you scale or rotate.')));
    } else blocks.push(section(numeric('opacity')));
    if (!obj.type) blocks.push(speedControls(obj));
    if (obj.type) blocks.push(links(e, obj), timing(e));
    if (isWords(obj)) blocks.push(wordTiming(obj, e.until - e.at));
    if (!obj.type || ['camera', 'image', 'video'].includes(obj.type)) blocks.push(fold('Crop', rows(crops), note('Crop percentages are measured before fitting.')));
    const masking = [
      choice('mask', [['', 'None'], ['rect', 'Rectangle'], ['ellipse', 'Ellipse']], ''),
      obj.mask && !flat(obj) && check('Edit mask on canvas', s.maskEditing, enabled => {
        s.maskEditing = enabled; paintStage();
      }),
      obj.mask && rows(maskProps), obj.mask && check('Invert mask', obj.maskInvert, v => modify('maskInvert', v)),
    ];
    if (flat(obj)) blocks.push(section(toolRow('Mask'), ...masking));
    else if (obj.type !== 'null') blocks.push(fold('Mask', ...masking));
    if (!['mask', 'null'].includes(obj.type)) {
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
    if (s.more.length) $('item').append(note((s.more.length + 1) + ' layers chosen. The fields change this one.'));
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
  const zero = e => e.at - (e.shot?.offset || 0);  // when the clock of its keys starts
  const keyTime = (e, k) => zero(e) + k.time;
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
    const keys = M.keys(effective(), s.property), prefix = owner(current()) + '|' + s.property + '|';
    let index = keys.findIndex(k => s.keys.includes(prefix + k.time));
    if (index < 0) index = keys.findLastIndex(k => k.time <= elapsed());
    index = M.clamp(index, 0, Math.max(0, keys.length - 2));
    return [keys[index], keys[index + 1]];
  }
  function alterCurve(easing, curve) {
    const [key] = segment();
    if (!key) return;
    const target = M.destination(subject(), s.aspect, true);
    M.setEase(target.keyframes.find(k => k && M.keyName(k) === M.keyName(key)), easing, curve);
  }

  // Keys are chosen across layers. A clip's layer name is "#" and its id.
  const owner = e => e.shot ? '#' + e.shot.id : e.item.id;
  function ownedBy(name) {
    const clip = name[0] === '#' && s.clips.find(c => '#' + c.id === name);
    return clip ? shotEntry(clip) : byId(name);
  }
  const trackOf = name => name.slice(0, name.lastIndexOf('|'));
  function chosenKeys() {
    const map = new Map();
    for (const name of s.keys) {
      const track = trackOf(name), id = trackOf(track);
      if (!map.has(id)) map.set(id, new Set());
      map.get(id).add(name.slice(id.length + 1));
    }
    return [...map].map(([id, names]) => ({ e: ownedBy(id), names })).filter(g => g.e && !locked(g.e));
  }
  // Undo and edits can take away what was chosen.
  function prune() {
    s.more = [...new Set(s.more)].filter(id => id !== s.selected && byId(id));
    if (!byId(s.selected)) s.selected = s.more.shift() || null;
    if (!s.keys.length && !s.tracks.length) return;
    const there = new Set();
    for (const id of new Set([...s.keys.map(trackOf), ...s.tracks].map(trackOf))) {
      const e = ownedBy(id);
      if (!e || locked(e)) continue;
      for (const prop of animatable(M.resolve(e.item, s.aspect))) there.add(id + '|' + prop);
      for (const k of M.resolve(e.item, s.aspect).keyframes || []) if (k) there.add(id + '|' + M.keyName(k));
    }
    s.keys = s.keys.filter(name => there.has(name));
    s.tracks = s.tracks.filter(name => there.has(name));
  }
  // The layers of the chosen keys become the chosen layers.
  function adopt() {
    if (!s.keys.length) return;
    const ids = [...new Set(s.keys.map(name => trackOf(trackOf(name))))].filter(id => byId(id));
    if (!ids.includes(s.selected)) s.selected = ids[0] || null;
    s.more = ids.filter(id => id !== s.selected);
    const own = owner(current()) + '|', mine = s.keys.map(trackOf).filter(track => trackOf(track) + '|' === own);
    if (mine.length && !mine.includes(own + s.property)) s.property = mine[0].slice(own.length);
    s.tracks = [...new Set(s.keys.map(trackOf))];
  }
  // Every change starts from where the keys were, so a long drag does not add up errors.
  const grabKeys = () => chosenKeys().map(({ e, names }) => {
    const target = M.destination(e.item, s.aspect, true);
    target.keyframes = (target.keyframes || []).filter(Boolean);
    return { e, names, target, list: M.clone(target.keyframes) };
  });
  function placeKeys(grabbed, change) {
    s.keys = [];
    for (const { e, names, target, list } of grabbed) {
      const out = M.changeKeys(list, names, k => change(k, e));
      target.keyframes = out.keyframes;
      for (const name of out.names) s.keys.push(owner(e) + '|' + name);
    }
    s.tracks = [...new Set(s.keys.map(trackOf))];
  }
  // Keys on a frame land on a frame. Those between frames keep their distance.
  const landed = (k, e, at) => Math.round(M.frameMS(keyTime(e, k), s.fps) === keyTime(e, k) ? M.frameMS(at, s.fps) : at) - zero(e);
  const chosenTimes = grabbed => grabbed.flatMap(({ e, names, list }) => list.filter(k => names.has(M.keyName(k))).map(k => ({ e, at: keyTime(e, k) })));
  // A key inside its layer stays inside. One that is outside already may come in.
  const keyRoom = times => common(times.map(({ e, at }) => [Math.min(0, e.at - at), Math.max(0, Math.min(last, e.until - frame) - at)]));
  function shiftKeys(by) {
    const grabbed = grabKeys();
    if (!grabbed.length) return;
    pause(); mark('shift');
    by = M.clamp(by, ...keyRoom(chosenTimes(grabbed)));
    placeKeys(grabbed, (k, e) => ({ time: landed(k, e, keyTime(e, k) + by) }));
    redraw();
  }
  function removeKeys() {
    pause(); mark();
    for (const { e, names, target, list } of grabKeys()) {
      const before = M.resolve(e.item, s.aspect), still = {};
      for (const name of names) { const prop = trackOf(name); still[prop] ??= M.value(before, prop, elapsed(e)); }
      target.keyframes = list.filter(k => !names.has(M.keyName(k)));
      // A property without keys stays as it looks now.
      for (const [prop, val] of Object.entries(still)) if (!M.keys(target, prop).length) target[prop] = M.measurement(prop, val);
    }
    s.keys = [];
    redraw();
  }
  // Calls change(track, i, only) for each chosen key.
  function eachKey(change) {
    if (!s.keys.length) return;
    pause(); mark();
    for (const { names, target } of grabKeys()) {
      for (const prop of new Set([...names].map(trackOf))) {
        const track = M.keys(target, prop), list = track.flatMap((k, i) => names.has(M.keyName(k)) ? [i] : []);
        for (const i of list) change(track, i, list);
      }
    }
    redraw();
  }
  const easyEase = side => eachKey((track, i) => M.easyEase(track, i, side));
  // A curve belongs to the way from one key to the next: between the chosen
  // ones, or after a single one. The last key of a track takes the way to it.
  const setEases = (easing, curve) => eachKey((track, i, list) => {
    if (list.length > 1 && i === list.at(-1)) return;
    const key = track[i + 1] ? track[i] : track[i - 1];
    if (key) M.setEase(key, easing, curve);
  });
  function easeIcon(easing, curve) {
    const points = Array.from({ length: 25 }, (_, i) => (3 + 18 * i / 24).toFixed(1) + ',' + (18 - 12 * M.ease(i / 24, { easing, curve })).toFixed(1));
    const el = svg('svg', { class: 'icon ease', viewBox: '0 0 24 24', 'aria-hidden': 'true', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.6 });
    el.append(svg('polyline', { points: points.join(' ') }));
    return el;
  }
  function keyMenu(x, y) {
    const item = (label, run, glyph) => {
      const el = button(label, () => { menu.hidePopover(); run(); }, '', '', true);
      if (glyph) el.prepend(glyph);
      return el;
    };
    popup([...M.eases.map(ease => ease ? item(ease[0], () => ease[0] === 'Easy ease' ? easyEase() : setEases(ease[1], ease[2]), easeIcon(ease[1], ease[2])) : h('hr')),
      h('hr'), item('Copy keys', copy, icon('duplicate')), item('Delete keys', removeKeys, icon('remove'))], () => [x, y]);
    menu.classList.add('eases');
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
      const c = M.curveOf(k);
      for (const i of [0, 1]) {
        const x = X(c[i * 2]), y = M.clamp(Y(c[i * 2 + 1]), 7, 131);  // the graph shows the rest
        out.append(line(X(i), Y(i), x, y, '#969398'),
          svg('circle', { cx: x, cy: y, r: 5, fill: '#ff2e4c', stroke: '#ffffff', 'data-knot': i }));
      }
    }
    const pos = M.clamp((elapsed() - k.time) / (next.time - k.time || 1), 0, 1);
    out.append(svg('circle', { cx: X(pos), cy: Y(M.ease(pos, k)), r: 3, fill: '#ff2e4c', 'pointer-events': 'none' }));
    graph.replaceChildren(out);
  }
  // The names play their own animation while the pointer or the focus is on them.
  function moveTile(name, chosen) {
    const [, by, , clip] = M.textMoves.find(m => m[0] === name) || [];
    const el = button(name, () => setMove(name === 'None' ? '' : name), 'move');
    pressed(el, chosen);
    if (!by) return el;
    const { phase } = M.textMove(name, 'in'), parts = (by === 'character' ? [...name] : name.split(' ')).map(text => span(text === ' ' ? '\u00a0' : text));
    const words = by !== 'character' && parts.length > 1 ? parts.flatMap((p, i) => i ? ['\u00a0', p] : [p]) : parts;
    el.replaceChildren(...words.map(p => clip && p.nodeType ? h('span', { className: 'clip' }, p) : p));
    const pose = time => parts.forEach((p, i) => {
      const a = M.animated({ in: phase }, i, parts.length, time, 0);
      p.style.cssText = time == null ? '' : 'transform:translate(' + a.x / 100 + 'em,' + a.y / 100 + 'em) rotate(' + a.rotation + 'deg) scale(' + a.scale / 100 +
        ');opacity:' + a.opacity / 100 + (a.blur ? ';filter:blur(' + a.blur / 100 + 'em)' : '');
    });
    let playing = 0;
    const run = () => {
      if (playing || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
      const start = performance.now(), span = M.animatorSpan(phase, parts.length);
      const step = now => {
        const time = now - start;
        playing = el.isConnected && time < span ? requestAnimationFrame(step) : 0;
        pose(playing ? Math.max(0, time) : null);
      };
      playing = requestAnimationFrame(step);
    };
    el.addEventListener('pointerenter', run); el.addEventListener('focus', run);
    return el;
  }
  function setMove(name) {
    const e = current(), obj = effective(), side = s.phase, next = { ...obj.animator };
    pause(); mark();
    delete next[side];
    if (name) {
      const { by, clip, phase } = M.textMove(name, side);
      Object.assign(next, { by, clip, [side]: phase });
      if (side === 'out' && !(e.item.duration_ms > 0)) e.item.duration_ms = e.until - e.at;
    }
    write('animator', next.in || next.out ? next : null);
    if (!name || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return redraw();
    // Show it once, then stop.
    const span = M.animatorSpan(next[side], M.textParts(obj.text || '', next.by)) + 250;
    s.head = side === 'in' ? snapFrame(e.at) : snapFrame(Math.max(e.at, e.until - span));
    redraw();
    play(side === 'in' ? Math.min(e.until - frame, e.at + span) : e.until - frame);
  }
  function textAnimation(obj) {
    const side = s.phase, animator = obj.animator || {}, phase = animator[side];
    const same = name => {
      if (!phase) return false;
      const move = M.textMove(name, side);
      return animator.by === move.by && Boolean(animator.clip) === move.clip && Object.keys(move.phase).every(k => JSON.stringify(move.phase[k]) === JSON.stringify(phase[k]));
    };
    const change = patch => modify('animator', { ...animator, ...patch });
    const set = patch => change({ [side]: { ...phase, ...patch } });
    const sides = div('choice', ...[['in', 'In'], ['out', 'Out']].map(([key, label]) => {
      const el = button(label + (animator[key] ? ' •' : ''), () => { s.phase = key; renderInspector(); });
      pressed(el, side === key);
      return el;
    }));
    const amount = (label, key, min, max, fallback, step = 1) => numericField(label, phase[key] ?? fallback, min, max, step, v => set({ [key]: v }));
    return section(toolRow('Text animation'), sides,
      div('moves', ...M.textMoves.map(([name]) => moveTile(name, same(name))), moveTile('None', !phase)),
      phase && pair(field('Animate by', select('Animate by', [['character', 'Letter'], ['word', 'Word'], ['line', 'Line']], animator.by || 'character', by => change({ by }))),
        field('Order', select('Order', [['forward', 'First to last'], ['backward', 'Last to first'], ['center', 'From the middle'], ['random', 'Random']], phase.order || 'forward', order => set({ order })))),
      phase && pair(numericField('Each one takes (s)', (phase.duration ?? 500) / 1000, 0, 60, .05, v => set({ duration: Math.round(v * 1000) })),
        numericField('Next one after (s)', (phase.stagger ?? 40) / 1000, 0, 60, .01, v => set({ stagger: Math.round(v * 1000) }))),
      phase && field('Easing', easePicker('Text easing', { easing: side === 'in' ? 'easeOut' : 'easeIn', ...phase }, (easing, curve) => set({ easing, curve }))),
      phase && fold(side === 'in' ? 'Comes from' : 'Goes to',
        pair(amount('Right (% of type)', 'x', -5000, 5000, 0), amount('Down (% of type)', 'y', -5000, 5000, 0)),
        pair(amount('Scale (%)', 'scale', 0, 1000, 100), amount('Rotation (°)', 'rotation', -3600, 3600, 0)),
        pair(amount('Blur (% of type)', 'blur', 0, 500, 0), amount('Opacity (%)', 'opacity', 0, 100, 100)),
        check('Another direction for each', phase.scatter, scatter => set({ scatter })),
        check('Cut off at the line', animator.clip, clip => change({ clip })),
        (phase.scatter || phase.order === 'random') && button('Shuffle', () => set({ seed: (phase.seed || 0) + 1 }), 'plain')));
  }
  function easePicker(label, key, pick, custom = false) {
    const known = M.eases.findIndex(e => e && e[1] === (key.easing || 'linear') && (!e[2] || JSON.stringify(e[2]) === JSON.stringify(key.curve)));
    const list = M.eases.flatMap((e, i) => e ? [[i, e[0]]] : []);
    if (known < 0 || custom) list.push([-1, 'Custom curve']);
    return select(label, list, known, n => +n < 0 ? pick('bezier', M.curveOf(key) || curveDefault) : pick(M.eases[n][1], M.eases[n][2]));
  }
  function loopControls(prop, obj) {
    const mode = typeof obj.loop === 'string' ? obj.loop : obj.loop?.[prop];
    return field('After the last key', select('After the last key', [['', 'Stay'], ['cycle', 'Start again'], ['pingpong', 'Back and forth']], mode || '', next => {
      const all = typeof obj.loop === 'string' ? Object.fromEntries((obj.keyframes || []).filter(Boolean).map(k => [k.property, obj.loop])) : { ...obj.loop };
      if (next) all[prop] = next; else delete all[prop];
      modify('loop', Object.keys(all).length ? all : null);
    }));
  }
  function wiggleControls(prop, obj) {
    const list = [obj.wiggle].flat().filter(Boolean), mine = list.find(w => w.property === prop);
    const save = patch => {
      const rest = list.filter(w => w !== mine);
      if (patch) rest.push({ property: prop, amount: prop === 'rotation' ? 6 : 3, perSecond: 2, seed: 1, ...mine, ...patch });
      modify('wiggle', rest.length ? rest : null);
    };
    return section(check('Wiggle · ' + fields[prop][0], mine, on => save(on ? {} : null)),
      mine && pair(numericField('Amount', mine.amount ?? 0, 0, 5000, .5, amount => save({ amount })),
        numericField('Times a second', mine.perSecond ?? 0, .05, 60, .1, perSecond => save({ perSecond }))),
      mine && button('Another pattern', () => save({ seed: (mine.seed || 0) + 1 }), 'plain'));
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
    const result = [isWords(obj) && textAnimation(obj), section(obj.type !== 'null' && field(isWords(obj) ? 'Whole layer' : 'Preset', select('Animation preset', presetChoices, '', preset)),
      div('inline', picker, pixelProps.includes(prop) && units()), numeric(prop, false), div('key-nav', prevKey, keyButton, nextKey),
      (!key || !next) && note('Add a key, move the playhead, then change the value to set the next one.'))];
    if (key && next) {
      const easing = easePicker('Easing', key, (type, curve) => {
        if (chosenKeys().some(g => g.names.has(M.keyName(key)))) return setEases(type, curve);
        mark(); alterCurve(type, curve); redraw();
      }, true);
      const graph = h('div', { id: 'curve', title: 'Choose Custom curve to drag the handles.' });
      const controls = [];
      if (key.easing === 'bezier') {
        const c = M.curveOf(key);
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
        easing, graph, controls.length > 0 && div('inline', ...controls), loopControls(prop, obj)));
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
    result.push(wiggleControls(prop, obj));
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
    return result.filter(Boolean);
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
      const c = M.curveOf(segment()[0]);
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
    if (!['x', 'y'].includes(s.property) || editingMask()) return;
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
    const boxes = geometry(), outline = box => vertices(box).map(p => p.x + ',' + p.y).join(' ');
    for (const id of s.more) if (boxes.has(id)) {
      out.append(svg('polygon', { points: outline(boxes.get(id)), fill: 'none', stroke: '#0008', 'stroke-width': 2.5 }),
        svg('polygon', { points: outline(boxes.get(id)), fill: 'none', stroke: '#ffffff8c' }));
    }
    // A null is not in the picture, so it needs a mark of its own.
    visit(({ item }) => {
      const box = item.type === 'null' && item.id !== s.selected && boxes.get(item.id);
      if (box) out.append(svg('polygon', { points: outline(box), fill: 'none', stroke: '#ffffff66', 'stroke-dasharray': '3 3' }));
    });
    const box = selectionBox(boxes);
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
  function moveBox(box, origin, pointer, ev, moving) {
    let dx = pointer.x - origin.x, dy = pointer.y - origin.y;
    const horizontal = Math.abs(dx) >= Math.abs(dy);
    if (ev.shiftKey) { if (horizontal) dy = 0; else dx = 0; }
    const snap = s.snap && !ev.altKey;
    const corners = vertices(box);
    const center = middle(corners[0], corners[2]);
    const xs = snapAxis([center.x, ...corners.map(p => p.x)], dx, stageW, snap && (!ev.shiftKey || horizontal));
    const ys = snapAxis([center.y, ...corners.map(p => p.y)], dy, stageH, snap && (!ev.shiftKey || !horizontal));
    const [xProp, yProp] = editingMask() ? ['maskX', 'maskY'] : ['x', 'y'];
    for (const m of moving) {
      const p = localPoint({ x: m.box.pivot.x + xs.delta, y: m.box.pivot.y + ys.delta }, m.box.parent);
      writeTo(m.e, xProp, bounded(xProp, p.x * 100 / m.box.parentW, m.e));
      writeTo(m.e, yProp, bounded(yProp, p.y * 100 / m.box.parentH, m.e));
    }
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
    if (!handle && (e.shiftKey || !((s.selected || editingMask()) && box && !locked(current()) && M.contains(box, origin.x, origin.y)))) {
      const layer = allLayers(false).find(entry => {
        const bounds = boxes.get(entry.item.id);
        return bounds && !locked(entry) && !flat(entry.item) && entry.item.type !== 'camera' &&
          (entry.item.type !== 'group' || s.collapsed.has(entry.item.id)) &&
          M.contains(bounds, origin.x, origin.y);
      });
      const id = layer?.item.id || null;
      if (e.shiftKey) { if (id && !chosenIds().includes(id)) return choose(id, false, 'toggle'); }
      else if (id ? !chosenIds().includes(id) : s.selected) choose(id, false);
      box = selectionBox(boxes);
    }
    if (!box || locked(current())) return;
    const initial = { rotation: fieldValue('rotation'), scale: fieldValue('scale') };
    const moving = editingMask() || !s.selected ? [{ e: current(), box }] : movers(boxes);
    beginDrag(e, ev => {
      const p = coord(ev);
      const guides = handle ? dragHandle(handle, box, origin, initial, p, ev) : moveBox(box, origin, p, ev, moving);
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
    s.tab = 'edit';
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
    const row = shownRows.find(r => r.kind === 'layer' ? r.entries[0].item.id === s.selected : r.kind === 'shots' && !s.selected);
    if (!row) return;
    const scroll = $('scroller'), view = scroll.clientHeight - 28;
    if (row.top < scroll.scrollTop) scroll.scrollTop = row.top;
    else if (row.top + row.height > scroll.scrollTop + view) scroll.scrollTop = row.top + row.height - view;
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
    const line = $('graph').querySelector('.head');
    if (line) line.setAttribute('transform', 'translate(' + (at - scroll.scrollLeft - labelW) + ')');
  }
  // What the lanes show right now, in milliseconds, with some room to both sides.
  function visibleTime(room = 80) {
    const scroll = $('scroller'), width = scroll.clientWidth || 1e6;
    return [scroll.scrollLeft - room, scroll.scrollLeft + width - labelW + room].map(x => x / laneW * s.duration);
  }
  const graphButton = button('Graph editor (⇧F3)', () => action('graph'), '', 'graph');
  const marks = div('ticks');
  const everyButton = h('button', { type: 'button', className: 'every' });
  everyButton.addEventListener('click', () => { s.every = !s.every; renderTimeline(); scrollSelected(); });
  $('ruler').append(div('groupbar', h('strong', {}, 'Layers'), everyButton, div('flex'), graphButton,
    button('Add a layer', () => showMenu(document.querySelector('[data-menu=text]')), '', 'plus')), marks);
  function ticks() {
    const list = [];
    const min = s.duration / laneW * 72;
    const period = [1, 2, 5, 10, 15, 30].map(n => n * 1000 / s.fps)
      .concat([1000, 2000, 5000, 10000, 15000, 30000, 60000, 120000, 300000, 600000, 1800000, 3600000])
      .sort((a, b) => a - b).find(t => t >= min) || min;
    const step = Math.max(period / 5, 1000 / s.fps);
    const [from, to] = visibleTime();
    for (let n = Math.max(0, Math.floor(from / period)); n * period < Math.min(to, s.duration); n++) {
      const start = n * period;
      const label = period < 1000 ? clock(start).slice(3) :
        clock(start).slice(s.duration < 3600000 ? 3 : 0, -3);
      for (let i = 0; i * step < period - .0001; i++) {
        const t = start + i * step;
        const x = timeX(t);
        if (x > labelW + laneW - (i ? 0 : 42)) break;
        const tick = div(i ? 'tick' : 'tick major', !i && span(label));
        tick.style.left = x + 'px'; list.push(tick);
      }
    }
    marks.replaceChildren(...list);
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
    // An open layer has its keys in the rows below.
    if (!s.open.has(rowOf(entry))) {
      const [from, to] = visibleTime(), times = new Map();
      for (const k of M.resolve(item, s.aspect).keyframes || []) {
        if (!k || !fields[k.property]) continue;
        const t = keyTime(entry, k);
        if (t < Math.max(at, from) || t >= until || t > to) continue;
        if (!times.has(t)) times.set(t, []);
        times.get(t).push(k);
      }
      for (const [t, list] of times) el.append(keyMark(entry, list, (100 * (t - at) / Math.max(1, until - at)) + '%'));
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
  // One mark for the keys a layer has at one time. Its shape tells how it eases:
  // a diamond goes straight, a waisted one eases, a square holds.
  function keyMark(entry, list, left, easing = list[0].easing || 'linear') {
    const t = keyTime(entry, list[0]), id = owner(entry);
    const names = list.map(k => id + '|' + M.keyName(k));
    const el = h('span', { className: 'key' + (easing === 'hold' ? ' hold' : easing === 'linear' ? '' : ' eased') +
      (names.some(name => chosenNames.has(name)) ? ' chosen' : ''), 'data-at': t, 'data-owner': id, 'data-keys': list.map(M.keyName).join(' '),
      title: list.map(k => fields[k.property][0]).join(', ') + ' · ' + clock(t) });
    el.style.left = left;
    return el;
  }

  // ---- Rows. Only those in view exist in the page, so a thousand captions scroll as well as ten.
  const rowHeight = { layer: 30, prop: 24, shots: 36 };
  let shownRows = [], chosenNames = new Set();
  const rowOf = e => e.shot ? '#' : e.item.id;
  function shownProps(how, entries) {
    if (!how) return [];
    const items = entries.map(e => M.resolve(e.item, s.aspect));
    const can = [...new Set(items.flatMap(animatable))];
    const keyed = new Set(items.flatMap(item => (item.keyframes || []).map(k => k?.property)));
    if (Array.isArray(how)) return can.filter(prop => how.includes(prop));
    // A layer without animation opens with what you would animate first.
    const basics = how === 'open' && !can.some(prop => keyed.has(prop)) && ['x', 'y', 'scale', 'rotation', 'opacity'];
    return can.filter(prop => basics ? basics.includes(prop) : keyed.has(prop));
  }
  function timelineRows() {
    const rows = [];
    let top = 0;
    const push = row => {
      row.top = top; row.height = rowHeight[row.kind];
      top += row.height; rows.push(row);
    };
    const open = (id, entries, depth) => {
      for (const prop of shownProps(s.open.get(id), entries)) push({ kind: 'prop', prop, id, entries, depth });
    };
    for (const e of listed()) {
      push({ kind: 'layer', entries: [e], depth: e.depth });
      open(e.item.id, [e], e.depth);
    }
    const clips = s.clips.map(shotEntry);
    push({ kind: 'shots', entries: clips, depth: 0 });
    open('#', clips, 0);
    rows.total = top;
    return rows;
  }
  function twirl(id, group, name) {
    const open = s.open.has(id) || (group && !s.collapsed.has(id));
    const el = button((open ? 'Close ' : 'Open ') + name, () => {
      if (open) { s.open.delete(id); if (group) s.collapsed.add(id); }
      else { s.open.set(id, group ? 'keys' : 'open'); if (group) s.collapsed.delete(id); }
      renderTimeline();
    }, 'toggle', open ? 'down' : 'right');
    el.setAttribute('aria-expanded', String(open));
    return el;
  }
  // Clicks in the names choose like in the lanes: Shift up to here, Command one more.
  const mac = navigator.platform.startsWith('Mac');
  const addToSelection = ev => ev.shiftKey || ev.metaKey || (!mac && ev.ctrlKey);
  const how = ev => ev.shiftKey ? 'range' : addToSelection(ev) ? 'toggle' : '';
  function layerRow(e, ids) {
    const { item } = e, on = ids.has(item.id), title = M.layerName(item);
    const label = button(title, ev => { choose(item.id, false, how(ev)); scrollSelected(); }, 'name', item.type);
    label.append(span(title, 'truncate'));
    const hide = button(item.hidden ? 'Show layer' : 'Hide layer', () => layerOp('visibility', e), '', item.hidden ? 'eyeOff' : 'eye');
    const lock = button(item.locked ? 'Unlock layer' : 'Lock layer', () => layerOp('lock', e), '', item.locked ? 'lock' : 'unlock');
    hide.disabled = locked(e); lock.disabled = e.disabled;
    return [on, item.hidden, div('groupbar' + (on ? ' active' : ''), twirl(item.id, item.type === 'group', title), label, hide, lock),
      e.at < e.until && clipBar(e, on)];
  }
  function propRow({ prop, entries }) {
    const e = entries.length > 1 || entries[0].shot ? shotEntry(activeClip()) : entries[0];
    const obj = M.resolve(e.item, s.aspect), time = elapsed(e), keys = M.keys(obj, prop), track = owner(e) + '|' + prop;
    const label = fields[prop][0], off = locked(e);
    const edit = change => { pause(); mark(); change(); redraw(); };
    const watch = button((keys.length ? 'Stop animating ' : 'Animate ') + label.toLowerCase(), () => {
      if (keys.length && s.keys.length) s.keys = [];
      edit(() => keys.length ? M.clearKeys(e.item, s.aspect, prop, elapsed(e)) : M.toggleKey(e.item, s.aspect, prop, elapsed(e)));
    }, 'watch' + (keys.length ? ' animated' : ''), 'watch');
    const on = keys.some(k => k.time === time);
    const diamond = button((on ? 'Remove' : 'Add') + ' ' + label.toLowerCase() + ' key here', () => edit(() => M.toggleKey(e.item, s.aspect, prop, elapsed(e))),
      'diamond' + (keys.length ? ' animated' : ''), 'key');
    pressed(diamond, on);
    const name = button(label, ev => {
      const add = how(ev) && s.tracks.length;
      if (!chosenIds().includes(e.item.id) && !e.shot) { choose(e.item.id, false, add ? 'toggle' : ''); }
      else if (e.shot && s.selected) choose(null, false);
      s.keys = add ? s.keys : [];
      s.tracks = !add ? [track] : s.tracks.includes(track) ? s.tracks.filter(t => t !== track) : [...s.tracks, track];
      if (owner(current()) === owner(e)) s.property = prop;
      redraw();
    }, 'name');
    name.replaceChildren(span(label, 'truncate'));
    const input = h('input', { type: 'number', step: 'any', value: shown(prop, fieldValue(prop, obj, time), e), 'aria-label': label + ' of ' + (e.shot?.name || M.layerName(e.item)),
      title: 'Drag or type' });
    const set = val => writeTo(e, prop, bounded(prop, val, e));
    input.addEventListener('change', () => {
      if (input.isConnected && Number.isFinite(input.valueAsNumber)) edit(() => set(input.valueAsNumber / unitScale(prop, e)));
    });
    input.addEventListener('keydown', ev => {
      if (ev.key === 'Escape') input.value = shown(prop, fieldValue(prop, M.resolve(e.item, s.aspect), elapsed(e)), e);
      if (ev.key === 'Enter') input.blur();
    });
    input.addEventListener('pointerdown', ev => {
      if (ev.button || document.activeElement === input) return;
      const from = fieldValue(prop, M.resolve(e.item, s.aspect), elapsed(e));
      const step = s.pixels && pixelProps.includes(prop) ? 1 / unitScale(prop, e) : prop === 'exposure' ? .02 : .25;
      beginDrag(ev, (move, dx) => { set(from + dx * step * (move.shiftKey ? .1 : move.altKey ? 5 : 1)); refresh(); }, changed => {
        if (changed) return redraw();
        input.focus(); input.select();
      });
    });
    watch.disabled = diamond.disabled = input.disabled = off;
    const [from, to] = visibleTime(), marks = [];
    for (const each of entries) {
      const track = M.keys(each === e ? obj : M.resolve(each.item, s.aspect), prop);
      const extent = div('extent'); positionBar(extent, each.at, each.until);
      marks.push(extent);
      if (track.length > 1) {
        const path = div('path'); positionBar(path, keyTime(each, track[0]), keyTime(each, track.at(-1)));
        marks.push(path);
      }
      for (const [i, k] of track.entries()) {
        const t = keyTime(each, k), easing = (track[i + 1] ? k : track[i - 1] || k).easing;
        if (t >= from && t <= to && (!each.shot || (t >= each.at && t < each.until))) marks.push(keyMark(each, [k], 100 * t / s.duration + '%', easing));
      }
    }
    return [s.tracks.includes(track) || (!s.tracks.length && owner(current()) === owner(e) && s.property === prop), false,
      div('groupbar', watch, name, input, diamond), ...marks];
  }
  function renderRows() {
    const scroll = $('scroller'), focus = $('rows').contains(document.activeElement) && document.activeElement;
    const place = focus && [focus.closest('.track').dataset.row, [...focus.closest('.groupbar').children].indexOf(focus), focus.value];
    shownRows = timelineRows();
    chosenNames = new Set(s.keys);
    $('rows').style.height = shownRows.total + 'px';
    const from = scroll.scrollTop - 90, to = scroll.scrollTop + (scroll.clientHeight || 600) + 60, ids = new Set(chosenIds());
    const list = [];
    for (const row of shownRows) {
      if (row.top + row.height < from || row.top > to) continue;
      const clip = activeClip();
      const [on, dim, heading, ...lane] = row.kind === 'layer' ? layerRow(row.entries[0], ids) : row.kind === 'prop' ? propRow(row) :
        [!s.selected, false, div('groupbar' + (s.selected ? '' : ' active'), twirl('#', false, 'the clip'), button('Clip', () => choose(null), 'name', 'shot', true)),
          ...row.entries.map(e => clipBar(e, !s.selected && e.shot === clip))];
      heading.style.paddingLeft = 6 + Math.min(4, row.depth) * 9 + (row.kind === 'prop' ? 16 : 0) + 'px';
      const el = div('track ' + row.kind + (on ? ' active' : '') + (dim ? ' dim' : ''), heading, div('lane', ...lane));
      el.dataset.row = row.kind === 'prop' ? row.id + '|' + row.prop : rowOf(row.entries[0]);
      Object.assign(el.style, { top: row.top + 'px', height: row.height + 'px' });
      list.push(el);
    }
    $('rows').replaceChildren(...list);
    if (place) {
      const el = list.find(el => el.dataset.row === place[0])?.querySelector('.groupbar').children[place[1]];
      if (el) { el.focus({ preventScroll: true }); if (place[2]) el.value = place[2]; }
    }
  }
  function renderTimeline() {
    const scroll = $('scroller');
    labelW = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--labels')) || 170;
    laneW = Math.max(100, scroll.clientWidth - labelW - 16) * s.timeZoom;
    $('tracks').style.width = Math.ceil(labelW + laneW + 16) + 'px';
    const count = allLayers(false).length;
    everyButton.hidden = count <= FEW;
    everyButton.textContent = 'All ' + count;
    everyButton.title = s.every ? 'Show only the layers of this clip' : 'Show the layers of every clip';
    pressed(everyButton, s.every);
    ticks();
    renderRows();
    paintGraph();
    op('timeIn').disabled = s.timeZoom >= 64;
    op('timeOut').disabled = s.timeZoom <= 1;
    showHead();
  }
  // The values and diamonds of open rows follow the playhead.
  function updateRows() {
    for (const el of $('rows').querySelectorAll('.track.prop')) {
      const row = shownRows.find(r => r.kind === 'prop' && r.id + '|' + r.prop === el.dataset.row);
      if (!row) continue;
      const e = row.entries[0].shot ? shotEntry(activeClip()) : row.entries[0], obj = M.resolve(e.item, s.aspect), time = elapsed(e);
      const input = el.querySelector('input'), diamond = el.querySelector('.diamond');
      if (input !== document.activeElement) input.value = shown(row.prop, fieldValue(row.prop, obj, time), e);
      pressed(diamond, M.keys(obj, row.prop).some(k => k.time === time));
    }
  }
  // Show some properties of the chosen layers, or close them again.
  function reveal(props, add) {
    const list = chosenIds().length ? chosenIds().map(byId).filter(Boolean) : [shotEntry(activeClip())];
    const same = list.every(e => String(s.open.get(rowOf(e))) === String(props));
    for (const e of list) {
      const id = rowOf(e), now = shownProps(s.open.get(id), [e]);
      if (add && now.length) s.open.set(id, now.includes(props[0]) ? now.filter(p => !props.includes(p)) : [...now, ...props]);
      else if (same) s.open.delete(id);
      else s.open.set(id, props);
    }
    if (Array.isArray(props) && activeField(props[0])) s.property = props[0];
    redraw();
    scrollSelected();
  }
  // The next moment with a key, in the rows that are open or in all of them.
  function jumpAny(direction, pick) {
    const list = chosenIds().length ? chosenIds().map(byId).filter(Boolean) : s.clips.map(shotEntry), found = [];
    for (const e of list) {
      const props = shownProps(s.open.get(rowOf(e)) || 'keys', [e]);
      for (const k of M.resolve(e.item, s.aspect).keyframes || []) {
        const t = k && keyTime(e, k);
        if (k && props.includes(k.property) && t >= e.at && t < e.until && (t - s.head) * direction > 0) found.push([t, owner(e) + '|' + M.keyName(k)]);
      }
    }
    if (!found.length) return;
    const to = found.reduce((best, [t]) => Math.abs(t - s.head) < Math.abs(best - s.head) ? t : best, found[0][0]);
    if (pick) { s.keys = found.filter(([t]) => t === to).map(([, name]) => name); adopt(); }
    seek(to, true);
    if (pick) redraw();
  }
  function timeZoom(factor) {
    const scroll = $('scroller');
    const x = timeX(s.head) - scroll.scrollLeft;
    s.timeZoom = factor ? M.clamp(s.timeZoom * factor, 1, 64) : 1;
    renderTimeline();
    scroll.scrollLeft = timeX(s.head) - x;
    showHead(true);
  }
  function snapTime(ms, skip, enabled, fixedHead = s.head, extra = []) {
    if (s.snap && enabled) {
      const threshold = Math.min(140, 7 * s.duration / laneW);
      const stops = [0, s.duration, ...s.clips.map(c => c.start_ms), ...extra];
      // Marker drags scrub as they move. Snapping to the moving playhead would
      // swallow slow drags, so snap to its position when the drag began.
      if (skip) stops.push(fixedHead);
      visit(e => { if (!skip?.has(e.item)) stops.push(e.at, e.until); });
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
      const absolute = snapTime(initial + dx / laneW * s.duration, new Set([entry.item]), !ev.altKey, initial);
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
  function startKeyDrag(event, marker, add) {
    const id = marker.dataset.owner, names = marker.dataset.keys.split(' ').map(name => id + '|' + name);
    const had = names.every(name => s.keys.includes(name)), several = s.keys.length > names.length;
    if (locked(ownedBy(id))) return;
    if (add) s.keys = had ? s.keys.filter(name => !names.includes(name)) : [...new Set([...s.keys, ...names])];
    else if (!had) s.keys = names;
    if (!s.keys.length) { s.tracks = []; return redraw(); }
    adopt();
    s.tab = 'animate';
    const from = +marker.dataset.at, fixed = s.head;
    const others = [...document.querySelectorAll('.key:not(.chosen)')].map(el => +el.dataset.at);
    redraw();
    if (add && had) return;
    let grabbed, times, end;
    const stretch = event.altKey;
    beginDrag(event, (ev, dx) => {
      if (!grabbed) {
        grabbed = grabKeys(); times = chosenTimes(grabbed);
        const all = times.map(k => k.at), first = Math.min(...all), final = Math.max(...all);
        // Option on the first or last key: the other end stays, all between spread out.
        if (stretch && first < final && (from === first || from === final)) end = from === first ? final : first;
      }
      const items = new Set(grabbed.map(g => g.e.item));
      const to = snapTime(from + dx / laneW * s.duration, items, end != null || !ev.altKey, fixed, others);
      if (end != null) {
        const by = Math.max((to - end) / (from - end), Math.min(1, tightest(grabbed)));
        placeKeys(grabbed, (k, e) => ({ time: landed(k, e, M.clamp(end + (keyTime(e, k) - end) * by, 0, last)) }));
      } else {
        const by = M.clamp(to - from, ...keyRoom(times));
        placeKeys(grabbed, (k, e) => ({ time: landed(k, e, keyTime(e, k) + by) }));
      }
      renderRows(); showHead(); paintStage(); requestPreview();
      $('readout').textContent = clock(M.clamp(to, 0, last)) + (s.keys.length > 1 ? '  ·  ' + s.keys.length + ' keys' : '');
      hide('readout', false);
    }, changed => {
      if (!changed && !add && several) { s.keys = names; adopt(); }
      redraw();
    });
  }
  // The closest two keys of a track may come is one frame.
  function tightest(grabbed) {
    let gap = Infinity;
    for (const { names, list } of grabbed) for (const prop of new Set([...names].map(trackOf))) {
      const times = list.filter(k => k.property === prop && names.has(M.keyName(k))).map(k => k.time).sort((a, b) => a - b);
      for (let i = 1; i < times.length; i++) gap = Math.min(gap, times[i] - times[i - 1]);
    }
    return 1000 / s.fps / gap;
  }
  // Drag over an empty place. Keys come first, else the layers whose bars it meets.
  function marquee(event, add) {
    const box = div('marquee'), at = ev => {
      const rect = $('tracks').getBoundingClientRect();
      return { x: ev.clientX - rect.left, y: ev.clientY - rect.top - 28 };
    };
    const start = at(event), before = { keys: add ? s.keys : [], ids: add ? chosenIds() : [] };
    beginDrag(event, ev => {
      const now = at(ev), [x1, x2] = [start.x, now.x].sort((a, b) => a - b), [y1, y2] = [start.y, now.y].sort((a, b) => a - b);
      Object.assign(box.style, { left: x1 + 'px', top: y1 + 28 + 'px', width: x2 - x1 + 'px', height: y2 - y1 + 'px' });
      $('tracks').append(box);
      const keys = new Set(before.keys), ids = new Set(before.ids);
      for (const row of shownRows) {
        if (row.top > y2 || row.top + row.height < y1) continue;
        for (const e of row.entries) {
          if (locked(e)) continue;
          if (row.kind === 'layer' && timeX(e.at) < x2 && timeX(e.until) > x1) ids.add(e.item.id);
          if (row.kind !== 'prop') continue;
          for (const k of M.keys(M.resolve(e.item, s.aspect), row.prop)) {
            const x = timeX(keyTime(e, k));
            if (x >= x1 - 4 && x <= x2 + 4) keys.add(owner(e) + '|' + M.keyName(k));
          }
        }
      }
      s.keys = [...keys];
      if (keys.size) adopt();
      else [s.selected = null, ...s.more] = ids;
      renderRows();
    }, changed => {
      box.remove();
      if (!changed && !add) {
        const row = shownRows.find(r => r.top <= start.y && start.y < r.top + r.height);
        if (row?.kind !== 'prop') return choose(null);
        s.keys = [];
      }
      redraw();
    }, false);
  }
  $('tracks').addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || (mac && ev.ctrlKey) || ev.target.closest('.groupbar')) return;
    const el = ev.target.closest('.bar-clip'), marker = ev.target.closest('.key'), add = addToSelection(ev);
    pause();
    const scrubbing = e => seek(Math.min(last, snapTime(fromClient(e.clientX), null, !e.altKey)), true, true);
    if (ev.target.closest('#ruler')) {
      scrubbing(ev);
      return beginDrag(ev, scrubbing, () => redraw(), false);
    }
    if (marker) return startKeyDrag(ev, marker, add);
    if (!el) return marquee(ev, add);
    s.maskEditing = false;
    if (el.dataset.shot) {
      const clip = s.clips.find(c => c.id === el.dataset.shot), stop = ev.target.closest('.web-stop');
      Object.assign(s, { selected: null, more: [], keys: [], tracks: [] });
      s.head = M.clamp(snapFrame(fromClient(ev.clientX)), clip.start_ms, Math.max(clip.start_ms, clip.end_ms - frame));
      if (stop) { s.tab = 'edit'; return startStopDrag(ev, stop); }
      redraw();
      return beginDrag(ev, scrubbing, () => redraw(), false);
    }
    const id = el.dataset.layer, had = chosenIds().includes(id);
    if (add) return choose(id, false, how(ev));
    if (!had) choose(id, false);
    else if (s.keys.length) { s.keys = []; s.tracks = []; redraw(); }
    const list = picked(), e = list.find(e => e.item.id === id) || list[0];
    if (!e || locked(byId(id))) return;
    const part = ev.target.classList.contains('left') ? 'left' : ev.target.classList.contains('right') ? 'right' : '';
    const limits = common(list.map(e => room(e, part))), items = new Set(list.map(e => e.item));
    let done = 0;
    beginDrag(ev, (event, dx) => {
      const delta = dx / laneW * s.duration;
      const by = t => snapTime(t + delta, items, !event.altKey) - t;
      let move = by(part === 'right' ? e.until : e.at);
      if (!part && Math.abs(by(e.until) - delta) < Math.abs(move - delta)) move = by(e.until);
      move = M.clamp(move, ...limits);
      for (const { item, at, until, start } of list) {
        // The picture stays where it is in time when only the start moves.
        if (part === 'left') M.trimStart(item, move - done);
        else if (part) item.duration_ms = until + move - at;
        else Object.assign(item, { start_ms: at - start + move, duration_ms: until - at });
      }
      done = move;
      renderRows(); showHead(); paintStage(); requestPreview();
      $('readout').textContent = clock(e.at + (part === 'right' ? 0 : move)) + ' – ' + clock(e.until + (part === 'left' ? 0 : move));
      hide('readout', false);
    }, changed => {
      if (!changed && had && s.more.length) return choose(id, false);
      redraw();
    });
  });
  $('tracks').addEventListener('dblclick', ev => {
    const key = document.elementFromPoint(ev.clientX, ev.clientY)?.closest('.key');
    if (key) seek(+key.dataset.at, true);
  });
  $('timeline').addEventListener('contextmenu', ev => {
    const key = ev.target.closest('[data-keys]');
    if (!key && !(s.keys.length && ev.target.closest('.lane,#graph'))) return;
    ev.preventDefault();
    if (key) {
      const names = key.dataset.keys.split(' ').map(name => key.dataset.owner + '|' + name);
      if (locked(ownedBy(key.dataset.owner))) return;
      if (!names.every(name => s.keys.includes(name))) { s.keys = names; adopt(); redraw(); }
    }
    keyMenu(ev.clientX, ev.clientY);
  });

  // ---- Graph. The same keys as values over time, drawn over the lanes.
  const tints = ['#dccb9a', '#93b8d0', '#afc596', '#d3a3b4', '#b2a8d6', '#96c7bb'];
  let graph = null, span0 = null;
  function graphTracks() {
    const tracks = names => names.map(name => {
      const e = ownedBy(trackOf(name)), prop = name.slice(trackOf(name).length + 1), obj = e && M.resolve(e.item, s.aspect);
      return { name, e, prop, obj, keys: e ? M.keys(obj, prop) : [] };
    }).filter(t => t.keys.length);
    const chosen = tracks([...new Set([...s.tracks, ...s.keys.map(trackOf)])]);
    if (chosen.length) return chosen;
    const own = owner(current()) + '|', all = tracks(animatable(effective()).map(prop => own + prop));
    return all.some(t => t.prop === s.property) ? all.filter(t => t.prop === s.property) : all;
  }
  function paintGraph() {
    const box = $('graph');
    pressed(graphButton, s.graph);
    box.hidden = !s.graph;
    graph = null;
    if (!s.graph) return;
    const scroll = $('scroller');
    Object.assign(box.style, { left: labelW + 'px', right: scroll.offsetWidth - scroll.clientWidth + 'px', bottom: scroll.offsetHeight - scroll.clientHeight + 'px' });
    const w = box.clientWidth, tall = box.clientHeight, tracks = graphTracks();
    const X = t => timeX(t) - labelW - scroll.scrollLeft, T = x => (x + scroll.scrollLeft) / laneW * s.duration;
    const out = svg('svg', { width: w, height: tall, 'aria-hidden': 'true' });
    $('graph-body').replaceChildren(out);
    for (const el of document.querySelectorAll('[data-op=value],[data-op=speed]')) pressed(el, (el.dataset.op === 'speed') === s.speed);
    $('graph-note').textContent = tracks.length ? '' : 'Add keys to a property to see its curve.';
    if (!tracks.length || !w) return;
    const [from, to] = [0, w].map(T);
    let lo = Infinity, hi = -Infinity;
    for (const t of tracks) {
      const at = time => M.value(t.obj, t.prop, time - zero(t.e), t.keys);
      const speed = time => Math.abs(at(time + 1) - at(time)) * 1000;
      const a = Math.max(from, t.e.at), b = Math.min(to, t.e.until), times = [];
      for (let x = X(a); x < X(b); x += 3) times.push(T(x));
      for (const k of t.keys) { const time = keyTime(t.e, k); if (time >= a && time <= b) times.push(time - 1.01, time - .001, time, time + .001); }
      times.sort((a, b) => a - b);
      t.points = times.filter(time => time >= a).map(time => [time, s.speed ? speed(time) : at(time)]);
      // The scale covers the whole curve, not just the part in view, so it holds still while you scroll.
      for (const [i, k] of t.keys.entries()) {
        const next = t.keys[i + 1], steps = next ? 16 : 1;
        for (let n = 0; n < steps; n++) {
          const time = keyTime(t.e, k) + (next ? (next.time - k.time) * n / steps : 0), v = s.speed ? speed(time) : at(time);
          lo = Math.min(lo, v); hi = Math.max(hi, v);
        }
      }
    }
    if (s.speed) lo = 0;
    if (hi - lo < 1e-6) { lo -= 1; hi += 1; }
    [lo, hi] = span0 || [lo, hi];
    const pad = Math.min(26, tall / 6), Y = v => tall - pad - (v - lo) / (hi - lo) * (tall - 2 * pad), V = y => lo + (tall - pad - y) / (tall - 2 * pad) * (hi - lo);
    graph = { X, T, Y, V, tracks, scale: [lo, hi] };
    const rough = (hi - lo) / Math.max(2, tall / 46), power = 10 ** Math.floor(Math.log10(rough));
    const step = [1, 2, 5, 10].map(n => n * power).find(n => n >= rough);
    for (let v = Math.ceil(V(tall) / step) * step; Y(v) > 0; v += step) {
      const label = svg('text', { x: 6, y: Y(v) - 4 });
      label.textContent = M.round(v) + (s.speed ? '/s' : '');
      out.append(svg('line', { x1: 0, x2: w, y1: Y(v), y2: Y(v), class: 'grid' }), label);
    }
    for (const [n, t] of tracks.entries()) {
      const points = t.points.map(([time, v]) => X(time).toFixed(1) + ',' + Y(v).toFixed(1)).join(' '), tint = tints[n % tints.length];
      out.append(svg('polyline', { points, class: 'curve', stroke: tint }), svg('polyline', { points, class: 'reach', 'data-track': t.name }));
      if (tracks.length > 1 || t.e !== current()) $('graph-note').append(h('span', { style: 'color:' + tint }, fields[t.prop][0]));
    }
    if (!s.speed) for (const t of tracks) for (const [i, k] of t.keys.entries()) {
      const name = trackOf(t.name) + '|' + M.keyName(k), chosen = s.keys.includes(name), x = X(keyTime(t.e, k)), y = Y(k.value);
      if (x < -200 || x > w + 200) continue;
      if (chosen && !locked(t.e)) for (const side of ['in', 'out']) {
        const a = t.keys[side === 'in' ? i - 1 : i], b = t.keys[side === 'in' ? i : i + 1], c = a && b && M.curveOf(a);
        if (!c) continue;
        const n = side === 'in' ? 2 : 0;
        const hx = X(keyTime(t.e, a) + c[n] * (b.time - a.time)), hy = Y(a.value + c[n + 1] * (b.value - a.value));
        out.append(svg('line', { x1: x, y1: y, x2: hx, y2: hy, class: 'arm' }), svg('circle', { cx: hx, cy: hy, r: 4, class: 'knob', 'data-handle': side, 'data-name': name }));
      }
      out.append(svg('rect', { x: x - 4, y: y - 4, width: 8, height: 8, class: 'point' + (chosen ? ' chosen' : ''),
        'data-owner': trackOf(t.name), 'data-keys': M.keyName(k), 'data-at': keyTime(t.e, k) }));
    }
    out.append(svg('line', { x1: 0, x2: 0, y1: 0, y2: tall, class: 'head', transform: 'translate(' + X(s.head) + ')' }));
  }
  function pullHandle(event, name, side) {
    const e = ownedBy(trackOf(trackOf(name))), prop = trackOf(name).slice(owner(e).length + 1), time = +name.slice(trackOf(name).length + 1);
    const rect = $('graph').getBoundingClientRect();
    let from;
    beginDrag(event, ev => {
      const target = M.destination(e.item, s.aspect, true);
      from ??= M.clone(target.keyframes);
      target.keyframes = M.clone(from);
      const track = M.keys(target, prop), i = track.findIndex(k => k.time === time);
      const val = ev.shiftKey ? track[i].value : graph.V(ev.clientY - rect.top);
      M.bend(track, i, side, graph.T(ev.clientX - rect.left) - zero(e), val, ev.altKey);
      paintGraph(); updateFields(); paintStage(); requestPreview();
    }, () => { span0 = null; redraw(); });
    span0 = graph.scale;
  }
  function dragPoints(event, el) {
    const name = el.dataset.owner + '|' + el.dataset.keys, add = addToSelection(event), had = s.keys.includes(name), several = s.keys.length > 1;
    if (locked(ownedBy(el.dataset.owner))) return;
    if (add) s.keys = had ? s.keys.filter(k => k !== name) : [...s.keys, name];
    else if (!had) s.keys = [name];
    const tracks = graph.tracks.map(t => t.name);
    adopt();
    s.tracks = tracks; s.tab = 'animate';
    redraw();
    if (add && had) return;
    const from = +el.dataset.at, fixed = s.head, scale = graph.scale, perPixel = graph.V(0) - graph.V(1);
    let grabbed, times;
    beginDrag(event, (ev, dx, dy) => {
      if (!grabbed) { grabbed = grabKeys(); times = chosenTimes(grabbed); span0 = scale; }
      const flatten = ev.shiftKey && Math.abs(dx) >= Math.abs(dy), upright = ev.shiftKey && !flatten;
      const to = upright ? from : snapTime(from + dx / laneW * s.duration, new Set(grabbed.map(g => g.e.item)), !ev.altKey, fixed);
      const by = M.clamp(to - from, ...keyRoom(times)), up = flatten ? 0 : -dy * perPixel;
      placeKeys(grabbed, (k, e) => ({ time: landed(k, e, keyTime(e, k) + by), value: M.measurement(k.property, bounded(k.property, k.value + up, e)) }));
      s.tracks = tracks;
      renderRows(); paintGraph(); showHead(); updateFields(); paintStage(); requestPreview();
      const [{ e }] = grabbed, key = (M.resolve(e.item, s.aspect).keyframes || []).find(k => owner(e) + '|' + M.keyName(k) === s.keys[0]);
      if (key) $('readout').textContent = clock(from + by) + '  ·  ' + fields[key.property][0] + ' ' + shown(key.property, key.value, e, keyTime(e, key));
      hide('readout', !key);
    }, changed => {
      span0 = null;
      if (!changed && !add && several) { s.keys = [name]; adopt(); s.tracks = tracks; }
      redraw();
    });
  }
  $('graph').addEventListener('pointerdown', ev => {
    if (ev.button !== 0 || (mac && ev.ctrlKey) || !graph || ev.target.closest('button')) return;
    pause();
    const { handle, name, keys, track } = ev.target.dataset;
    if (handle) return pullHandle(ev, name, handle);
    if (keys) return dragPoints(ev, ev.target);
    if (track) { s.tracks = [track]; s.keys = []; if (owner(current()) === trackOf(track)) s.property = track.slice(trackOf(track).length + 1); return redraw(); }
    if (s.speed) return;
    const rect = $('graph').getBoundingClientRect(), box = div('marquee'), add = addToSelection(ev), before = add ? s.keys : [];
    const { tracks, X, Y } = graph, names = tracks.map(t => t.name);
    beginDrag(ev, (move, dx, dy) => {
      const [x1, x2] = [ev.clientX - rect.left, move.clientX - rect.left].sort((a, b) => a - b), [y1, y2] = [ev.clientY - rect.top, move.clientY - rect.top].sort((a, b) => a - b);
      s.keys = [...new Set([...before, ...tracks.flatMap(t => t.keys.filter(k => {
        const x = X(keyTime(t.e, k)), y = Y(k.value);
        return x >= x1 && x <= x2 && y >= y1 && y <= y2;
      }).map(k => trackOf(t.name) + '|' + M.keyName(k)))])];
      s.tracks = names;
      paintGraph();
      Object.assign(box.style, { left: x1 + 'px', top: y1 + 'px', width: x2 - x1 + 'px', height: y2 - y1 + 'px' });
      $('graph').append(box);
    }, () => {
      box.remove();
      if (!s.keys.length || !add) s.tracks = names;
      if (s.keys.length === before.length && !add) s.keys = [];
      redraw();
    }, false);
  });
  $('graph').addEventListener('wheel', ev => {
    ev.preventDefault();
    $('scroller').scrollLeft += ev.deltaX; $('scroller').scrollTop += ev.deltaY;
  }, { passive: false });
  $('scroller').addEventListener('scroll', () => {
    if (!s.clips.length) return;
    ticks(); renderRows(); paintGraph(); showHead();
  });
  function setHeight(h) {
    document.documentElement.style.setProperty('--timeline', M.clamp(h, 105, Math.max(120, window.innerHeight * .68)) + 'px');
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
    prune();
    if (resize) sizeStage();
    renderInspector();
    renderTimeline();
    showHead(true);
    paintStage();
    requestPreview();
  }
  function refresh() {
    const e = current();
    if (!e.shot) $('item').querySelector('h2').textContent = M.layerName(effective());
    renderRows(); paintGraph(); showHead(); updateFields(); paintStage(); requestPreview();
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
  function play(until = 0) {
    if (s.playing) { pause(); return; }
    if (s.head >= last) seek(0, true);
    const start = performance.now() - s.head;
    s.playing = true; op('play').replaceChildren(icon('pause')); op('play').title = 'Pause (Space)';
    op('play').setAttribute('aria-label', 'Pause');
    const tick = now => {
      if (!s.playing) return;
      let t = now - start;
      if (until && t >= until) { seek(until); return; }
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
      case 'graph': s.graph = !s.graph; if (s.graph && $('timeline').offsetHeight < 250) setHeight(300); renderTimeline(); break;
      case 'value': case 'speed': s.speed = name === 'speed'; paintGraph(); break;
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
    const pixels = canvasSize()[axis ? 'height' : 'width'];
    const delta = sign * (large ? 10 : 1) * (axis ? stageH : stageW) / pixels;
    const mask = editingMask(), moving = mask || !s.selected ? [{ e: current(), box }] : movers(geometry());
    pause(); mark('nudge');
    for (const m of moving) {
      moveTo(m.e, m.box, { x: m.box.pivot.x + (axis ? 0 : delta), y: m.box.pivot.y + (axis ? delta : 0) }, mask ? ['maskX', 'maskY'] : undefined);
    }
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
      else if (s.keys.length) { s.keys = []; s.tracks = []; redraw(); }
      else cancel();
      return;
    }
    if (drag) return;
    const bindings = { KeyG: 'safe', KeyH: 'clean', KeyN: 'snap', Digit0: 'zoomFit', Comma: 'prev', Period: 'next', Equal: 'timeIn', Minus: 'timeOut' };
    const show = { KeyP: ['x', 'y'], KeyS: ['scale'], KeyR: ['rotation'], KeyT: ['opacity'], KeyA: ['anchorX', 'anchorY'], KeyU: 'keys' };
    const { shiftKey: shift, altKey: alt } = e, open = code === 'BracketLeft', close = code === 'BracketRight', frames = (shift ? 10 : 1) * 1000 / s.fps;
    if (code === 'F9') easyEase(!shift ? 'both' : cmd ? 'out' : 'in');
    else if (code === 'F3' && shift) action('graph');
    else if (cmd) {
      if (code === 'KeyZ') restore(!shift);
      else if (code === 'KeyD') layerOp(shift ? 'split' : 'duplicate');
      else if (close) layerOp('up');
      else if (open) layerOp('down');
      else if (code === 'KeyG' && !shift) layerOp('group');
      else if (code === 'KeyC') copy();
      else if (code === 'KeyX') cutOut();
      else if (code === 'KeyV') paste(alt);
      else if (code === 'KeyA') selectAll(shift);
      else if (!alt && s.selected && (code === 'ArrowLeft' || code === 'ArrowRight')) slide(code === 'ArrowLeft' ? -frames : frames, e.repeat);
      else if (code === 'ArrowUp' || code === 'ArrowDown') {
        const list = listed(), i = list.findIndex(l => l.item.id === s.selected);
        choose(list[M.clamp(i < 0 ? 0 : i + (code === 'ArrowUp' ? -1 : 1), 0, list.length - 1)]?.item.id, false);
        scrollSelected();
      } else return;
    } else if (code === 'Space') {
      if (e.target.closest('button') && e.target.matches(':focus-visible')) return;
      if (!e.repeat) spaceDown = true;
    } else if (bindings[code]) action(bindings[code]);
    else if (code === 'Home' || code === 'End') seek(code === 'Home' ? 0 : last);
    else if (show[code] && alt && shift) { for (const prop of [show[code]].flat()) if (activeField(prop)) toggleKey(prop); }
    else if (show[code]) reveal(show[code], shift && code !== 'KeyU');
    else if (code === 'KeyJ' || code === 'KeyK') jumpAny(code === 'KeyJ' ? -1 : 1, shift);
    else if (open || close) toHead(open ? 'in' : 'out', alt);
    else if ((code === 'KeyI' || code === 'KeyO') && s.selected) seek(code === 'KeyI' ? current().at : current().until - frame);
    else if (code === 'PageUp' || code === 'PageDown') {
      if (alt) slide(code === 'PageUp' ? -frames : frames, e.repeat);
      else seek(s.head + (code === 'PageUp' ? -frames : frames));
    }
    else if (code === 'Backspace' || code === 'Delete') s.keys.length ? removeKeys() : layerOp('remove');
    else if (alt && (code === 'ArrowLeft' || code === 'ArrowRight')) shiftKeys(code === 'ArrowLeft' ? -frames : frames);
    else if (code.startsWith('Arrow')) nudge(code, shift);
    else if (e.key === '?') action('help');
    else return;
    e.preventDefault();
  });
  function cutOut() {
    if (copy()) s.keys.length ? removeKeys() : layerOp('remove');
  }
  function selectAll(none) {
    if (none) return choose(null);
    const own = s.tracks.map(ownTrack => [ownTrack, ownedBy(trackOf(ownTrack))]).filter(([, e]) => e);
    if (s.keys.length && own.length) {
      s.keys = own.flatMap(([name, e]) => M.keys(M.resolve(e.item, s.aspect), name.slice(trackOf(name).length + 1)).map(k => trackOf(name) + '|' + M.keyName(k)));
      redraw();
    } else chooseAll(listed().filter(e => !locked(e)).map(e => e.item));
  }
  // The Mac panel turns ⌘C, ⌘X, ⌘V and ⌘A into commands before the page sees the keys.
  const free = e => s.clips.length && !s.busy && !document.querySelector('dialog[open]') && !e.target.closest?.('input,textarea,select');
  for (const [type, run] of [['copy', copy], ['cut', cutOut], ['paste', () => paste()]]) {
    document.addEventListener(type, e => {
      if (!free(e)) return;
      // Without any text of its own, a cancelled copy would empty the clipboard.
      if (type !== 'paste') { if (!s.selected && !s.keys.length) return; run(); e.clipboardData?.setData('text/plain', JSON.stringify(copied)); }
      else run();
      e.preventDefault();
    });
  }
  document.addEventListener('selectstart', e => { if (e.target === document.body && free(e)) { e.preventDefault(); selectAll(); } });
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
  if (!mac) {
    const named = t => t.replace(/[⌥⇧⌘]+/g, (keys, at) => {
      const mods = [keys.includes('⌘') && 'Ctrl', keys.includes('⌥') && 'Alt', keys.includes('⇧') && 'Shift'];
      const next = t[at + keys.length];
      return mods.filter(Boolean).join('+') + (next && !/\s/.test(next) ? '+' : '');
    }).replace('Return', 'Enter');
    document.querySelectorAll('[title*="⌘"]').forEach(el => { el.title = named(el.title); });
    document.querySelectorAll('#shortcuts dd').forEach(el => { el.textContent = named(el.textContent); });
  }
  window.CrimsonMotion = { open, receive, cancel, changed: () => changes() !== s.initial };
  window.addEventListener('message', e => {
    if (e.source === window.parent && e.origin === location.origin && e.data) receive(e.data);
  });
  send({ type: 'ready' });
})(MotionModel, MotionImports);
