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
    text: [60, 16], caption: [60, 16], callout: [60, 16], shape: [25, 20], image: [25, 20], cursor: [5, 8],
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
  function copyLayer(layer) {
    const copy = clone(layer);
    copy.id = id();
    if (Array.isArray(layer.layers)) copy.layers = layer.layers.map(copyLayer);
    return copy;
  }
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
      case 'bezier': {
        const [ax, ay, bx, by] = key.curve || [0.25, 0.1, 0.25, 1];
        const cubic = (a, b, t) => 3 * a * t * (1 - t) ** 2 + 3 * b * t * t * (1 - t) + t ** 3;
        let lo = 0, hi = 1;
        for (let i = 0; i < 20; i++) {
          const m = (lo + hi) / 2;
          if (cubic(ax, bx, m) < t) lo = m;
          else hi = m;
        }
        return cubic(ay, by, (lo + hi) / 2);
      }
      default: return t;
    }
  }
  function keys(item, property) {
    return (item.keyframes || []).filter(k => k.property === property).sort((a, b) => a.time - b.time);
  }
  // Resolve per-format edits sparsely so a position override does not swallow
  // unrelated animation or change the layout in any other aspect ratio.
  function resolve(item, aspect) {
    const override = item.overrides?.[aspect];
    if (!override || !aspect) return item;
    const out = { ...item, ...override };
    if (!override.keyframes && item.keyframes) {
      out.keyframes = item.keyframes.filter(k => !Object.hasOwn(override, k.property));
    }
    return out;
  }
  // Preview textures are rounded to even pixels. Select the exact layout here so
  // editing the default is possible even when the canvas has its own override.
  function preview(item, aspect, time) {
    const effective = resolve(item, aspect);
    const local = time == null ? null : time - (effective.start_ms || 0);
    if (local != null && (effective.hidden || local < 0 || effective.duration_ms > 0 && local >= effective.duration_ms)) return null;
    if (!item.overrides && !Array.isArray(item.layers)) return item;
    const { overrides, ...out } = effective;
    if (Array.isArray(out.layers)) out.layers = out.layers.map(child => preview(child, aspect, local)).filter(Boolean);
    return out;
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
      case 'caption': spec = { ...text, text: 'Your caption', width: 75, height: 13, fontSize: 4.5, y: 84, highlight: accent }; break;
      case 'callout': spec = { ...text, text: 'Take a closer look', width: 35, height: 11, fontSize: 4.2, background: accent }; break;
      case 'shape': case 'rect': case 'line': case 'arrow': case 'ellipse': case 'star': case 'path': {
        const shape = kind === 'shape' ? 'rect' : kind;
        spec = { type: 'shape', shape, color: accent, height: 25, width: 25 / aspect };
        if (shape === 'line' || shape === 'arrow') Object.assign(spec, { width: 26, height: 10, stroke: accent, strokeWidth: 8 });
        if (shape === 'rect') Object.assign(spec, { width: 27, height: 24, radius: 8 });
        if (shape === 'path') Object.assign(spec, { points: [[0, 50], [30, 90], [100, 5]], stroke: accent, strokeWidth: 5, color: '#00000000' });
        break;
      }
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
  function boxFor(item, time, w, h, source, parent = identity) {
    const beat = item.beat;
    const elapsed = time - (beat?.offset || 0);
    const p = prop => {
      const delta = (beat?.property || 'scale') === prop && beat?.bpm > 0 && elapsed >= 0
        ? (beat.amount ?? 8) * Math.exp(-7 * ((elapsed * beat.bpm / 60000) % 1)) : 0;
      return value(item, prop, time) + delta;
    };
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
    const x = p('x') * w / 100, y = p('y') * h / 100;
    const anchorX = p('anchorX') * width / 100, anchorY = p('anchorY') * height / 100;
    const angle = p('rotation') * Math.PI / 180;
    const scale = Math.max(0.001, p('scale') / 100);
    const a = Math.cos(angle) * scale, b = Math.sin(angle) * scale;
    const matrix = compose(parent, [a, b, -b, a, x - anchorX * a + anchorY * b, y - anchorX * b - anchorY * a]);
    return { matrix, imageTransform, parent, parentW: w, parentH: h, width, height, anchorX, anchorY, pivot: point(parent, x, y) };
  }

  // Evaluate the stack from front to back. A camera affects everything behind it.
  // Each group defines its own time base and normalized canvas.
  function layout(layers, motion, aspect, ms, localMS, width, height, source) {
    const boxes = new Map();
    function walk(stack, parent, time, w, h, depth) {
      for (let i = stack.length - 1; i >= 0; --i) {
        const obj = resolve(stack[i], aspect);
        const local = time - (obj.start_ms || 0);
        if (obj.hidden || local < 0 || (obj.duration_ms > 0 && local >= obj.duration_ms)) continue;
        const camera = obj.type === 'camera';
        const box = boxFor(obj, local, w, h, camera ? { width: w, height: h } : null, parent);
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
    aspectKey, identity, compose, point, inverse, contains, boxFor, layout, History };
})();

if (typeof module !== 'undefined') module.exports = MotionModel;
