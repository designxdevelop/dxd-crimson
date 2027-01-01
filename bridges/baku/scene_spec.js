// One data contract for the offline preflights and the Baku build.
// Keep this module independent of bpy, filesystem APIs and host globals.
export const origin = [0, 0, 0];
export const own = (v, k) => Object.prototype.hasOwnProperty.call(v, k);
export function need(ok, path, reason) {
  if (!ok) throw new Error('Baku scene · ' + path + ' ' + reason);
}

export const keyed = (o, k) => o.keys?.some(key => own(key, k));
export function track(o, k, initial) {
  const keys = (o.keys ?? []).filter(a => own(a, k)).map(a => [a.t, a[k]]);
  if (!keys.length || keys[0][0] > 0) keys.unshift([0, initial]);
  return keys;
}
export function trackEase(o, k) {
  const base = o.ease ?? 'smooth';
  const list = (o.keys ?? []).filter(a => own(a, k));
  const out = list.map(a => a.ease ?? a.easing ?? base);
  if (!list.length || list[0].t > 0) out.unshift(base);
  return out;
}

// Validate the complete plan before allocating a single mesh or shader. Unknown
// keys are errors, including keys a different local renderer might understand.
function fields(v, spec, path, required = []) {
  need(v && typeof v === 'object' && !Array.isArray(v) && Object.getPrototypeOf(v) === Object.prototype, path, 'needs an object.');
  for (const key of required) need(own(v, key), path, 'needs ' + key + '.');
  for (const [key, value] of Object.entries(v)) {
    need(own(spec, key), path + '.' + key, 'is unsupported. Use ' + Object.keys(spec).join(', ') + '.');
    spec[key](value, path + '.' + key);
  }
}
const num = (lo, hi) => (n, p) => need(Number.isFinite(n) && n >= lo && n <= hi, p, 'must be ' + lo + '…' + hi + '.');
const int = (lo, hi) => (n, p) => { num(lo, hi)(n, p); need(Number.isInteger(n), p, 'needs an integer.'); };
const flag = (v, p) => need(typeof v === 'boolean', p, 'needs true or false.');
const choice = (...allowed) => (v, p) => need(allowed.includes(v), p, 'must be ' + allowed.join(' or ') + '.');
const list = (min, max, check) => (v, p) => {
  need(Array.isArray(v) && v.length >= min && v.length <= max, p, 'needs ' + (min === max ? min : min + '…' + max) + ' entries.');
  v.forEach((item, i) => check(item, p + '[' + i + ']'));
};
const id = (v, p) => need(typeof v === 'string' && /^[a-zA-Z0-9_.-]{1,60}$/.test(v) && v !== '.' && !v.includes('..'),
  p, 'needs a short, stable ID (letters, digits, . _ -).');
