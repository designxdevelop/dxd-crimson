// Motion's edit math is shared by the inspector, the stage and the timeline.
// Coordinates are percentages of the parent canvas, with (0, 0) at top left.
// Time in a keyframe is always local to its object, in milliseconds.
'use strict';

const MotionModel = (() => {
  const clone = object => JSON.parse(JSON.stringify(object));
  const clamp = (value, lo, hi) => Math.max(lo, Math.min(value, hi));
  const round = n => Math.round(n * 1000) / 1000;
  const measurement = (prop, n) => ['x', 'y', 'width', 'height', 'fontSize'].includes(prop)
    ? Math.round(n * 1e6) / 1e6 : round(n);
  const number = (value, fallback = 0) => Number.isFinite(value) ? value : fallback;
  const frameMS = (ms, fps) => Math.floor(Math.round(ms * fps / 1000) * 1000 / fps);
  const asTimecode = (ms, fps) => {
    const frames = Math.round(ms * fps / 1000);
    const rate = Math.round(fps);
    const parts = [Math.floor(frames / (rate * 3600)), Math.floor(frames / (rate * 60)) % 60,
      Math.floor(frames / rate) % 60, frames % rate];
    return parts.map(n => String(n).padStart(2, '0')).join(':');
  };
  const labelFor = {
    text: 'Text', caption: 'Caption', shape: 'Shape', image: 'Image', group: 'Group',
    cursor: 'Pointer', callout: 'Callout', camera: 'Camera', adjustment: 'Adjustment', shot: 'Clip', mask: 'Mask',
    null: 'Null', video: 'Video',
  };

  const defaults = {
    x: 50, y: 50, scale: 100, rotation: 0, opacity: 100, anchorX: 50, anchorY: 50,
    cropLeft: 0, cropRight: 0, cropTop: 0, cropBottom: 0, speed: 100,
    maskWidth: 100, maskHeight: 100, maskX: 50, maskY: 50, maskRadius: 0,
    blur: 0, brightness: 0, exposure: 0, glow: 0, contrast: 100, saturation: 100,
    vignette: 0, grain: 0, strokeWidth: 0, trim: 100, radius: 0,
    padding: 8, tracking: 0, reveal: 100, fontSize: 6, weight: 700, activeWord: -1, pulse: 0,
  };
  const sizes = {
    text: [60, 16], caption: [60, 16], callout: [60, 16], shape: [25, 20], image: [25, 20], video: [25, 20], cursor: [5, 8], null: [4.5, 8],
  };
  function base(item, property) {
    if (Number.isFinite(item[property])) return item[property];
    if (property === 'width' || property === 'height') return sizes[item.type]?.[property === 'width' ? 0 : 1] ?? 100;
    if (property === 'radius' && ['caption', 'callout'].includes(item.type)) return 10;
    if (property === 'endSpeed') return item.speed ?? 100;
    return defaults[property] ?? 0;
  }

  function id() {
    return 'layer-' + (globalThis.crypto?.randomUUID?.() ||
      Date.now().toString(36) + '-' + Math.random().toString(36).slice(2));
  }
  // Copies made together keep following each other, not the originals.
  function copyLayers(list) {
    const ids = new Map();
    const copies = list.map(layer => {
      const copy = clone(layer);
      ids.set(layer.id, copy.id = id());
      if (Array.isArray(layer.layers)) copy.layers = copyLayers(layer.layers);
      return copy;
    });
    for (const copy of copies) {
      if (ids.has(copy.parent)) copy.parent = ids.get(copy.parent);
      if (ids.has(copy.matte?.layer)) copy.matte.layer = ids.get(copy.matte.layer);
    }
    return copies;
  }
  const copyLayer = layer => copyLayers([layer])[0];
  function layerName(item) {
    return item.name || item.text || (item.shape && item.shape[0].toUpperCase() + item.shape.slice(1)) ||
      labelFor[item.type] || 'Layer';
  }

  function ease(t, key) {
    if (t <= 0 || t >= 1) return clamp(t, 0, 1);
    switch (key.easing) {
      case 'hold': return 0;
      case 'easeIn': return t * t;
      case 'easeOut': return 1 - (1 - t) ** 2;
      case 'easeInOut': return t * t * (3 - 2 * t);
      case 'spring': return 1 - Math.exp(-7 * t) * Math.cos(12 * t);
      case 'bounce': {
        // A ball that falls and comes back up three times, each time lower.
        const [from, height] = t < 1 / 2.75 ? [0, 0] : t < 2 / 2.75 ? [1.5, .75] : t < 2.5 / 2.75 ? [2.25, .9375] : [2.625, .984375];
        return 7.5625 * (t - from / 2.75) ** 2 + height;
      }
      case 'bezier': {
        if (key.curve?.length !== 4) return t;
        const [ax, ay, bx, by] = [.25, .1, .25, 1].map((n, i) => number(key.curve[i], n));
        const cubic = (a, b, t) => 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3;
        let lo = 0, hi = 1;
        for (let i = 0; i < 20; i++) {
          const m = (lo + hi) / 2;
          if (cubic(clamp(ax, 0, 1), clamp(bx, 0, 1), m) < t) lo = m;
          else hi = m;
        }
        return cubic(ay, by, (lo + hi) / 2);
      }
      default: return t;
    }
  }
  function keys(item, property) {
    return (item.keyframes || []).filter(k => k?.property === property && Number.isFinite(k.time) && Number.isFinite(k.value))
      .sort((a, b) => a.time - b.time);
  }

  // Random numbers that come out the same in the editor, in every export and on every Mac.
  function hash(seed, n) {
    let h = Math.imul(seed ^ Math.imul(n, 0x9e3779b1), 0x85ebca6b);
    h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
    return (h ^ (h >>> 16)) >>> 0;
  }
  const chance = (seed, n) => hash(seed, n) / 2147483647.5 - 1;  // −1 to 1
  function wiggle(item, property, time) {
    let sum = 0;
    for (const w of [item.wiggle].flat().slice(0, 16)) {
      if (w?.property !== property || !(w.perSecond > 0) || !Number.isFinite(w.amount)) continue;
      let seed = number(w.seed) | 0;
      for (let i = 0; i < property.length; i++) seed = hash(seed, property.charCodeAt(i)) | 0;
      const t = (time - number(w.offset)) * Math.min(w.perSecond, 1000) / 1000, i = Math.floor(t), u = t - i;
      // A smooth line through one random value per step.
      const [a, b, c, d] = [i - 1, i, i + 1, i + 2].map(n => chance(seed, n));
      sum += w.amount * (b + u / 2 * (c - a + u * (2 * a - 5 * b + 4 * c - d + u * (3 * (b - c) + d - a))));
    }
    return sum;
  }
  // After the last key a loop starts over, or runs back and forth. Before the first one it waits.
  function looped(item, property, time, first, last) {
    const mode = typeof item.loop === 'string' ? item.loop : item.loop?.[property];
    const span = last - first;
    if (time <= last || span <= 0 || (mode !== 'cycle' && mode !== 'pingpong')) return time;
    const phase = (time - first) % (mode === 'cycle' ? span : 2 * span);
    return first + (phase > span ? 2 * span - phase : phase);
  }
  // Resolve per-format edits sparsely so a position override does not swallow
  // unrelated animation or change the layout in any other aspect ratio.
  function resolve(item, aspect) {
    const override = item.overrides?.[aspect];
    if (!override || !aspect) return item;
    const out = { ...item, ...override };
    if (!override.keyframes && item.keyframes) {
      out.keyframes = item.keyframes.filter(k => k && !Object.hasOwn(override, k.property));
    }
    return out;
  }
  // ---- Parents and mattes. Both name a layer in the same list, in every layout.
  const siblings = stack => new Map(stack.filter(l => l?.id).map(l => [l.id, l]));
  // The parents of a layer, nearest first. A circle counts as no parent.
  function lineage(item, byId) {
    const seen = new Set([item.id]), list = [];
    for (let p = byId.get(item.parent); p; p = byId.get(p.parent)) {
      if (seen.has(p.id)) return [];
      seen.add(p.id);
      list.push(p);
    }
    return list;
  }
  const matteModes = [['alpha', 'Alpha'], ['alphaInverted', 'Alpha, inverted'], ['luma', 'Brightness'], ['lumaInverted', 'Brightness, inverted']];
  const draws = item => ['text', 'caption', 'callout', 'shape', 'image', 'video', 'cursor', 'group'].includes(item?.type);
  function matteOf(item, byId) {
    const matte = item?.matte, layer = byId.get(matte?.layer);
    if (!draws(layer) || layer === item || !(draws(item) || ['adjustment', 'mask'].includes(item.type))) return null;
    return matte.mode == null || matteModes.some(([mode]) => mode === matte.mode) ? layer : null;
  }

  // Preview textures are rounded to even pixels. Select the exact layout here so
  // editing the default is possible even when the canvas has its own override.
  function preview(item, aspect, time, always = false) {
    if (!item) return null;
    const effective = resolve(item, aspect);
    const local = time == null ? null : time - (effective.start_ms || 0);
    if (!always && local != null && (effective.hidden || local < 0 || effective.duration_ms > 0 && local >= effective.duration_ms)) return null;
    if (!item.overrides && !Array.isArray(item.layers)) return item;
    const { overrides, ...out } = effective;
    if (Array.isArray(out.layers)) out.layers = previewStack(out.layers, aspect, local);
    return out;
  }
  // Only what the frame needs. A layer that moves or cuts out another one stays,
  // marked as hidden, even when it is over or switched off itself.
  function previewStack(stack, aspect, time) {
    const byId = siblings(stack), out = new Map(), needed = new Set();
    const cutouts = new Set(stack.map(l => matteOf(l, byId)).filter(Boolean));
    const need = item => {
      for (const other of [...lineage(item, byId), matteOf(item, byId)]) {
        if (other && !needed.has(other)) { needed.add(other); need(other); }
      }
    };
    for (const item of stack) {
      const live = cutouts.has(item) ? null : preview(item, aspect, time);
      if (live) { out.set(item, live); need(item); }
    }
    return stack.filter(item => out.has(item) || needed.has(item))
      .map(item => out.get(item) || { ...preview(item, aspect, time, true), hidden: true });
  }
  function destination(item, aspect, animate = false) {
    if (!aspect) return item;
    item.overrides ??= {};
    const target = item.overrides[aspect] ??= {};
    if (animate && !target.keyframes) target.keyframes = clone(resolve(item, aspect).keyframes || []);
    return target;
  }

  function value(item, property, time, k = keys(item, property)) {
    if (property === 'activeWord' && !k.length && !Number.isFinite(item.activeWord) && item.wordTimes?.length) {
      let index = -1;
      while (index + 1 < item.wordTimes.length && item.wordTimes[index + 1] <= time) index++;
      return index;
    }
    if (!k.length) return base(item, property);
    time = looped(item, property, time, k[0].time, k.at(-1).time);
    if (time <= k[0].time) return k[0].value;
    if (time >= k.at(-1).time) return k.at(-1).value;
    let lo = 0, hi = k.length - 1;
    while (hi - lo > 1) {
      const i = (lo + hi) >> 1;
      if (time >= k[i].time) lo = i; else hi = i;
    }
    const prev = k[lo], next = k[hi];
    const part = ease((time - prev.time) / (next.time - prev.time || 1), prev);
    return prev.value + (next.value - prev.value) * part;
  }

  function put(item, property, time, val, easing, curve) {
    const list = item.keyframes ??= [];
    let k = list.find(k => k.property === property && k.time === time);
    if (!k) {
      k = { property, time, easing: property === 'activeWord' ? 'hold' : 'easeInOut' };
      list.push(k);
      list.sort((a, b) => a.time - b.time);
    }
    k.value = measurement(property, val);
    if (easing) k.easing = easing;
    if (curve) k.curve = [...curve];
    return k;
  }

  // Editing an animated property writes the key at the playhead. Unanimated
  // properties remain constants until their diamond is clicked.
  function edit(item, aspect, property, time, val) {
    const animated = typeof val === 'number' && keys(resolve(item, aspect), property).length > 0;
    const target = destination(item, aspect, animated);
    if (animated) put(target, property, time, val);
    else target[property] = typeof val === 'number' ? measurement(property, val) : val;
  }
  function toggleKey(item, aspect, property, time) {
    const effective = resolve(item, aspect);
    const val = value(effective, property, time);
    const target = destination(item, aspect, true);
    const i = target.keyframes?.findIndex(k => k.property === property && k.time === time) ?? -1;
    if (i === -1) return put(target, property, time, val);
    target.keyframes.splice(i, 1);
    if (!keys(target, property).length) target[property] = measurement(property, val);
  }
  function clearKeys(item, aspect, property, time) {
    const val = value(resolve(item, aspect), property, time);
    const target = destination(item, aspect, true);
    target.keyframes = (target.keyframes || []).filter(k => k.property !== property);
    target[property] = measurement(property, val);
  }
  function replaceKeys(item, aspect, property, list) {
    const target = destination(item, aspect, true);
    target.keyframes = (target.keyframes || []).filter(k => k.property !== property);
    for (const [time, val, easing, curve] of list) put(target, property, time, val, easing, curve);
  }
  function wordTiming(item, aspect, times) {
    const target = destination(item, aspect, Boolean(times.length && keys(resolve(item, aspect), 'activeWord').length));
    target.wordTimes = times;
    if (times.length) {
      if (aspect) target.activeWord = null;
      else delete target.activeWord;
      if (target.keyframes) target.keyframes = target.keyframes.filter(k => k.property !== 'activeWord');
    }
  }

  // Track the layer's own position in its parent's coordinate space. Neither
  // camera movement nor beat modulation adds synthetic keys to this track.
  function trajectory(item, from, until) {
    const x = keys(item, 'x'), y = keys(item, 'y');
    const all = [...new Set([...x, ...y].map(k => k.time))].sort((a, b) => a - b);
    if (all.length < 2) return;
    const start = Math.max(from, all[0]), end = Math.min(until - 1, all.at(-1));
    if (end <= start) return;
    const stops = all.filter(t => t >= start && t <= end);
    const samples = new Set(stops.length <= 120 ? stops : []);
    for (let n = 0; n <= 72; n++) samples.add(start + (end - start) * n / 72);
    const at = time => ({ time, x: value(item, 'x', time, x), y: value(item, 'y', time, y) });
    return { points: [...samples].sort((a, b) => a - b).map(at),
      handles: stops.length <= 120 ? stops.map(at) : [] };
  }
  function moveWaypoint(item, aspect, time, x, y) {
    const obj = resolve(item, aspect);
    const target = destination(item, aspect, true);
    const times = (obj.keyframes || []).filter(k => k.property === 'x' || k.property === 'y').map(k => k.time);
    for (const [prop, next] of [['x', x], ['y', y]]) {
      if (!keys(obj, prop).length && times.length) {
        // An unanimated axis needs bookends or dragging one point would move the whole line.
        put(target, prop, Math.min(...times), base(obj, prop));
        put(target, prop, Math.max(...times), base(obj, prop));
      }
      put(target, prop, time, next);
    }
  }

  // Website moves are filmed once in the source, before ordinary clip effects.
  // Their times stay on that clock when the video is split or trimmed.
  function websiteStyle(shot) {
    if (shot.kind !== 'website' || ['fly', 'wall'].includes(shot.camera_motion)) return '';
    return ['static', 'hold'].includes(shot.camera_motion) ? 'hold' : 'scroll';
  }
  function scrollPlan(web, offset, duration, frame) {
    const start = { time: offset, easing: 'easeInOut' };
    if (web?.selector) Object.assign(start, { selector: web.selector, align: web.align ?? 50, offset: web.offset ?? 0 });
    else start.position = 0;
    const stops = [start];
    if (duration > frame) stops.push({ time: offset + duration - frame, position: 100, easing: 'hold' });
    return { stops };
  }
  function webIssue(web) {
    if (!web) return '';
    const filled = s => typeof s === 'string' && s.trim().length > 0 && s.length <= 512;
    if (!web.stops?.length) {
      return Object.hasOwn(web, 'selector') && !filled(web.selector) ? 'Enter a CSS selector for the website section.' : '';
    }
    if (web.stops.length > 64) return 'Keep up to 64 scroll stops per clip.';
    const seen = new Set();
    for (const stop of web.stops) {
      if (!Number.isInteger(stop.time) || stop.time < 0 || stop.time > 86400000) return 'Choose a scroll time within 24 hours.';
      if (seen.has(stop.time)) return 'Two scroll stops cannot share a time.';
      seen.add(stop.time);
      if (Object.hasOwn(stop, 'selector')) {
        if (!filled(stop.selector)) return 'Enter a CSS selector for each section stop.';
      } else if (!Number.isFinite(stop.position) || stop.position < 0 || stop.position > 100) {
        return 'Choose a page position between 0 and 100%.';
      }
    }
    return '';
  }

  // ---- Text animators. Distances and blur are in percent of the type size.
  const still = { x: 0, y: 0, scale: 100, rotation: 0, opacity: 100, blur: 0 };
  // Whose turn it is: a rank for each part, and the highest one.
  function turns(n, order, seed) {
    const rank = Array.from({ length: n }, (_, i) => order === 'backward' ? n - 1 - i :
      order === 'center' ? Math.floor(Math.abs(2 * i - (n - 1)) / 2) : i);
    if (order === 'random') {
      const drawn = rank.map(i => [hash(seed, i), i]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      drawn.forEach(([, i], place) => { rank[i] = place; });
    }
    return { rank, last: order === 'center' ? Math.floor((n - 1) / 2) : n - 1 };
  }
  function animatorSpan(phase, n) {
    if (!phase || typeof phase !== 'object' || n < 1) return 0;
    return clamp(number(phase.duration, 500), 0, 600000) + clamp(number(phase.stagger, 40), 0, 600000) * turns(n, phase.order, 0).last;
  }
  // Where part i of n stands. A layer too short for both ends plays them faster.
  function animated(animator, i, n, time, duration) {
    const out = { ...still };
    const spans = { in: animatorSpan(animator?.in, n), out: duration > 0 ? animatorSpan(animator?.out, n) : 0 };
    const pace = duration > 0 ? Math.max(1, (spans.in + spans.out) / duration) : 1;
    for (const name of ['in', 'out']) {
      const phase = animator?.[name];
      if (!phase || typeof phase !== 'object' || (name === 'out' && !(duration > 0))) continue;
      const seed = number(phase.seed) | 0;
      const start = (name === 'out' ? duration * pace - spans.out : 0) +
        turns(n, phase.order, seed).rank[i] * clamp(number(phase.stagger, 40), 0, 600000);
      const length = clamp(number(phase.duration, 500), 0, 600000), elapsed = time * pace - start;
      const t = length > 0 ? clamp(elapsed / length, 0, 1) : elapsed >= 0 ? 1 : 0;
      const eased = ease(t, { easing: name === 'in' ? 'easeOut' : 'easeIn', ...phase });
      const away = name === 'in' ? 1 - eased : eased;
      for (const [n, key] of Object.keys(still).entries()) {
        // A bounce would flicker. Opacity goes evenly.
        const amount = key === 'opacity' ? (name === 'in' ? 1 - t : t) : away;
        const spread = phase.scatter && ['x', 'y', 'rotation'].includes(key) ? chance(seed + n + 1, i) : 1;
        out[key] += (number(phase[key], still[key]) - still[key]) * amount * spread;
      }
    }
    out.opacity = clamp(out.opacity, 0, 100);
    out.blur = Math.max(0, out.blur);
    out.scale = Math.max(0, out.scale);
    return out;
  }
  // Text animations with one click: name, unit, how the parts come in, cut at the line.
  const swift = { easing: 'bezier', curve: [.16, 1, .3, 1] };
  const textMoves = [
    ['Rise', 'word', { y: 115, duration: 800, stagger: 70, ...swift }, true],
    ['Lines', 'line', { y: 115, duration: 900, stagger: 120, ...swift }, true],
    ['Cascade', 'character', { y: 70, opacity: 0, duration: 600, stagger: 25, ...swift }],
    ['Typewriter', 'character', { opacity: 0, duration: 0, stagger: 45, easing: 'hold' }],
    ['Blur in', 'word', { blur: 28, scale: 112, opacity: 0, duration: 800, stagger: 90, easing: 'easeOut' }],
    ['Pop', 'word', { scale: 0, duration: 450, stagger: 80, easing: 'bezier', curve: [.34, 1.56, .64, 1] }],
    ['Bounce', 'character', { y: -160, opacity: 0, duration: 800, stagger: 35, easing: 'bounce' }],
    ['Scatter', 'character', { x: 350, y: 300, rotation: 180, scale: 40, opacity: 0, scatter: true, seed: 4, order: 'random', duration: 1000, stagger: 14, ...swift }],
  ];
  // On the way out a curve runs the other way round.
  function textMove(name, side) {
    const [, by, phase, clip = false] = textMoves.find(m => m[0] === name);
    const out = clone(phase);
    if (side === 'out') {
      if (out.curve) out.curve = [1 - out.curve[2], 1 - out.curve[3], 1 - out.curve[0], 1 - out.curve[1]].map(round);
      else out.easing = { easeOut: 'easeIn', bounce: 'easeIn' }[out.easing] || out.easing;
    }
    return { by, clip, phase: out };
  }
  const graphemes = typeof Intl === 'object' && Intl.Segmenter && new Intl.Segmenter();
  // Lines depend on the font. Only the compositor knows them; here each return counts as one.
  function textParts(text, by) {
    if (by === 'line') return String(text).split('\n').length;
    if (by === 'word') return (String(text).match(/\S+/g) || []).length;
    const parts = graphemes ? Array.from(graphemes.segment(String(text)), s => s.segment) : [...String(text)];
    return parts.filter(p => /\S/.test(p)).length;
  }

  // ---- Curves. The ones designers reach for, by name.
  const eases = [
    ['Linear', 'linear'], ['Easy ease', 'easeInOut'], ['Ease in', 'easeIn'], ['Ease out', 'easeOut'], ['Hold', 'hold'], null,
    ['Smooth', 'bezier', [.65, 0, .35, 1]], ['Swift', 'bezier', [.16, 1, .3, 1]], ['Sharp', 'bezier', [.7, 0, .84, 0]],
    ['Whip', 'bezier', [.87, 0, .13, 1]], ['Overshoot', 'bezier', [.34, 1.56, .64, 1]], ['Anticipate', 'bezier', [.36, 0, .66, -.56]],
    ['Spring', 'spring'], ['Bounce', 'bounce'],
  ];
  const third = 1 / 3;
  const curves = { linear: [third, third, 1 - third, 1 - third], easeIn: [third, 0, 1 - third, third],
    easeOut: [third, 1 - third, 1 - third, 1], easeInOut: [third, 0, 1 - third, 1] };
  // The Bézier handles of a segment. Hold, spring and bounce have none.
  function curveOf(key) {
    if (['hold', 'spring', 'bounce'].includes(key.easing)) return null;
    return [...(key.easing === 'bezier' && key.curve?.length === 4 ? key.curve : curves[key.easing] || curves.linear)];
  }
  function setCurve(key, curve) {
    const name = Object.keys(curves).find(name => curves[name].every((n, i) => Math.abs(n - curve[i]) < .002));
    key.easing = name || 'bezier';
    if (name) delete key.curve; else key.curve = curve.map(round);
  }
  function setEase(key, easing, curve) {
    key.easing = easing;
    if (curve) key.curve = [...curve]; else delete key.curve;
  }
  // Easy ease belongs to the key, the curve to the segment after it. So it
  // changes the end of the segment before and the start of the one after.
  function easyEase(track, i, side = 'both') {
    const before = track[i - 1], key = track[i];
    if (before && side !== 'out') {
      const c = curveOf(before);
      if (c) setCurve(before, [c[0], c[1], 1 - third, 1]);
    }
    if (track[i + 1] && side !== 'in') {
      const c = curveOf(key) || curves.linear;
      setCurve(key, [third, 0, c[2], c[3]]);
    }
  }

  // How steep a curve arrives at a key or leaves it, in units per millisecond.
  function slope(track, i, side) {
    const a = track[side === 'in' ? i - 1 : i], b = track[side === 'in' ? i : i + 1], c = a && b && curveOf(a);
    const run = c && (side === 'in' ? 1 - c[2] : c[0]) * (b.time - a.time);
    return run > 0 ? (side === 'in' ? 1 - c[3] : c[1]) * (b.value - a.value) / run : null;
  }
  // Pull a handle of key i to a time and value. A key that was smooth stays
  // smooth: the handle across from it turns along, unless they are parted.
  function bend(track, i, side, time, val, part = false) {
    const seg = n => {
      const a = track[n], b = track[n + 1], curve = a && b && curveOf(a);
      return curve && { a, curve, run: b.time - a.time, rise: b.value - a.value };
    };
    const own = seg(side === 'in' ? i - 1 : i), other = seg(side === 'in' ? i : i - 1);
    if (!own) return;
    const [was, across] = ['in', 'out'].map(s => slope(track, i, s));
    const smooth = !part && other && was != null && across != null && Math.abs(was - across) <= .02 * Math.max(Math.abs(was), Math.abs(across));
    const at = side === 'in' ? 2 : 0, back = 2 - at;
    own.curve[at] = clamp((time - own.a.time) / own.run, 0, 1);
    if (own.rise) own.curve[at + 1] = clamp((val - own.a.value) / own.rise, -4, 4);
    setCurve(own.a, own.curve);
    const steep = smooth && slope(track, i, side);
    if (!smooth || steep == null || !other.rise) return;
    const reach = back ? 1 - other.curve[2] : other.curve[0];
    const rise = steep * reach * other.run / other.rise;
    other.curve[back + 1] = clamp(back ? 1 - rise : rise, -4, 4);
    setCurve(other.a, other.curve);
  }

  // ---- Groups of keys, named property|time
  const keyName = k => k.property + '|' + k.time;
  // Change the chosen keys. One that lands on another key takes its place.
  function changeKeys(list, chosen, change) {
    const out = new Map(), names = new Set();
    for (const k of list) if (!chosen.has(keyName(k))) out.set(keyName(k), k);
    for (const k of list) if (chosen.has(keyName(k))) {
      const next = { ...k, ...change(k) };
      out.delete(keyName(next));
      out.set(keyName(next), next); names.add(keyName(next));
    }
    return { keyframes: [...out.values()].sort((a, b) => a.time - b.time), names };
  }

  // ---- Layer time. Move the start of a layer without moving what it shows.
  function trimStart(item, by) {
    item.start_ms = (item.start_ms || 0) + by;
    if (item.duration_ms > 0) item.duration_ms -= by;
    if (item.type === 'video') item.trim_in_ms = Math.max(0, (item.trim_in_ms || 0) + by);
    for (const obj of [item, ...Object.values(item.overrides || {})]) {
      for (const k of obj.keyframes || []) k.time -= by;
      if (obj.wordTimes) obj.wordTimes = obj.wordTimes.map(t => t - by);
      for (const wave of [obj.beat, obj.wiggle].flat()) if (wave) wave.offset = (wave.offset || 0) - by;
    }
    for (const child of item.layers || []) child.start_ms = (child.start_ms || 0) - by;
  }
  // Cut a layer in two. Each half keeps the end of the text animation that is its own.
  function splitLayer(item, at, length) {
    const rest = copyLayer(item);
    trimStart(rest, at);
    rest.duration_ms = length;
    item.duration_ms = at;
    for (const [half, end] of [[item, 'out'], [rest, 'in']]) {
      for (const obj of [half, ...Object.values(half.overrides || {})]) if (obj.animator) delete obj.animator[end];
    }
    return rest;
  }

  function applyPreset(item, aspect, preset, duration, frame, offset = 0) {
    const effective = resolve(item, aspect);
    const start = property => base(effective, property);
    const end = Math.max(1, duration - frame);
    const inTime = Math.max(1, Math.min(end, 480, Math.round(duration * 0.4)));
    const set = (property, list) => replaceKeys(item, aspect, property, list.map(([t, ...rest]) => [Math.max(t, 0) + offset, ...rest]));
    const fade = () => set('opacity', [[0, 0, 'easeOut'], [inTime, start('opacity')]]);
    switch (preset) {
      case 'fade': fade(); break;
      case 'out': set('opacity', [[0, start('opacity'), 'hold'], [end - inTime, start('opacity')], [end, 0]]); break;
      case 'rise':
        set('y', [[0, start('y') + 8, 'bezier', [0.2, 0.8, 0.2, 1]], [inTime, start('y')]]);
        fade(); break;
      case 'left':
        set('x', [[0, start('x') - 18, 'easeOut'], [inTime, start('x')]]);
        fade(); break;
      case 'pop':
        set('scale', [[0, start('scale') * 0.62, 'spring'], [Math.min(end, inTime * 2), start('scale')]]); fade(); break;
      case 'push': set('scale', [[0, start('scale'), 'easeInOut'], [end, start('scale') * 1.28]]); break;
      case 'type': set('reveal', [[0, 0, 'linear'], [Math.min(end, Math.max(180, (item.text?.length || 15) * 38)), 100]]); break;
      case 'draw': set('trim', [[0, 0, 'easeInOut'], [Math.min(end, 2 * inTime), 100]]); break;
      case 'pulse': set('pulse', [[0, 1, 'easeOut'], [Math.min(end, 520), 100], [end, 100]]); break;
      case 'focus': {
        const enter = Math.min(500, Math.floor(end / 3));
        set('scale', [[0, 100], [enter, 152], [end - enter, 152], [end, 100]]);
        break;
      }
    }
  }

  function newLayer(kind, start, duration, brand = {}, aspect = 16 / 9) {
    const accent = brand.primary_color || '#ff2e4c';
    const text = { color: '#ffffff', font: brand.font || '', fontSize: 6, weight: 700 };
    const layer = { id: id(), type: kind, start_ms: start, duration_ms: Math.max(1, duration) };
    let spec = {};
    switch (kind) {
      case 'text': spec = { ...text, text: 'Your title', width: 78, height: 22, fontSize: 9 }; break;
      case 'caption': spec = { ...text, text: 'Your caption', width: 75, height: 13, fontSize: 4.5, y: 84, highlight: accent, hug: true, radius: 22 }; break;
      case 'callout': spec = { ...text, text: 'Take a closer look', width: 35, height: 11, fontSize: 4.2, background: accent }; break;
      case 'shape': case 'rect': case 'line': case 'arrow': case 'ellipse': case 'star': case 'path': {
        const shape = kind === 'shape' ? 'rect' : kind;
        spec = { type: 'shape', shape, color: accent, height: 25, width: 25 / aspect };
        if (shape === 'line' || shape === 'arrow') Object.assign(spec, { width: 26, height: 10, stroke: accent, strokeWidth: 8 });
        if (shape === 'rect') Object.assign(spec, { width: 27, height: 24, radius: 8 });
        if (shape === 'path') Object.assign(spec, { points: [[0, 50], [30, 90], [100, 5]], stroke: accent, strokeWidth: 5, color: '#00000000' });
        break;
      }
      case 'null': spec = { width: 8 / aspect, height: 8 }; break;
      case 'cursor': spec = { anchorX: 0, anchorY: 0, color: '#ffffff', width: 8 / aspect, height: 8 }; break;
      case 'adjustment': spec = { contrast: 110 }; break;
      case 'group': spec = { layers: [] }; break;
      case 'image': spec = { width: 28, height: 28, fit: 'fit' }; break;
    }
    return Object.assign(layer, spec);
  }

  function aspectKey(width, height) {
    if (width * 9 === height * 21) return '21:9';
    const gcd = (a, b) => b === 0 ? a : gcd(b, a % b);
    const divisor = gcd(width, height);
    return (width / divisor) + ':' + (height / divisor);
  }

  // Return display transforms in preview pixels. An affine matrix is represented as
  // [a, b, c, d, x, y], the same order used by SVG and DOMMatrix.
  const identity = [1, 0, 0, 1, 0, 0];
  function compose([a, b, c, d, x, y], [e, f, g, h, u, v]) {
    return [a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h,
      a * u + c * v + x, b * u + d * v + y];
  }
  const point = ([a, b, c, d, u, v], x, y) => ({ x: a * x + c * y + u, y: b * x + d * y + v });
  function inverse([a, b, c, d, x, y]) {
    const det = a * d - b * c;
    if (Math.abs(det) < 1e-9) return identity;
    return [d / det, -b / det, -c / det, a / det, (c * y - d * x) / det, (b * x - a * y) / det];
  }
  function contains(box, x, y) {
    const p = point(inverse(box.matrix), x, y);
    return p.x >= 0 && p.y >= 0 && p.x <= box.width && p.y <= box.height;
  }
  // A property with its beat and wiggle, as the picture has it.
  function sampler(item, time) {
    const beat = item.beat;
    const elapsed = time - (beat?.offset || 0);
    return prop => {
      const track = keys(item, prop);
      let now = value(item, prop, time, track);
      if ((beat?.property || 'scale') === prop && beat?.bpm > 0 && elapsed >= 0) {
        // Like the compositor: a beat on a property without a value starts from zero.
        if (!track.length && !Number.isFinite(item[prop]) && !['scale', 'opacity'].includes(prop)) now = 0;
        now += (beat.amount ?? 8) * Math.exp(-7 * ((elapsed * beat.bpm / 60000) % 1));
      }
      return now + wiggle(item, prop, time);
    };
  }
  function turned(p, w, h) {
    const angle = p('rotation') * Math.PI / 180;
    const scale = Math.max(0.001, p('scale') / 100);
    const a = Math.cos(angle) * scale, b = Math.sin(angle) * scale;
    return [a, b, -b, a, p('x') * w / 100, p('y') * h / 100];
  }
  // What the parents of a layer do to it. A parent at rest in the middle changes nothing.
  function linkFor(item, byId, aspect, time, w, h) {
    let link = identity;
    for (const layer of lineage(item, byId)) {
      const obj = resolve(layer, aspect);
      link = compose(compose(turned(sampler(obj, time - (obj.start_ms || 0)), w, h), [1, 0, 0, 1, -w / 2, -h / 2]), link);
    }
    return link;
  }
  function boxFor(item, time, w, h, source, parent = identity) {
    const p = sampler(item, time);
    let width = w * p('width') / 100;
    let height = h * p('height') / 100;
    let imageTransform = identity;
    if (source?.width && source.height) {
      const [left, top, right, bottom] = ['cropLeft', 'cropTop', 'cropRight', 'cropBottom']
        .map(k => clamp(p(k) / 100, 0, 1));
      const sw = source.width * Math.max(.0001, 1 - left - right);
      const sh = source.height * Math.max(.0001, 1 - top - bottom);
      const fit = (item.fit === 'fit' ? Math.min : Math.max)(w / sw, h / sh);
      width = item.fit === 'stretch' ? w : sw * fit;
      height = item.fit === 'stretch' ? h : sh * fit;
      imageTransform = [width / sw, 0, 0, height / sh, -left * source.width * width / sw, -top * source.height * height / sh];
    }
    const anchorX = p('anchorX') * width / 100, anchorY = p('anchorY') * height / 100;
    const own = turned(p, w, h), x = own[4], y = own[5];
    const matrix = compose(compose(parent, own), [1, 0, 0, 1, -anchorX, -anchorY]);
    return { matrix, imageTransform, parent, parentW: w, parentH: h, width, height, anchorX, anchorY, pivot: point(parent, x, y) };
  }

  // Evaluate the stack from front to back. A camera affects everything behind it.
  // Each group defines its own time base and normalized canvas.
  function layout(layers, motion, aspect, ms, localMS, width, height, source) {
    const boxes = new Map();
    function walk(stack, parent, time, w, h, depth) {
      const byId = siblings(stack);
      for (let i = stack.length - 1; i >= 0; --i) {
        const obj = resolve(stack[i], aspect);
        const local = time - (obj.start_ms || 0);
        if (obj.hidden || local < 0 || (obj.duration_ms > 0 && local >= obj.duration_ms)) continue;
        const camera = obj.type === 'camera';
        const linked = stack[i].parent ? compose(parent, linkFor(stack[i], byId, aspect, time, w, h)) : parent;
        const box = boxFor(obj, local, w, h, camera ? { width: w, height: h } : null, linked);
        box.canvas = parent;
        boxes.set(obj.id, box);
        if (camera) parent = compose(box.matrix, box.imageTransform);
        if (obj.type === 'group' && depth < 12) walk(obj.layers || [], box.matrix, local, box.width, box.height, depth + 1);
      }
      return parent;
    }
    const stack = walk(layers, identity, ms, width, height, 0);
    boxes.set(null, boxFor(resolve(motion, aspect), localMS, width, height, source, stack));
    return boxes;
  }

  // Give a layer another parent, or none, and leave it where it is at this
  // moment. shapes has the width of each layout for a height of one.
  function relink(item, parent, stack, time, shapes) {
    const byId = siblings(stack), old = clone(item);
    const links = shape => Object.keys(shapes).map(aspect => [aspect, linkFor(shape, byId, aspect, time, shapes[aspect], 1)]);
    const before = links(item), family = lineage(item, byId);
    if (parent) item.parent = parent; else delete item.parent;
    byId.set(item.id, item);
    family.push(item, ...lineage(item, byId));
    for (const [n, [aspect, link]] of links(item).entries()) {
      if (aspect && !family.some(l => l.overrides?.[aspect])) continue;
      const change = compose(inverse(link), before[n][1]);
      if (change.every((v, i) => Math.abs(v - identity[i]) < 1e-9)) continue;
      const source = resolve(old, aspect), w = shapes[aspect];
      const target = aspect ? (item.overrides ??= {})[aspect] ??= {} : item;
      const turn = Math.atan2(change[1], change[0]) * 180 / Math.PI, zoom = Math.hypot(change[0], change[1]);
      const spot = at => {
        const p = point(change, (at == null ? base(source, 'x') : value(source, 'x', at)) * w / 100,
          (at == null ? base(source, 'y') : value(source, 'y', at)) / 100);
        return { x: p.x * 100 / w, y: p.y * 100 };
      };
      Object.assign(target, spot(), { scale: round(base(source, 'scale') * zoom), rotation: round(base(source, 'rotation') + turn) });
      if (!source.keyframes?.length) continue;
      const list = clone(source.keyframes).filter(k => !['x', 'y'].includes(k?.property));
      for (const k of list) {
        if (k?.property === 'scale') k.value = round(k.value * zoom);
        if (k?.property === 'rotation') k.value = round(k.value + turn);
      }
      // A turned parent mixes the two axes, so both need a key wherever one has it.
      const xs = keys(source, 'x'), ys = keys(source, 'y');
      const times = tracks => [...new Set(tracks.flat().map(k => k.time))];
      for (const [prop, own, other] of [['x', xs, ys], ['y', ys, xs]]) {
        for (const at of times(Math.abs(turn) < 1e-6 ? [own] : [own, other])) {
          const from = own.find(k => k.time === at) || other.find(k => k.time === at);
          list.push({ ...from, property: prop, value: measurement(prop, spot(at)[prop]) });
        }
      }
      target.keyframes = list.sort((a, b) => a.time - b.time);
    }
  }

  class History {
    constructor(max = 80, maxChars = 16 * 1024 * 1024) {
      this.max = max;
      this.maxChars = maxChars;
      this.undo = [];
      this.redo = [];
      this.merge = '';
    }
    begin(snapshot, merge = '') {
      if (!merge || this.merge !== merge) {
        this.undo.push(snapshot);
        // Large vector and caption imports should not keep 80 full copies alive.
        let chars = this.undo.reduce((n, entry) => n + entry.length, 0);
        while (this.undo.length > 1 && (this.undo.length > this.max || chars > this.maxChars)) {
          chars -= this.undo.shift().length;
        }
      }
      this.merge = merge;
      this.redo.length = 0;
    }
    step(back, current) {
      const from = back ? this.undo : this.redo;
      if (!from.length) return;
      this.merge = '';
      (back ? this.redo : this.undo).push(current);
      return from.pop();
    }
  }

  return { clone, clamp, round, measurement, number, frameMS, asTimecode, labelFor, defaults, base, id, copyLayer, layerName,
    websiteStyle, scrollPlan, webIssue, trajectory, moveWaypoint,
    ease, keys, resolve, preview, destination, value, put, edit, toggleKey, clearKeys, replaceKeys, wordTiming, applyPreset, newLayer,
    aspectKey, identity, compose, point, inverse, contains, boxFor, layout, History,
    copyLayers, looped, wiggle, siblings, lineage, matteOf, matteModes, draws, previewStack, linkFor, relink,
    animated, animatorSpan, textParts, eases, curveOf, setCurve, setEase, easyEase, slope, bend, textMoves, textMove, keyName, changeKeys, trimStart, splitLayer };
})();

if (typeof module !== 'undefined') module.exports = MotionModel;
