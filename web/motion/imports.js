// Convert local captions and simple Bodymovin artwork to editable native layers.
// Never load URLs, embedded media, expressions or scripts from imported files.
'use strict';
const MotionImports = ((M) => {
  function parseTime(text) {
    const match = /^(?:(\d+):)?([0-5]?\d):([0-5]?\d)[.,](\d{1,3})$/.exec(text);
    if (!match) return NaN;
    return (+match[1] || 0) * 3600000 + +match[2] * 60000 + +match[3] * 1000 + +match[4].padEnd(3, '0');
  }

  function captions(raw, duration, brand) {
    const result = [];
    for (const block of raw.replace(/\r\n?/g, '\n').replace(/^\uFEFF/, '').split(/\n\s*\n/)) {
      const lines = block.split('\n');
      const i = lines.findIndex(line => line.includes('-->'));
      if (i < 0 || i > 1) continue;
      const match = /^\s*(\S+)\s+-->\s+(\S+)/.exec(lines[i]);
      if (!match) continue;
      const from = parseTime(match[1]), to = Math.min(duration, parseTime(match[2]));
      if (!(to > from)) continue;
      const body = lines.slice(i + 1).join('\n').trim();
      const text = body.replace(/<[^>]*>/g, '').replace(/&lt;/g, '<').replace(/&gt;/g, '>')
        .replace(/&amp;/g, '&').replace(/&nbsp;/g, ' ').trim();
      if (!text) continue;
      const layer = { ...M.newLayer('caption', from, to - from, brand), text, height: text.includes('\n') ? 18 : 13 };
      // Preserve WebVTT inline timestamps when available. Plain SRT cues stay static.
      if (/<\d[\d:.]*>/.test(body)) {
        const times = [];
        let t = 0;
        for (const part of body.split(/(<\d[\d:.]*>)/g)) {
          if (/^<\d/.test(part)) {
            const at = parseTime(part.slice(1, -1));
            if (Number.isFinite(at)) t = M.clamp(at - from, 0, to - from);
          } else {
            for (const word of part.replace(/<[^>]*>/g, '').match(/\S+/g) || []) times.push(t);
          }
        }
        if (times.length) layer.wordTimes = times;
      }
      result.push(layer);
      if (result.length > 10000) throw Error('Add up to 10,000 captions at a time.');
    }
    if (!result.length) throw Error('No SRT or WebVTT cues fall inside this timeline.');
    return result;
  }

  // A child runs on its group's clock. Cues may overlap or arrive out of order.
  function captionGroups(cues, name, duration) {
    const size = 1000, count = Math.ceil(cues.length / size);
    const groups = [];
    for (let i = 0; i < count; i++) {
      const part = cues.slice(i * size, (i + 1) * size);
      const start = count === 1 ? 0 : Math.min(...part.map(c => c.start_ms));
      const end = count === 1 ? duration : Math.max(...part.map(c => c.start_ms + c.duration_ms));
      groups.push({
        ...M.newLayer('group', start, end - start),
        name: count === 1 ? name : name + ' ' + (i + 1) + ' of ' + count,
        layers: part.map(c => ({ ...c, start_ms: c.start_ms - start })),
      });
    }
    return groups;
  }

  // Lottie layer and group transforms are applied to children expressed in
  // composition space. Keep that space intact and normalize only at each boundary.
  function lottie(raw, fileName, start, room, aspect) {
    const data = JSON.parse(raw);
    const { w, h, fr, ip = 0, op } = data;
    if (!Array.isArray(data.layers) || ![w, h, fr, op, ip].every(Number.isFinite) ||
      w <= 0 || h <= 0 || fr <= 0 || op <= ip) throw Error('Choose a Bodymovin JSON animation with a canvas and frame rate.');
    const ms = t => Math.round((t - ip) * 1000 / fr);
    const duration = Math.min(room, ms(op));
    if (duration <= 0) throw Error('Move the playhead earlier to place this animation.');
    const warnings = new Set();
    const maxNodes = 600;
    let nodes = 0, keys = 0;
    const count = () => {
      if (++nodes > maxNodes) throw Error('This animation has too many objects. Import a smaller composition.');
    };
    const read = (prop, def) => {
      if (!prop || prop.k == null) return def;
      if (prop.a === 1) {
        warnings.add('animated artwork uses its first shape or color');
        const first = prop.k[0]?.s;
        return (Array.isArray(def) ? first : first?.[0]) ?? def;
      }
      return prop.k;
    };
    const color = (arr, opacity = 100) => {
      if (!Array.isArray(arr) || arr.length < 3) return '#ffffff';
      return '#' + [...arr.slice(0, 3), (arr[3] ?? 1) * opacity / 100].map(x =>
        Math.round(M.clamp(x * 255, 0, 255)).toString(16).padStart(2, '0')).join('');
    };
    const number = (val, index = 0) => Array.isArray(val) ? Number(val[index]) : Number(val);
    function transform(target, ks, t0) {
      const put = (prop, field, divisor = 100, axis = 0) => {
        if (!prop) return;
        const convert = v => M.round(number(v, axis) * 100 / divisor);
        if (prop.a !== 1) {
          const n = convert(prop.k);
          if (Number.isFinite(n)) target[field] = n;
          return;
        }
        if (!Array.isArray(prop.k)) return;
        for (let i = 0; i < prop.k.length; ++i) {
          const k = prop.k[i];
          const n = convert(k.s ?? prop.k[i - 1]?.e);
          if (!Number.isFinite(n) || !Number.isFinite(k.t)) continue;
          const curve = [number(k.o?.x), number(k.o?.y), number(k.i?.x), number(k.i?.y)];
          const custom = curve.every(Number.isFinite);
          if (++keys > 8000) throw Error('This animation has too many keyframes. Simplify it before importing.');
          M.put(target, field, Math.max(0, ms(k.t) - t0), n, k.h === 1 ? 'hold' : custom ? 'bezier' : 'linear', custom ? curve : null);
        }
      };
      target.x = target.y = target.anchorX = target.anchorY = 0;
      if (ks.p?.s) {
        put(ks.p.x, 'x', w); put(ks.p.y, 'y', h);
      } else {
        put(ks.p, 'x', w); put(ks.p, 'y', h, 1);
      }
      put(ks.a, 'anchorX', w); put(ks.a, 'anchorY', h, 1);
      put(ks.s, 'scale'); put(ks.r || ks.rz, 'rotation'); put(ks.o, 'opacity');
      if (ks.sk?.k || (ks.s?.a === 0 && ks.s.k?.[0] !== ks.s.k?.[1])) warnings.add('skew and nonuniform scale are simplified');
      return target;
    }
    function pathShape(obj) {
      const p = read(obj.ks, {});
      if (!Array.isArray(p.v) || p.v.length < 2) return null;
      if (p.v.length > 500) throw Error('Simplify paths with more than 500 points before importing.');
      const points = [p.v[0]];
      const count = p.c ? p.v.length : p.v.length - 1;
      for (let j = 0; j < count; j++) {
        const next = (j + 1) % p.v.length;
        const from = p.v[j], to = p.v[next];
        const out = p.o?.[j] || [0, 0], into = p.i?.[next] || [0, 0];
        if (out.some(Boolean) || into.some(Boolean)) {
          for (let n = 1; n < 10; ++n) {
            const t = n / 10, u = 1 - t;
            points.push([0, 1].map(a => from[a] * u ** 3 + 3 * (from[a] + out[a]) * t * u ** 2 +
              3 * (to[a] + into[a]) * t ** 2 * u + to[a] * t ** 3));
          }
        }
        points.push(to);
      }
      const xs = points.map(p => p[0]), ys = points.map(p => p[1]);
      const x = Math.min(...xs), y = Math.min(...ys);
      const width = Math.max(1, Math.max(...xs) - x), height = Math.max(1, Math.max(...ys) - y);
      return { shape: 'path', closed: !!p.c, x: x + width / 2, y: y + height / 2, width, height,
        points: points.map(([a, b]) => [M.round((a - x) * 100 / width), M.round((b - y) * 100 / height)]) };
    }
    function shapes(items, t0, depth) {
      if (depth > 8) throw Error('This animation has more than eight nested groups.');
      const list = [];
      const fill = items.find(s => s.ty === 'fl' && !s.hd);
      const stroke = items.find(s => s.ty === 'st' && !s.hd);
      for (const obj of [...items].reverse()) {
        if (obj.hd || ['tr', 'fl', 'st'].includes(obj.ty)) continue;
        count();
        const common = { id: M.id(), name: obj.nm || '' };
        if (obj.ty === 'gr') {
          const layers = shapes(obj.it, t0, depth + 1);
          if (layers.length) list.push(transform({ ...common, type: 'group', layers }, obj.it.find(x => x.ty === 'tr') || {}, t0));
          continue;
        }
        let box;
        if (obj.ty === 'sh') box = pathShape(obj);
        else if (obj.ty === 'rc' || obj.ty === 'el') {
          const [x, y] = read(obj.p, [0, 0]), [width, height] = read(obj.s, [1, 1]);
          box = { x, y, width, height, shape: obj.ty === 'rc' ? 'rect' : 'ellipse' };
        }
        if (!box || ![box.x, box.y, box.width, box.height].every(Number.isFinite)) {
          warnings.add('some paths or effects were skipped');
          continue;
        }
        const edge = Math.max(1, Math.min(box.width, box.height));
        list.push({ ...common, ...box, type: 'shape',
          x: M.round(box.x * 100 / w), y: M.round(box.y * 100 / h),
          width: M.round(box.width * 100 / w), height: M.round(box.height * 100 / h),
          color: fill ? color(read(fill.c, []), read(fill.o, 100)) : '#00000000',
          radius: M.round(read(obj.r, 0) * 100 / edge),
          stroke: stroke ? color(read(stroke.c, []), read(stroke.o, 100)) : '#00000000',
          strokeWidth: stroke ? M.round(read(stroke.w, 1) * 100 / edge) : 0 });
      }
      return list;
    }
    // Bodymovin groups have no clipping plane. Crimson groups do. A centered
    // rectangle commonly starts at (-w/2, -h/2) and a line of type starts above
    // its baseline. Give these groups bounds that enclose their artwork and
    // rebase child positions and the group's anchor in the same coordinate space.
    function fitGroup(group) {
      if (group.type !== 'group' || !group.layers?.length) return;
      const extent = (obj, property) => {
        const track = M.keys(obj, property);
        let min = track[0]?.value ?? M.base(obj, property), max = min;
        for (let i = 1; i < track.length; i++) {
          const a = track[i - 1], b = track[i];
          min = Math.min(min, b.value); max = Math.max(max, b.value);
          if (a.curve) for (const control of [a.curve[1], a.curve[3]]) {
            const v = a.value + control * (b.value - a.value);
            min = Math.min(min, v); max = Math.max(max, v);
          }
        }
        return [min, max];
      };
      let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
      for (const child of group.layers) {
        fitGroup(child);
        const box = M.boxFor(child, 0, w, h);
        const [x1, x2] = extent(child, 'x'), [y1, y2] = extent(child, 'y');
        let dx1 = Infinity, dy1 = Infinity, dx2 = -Infinity, dy2 = -Infinity;
        if (child.keyframes?.some(k => ['rotation', 'scale', 'anchorX', 'anchorY'].includes(k.property))) {
          const radius = (key, size) => Math.max(...extent(child, key).map(a => Math.max(Math.abs(a), Math.abs(100 - a)))) * size / 100;
          dx2 = dy2 = Math.hypot(radius('anchorX', box.width), radius('anchorY', box.height))
            * Math.max(...extent(child, 'scale').map(Math.abs)) / 100;
          dx1 = dy1 = -dx2;
        } else {
          for (const x of [0, box.width]) for (const y of [0, box.height]) {
            const p = M.point(box.matrix, x, y);
            dx1 = Math.min(dx1, p.x - box.pivot.x); dx2 = Math.max(dx2, p.x - box.pivot.x);
            dy1 = Math.min(dy1, p.y - box.pivot.y); dy2 = Math.max(dy2, p.y - box.pivot.y);
          }
        }
        left = Math.min(left, w * x1 / 100 + dx1); right = Math.max(right, w * x2 / 100 + dx2);
        top = Math.min(top, h * y1 / 100 + dy1); bottom = Math.max(bottom, h * y2 / 100 + dy2);
      }
      if (left >= 0 && right <= w && top >= 0 && bottom <= h) return;
      const width = right - left, height = bottom - top;
      if (!(width > 0 && width <= w * 16 && height > 0 && height <= h * 16)) {
        warnings.add('some oversized artwork may be clipped'); return;
      }
      const adjust = (obj, key, ratio, offset = 0) => {
        const convert = n => M.measurement(key, n * ratio - offset);
        obj[key] = convert(M.base(obj, key));
        for (const k of obj.keyframes || []) if (k.property === key) k.value = convert(k.value);
      };
      const sx = w / width, sy = h / height, ox = left * 100 / width, oy = top * 100 / height;
      group.width = M.measurement('width', 100 / sx);
      group.height = M.measurement('height', 100 / sy);
      adjust(group, 'anchorX', sx, ox); adjust(group, 'anchorY', sy, oy);
      for (const child of group.layers) {
        adjust(child, 'x', sx, ox); adjust(child, 'y', sy, oy);
        adjust(child, 'width', sx); adjust(child, 'height', sy);
        if (child.type === 'text') adjust(child, 'fontSize', sy);
      }
    }
    const layers = [];
    for (const layer of [...data.layers].reverse()) {
      if (layer.hd) continue;
      count();
      const t0 = Math.max(0, ms(layer.ip ?? ip));
      const length = Math.min(duration, ms(layer.op ?? op)) - t0;
      if (length <= 0) continue;
      const group = transform({ type: 'group', id: M.id(), name: layer.nm || '', layers: [], start_ms: t0, duration_ms: length }, layer.ks || {}, t0);
      if (layer.parent || layer.masksProperties?.length || layer.ef?.length || layer.ddd) {
        warnings.add('parenting, masks and 3D effects are omitted');
      }
      if (layer.ty === 4) group.layers = shapes(layer.shapes || [], t0, 0);
      else if (layer.ty === 1) {
        group.layers.push({ id: M.id(), type: 'shape', shape: 'rect', color: layer.sc || '#ffffff',
          anchorX: 0, anchorY: 0, x: 0, y: 0, width: (layer.sw || w) * 100 / w, height: (layer.sh || h) * 100 / h });
      } else if (layer.ty === 5) {
        const text = layer.t?.d?.k?.[0]?.s;
        if (text) group.layers.push({ id: M.id(), type: 'text', text: text.t || '', color: color(text.fc),
          align: ['left', 'right', 'center'][text.j] || 'left', font: text.f || '',
          fontSize: text.s * 100 / h, width: 100, height: text.s * 140 / h, anchorX: [0, 100, 50][text.j] || 0,
          anchorY: 80, x: 0, y: 0, padding: 0 });
      } else warnings.add('external assets and precompositions were skipped');
      if (group.layers.length) layers.push(group);
    }
    if (!layers.length) throw Error('No supported vector shapes, solids or text in this animation.');
    layers.forEach(fitGroup);
    const root = { ...M.newLayer('group', start, duration), name: fileName.replace(/\.json$/i, ''), layers,
      width: M.round(Math.min(100, 100 * w / h / aspect)), height: M.round(Math.min(100, 100 * h / w * aspect)) };
    return { layer: root, warnings: [...warnings] };
  }
  return { captions, captionGroups, lottie };
})(typeof module !== 'undefined' ? require('./model.js') : MotionModel);

if (typeof module !== 'undefined') module.exports = MotionImports;