const color = (v, p) => need(typeof v === 'string' && /^#[0-9a-f]{6}$/i.test(v), p, 'needs a #rrggbb colour.');
const seed = int(0, 999999);
const unit = num(0, 1);
const length = num(0.0001, 10000);
const vec = list(3, 3, num(-30000, 30000));
const size = list(3, 3, length);
const scale = list(3, 3, num(0.0001, 100));
const direction = (v, p) => { vec(v, p); need(Math.hypot(...v) > 0.0001, p, 'needs a nonzero direction.'); };
const interval = (v, p) => { list(2, 2, unit)(v, p); need(v[1] > v[0], p, 'needs increasing times.'); };
const cue = (v, p) => {
  list(2, 2, num(-86400, 86400))(v, p);
  need(v[1] - v[0] >= 0.01, p, 'needs increasing start and end times in seconds.');
};
const angle = num(-3600, 3600);
const power = num(0, 100000000);
const points = list(2, 256, vec);
const strength = num(0, 10000);
const transform = { position: vec, rotation: vec, scale };
const optics = { position: vec, target: vec, lens: num(4, 400), focus: length, aperture: num(0.1, 128), roll: angle };
const illumination = { position: vec, target: vec, power, color };

function motion(channels) {
  const ease = choice('smooth', 'linear', 'hold');
  return {
    ease,
    keys(keys, path) {
      let previous = -1;
      list(1, 32, (k, p) => {
        fields(k, { t: unit, ease, easing: ease, ...channels }, p, ['t']);
        need(k.t > previous, p, 'needs increasing key times.');
        need(Object.keys(k).some(key => key !== 't' && key !== 'ease' && key !== 'easing'), p, 'must change at least one property.');
        previous = k.t;
      })(keys, path);
    },
  };
}

const lens = {
  ...optics, ...motion(optics), sensor: num(4, 100),
  shake: num(0, 10), clear: num(0, 1000), above: flag, ortho: length, subject: id, protect: flag,
  fit: num(0.2, 0.95),
};
const displacement = num(-0.25, 0.25);
// Surface weights may come from tracks, maps and then ordered masks.
const surfaceWeights = {
  roughness: unit, metallic: unit, transmission: unit, coat: unit, coatRoughness: unit,
  sheen: unit, subsurface: unit, anisotropy: unit, alpha: unit,
};
const coating = {
  type: choice('noise', 'wave', 'cell', 'edge', 'gradient', 'facing', 'light', 'cavity', 'random'),
  blend: choice('mix', 'multiply', 'screen', 'add', 'overlay', 'difference', 'darken', 'lighten'),
  opacity: unit, bands: int(2, 256),
  range: list(2, 2, num(-10000, 10000)),
};
const coordinates = {
  space: choice('generated', 'object', 'world'), scale: num(0.0001, 10000), stretch: vec,
  offset: vec, flow: vec,
};
const pattern = { detail: num(0, 15), distortion: num(-100, 100) };
const axis = choice('X', 'Y', 'Z');
const masks = {
  facing: {}, light: { direction }, cavity: { distance: num(0.0001, 100), local: flag }, random: {},
  cell: coordinates, edge: coordinates,
  gradient: { ...coordinates, axis }, wave: { ...coordinates, ...pattern, axis },
  noise: { ...coordinates, ...pattern },
};

// UVs use the first two coordinates. Accept a neutral third component so a
// material patch can keep its existing transform without discarding a value.
function uvTransform(check, z) {
  return (value, path) => {
    list(2, 3, check)(value, path);
    need(value.length === 2 || value[2] === z, path, 'uses [u,v] for UV projection. Omit Z or set it to ' + z + '.');
  };
}
// Stock sources have their own namespace. Neither a project filename nor
// a path supplied by a writer is ever used to look up a bundled image.
// Tile is the measured scan width in metres. Bump is in scene units.
// Mean is the linear Rec.709 luminance of the bundled sRGB albedo.
export const scans = new Map([
  ['dark_rock', { name: 'dark_rock', mean: 0.01256, resolution: '2k' }],
  ['scan:walnut', { name: 'walnut_veneer', mean: 0.16199, tile: 1.8, bump: 0.00085, relief: 0.6 }],
  ['scan:jute', { name: 'hessian_230', mean: 0.20839, tile: 0.3, bump: 0.00065, relief: 0.8 }],
  ['scan:plaster', { name: 'white_rough_plaster', mean: 0.48999, tile: 1, bump: 0.0025, relief: 0.68 }],
  ['scan:steel', { name: 'metal_plate_02', mean: 0.07055, tile: 2, bump: 0.0025, relief: 0.66, metal: true }],
  ['scan:soil', { name: 'forrest_ground_03', mean: 0.247, tile: 2, bump: 0.011, relief: 0.75 }],
  ['scan:shore', { name: 'rock_3', mean: 0.13764, resolution: '2k', tile: 1.5, bump: 0.006, relief: 0.78 }],
  ['scan:ochre', { name: 'rock_06', mean: 0.15524, tile: 1.5, bump: 0.01, relief: 0.82 }],
]);

// These describe interfaces and the medium inside them, independently of
// reflectance. Distances in the submitted scene are always in metres.
function closedInterior(o) {
  if (!o) return false;
  if (['box', 'sphere', 'torus', 'cylinder'].includes(o.type)) return true;
  if (o.type === 'lathe') return o.profile[0][0] === 0 && o.profile[o.profile.length - 1][0] === 0;
  if (o.type !== 'mesh') return false;
  // Every directed edge must have exactly one opposite. Closed shells can
  // include a separate, oppositely wound cavity.
  const edges = new Set();
  for (const face of o.faces) for (let i = 0; i < face.length; i++) {
    const a = face[i], b = face[(i + 1) % face.length];
    if (a === b || edges.has(a + ':' + b)) return false;
    edges.add(a + ':' + b);
  }
  for (const e of edges) {
    const [a, b] = e.split(':');
    if (!edges.has(b + ':' + a)) return false;
  }
  return true;
}

function grain(v, p) {
  fields(v, {
    size: num(0.00001, 100), aspect: num(1, 300), axis: direction, rings: flag,
    height: num(-0.1, 0.1), roughness: unit, contrast: unit,
  }, p, ['size']);
  need(v.height || v.roughness || v.contrast, p, 'needs height, roughness or contrast variation.');
}

function material(m, path) {
  const type = m?.type ?? 'surface';
  const attrs = { id, type: choice('surface', 'unlit', 'volume'), color };
  if (type === 'volume') {
    fields(m, { ...attrs, density: num(0.000001, 20), anisotropy: num(-0.99, 0.99) }, path, ['id', 'density']);
    return;
  }
  const lit = type === 'surface' ? surfaceWeights : {};
  fields(m, {
    ...attrs, ...motion({ color, strength, ...lit }), strength, ...lit,
    ...(type === 'surface' ? {
      ior: num(1, 5), emission: color, grain,
      absorption: (v, p) => fields(v, { color, distance: length }, p, ['color', 'distance']),
      thinFilm: (v, p) => fields(v, { nm: num(1, 2000), ior: num(1, 4) }, p, ['nm']),
      coatIor: num(1, 5), coatTint: color, sheenTint: color, sheenRoughness: unit,
      subsurfaceScale: num(0.000001, 100), subsurfaceRadius: size,
    } : {}),
    texture: (t, p) => fields(t, {
      source: (v, k) => need(scans.has(v) || (typeof v === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(v)), k,
        'needs a surface ID, artwork or a bundled scan. Paths and URLs cannot be used.'),
      projection: choice('triplanar', 'uv'), matchColor: flag, scale: num(0.001, 1000), tile: num(0.001, 10000), turn: angle, amount: unit,
      stretch: t?.projection === 'uv' ? uvTransform(num(0.0001, 100), 1) : scale,
      offset: t?.projection === 'uv' ? uvTransform(num(-30000, 30000), 0) : vec,
      ...(type === 'surface' ? { relief: num(0, 3), height: displacement, displace: displacement } : {}),
    }, p, ['source']),
    layers: list(1, 6, (l, p) => {
      const spatial = ['noise', 'wave', 'cell', 'edge', 'gradient'].includes(l?.type);
      const relief = type === 'surface' && spatial ? { displace: displacement } : {};
      const bump = type === 'surface' && !['random', 'cavity'].includes(l?.type) ? { bump: num(-10, 10) } : {};
      const channels = { ...lit, ...bump, ...relief, color, strength };
      // A complete finish has its own parameters, including normals and
      // animation. Mixing it with single-channel overrides is ambiguous.
      const writes = l?.material !== undefined ? { material: id } : channels;
      fields(l, { ...coating, ...writes, ...(own(masks, l?.type) ? masks[l.type] : {}) }, p, ['type']);
      need(Object.keys(writes).some(k => own(l, k)), p, 'needs a colour, a strength, a surface channel or a material.');
      need(!l.blend || l.color, p, 'needs a colour to blend.');
      if (l.range) need(l.range[0] !== l.range[1], p, 'needs two distinct range values.');
    }),
  }, path, ['id']);
}

// Longitude of each image's key light, measured east of the centre of
// its equirectangular frame. Custom panoramas use their centre meridian.
export const panoramaLights = new Map([
  ['studio_window', { file: 'studio_window.hdr', longitude: 54 }],
  ['coastal_dusk', { file: 'coastal_dusk.hdr', longitude: 60 }],
]);

function checkPanorama(env, params) {
  const p = env.panorama;
  if (!p) return;
  need(!env.sky, 'environment.panorama', 'cannot combine with sky. Clear the inherited sky with "sky":null.');
  need(!p.visible || !['color', 'zenith', 'strength'].some(k => own(env, k)), 'environment.panorama',
    'shows the panorama. Clear environment color, zenith and strength with null, or set visible to false.');
  need(panoramaLights.has(p.source) || (Array.isArray(params.panoramas) && params.panoramas.includes(p.source)),
    'environment.panorama.source', 'needs an imported panorama named ' + p.source + ', studio_window or coastal_dusk.');
}

const atmosphere = {
  color, zenith: color, strength, time: num(-86400, 86400),
  panorama: (v, p) => fields(v, {
    source: (s, k) => need(typeof s === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(s), k,
      'needs a panorama ID. Paths and URLs cannot be used.'),
    strength: num(0, 100), turn: angle, visible: flag,
  }, p, ['source']),
  sky: (v, p) => fields(v, {
    sun: num(-10, 90), turn: angle, strength: num(0.00001, 100), clouds: unit, cloudScale: num(0.01, 100),
    drift: num(-1, 1), dust: num(0, 10), haze: num(0, 1), seed, disc: flag,
  }, p),
  land: (v, p) => fields(v, {
    kind: choice('peaks', 'dunes'), along: num(1, 320), ...(v?.material ? { material: id } : { color }),
    ...(v?.kind === 'peaks' ? { seed: int(1, 4), ...(!v?.material ? { snow: unit } : {}), lake: num(0, 1000) }
      : { seed, height: num(0.01, 1000), scale: num(0.1, 1000), turn: angle, ripples: unit }),
  }, p, ['kind']),
  sea: (v, p) => fields(v, {
    swell: num(0.001, 30), wind: num(0.75, 40), turn: angle,
    ...(v?.material ? { material: id } : { foam: unit, ...(v?.foam === 0 ? {} : { foamColor: color }), color, crest: color }),
    along: num(1, 320), speed: num(0, 10), seed,
  }, p),
};
function bounds(lo, hi) {
  return (value, path) => {
    list(2, 2, num(lo, hi))(value, path);
    need(value[0] < value[1], path, 'needs an increasing pair.');
  };
}
function stops(values, path) {
  let last = -1;
  list(2, 16, (v, k) => {
    need(Array.isArray(v) && v.length === 2, k, 'needs [position, color].');
    unit(v[0], k);
    color(v[1], k);
    need(v[0] - last > 0.000001, k, 'needs increasing stop positions.');
    last = v[0];
  })(values, path);
}
const operations = {
  grade: { slope: list(3, 3, num(0, 4)), offset: list(3, 3, num(-1, 1)), power: list(3, 3, num(0.1, 4)),
    saturation: num(0, 2), hue: num(-180, 180) },
  palette: { stops, range: bounds(0, 100), interpolation: choice('linear', 'step', 'smooth') },
  posterize: { levels: int(2, 256) },
  ink: { color, range: bounds(0, 100) },
  vignette: { stops: num(-6, 6), center: list(2, 2, unit), range: bounds(0, 2) },
  grain: { amount: unit, size: num(0.5, 32), still: flag, seed },
};
function pass(v, path) {
  const key = v?.type;
  need(typeof key === 'string' && own(operations, key), path, 'needs grade, palette, posterize, ink, vignette or grain.');
  const required = { palette: 'stops', posterize: 'levels', ink: 'color', vignette: 'stops', grain: 'amount' }[key];
  fields(v, { type: choice(key), mix: unit, ...operations[key] }, path, required ? [required] : []);
  need(Object.keys(operations[key]).some(k => own(v, k)), path, 'needs a finishing control.');
}

const finish = {
  distortion: num(-0.4, 0.4), passes: list(1, 8, pass),
  view: choice('AgX', 'Standard'), exposure: num(-20, 20), contrast: num(0.1, 4),
  bloom: num(0, 10), threshold: num(0, 1000), fringe: num(0, 1), shutter: num(0, 2),
  meter: (v, p) => fields(v, { at: unit, range: interval, limit: num(0.01, 2) }, p, ['range']),
};
const repeat = (v, p) => fields(v, {
  count: int(2, 96), offset: vec, rotation: vec, pivot: vec, jitter: vec, seed,
  variation: num(0, 0.95),
}, p, ['count']);
const motionHz = 120, maxContacts = 64;
const radians = Math.PI / 180;
const velocity = list(3, 3, num(-100, 100));
function physics(v, p) {
  fields(v, {
    start: num(-3600, 604800), duration: num(0.05, 60), stagger: num(0, 120),
    velocity, wind: velocity, scatter: list(3, 3, num(0, 100)),
    gravity: num(-100, 100), drag: num(0, 100), mass: num(0.001, 1000),
    spin: list(3, 3, angle), flutter: list(3, 3, num(0, 180)), sway: list(2, 2, num(0, 10)),
    frequency: num(0.02, 10), ground: num(-30000, 30000), radius: num(0, 1000),
    restitution: num(0, 0.9), friction: unit, slide: num(0, 5),
  }, p);
  need(!v.wind || v.drag > 0, p + '.wind', 'needs positive drag to carry the body.');
  need(!v.frequency || v.flutter?.some(Boolean) || v.sway?.some(Boolean),
    p + '.frequency', 'needs flutter or sway.');
  if (own(v, 'ground')) {
    need((v.gravity ?? 9.81) > (v.wind?.[2] ?? 0) * (v.drag ?? 0) / (v.mass ?? 1),
      p + '.ground', 'needs net downward acceleration. Omit ground for free flight.');
  } else {
    for (const k of ['radius', 'restitution', 'friction', 'slide'])
      need(!own(v, k), p + '.' + k, 'needs physics.ground in metres.');
  }
}
const segments = int(3, 128);
const flutes = (v, p) => fields(v, {
  count: int(2, 72), depth: num(0.0001, 0.4), twist: num(-360, 360),
  phase: num(-360, 360), crest: num(0.25, 8), weights: list(2, 80, unit),
}, p, ['count', 'depth']);

// Keep an even number of edges per flute, so every crest and valley survives
// the draft. Rotate the rings themselves to follow the helix. Straight sides
// can span the entire vessel, so a twist also needs longitudinal samples.
// Cost and construction must use the same subdivisions, including inside walls.
export function fluteLayout(o, draft = false) {
  const { count, depth, twist = 0, phase = 0, weights } = o.flutes;
  const samples = 2 * Math.ceil((o.segments ?? (draft ? 32 : 72)) / (2 * count));
  const n = count * Math.max(draft ? 8 : 12, samples);
  const z = o.profile.map(row => row[1]);
  const floor = Math.min(...z);
  const height = Math.max(...z) - floor;
  const rows = o.profile.map(([r, h], i) => {
    const turn = height ? twist * ((h - floor) / height) : 0;
    const angle = (phase + turn) * Math.PI / 180;
    const relief = r * depth * (weights?.[i] ?? 1);
    const sweep = i && height ? Math.abs(twist * ((h - z[i - 1]) / height)) : 0;
    return { r, h, angle, relief, steps: Math.max(1, Math.ceil(sweep * Math.max(1 / 6, count / 180))) };
  });
  return { n, rows };
}
const bevel = num(0, 100);
// One line of literal set dressing. Count Unicode code points, so a
// supplementary-plane character occupies one of the 160 positions.
const inscription = (v, p) => need(typeof v === 'string' && v.length <= 320 &&
  v.trim() && Array.from(v).length <= 160 && !/[\p{C}\p{Zl}\p{Zp}]/u.test(v),
  p, 'needs a nonblank line of 1–160 printable Unicode characters.');
const bend = num(-360, 360);
const subdivide = int(0, 8);
const strand = { material: id, repeat, smooth: flag, bend, bendAxis: axis, physics };
const shape = { ...strand, subdivide };
const geometry = {
  group: { physics }, instance: { source: id, repeat, physics },
  model: {
    asset: (v, p) => need(typeof v === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$/.test(v), p,
      'needs an imported model ID. Paths and URLs cannot be used.'),
    span: length, origin: choice('base', 'center', 'source'), repeat, physics, material: id,
    finishes: list(0, 256, (v, p) => fields(v, { slot: int(0, 255), material: id }, p, ['slot', 'material'])),
  },
  box: { material: id, size, bevel, repeat, physics, subdivide },
  sphere: { ...shape, size, segments }, cylinder: { ...shape, size, segments, bevel },
  torus: { ...shape, radius: length, tube: length, segments },
  lathe: { ...shape, profile: list(2, 80, list(2, 2, num(-10000, 10000))), segments, flutes },
  mesh: { ...shape, vertices: list(3, 4096, vec), faces: list(1, 4096, list(3, 32, int(0, 4095))),
    uv: list(3, 4096, list(2, 2, num(-10000, 10000))) },
  curve: { ...strand, points, radius: length, closed: flag, draw: unit, taper: list(2, 256, num(0.001, 10)) },
  stone: { material: id, size, color, wear: num(0, 3), relief: unit, round: unit, step: num(0.02, 20), seed, physics,
    form: choice('block', 'boulder') },
  liquid: { material: id, size: num(0.1, 100), drops: int(1, 32), speed: num(0, 10), seed },
  letters: { material: id, text: inscription, height: length, depth: length, bevel, spacing: num(0.2, 5) },
};
const special = {
  columns: { points: list(1, 32, vec), height: length, radius: length, broken: list(0, 8, int(0, 31)), wear: num(0, 3), color, seed },
  steps: { position: vec, count: int(1, 96), width: length, rise: length, run: length, turn: angle, color },
  screen: { position: vec, width: length, turn: angle, bright: strength },
  opening: { position: vec, width: length, height: length, turn: angle, depth: length, spill: strength },
  moon: { size: num(0.01, 60), up: num(-80, 80), turn: angle, color, bright: strength, full: unit, broken: unit, glow: color, wakes: interval, seed, cue },
  spark: { points: list(2, 16, vec), during: interval, size: length, color, tail: num(0, 10), rush: num(0.1, 10), cue },
  birds: { count: int(1, 64), from: vec, to: vec, spread: length, size: length, color, seed, cue },
  drift: { kind: choice('snow', 'sand', 'embers', 'seeds'), count: int(1, 40000), along: num(-1000, 1000),
    from: num(-1000, 1000), wide: length, tall: length, wind: list(2, 2, num(-100, 100)), seed,
    color, size: length, fall: num(-100, 100), glow: strength },
};
const essentials = {
  model: ['asset'], instance: ['source'], box: ['size'], sphere: ['size'], cylinder: ['size'], torus: ['radius', 'tube'],
  lathe: ['profile'], mesh: ['vertices', 'faces'], curve: ['points', 'radius'], stone: ['size'],
  columns: ['points'], spark: ['points'],
};

const pathSwitches = (v, k, object = false) => {
  fields(v, {
    diffuse: flag, glossy: flag, transmission: flag, volume: flag,
    ...(object ? { camera: flag, shadow: flag } : {}),
  }, k);
  need(Object.keys(v).length > 0, k, 'choose at least one light path.');
};

function object(o, p) {
  const type = o?.type;
  need(typeof type === 'string' && (own(geometry, type) || own(special, type)), p, 'needs a supported Baku object type. See SCENE.md.');
  const channels = type === 'curve' ? { ...transform, bend, draw: unit }
    : geometry[type]?.bend ? { ...transform, bend } : transform;
  const options = own(geometry, type)
    ? { ...transform, ...motion(channels), parent: id, ground: flag, ...geometry[type] }
    : special[type];
  const cards = ['box', 'sphere', 'torus', 'cylinder', 'mesh', 'lathe', 'curve', 'letters'];
  if (cards.includes(type)) options.rays = (v, k) => pathSwitches(v, k, true);
  fields(o, { id, type: id, ...options }, p, ['id', 'type', ...(essentials[type] ?? [])]);
  if (o.uv) need(o.uv.length === o.vertices.length, p + '.uv', 'needs one [u,v] pair per vertex. Split vertices at seams.');
  if (type === 'mesh') for (const face of o.faces) {
    need(new Set(face).size === face.length && face.every(i => i < o.vertices.length), p, 'needs valid, distinct vertex indices for every face.');
    const delta = i => o.vertices[i].map((v, k) => v - o.vertices[face[0]][k]);
    const [a, b, c] = delta(face[1]);
    need(face.slice(2).some(i => {
      const [x, y, z] = delta(i);
      return Math.hypot(b * z - c * y, c * x - a * z, a * y - b * x) > 0;
    }), p, 'contains a face with zero area. Separate the vertices.');
  }
  if (type === 'lathe') {
    need(o.profile.every(([r]) => r >= 0) && o.profile.some(([r]) => r > 0), p, 'needs nonnegative profile radii with at least one above zero.');
    need(o.profile.every(([r, h], i) => !i || r !== o.profile[i - 1][0] || h !== o.profile[i - 1][1]),
      p + '.profile', 'contains repeated consecutive points. Use distinct positions.');
    if (o.flutes) {
      const { weights, twist } = o.flutes;
      need(!weights || (weights.length === o.profile.length && weights.some((w, i) => w > 0 && o.profile[i][0] > 0)),
        p + '.flutes.weights', 'needs one weight per profile point and a nonzero weight on a nonzero radius.');
      need(!twist || o.profile.some(row => row[1] !== o.profile[0][1]), p + '.flutes.twist', 'needs a profile with height.');
      const { rows } = fluteLayout(o);
      for (let i = 1; i < rows.length; i++) {
        const a = rows[i - 1], b = rows[i];
        if (a.h === b.h) need((b.r - a.r) * (b.r + b.relief - a.r - a.relief) > 0,
          p + '.flutes.weights', 'would fold a horizontal rim through itself. Reduce the depth or match the adjacent weights.');
      }
    }
  }
  if (type === 'torus') need(o.radius > o.tube, p, 'needs a radius larger than its tube.');
  if (type === 'cylinder' && o.bevel) need(2 * o.bevel < Math.min(...o.size), p + '.bevel',
    'needs to be smaller than half the shortest cylinder dimension.');
  if (type === 'curve' && o.closed) need(o.points.length >= 3, p, 'a loop needs at least three points.');
  if (type === 'curve' && o.closed) need(!own(o, 'draw') && !keyed(o, 'draw'), p + '.draw',
    'needs an open curve. Repeat the first point at the end to draw a loop.');
  if (type === 'curve' && o.taper) need(o.taper.length === o.points.length, p, 'needs one taper multiplier per point.');
  if (type === 'spark' || type === 'curve') {
    need(o.points.every((v, i) => !i || v.some((n, k) => n !== o.points[i - 1][k])), p,
      'contains repeated consecutive points. Use distinct positions.');
  }
  if (type === 'stone') need(!o.material || !o.color, p, 'takes a material or a stone colour.');
  if (type === 'columns') need(!o.broken || o.broken.every(i => i < o.points.length), p, 'has no column at a requested broken index.');
  if (type === 'drift') need((o.along ?? 90) > (o.from ?? -10), p, 'needs along greater than from.');
  if (o.cue) need(!o.wakes && !o.during, p, 'choose cue in set seconds or shot-relative times.');
  if (type === 'moon' && (o.wakes || o.glow || o.cue)) need(o.broken, p, 'a glowing chasm needs broken above zero.');
  if (o.bendAxis) need(own(o, 'bend') || keyed(o, 'bend'), p, 'needs a bend amount in degrees.');
  if (o.ground) need(!o.parent && !keyed(o, 'position'), p, 'ground placement needs a fixed world-space position.');
  if (o.physics) {
    need(!o.parent && !o.keys && !o.ease && !o.ground, p + '.physics',
      'requires a root without keys, ease or terrain placement. Animate children instead.');
    need(o.repeat || (!own(o.physics, 'stagger') && !o.physics.scatter), p + '.physics',
      'needs repeat for stagger or scatter.');
  }
  if (o.repeat) {
    need(!o.keys, p, 'use an animated parent for repeated elements.');
    need(o.repeat.offset || o.repeat.rotation || o.repeat.jitter || o.physics?.stagger || o.physics?.scatter?.some(Boolean),
      p, 'repeats need a displacement, jitter, rotation or varied launch.');
    need(!o.repeat.pivot || o.repeat.rotation, p, 'a pivot needs rotation.');
  }
}

function light(o, p) {
  const channels = { ...illumination };
  if (o?.type === 'point') delete channels.target;
  fields(o, {
    id, type: choice('area', 'point', 'spot', 'sun'), ...channels, ...motion(channels),
    rays: (v, k) => pathSwitches(v, k),
    size: o?.type === 'sun' ? num(0, 180) : num(0.001, 10000),
    ...(o?.type === 'area' ? { height: num(0.001, 10000), round: flag, spread: num(0.1, 180) } : {}),
    ...(o?.type === 'spot' ? { cone: num(1, 179), blend: unit } : {}),
  }, p, ['id', 'type', 'position', 'power']);
  if (o.type !== 'point') checkAim(o, p);
}

function checkAim(o, p, epsilon = 0) {
  const from = track(o, 'position', o.position), to = track(o, 'target', o.target ?? origin);
  const separate = (a, b) => need(Math.hypot(...a.map((v, i) => v - b[i])) > epsilon,
    p, 'meets its target. Separate target and position.');
  // Sparse channels can be in motion at another channel's key. Test only
  // pairs which are explicitly specified or held at this time.
  for (const [t, v] of from) {
    const at = to.find(([u]) => u === t);
    if (at) separate(v, at[1]);
    else if (t > to[to.length - 1][0]) separate(v, to[to.length - 1][1]);
  }
  for (const [t, v] of to) if (t > from[from.length - 1][0]) separate(v, from[from.length - 1][1]);
}

export const cylinderRows = (o, n) => own(o, 'bend') || keyed(o, 'bend') ? Math.ceil(n / 2) : 1;
export const rimSteps = draft => draft ? 3 : 6;

// Project the rest shape onto world Z. This support distance is invariant
// under yaw. An arbitrary rolling shape needs an artist-supplied envelope.
function contact(o, source, at, angles, scale, index) {
  const p = o.physics, path = o.id + '.physics';
  if (!own(p, 'ground')) return {};
  const [x, y] = angles;
  const [a, b, c] = [-Math.sin(y), Math.sin(x) * Math.cos(y), Math.cos(x) * Math.cos(y)]
    .map((v, i) => v * scale[i]);
  const half = source.size?.map(v => v / 2);
  const round = source.type === 'sphere' && half.every((v, i) =>
    Math.abs(v * scale[i] - half[0] * scale[0]) < 1e-7) && !source.bend;
  let base, reach;
  if (own(p, 'radius')) {
    base = reach = p.radius * Math.max(...scale);
  } else {
    need(!source.bend && (round || (!p.spin?.[0] && !p.spin?.[1])),
      path + '.radius', 'is required for bent or tumbling shapes on a plane.');
    const radial = Math.hypot(a, b), norm = Math.hypot(a, b, c);
    const r = source.bevel ?? 0;
    const dotZ = ([u,v,w]) => a*u + b*v + c*w;
    switch (source.type) {
      case 'box': {
        const cut = Math.min(r, ...half);
        base = [a,b,c].reduce((sum, v, i) => sum + Math.abs(v) * (half[i] - cut), 0) + cut * norm;
        break;
      }
      case 'sphere': base = Math.hypot(a * half[0], b * half[1], c * half[2]); break;
      case 'cylinder': {
        const side = Math.hypot(a * half[0], b * half[1]), lip = r / Math.min(half[0], half[1]);
        base = side * (1 - lip) + Math.abs(c) * (half[2] - r) + Math.hypot(side * lip, c * r);
        break;
      }
      case 'torus':
        base = source.radius * radial + source.tube * norm;
        reach = source.radius + source.tube;
        break;
      case 'lathe': {
        // The crests bound the surface even as a fluted object turns.
        const profile = source.flutes
          ? fluteLayout(source).rows.map(row => [row.r + row.relief, row.h]) : source.profile;
        base = Math.max(...profile.map(([radius,z]) => radius * radial - z * c));
        reach = Math.max(...profile.map(v => Math.hypot(...v)));
        break;
      }
      case 'mesh':
        base = Math.max(...source.vertices.map(v => -dotZ(v)));
        reach = Math.max(...source.vertices.map(v => Math.hypot(...v)));
        break;
      default: need(false, path + '.radius', 'is required for contact with a ' + source.type + '.');
    }
    reach = round ? 0 : (reach ?? Math.hypot(...half)) * Math.max(...scale);
  }
  const floor = p.ground + base;
  // Repeated copies can be pushed under the plane by vertical jitter or
  // rotation. They rest on the plane; the authored base object stays strict.
  if (!index) need(at[2] >= floor - 1e-6, path,
    'copy ' + index + ' starts below the plane. Raise position.z or reduce spread.');
  return { floor, reach };
}

// Integrals of exponential decay. The series avoids cancellation near zero.
function coefficients(k, dt) {
  const x = k * dt;
  if (x < 1e-4) return [dt * (1 - x/2 + x*x/6), dt*dt * (0.5 - x/6 + x*x/24)];
  const a = -Math.expm1(-x) / k;
  return [a, (dt - a) / k];
}
function smooth(t) {
  t = Math.min(1, Math.max(0, t));
  return t*t * (3 - 2*t);
}

// Solve impacts once. Evaluation is pure and random-access, including when
// scrubbing backwards, resuming a partial take or switching cameras.
export function trajectory(o, source, position, angles, scale, index, random) {
  const p = o.physics;
  const { floor, reach = 0 } = contact(o, source, position, angles, scale, index);
  if (floor !== undefined && index > 0 && position[2] < floor) position = [position[0], position[1], floor];
  const start = (p.start ?? 0) + index * (p.stagger ?? 0);
  const duration = p.duration ?? 4, drag = (p.drag ?? 0) / (p.mass ?? 1);
  const acceleration = (p.wind ?? origin).map((v, i) => drag * v - (i === 2 ? p.gravity ?? 9.81 : 0));
  const spin = (p.spin ?? origin).map(v => v * radians);
  const flutter = (p.flutter ?? origin).map(v => v * radians);
  const tilt = reach * (flutter[0] + flutter[1]);
  const phase = origin.map(() => 2 * Math.PI * random());
  const initial = (p.velocity ?? origin).map((v, i) => v + (index && p.scatter ? (2*random() - 1) * p.scatter[i] : 0));
  const slide = p.slide ?? 0.15, retain = 1 - (p.friction ?? 0.25);
  const arcs = [{ time: 0, position, velocity: initial, turn: 0, rate: 1 }];
  let rest = Infinity;
  for (let hit = 0; floor !== undefined && hit < maxContacts; hit++) {
    const arc = arcs[arcs.length - 1];
    const gap = dt => {
      const [a,b] = coefficients(drag, dt);
      return Math.max(0, arc.position[2] - floor) + arc.velocity[2] * a + acceleration[2] * b;
    };
    let lo = 0, hi = duration - arc.time;
    if (gap(hi) > 0) break;
    // Net acceleration points down. Even an upward launch from the plane
    // has exactly one descending crossing, including under linear drag.
    if (arc.position[2] <= floor && arc.velocity[2] <= 0) hi = 0;
    else for (let i = 0; i < 48; i++) {
      const mid = (lo + hi) / 2;
      if (gap(mid) > 0) lo = mid;
      else hi = mid;
    }
    const [a,b] = coefficients(drag, hi);
    const landed = arc.position.map((v,i) => v + arc.velocity[i] * a + acceleration[i] * b);
    landed[2] = floor;
    const v = arc.velocity.map((u,i) => u * Math.exp(-drag * hi) + acceleration[i] * a);
    let rise = Math.max(0, -v[2] * (p.restitution ?? 0.25));
    if (rise * rise < -0.002 * acceleration[2] || hit + 1 === maxContacts) {
      rise = 0; // Settle sub-millimetre hops.
      rest = arc.time + hi;
    }
    arcs.push({ time: arc.time + hi, position: landed, velocity: [v[0] * retain, v[1] * retain, rise],
      turn: arc.turn + hi * arc.rate, rate: arc.rate * retain });
    if (!rise) break;
  }
  const end = Math.min(duration, rest + slide);
  function pose(t) {
    let i = arcs.length - 1;
    while (i && t < arcs[i].time) --i;
    const arc = arcs[i], dt = t - arc.time;
    // Constant braking after the last impact, with an exact stop.
    const turn = t < rest ? dt : slide ? dt * (1 - dt / (2 * slide)) : 0;
    const [a,b] = t < rest ? coefficients(drag, dt) : [turn, 0];
    const pos = arc.position.map((v,k) => v + arc.velocity[k]*a + acceleration[k]*b);
    if (floor !== undefined) pos[2] = Math.max(floor, pos[2]);
    const rot = angles.map((v,k) => v + spin[k] * (arc.turn + turn * arc.rate));
    if (!i && (p.sway || p.flutter)) {
      const hz = p.frequency ?? 1.5;
      const amp = smooth(4 * t * hz) * (arcs[1] ? smooth(4 * (arcs[1].time - t) * hz) : 1);
      // Limit tilt near contact so a thin leaf's corners cannot tunnel.
      const safe = tilt ? Math.min(amp, (pos[2] - floor) / tilt) : amp;
      for (let k = 0; k < 3; k++) {
        const theta = 2 * Math.PI * hz * t * [1, 0.73, 1.27][k] + phase[k];
        rot[k] += flutter[k] * Math.sin(theta) * (k < 2 ? safe : amp);
        if (p.sway && k < 2) pos[k] += p.sway[k] * amp * Math.cos(theta);
      }
    }
    return [...pos, ...rot];
  }
  const at = seconds => pose(Math.max(0, Math.min(end, seconds - start)));
  function samples(elapsed, frames, fps) {
    // A launch-anchored grid plus exact impacts keeps cuts in phase. Pad
    // both sides for the longest shutter. Static holds need no keyframes.
    const begin = elapsed - start;
    const first = Math.max(0, Math.floor((begin - 1/fps) * motionHz));
    const last = Math.min(Math.ceil(end * motionHz), Math.ceil((begin + frames/fps) * motionHz));
    if (first > last || first > end * motionHz) return [[1, ...at(elapsed)]];
    const times = new Set();
    for (let i = first; i <= last && i / motionHz <= end; i++) times.add(i / motionHz);
    for (const t of [...arcs.map(arc => arc.time), end]) {
      if (first <= t * motionHz && t * motionHz <= last && t <= end) {
        const nearest = Math.round(t * motionHz) / motionHz;
        if (Math.abs(t - nearest) < 1e-7) times.delete(nearest);
        times.add(t);
      }
    }
    // Native time keys are floats. For an exact float32 tie keep contact.
    const result = [];
    for (const t of [...times].sort((a,b) => a-b)) {
      const frame = Math.fround(1 + (t - begin) * fps), row = [frame, ...pose(t)];
      const prior = result[result.length - 1];
      if (prior?.[0] !== frame) result.push(row);
      else if (row[3] < prior[3]) result[result.length - 1] = row;
    }
    return result;
  }
  return { at, samples };
}

// The input budget protects mesh uploads. A second estimate also counts the
// scene Cycles has to evaluate after links, bevels and group expansion.
// Keep quarried blocks and graphic or optically exotic surfaces procedural.
// A caller may explicitly combine the scanned form with any authored material.
export function usesBoulder(o, m) {
  if (o.type !== 'stone') return false;
  if (o.form) return o.form === 'boulder';
  return o.wear >= 0.75 && (o.round ?? 0.16) <= 0.45 && (o.relief ?? (m ? 0 : 0.7)) > 0 &&
    !o.physics && (m?.type ?? 'surface') === 'surface' && !m?.metallic && !m?.transmission &&
    !m?.emission && !m?.strength && !m?.sheen && !m?.subsurface && (m?.alpha ?? 1) === 1 &&
    !m?.layers?.some(l => !l.material && (l.bands || l.type === 'light' || l.type === 'facing'));
}

function checkTexture(m, params) {
  const t = m.texture, path = m.id + '.texture';
  if (own(t, 'tile')) {
    need(t.projection !== 'uv', path + '.tile', 'requires triplanar projection. UV maps use their authored dimensions.');
    need(!own(t, 'scale'), path + '.tile', 'is a repeat distance in metres. Omit scale or remove tile.');
  }
  const asset = t.source;
  if (t.matchColor) {
    need(scans.has(asset), path + '.matchColor', 'requires a calibrated surface scan.');
    need(m.color || keyed(m, 'color'), path + '.matchColor', 'needs a material tint to match.');
  }
  const channels = scans.has(asset) ? { color: true, normal: true, roughness: true, height: true, ao: true }
    : asset === 'artwork' ? (params.image_path && { color: true })
    : params.surfaces && own(params.surfaces, asset) && params.surfaces[asset];
  need(channels, path, asset === 'artwork' ? 'needs artwork on this shot.' : 'needs an imported surface named ' + asset + '.');
  if (own(t, 'relief')) need(channels.normal, path + '.relief', 'needs a normal map.');
  if (own(t, 'height')) need(channels.height, path + '.height', 'needs a height map.');
  if (own(t, 'displace')) need(channels.height, path + '.displace', 'needs a height map.');
  if (m.type === 'unlit') need(channels.color, path, 'needs a color map for an unlit material.');
}

// Native import computed these counts from a verified, self-contained GLB.
// Preflight sees counts and slot numbers. Only the render job gets a local path.
function checkFinishes(o, file, palette, uv) {
  const changes = o.finishes ?? [];
  need(!o.material || !changes.length, o.id, 'choose either one material for the entire model or finishes for specific slots.');
  const seen = new Set();
  for (const { slot, material } of changes) {
    need(!seen.has(slot), o.id + '.finishes', 'repeats material slot ' + slot + '.');
    seen.add(slot);
    need(Array.isArray(file.slots) && file.slots.includes(slot), o.id + '.finishes',
      'needs slot ' + slot + ' on ' + o.asset + '. Check the imported model or import it again.');
    const m = palette.get(material);
    need(m && m.type !== 'volume', o.id + '.finishes', 'needs a surface or unlit material named ' + material + '.');
    need(!m.absorption, o.id + '.finishes', 'cannot verify a closed interior for a model slot. Use a closed mesh for absorption.');
    need(!uv.has(material), o.id + '.finishes', 'requires triplanar projection for a new material on an imported model.');
  }
}

function modelCosts(objects, files) {
  const used = new Map();
  let pixels = 0;
  for (const o of objects) {
    if (o.type !== 'model' || used.has(o.asset)) continue;
    const file = files && own(files, o.asset) && files[o.asset];
    need(file, o.id, 'needs an imported model named ' + o.asset + '.');
    const label = 'model ' + o.asset;
    int(1, 256)(file.meshes, label + ' mesh count');
    int(file.meshes, 300000)(file.triangles, label + ' triangle count');
    int(0, 64000000)(file.pixels, label + ' texture pixels');
    pixels += file.pixels;
    need(pixels <= 128000000, label, 'exceeds 128 million model texture pixels. Reduce texture resolution or reuse the same asset ID.');
    used.set(o.asset, file);
  }
  return used;
}

// Resolve only named layers. A finish can be shared by many objects, but
// never generate a recursive tree of BSDFs. Account for UVs on both sides.
function surfaceMixes(palette) {
  let total = 0;
  const uv = new Set();
  for (const m of palette.values()) {
    if (m.texture?.projection === 'uv') uv.add(m.id);
    let links = 0;
    for (const layer of m.layers ?? []) {
      const label = m.id + '.layers';
      if (!layer.material) {
        need(!links, label, 'must set individual channels before mixing another material.');
        continue;
      }
      links++;
      total++;
      need(links <= 2 && total <= 24, label, 'allows two material mixes per surface and 24 per scene.');
      const source = palette.get(layer.material);
      need(source && source !== m && source.type !== 'volume', label,
        'needs another surface or unlit material. Check ' + layer.material + '.');
      need(!source.layers?.some(other => other.material), label, 'cannot mix a material that already mixes a second material.');
      need(!source.absorption, label, 'put absorption on the base material. A layer changes only the outer surface.');
      need(source.texture?.displace === undefined && !source.layers?.some(other => own(other, 'displace')), label,
        'keeps true displacement on the base. Use normal and bump maps on ' + source.id + '.');
      if (source.texture?.projection === 'uv') uv.add(m.id);
    }
  }
  return uv;
}

// Tangents need an actual island for every face. Check the coordinates at
// mesh storage precision, allowing mirrored islands and tiled maps.
function checkUVs(o, material) {
  need(o.type === 'mesh' && o.uv, o.id, 'uses ' + material.id + ' with UV projection. Supply mesh.uv or use triplanar projection.');
  const uv = o.uv.map(([u, v]) => [Math.fround(u), Math.fround(v)]);
  for (const [i, face] of o.faces.entries()) {
    const [x, y] = uv[face[0]];
    let area = 0;
    for (let k = 1; k < face.length - 1; k++) {
      const [a, b] = uv[face[k]], [c, d] = uv[face[k + 1]];
      area += (a - x) * (d - y) - (b - y) * (c - x);
    }
    need(area !== 0, o.id + '.faces[' + i + ']', 'has zero UV area. Unwrap this face or use triplanar projection.');
  }
}

function geometryCost(o) {
  const n = o.segments ?? 72;
  switch (o.type) {
    case 'sphere': case 'torus': return n * Math.ceil(n / 2);
    case 'cylinder': return (2 + cylinderRows(o, n) + (o.bevel ? 2 * rimSteps(false) : 0)) * n;
    case 'lathe': {
      if (!o.flutes) return n * o.profile.length;
      const { n: around, rows } = fluteLayout(o);
      return around * rows.reduce((total, row) => total + row.steps, 0);
    }
    case 'mesh': return o.faces.reduce((sum, f) => sum + Math.ceil((f.length - 2) / 2), 0);
    case 'curve': return o.points.length * (o.smooth ? 192 : 16);
    case 'box': return o.bevel ? 200 : 6;
    case 'columns': return (1 + (o.broken?.length ?? 0)) * 7200;
    case 'stone': {
      const [x, y, z] = o.size.map(v => Math.max(2, Math.round(v / (o.step ?? 0.16))));
      return 2 * (x * y + x * z + y * z);
    }
    default: return 0;
  }
}

export function validate(plan, params) {
  fields(plan, {
    version: choice(1), seed,
    intent: (v, p) => need(typeof v === 'string' && v.length <= 4000, p, 'needs at most 4000 characters.'),
    camera: (v, p) => fields(v, lens, p, ['position', 'target']),
    objects: list(0, 128, object), materials: list(0, 48, material), lights: list(0, 16, light),
    environment: (v, p) => fields(v, atmosphere, p), finish: (v, p) => fields(v, finish, p),
  }, 'scene', ['version', 'objects', 'camera']);
  const { objects, materials = [], lights = [], camera, environment = {} } = plan;
  checkPanorama(environment, params);
  const reserved = new Set();
  for (const o of [...materials, ...objects, ...lights]) {
    need(!reserved.has(o.id), o.id, 'is a duplicate ID. Give each component a different ID.');
    reserved.add(o.id);
  }
  const catalog = new Map(objects.map(o => [o.id, o]));
  const models = modelCosts(objects, params.models);
  const descendants = new Map();
  const palette = new Map(materials.map(m => [m.id, m]));
  for (const m of materials) if (m.texture) checkTexture(m, params);
  const uvMaterials = surfaceMixes(palette);
  for (const field of ['land', 'sea']) {
    const surface = environment[field]?.material;
    if (surface) need(palette.has(surface) && palette.get(surface).type !== 'volume',
      'environment.' + field, 'needs a known surface or unlit material.');
    if (surface) need(!palette.get(surface).absorption, 'environment.' + field, 'needs a closed object to hold absorption.');
    if (surface) need(!uvMaterials.has(surface),
      'environment.' + field, 'cannot use UV projection. Use triplanar projection on terrain and water.');
  }
  let expanded = 0, faces = 0, evaluated = 0, particles = 0, kinetics = 0, moons = 0, portals = 0;
  let bodies = 0, samples = 0;
  // One linked scan, but every copy still costs triangles in the evaluated scene.
  const scanned = new Set(objects.filter(o => usesBoulder(o, palette.get(o.material))).map(o => o.id));
  if (scanned.size) faces += 66122;
  const costs = new Map(objects.map(o => [o.id, scanned.has(o.id) ? 66122 : geometryCost(o)]));
  // Simple subdivision emits one quad per input corner on the first pass.
  // Linked objects share the source cage, but Cycles evaluates every copy.
  const rendered = new Map(objects.map(o => {
    if (o.type === 'model') return [o.id, models.get(o.asset).triangles];
    const base = costs.get(o.id);
    if (!o.subdivide) return [o.id, base];
    const corners = o.type === 'mesh' ? o.faces.reduce((n, f) => n + f.length, 0) : base * 4;
    return [o.id, corners * (4 ** (o.subdivide - 1))];
  }));
  const copies = o => (o.repeat?.count ?? 1) * rendered.get(o.source ?? o.id);
  // A model has one editable root and one child per visible mesh. Count all
  // mesh nodes even when an entire group of models is repeated.
  const nodes = o => (o.repeat?.count ?? 1) * (1 + (models.get(catalog.get(o.source ?? o.id).asset)?.meshes ?? 0));
  for (const o of objects) {
    if (o.type === 'model') checkFinishes(o, models.get(o.asset), palette, uvMaterials);
    if (o.ground) need(environment.land, o.id, 'ground placement needs landscape geometry.');
    if (o.material) {
      need(palette.has(o.material), o.id + '.material', 'refers to missing material ' + o.material + '.');
      if (uvMaterials.has(o.material)) checkUVs(o, palette.get(o.material));
      if (palette.get(o.material).absorption) need(closedInterior(catalog.get(o.source ?? o.id)), o.id,
        'absorption needs a closed object. Close both ends of a lathe at radius 0, or use a watertight, consistently wound mesh.');
      if (palette.get(o.material).type === 'volume') need(['box', 'sphere', 'torus', 'cylinder'].includes(o.type), o.id, 'needs a closed primitive to hold a volume.');
    }
    let node = o;
    const chain = new Set([o.id]);
    while (node.parent) {
      need(!chain.has(node.parent), o.id, 'has a parent cycle.');
      chain.add(node.parent);
      need(chain.size <= 16, o.id, 'has too many parents. Flatten the hierarchy to 16 levels.');
      node = catalog.get(node.parent);
      need(node && own(geometry, node.type), o.id, 'needs a known mesh or group parent.');
      if (!descendants.has(node.id)) descendants.set(node.id, []);
      descendants.get(node.id).push(o);
    }
    if (o.source) {
      const base = catalog.get(o.source);
      need(base && base.type !== 'instance' && (base.type === 'group' || base.type === 'stone' || geometry[base.type]?.repeat),
        o.id, 'needs a group, mesh or curve source to instance.');
    }
    const count = o.repeat?.count ?? 1;
    if (o.physics) {
      const source = catalog.get(o.source ?? o.id);
      need(!keyed(source, 'bend'), o.id, 'needs a physical parent group for animated bending.');
      contact(o, source, o.position ?? origin, (o.rotation ?? origin).map(v => v * radians), o.scale ?? [1,1,1], 0);
      bodies += count;
      samples += count * (Math.ceil((o.physics.duration ?? 4) * motionHz) + maxContacts + 2);
      need(bodies <= 256 && samples <= 150000, o.id + '.physics',
        'exceeds the motion budget. Reduce repeat counts or physics.duration.');
    }
    expanded += nodes(o);
    if (!scanned.has(o.id)) faces += costs.get(o.id);
    evaluated += copies(o);
    if (o.type === 'columns') {
      expanded += o.points.length;
      evaluated += o.points.length * 7200;
    }
    if (o.type === 'moon') moons++;
    if (o.type === 'liquid') kinetics += (o.drops ?? 10) * params.frames;
    if (o.type === 'spark') kinetics += 5 * params.frames;
    if (o.type === 'steps') expanded += o.count ?? 24;
    if (o.type === 'birds') expanded += o.count ?? 24;
    if (o.type === 'drift') particles += o.count ?? 9000;
    if (o.type === 'opening') portals++;
    if (o.type === 'letters' && !own(o, 'text')) need(params.headline && params.headline.trim() && params.headline.length <= 160, o.id, 'needs a shot headline of 1–160 characters.');
    if (o.type === 'screen') need(params.image_path, o.id, 'needs an existing picture on the shot.');
  }
  for (const o of objects) if (o.source && catalog.get(o.source).type === 'group') {
    const members = descendants.get(o.source) ?? [];
    need(members.length && members.every(m => !m.source || catalog.get(m.source).type !== 'group'),
      o.id, 'needs a nonempty source group without nested group instances.');
    for (const m of members) {
      expanded += (o.repeat?.count ?? 1) * nodes(m);
      evaluated += (o.repeat?.count ?? 1) * copies(m);
    }
  }
  need(expanded <= 384 && particles <= 60000 && faces <= 300000 && evaluated <= 2000000 && kinetics <= 100000 && moons <= 2,
    'scene', 'exceeds the geometry or motion budget. Reduce subdivision, copies, columns, drops, particles or segments, or increase stone step.');
  need(!environment.sky || !['color', 'zenith', 'strength'].some(k => own(environment, k)), 'environment', 'needs either a sky or a colour world.');
  if (environment.sky?.clouds === 0) need(!own(environment.sky, 'drift') && !own(environment.sky, 'cloudScale'),
    'environment.sky', 'needs visible clouds for drift or cloudScale. Remove these fields for a clear sky.');
  if (plan.finish && own(plan.finish, 'threshold')) need(plan.finish.bloom, 'finish.threshold', 'needs a positive bloom amount.');
  const zooms = camera.keys?.some(k => own(k, 'lens'));
  // A clearance constraint can move the camera relative to its target. Only
  // the renderer knows where the generated terrain will place it.
  if (!own(camera, 'clear') && !camera.above) checkAim(camera, 'camera', 0.001);
  need(!camera.ortho || (!zooms && !camera.lens && !camera.aperture && !keyed(camera, 'aperture') && !camera.sensor), 'camera', 'uses ortho instead of lens, sensor or aperture.');
  need(camera.aperture || (!camera.focus && !keyed(camera, 'focus') && !keyed(camera, 'aperture')), 'camera', 'focus or aperture animation needs a starting aperture in f-stops.');
  need(!camera.protect || camera.subject, 'camera.protect', 'needs a subject ID.');
  need(!camera.fit || camera.subject, 'camera.fit', 'needs a subject ID.');
  need(!camera.fit || !camera.protect, 'camera.fit', 'centres the complete move. Omit protect or remove fit for a hand-framed shot.');
  if (camera.subject) {
    const subject = catalog.get(camera.subject);
    need(own(geometry, subject?.type), 'camera.subject', 'needs a known geometry ID.');
    if (subject.type === 'group') need(descendants.get(subject.id)?.some(o => o.type !== 'group'),
      'camera.subject', 'needs a group with visible geometry.');
  }
  need(portals <= 1, 'scene', 'can have one Through opening.');
  if (portals) {
    need(!zooms && !camera.ortho && !camera.protect && !camera.fit && params.frames <= 1500, 'opening', 'needs a fixed perspective lens, no auto-framing and at most 1500 frames.');
    need(!plan.finish?.view || plan.finish.view === 'AgX', 'opening', 'requires the AgX view to match the next clip.');
  }
  if (params.clip) need(portals, 'scene', 'needs an opening to show the next shot.');
}

export const isGeometry = type => own(geometry, type);

// Same input checks and single-line shot diagnostics on every desktop.
export function checkBatch(batch) {
  if (!Array.isArray(batch)) throw new Error('Expected a list of resolved shots.');
  for (const [index, shot] of batch.entries()) {
    const id = shot?.id;
    if (typeof id !== 'string' || !id.trim()) throw new Error('Shot ' + (index + 1) + ' needs a nonempty ID.');
    try {
      const { scene, headline = '', frames = 1, image_path = false, clip = false } = shot;
      if (!Number.isSafeInteger(frames) || frames < 1) throw new Error('frames needs a positive integer.');
      if (typeof headline !== 'string') throw new Error('headline needs text.');
      if (!['boolean', 'string'].includes(typeof image_path)) throw new Error('image_path needs a string or boolean.');
      if (typeof clip !== 'boolean') throw new Error('clip needs a boolean.');
      validate(scene, { frames, headline, image_path, clip, surfaces: shot.surfaces, models: shot.models, panoramas: shot.panoramas });
    } catch (error) {
      const label = JSON.stringify(id.slice(0, 120));
      const message = error.message.replace(/^Baku scene · /, '').replace(/[\x00-\x1f\x7f]+/g, ' ');
      throw new Error('shot ' + label + ' · ' + message.slice(0, 500));
    }
  }
}
