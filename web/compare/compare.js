'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const sides = ['A', 'B'];
  let state, pending, sequence = 0, tick;

  function send(message) {
    const host = window.webkit?.messageHandlers?.compare;
    if (host) host.postMessage(message);
    else if (window.parent !== window) window.parent.postMessage(message, location.origin);
  }

  function pause() {
    clearTimeout(tick);
    state.playing = false;
    $('play').classList.remove('playing');
    $('play').setAttribute('aria-label', 'Play');
    $('play').title = 'Play (Space)';
  }

  function close() {
    if (!state) return;
    pause();
    clearTimeout(pending?.timeout);
    pending = state = null;
    document.body.inert = true;
    $('images').replaceChildren();
  }

  function finish(take) {
    if (!state) return;
    const project_id = state.projectId, shotId = state.shot.id;
    close();
    send(take ? { type: 'chooseTake', project_id, shotId, takeId: take.id } : { type: 'cancel', project_id });
  }

  function notice(text, retry = false) {
    $('picture').hidden = true;
    $('images').replaceChildren();
    $('notice').hidden = false;
    $('message').textContent = text;
    $('retry').hidden = !retry;
    $('useA').disabled = $('useB').disabled = true;
    $('play').disabled = true;
  }

  function updateClock() {
    const { frame, fps, count } = state;
    const seconds = Math.floor(frame / fps);
    $('time').textContent = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60, frame % fps]
      .map(n => String(n).padStart(2, '0')).join(':');
    $('frame').textContent = 'Frame ' + frame + ' / ' + (count - 1);
    $('scrub').max = count - 1;
    $('scrub').value = frame;
    $('scrub').setAttribute('aria-valuetext', $('frame').textContent);
    $('scrub').disabled = count <= 1;
    $('prev').disabled = frame === 0;
    $('next').disabled = frame === count - 1;
  }

  // Choosing a take keeps the shot's place and duration. Never compare a held
  // last frame against a moving one when the other take runs out of footage.
  function duration(take) {
    const source = take.id === state.current ? state.shot : take;
    const ms = source.source_ms > 0 ? source.source_ms - (source.trim_in_ms || 0) : source.duration_ms;
    return ms == null ? state.frames : Math.max(0, Math.ceil(ms * state.fps / 1000));
  }

  function setPair() {
    pause();
    const { pair, takes, blind, current } = state;
    $('blind').setAttribute('aria-pressed', String(blind));
    $('blind').title = blind ? 'Reveal the take names' : 'Shuffle both takes and hide their names';
    sides.forEach((side, i) => {
      const menu = $('take' + side);
      menu.disabled = blind || takes.length < 2;
      if (blind) menu.replaceChildren(new Option('Hidden', ''));
      else menu.replaceChildren(...takes.map(take => {
        const item = new Option('Take ' + take.number + (take.id === current ? ' · Current' : ''), take.id);
        item.selected = take === pair[i];
        return item;
      }));
    });
    state.count = pair.length < 2 ? 0 : Math.min(state.frames, ...pair.map(duration));
    if (!state.count) {
      state.version++;
      $('time').textContent = $('frame').textContent = '';
      $('scrub').disabled = $('prev').disabled = $('next').disabled = true;
      notice(takes.length < 2 ? 'Make two takes of this shot to compare them.' : 'These takes have no frames in common.');
      return;
    }
    notice('Loading takes…');
    seek(state.frame);
  }

  function seek(frame) {
    if (!state?.count) return;
    state.frame = Math.max(0, Math.min(frame, state.count - 1));
    state.version++;
    updateClock();
    if (!state.playing) $('useA').disabled = $('useB').disabled = true;
    if ($('picture').hidden) notice('Loading takes…');
    request();
  }

  // One pair in flight. Rapid seeks overwrite the target, never the pictures
  // independently. A late reply cannot show a stale take under a new label.
  function request() {
    if (pending || !state?.count) return;
    const { pair, frame, fps, shot, version, width, height, playing } = state;
    const scale = Math.min(1, (playing ? 800 : 1600) / Math.max(width, height));
    const job = pending = { version, ids: [++sequence, ++sequence], images: [], ready: 0 };
    job.timeout = setTimeout(() => complete(job, 'Preview timed out.'), 20000);
    pair.forEach((take, side) => send({
      type: 'preview', id: job.ids[side], shotId: shot.id, takeId: take.id, side,
      localMS: frame * 1000 / fps, width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale))
    }));
  }

  async function receive(message) {
    const job = pending;
    if (!job || message.type !== 'preview' || !Number.isInteger(message.id)) return;
    const side = job.ids.indexOf(message.id);
    if (side < 0) return;
    job.ids[side] = null;
    if (job.version === state.version) {
      if (message.error || message.note || !message.dataURL?.startsWith('data:image/jpeg;base64,')) job.failed = sides[side];
      else {
        const image = new Image();
        image.alt = 'Take ' + sides[side];
        image.src = message.dataURL;
        try { await image.decode(); job.images[side] = image; }
        catch { job.failed = sides[side]; }
      }
    }
    if (++job.ready === 2) complete(job, job.failed && 'Could not preview ' + job.failed + '.');
  }

  function complete(job, error) {
    if (job !== pending) return;
    clearTimeout(job.timeout);
    pending = null;
    if (job.version !== state.version) { request(); return; }
    if (error) { pause(); notice(error, true); return; }
    $('images').replaceChildren(...job.images);
    $('picture').hidden = false;
    $('notice').hidden = true;
    $('useA').disabled = $('useB').disabled = false;
    $('play').disabled = state.count <= 1;
    if (state.playing) {
      if (state.frame === state.count - 1) { pause(); seek(state.frame); }
      else advance();
    }
  }

  function advance() {
    const now = performance.now(), next = state.start + (state.frame + 1) * 1000 / state.fps;
    tick = setTimeout(() => {
      const elapsed = Math.floor((performance.now() - state.start) * state.fps / 1000);
      seek(Math.max(state.frame + 1, elapsed));
    }, Math.max(0, next - now));
  }

  function open(payload) {
    close();
    const { project, selectedId, currentTakeId, timeline, headMS } = payload;
    const shot = project.shots.find(s => s.id === selectedId) || {};
    const timing = timeline?.shots?.find(s => s.id === selectedId);
    const { width = 1920, height = 1080 } = project.format;
    const fps = timeline?.fps || project.format.fps || 30;
    const frames = timing?.frames || Math.ceil((shot.duration_ms || 1000) * fps / 1000);
    const at = Math.round((headMS || 0) * fps / 1000) - (timing?.start_frame || 0);
    const takes = [];
    for (const [i, take] of (shot.takes || []).entries()) {
      if (typeof take.id !== 'string' || !take.id || takes.some(t => t.id === take.id)) continue;
      if (!(take.id === currentTakeId ? shot : take).video_path) continue;
      takes.push({ ...take, number: i + 1 });
    }
    const first = takes.find(t => t.id === currentTakeId) || takes[0];
    const second = takes.findLast(t => t !== first);
    state = { projectId: project.id, shot, width, height, fps, frames, current: currentTakeId,
      frame: at >= 0 && at < frames ? at : 0, takes, pair: [first, second].filter(Boolean), blind: false, version: 0 };
    $('shot').textContent = shot.name || '';
    $('picture').style.setProperty('--ratio', width / height);
    $('blind').disabled = takes.length < 2;
    setPair();
    document.body.inert = false;
  }

  $('blind').onclick = () => {
    state.blind = !state.blind;
    if (state.blind && Math.random() < .5) state.pair.reverse();
    setPair();
  };
  sides.forEach((side, i) => {
    $('take' + side).onchange = e => {
      const chosen = state.takes.find(t => t.id === e.target.value);
      if (!chosen || state.blind) return;
      if (chosen === state.pair[1 - i]) state.pair[1 - i] = state.pair[i];
      state.pair[i] = chosen;
      setPair();
    };
    $('use' + side).onclick = () => finish(state.pair[i]);
  });
  for (const mode of ['split', 'beside']) {
    $(mode).onclick = () => {
      $('picture').classList.toggle('beside', mode === 'beside');
      $('splitter').hidden = mode === 'beside';
      $('split').setAttribute('aria-pressed', String(mode === 'split'));
      $('beside').setAttribute('aria-pressed', String(mode === 'beside'));
    };
  }
  const splitter = $('splitter');
  function position() {
    const cut = splitter.valueAsNumber;
    $('picture').style.setProperty('--cut', cut + '%');
    $('picture').classList.toggle('showA', cut > 5);
    $('picture').classList.toggle('showB', cut < 95);
    splitter.setAttribute('aria-valuetext', cut + '% A, ' + (100 - cut) + '% B');
  }
  // Allow dragging from anywhere on the picture, including outside the native range track.
  function drag(e) {
    const box = splitter.getBoundingClientRect();
    splitter.value = (e.clientX - box.left) * 100 / box.width;
    position();
  }
  splitter.onpointerdown = e => {
    if (e.button !== 0 || !e.isPrimary) return;
    e.preventDefault();
    splitter.setPointerCapture(e.pointerId);
    drag(e);
  };
  splitter.onpointermove = e => { if (splitter.hasPointerCapture(e.pointerId)) drag(e); };
  splitter.oninput = position;
  position();
  $('scrub').oninput = e => { pause(); seek(e.target.valueAsNumber); };
  $('prev').onclick = () => { pause(); seek(state.frame - 1); };
  $('next').onclick = () => { pause(); seek(state.frame + 1); };
  $('play').onclick = () => {
    if (state.playing) { pause(); seek(state.frame); return; }
    state.playing = true;
    $('play').classList.add('playing');
    $('play').setAttribute('aria-label', 'Pause');
    $('play').title = 'Pause (Space)';
    const from = state.frame === state.count - 1 ? 0 : state.frame;
    state.start = performance.now() - from * 1000 / state.fps;
    if (from === 0 || pending) seek(from);
    else advance();
  };
  $('retry').onclick = () => seek(state.frame);
  $('cancel').onclick = () => finish();
  document.addEventListener('keydown', e => {
    if (!state || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === 'Escape') { e.preventDefault(); finish(); return; }
    if (e.target.tagName === 'SELECT' || e.target === $('splitter')) return;
    if (e.key === 'ArrowLeft') $('prev').click();
    else if (e.key === 'ArrowRight') $('next').click();
    else if (e.key === ' ' && e.target.tagName !== 'BUTTON') $('play').click();
    else return;
    e.preventDefault();
  });
  window.CrimsonCompare = { open, receive, cancel: () => finish() };
  send({ type: 'ready' });
})();
