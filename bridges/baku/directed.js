// Data in, editable Blender objects out. The model only supplies PARAMS.scene.
// This file and Stage are application code; no scene property selects code, a
// filesystem path, a driver expression, a node class or an arbitrary RNA path.
import bpy from 'bpy';
import { Euler, Matrix, Vector } from 'mathutils';
import { composite } from './finish.js';
import { Stage, animate, hex, nodes, pose, random } from './stage.js';
import { cylinderRows, fluteLayout, isGeometry, keyed, need, origin, own, rimSteps, scans, track, trackEase, trajectory, usesBoulder, validate } from './scene_spec.js';
import { boulder, boulderMaps, lightPanorama, mappedSurface, surfaceGrain, weather, wetLine } from './surfaces.js';

const D = bpy.data;
const deg = Math.PI / 180;
const one = [1, 1, 1];

// Build one F curve for each authored channel. Sparse keys interpolate only
// their own values. No random per-frame sampling, ticker or generated code.
const easeMode = e => ({ smooth: 'BEZIER', linear: 'LINEAR', hold: 'CONSTANT' })[e ?? 'smooth'];
const interpolation = o => easeMode(o.ease);
const frame = t => 1 + t * (PARAMS.frames - 1);
function channel(ob, property, o, k, base, map = v => v, owner = ob) {
  const values = track(o, k, base).map(([t, v]) => [frame(t), map(v)]);
  const modes = trackEase(o, k).map(easeMode);
  ob[property] = values[0][1];
  if (values.length === 1 || PARAMS.frames < 2) return;
  const path = owner === ob ? property : ob.path_from_id(property);
  if (Array.isArray(values[0][1])) {
    values[0][1].forEach((_, i) => {
      const keys = values.map(([f, v]) => [f, v[i]]);
      if (keys.some(([, v]) => v !== keys[0][1])) animate(owner, path, i, keys, modes);
    });
  } else animate(owner, path, null, values, modes);
}
function shaderChannel(g, m, k, initial, map) {
  if (!keyed(m, k)) return map(initial);
  const output = g.n(k === 'color' ? 'RGB' : 'Value').outputs[0];
  channel(output, 'default_value', m, k, initial, map, g.tree);
  return output;
}

function mask(stage, g, l) {
  let f;
  if (l.type === 'facing') {
    f = g.n('LayerWeight').outputs.get('Facing');
  } else if (l.type === 'random') {
    // Object Info deliberately stays on the linked instance, never on a frame.
    f = g.n('ObjectInfo').outputs.get('Random');
  } else if (l.type === 'cavity') {
    // Invert the open hemisphere. A cavity can drive pigment or surface
    // response, but never feed back into the geometry being measured.
    const ao = g.n('AmbientOcclusion', { Distance: l.distance ?? 0.05 }, {
      only_local: l.local ?? false, samples: stage.P.quality === 'draft' ? 2 : stage.P.quality === 'preview' ? 4 : 8,
    });
    f = g.math('SUBTRACT', 1, ao.outputs.get('AO'));
  } else if (l.type === 'light') {
    const dir = l.direction ?? [-0.2, -0.6, 1];
    const cosine = g.vec('DOT_PRODUCT', g.n('NewGeometry').outputs.get('Normal'), dir.map(n => n / Math.hypot(...dir)));
    f = g.math('MULTIPLY_ADD', cosine, 0.5, 0.5);
  } else {
    const point = l.space === 'world' ? g.n('NewGeometry').outputs.get('Position')
      : g.n('TexCoord').outputs.get(l.space === 'generated' ? 'Generated' : 'Object');
    const at = g.n('Mapping', { Vector: point, Scale: l.stretch ?? one, Location: l.offset ?? origin });
    if (l.flow) {
      const socket = at.inputs.get('Location');
      const start = l.flow.map((v, i) => (l.offset ?? origin)[i] + v * stage.elapsed);
      socket.default_value = start;
      if (PARAMS.frames > 1) l.flow.forEach((v, i) => {
        if (v) animate(g.tree, socket.path_from_id('default_value'), i,
          [[1, start[i]], [PARAMS.frames, start[i] + v * (PARAMS.frames - 1) / PARAMS.fps]], 'LINEAR');
      });
    }
    const scale = l.scale ?? 1;
    const input = { Vector: at.outputs[0], Scale: scale };
    if (l.type === 'gradient') f = g.math('MULTIPLY', g.n('SeparateXYZ', { Vector: input.Vector }).outputs.get(l.axis ?? 'Z'), scale);
    else if (l.type === 'cell' || l.type === 'edge') {
      f = g.n('TexVoronoi', input, { feature: l.type === 'edge' ? 'DISTANCE_TO_EDGE' : 'F1' }).outputs[0];
    } else {
      input.Distortion = l.distortion ?? 0;
      input.Detail = l.detail ?? 4;
      f = l.type === 'wave' ? g.n('TexWave', input, { bands_direction: l.axis ?? 'X' }).outputs.get('Fac') : g.n('TexNoise', input).outputs[0];
    }
  }
  f = g.range(f, ...(l.range ?? [0, 1]), 0, 1, true);
  if (l.bands) f = g.math('DIVIDE', g.math('ROUND', g.math('MULTIPLY', f, l.bands - 1)), l.bands - 1);
  return l.opacity === undefined ? f : g.math('MULTIPLY', f, l.opacity);
}

function finishWeights(g, m) {
  const initial = {
    strength: m.type === 'unlit' || m.emission ? 1 : 0, roughness: 0.5, metallic: 0,
    transmission: 0, coat: 0, coatRoughness: 0.03, sheen: 0, subsurface: 0, anisotropy: 0, alpha: 1,
  };
  const weights = {};
  for (const [k, v] of Object.entries(initial)) weights[k] = shaderChannel(g, m, k, m[k] ?? v, x => x);
  return weights;
}

function shader(stage, m, stone) {
  const mat = D.materials.new(stone ? m.id + ' · weathered' : m.id);
  const g = nodes(mat.node_tree);
  if (m.type === 'volume') {
    const out = g.tree.nodes.get('Material Output');
    for (const link of out.inputs.get('Surface').links) g.tree.links.remove(link);
    g.link(g.n('VolumeScatter', { Color: hex(m.color ?? '#ffffff'), Density: m.density, Anisotropy: m.anisotropy ?? 0 }).outputs[0], out.inputs.get('Volume'));
    return mat;
  }
  let { surface, displacement } = surfaceNodes(stage, g, m, stone);
  // Blend complete closures instead of tinting albedo alone. Each keeps
  // its own Fresnel, normal, coat, emission and animation. Air and true
  // displacement belong to the object and are applied only once.
  const finishes = new Map();
  for (const layer of m.layers ?? []) {
    if (!layer.material || layer.opacity === 0) continue;
    if (!finishes.has(layer.material)) {
      const source = stage.P.scene.materials.find(item => item.id === layer.material);
      finishes.set(source.id, surfaceNodes(stage, g, source).surface);
    }
    const mix = g.n('MixShader');
    g.link(mask(stage, g, layer), mix.inputs[0]);
    g.link(surface, mix.inputs[1]);
    g.link(finishes.get(layer.material), mix.inputs[2]);
    surface = mix.outputs[0];
  }
  stage.air(g, surface);
  if (m.absorption) {
    // Beer–Lambert attenuation inside the solid. A neutral outer surface
    // still reflects white light. The tint comes from the distance travelled,
    // even through a cavity, a thin lip or the much thicker foot of a vessel.
    const { color, distance } = m.absorption;
    const sigma = hex(color).slice(0, 3).map(c => -Math.log(Math.max(1e-6, c)) / distance);
    const density = Math.max(...sigma, 1e-6);
    const medium = g.n('VolumeAbsorption', { Color: [...sigma.map(x => 1 - x / density), 1], Density: density });
    g.link(medium.outputs[0], g.tree.nodes.get('Material Output').inputs.get('Volume'));
  }
  if (displacement) {
    // Cycles moves the tessellated surface for real cast shadows and
    // silhouettes. Keep detail smaller than a face with residual bump.
    mat.displacement_method = 'BOTH';
    const node = g.n('Displacement', { Height: displacement, Midlevel: 0, Scale: 1 }, { space: 'WORLD' });
    g.link(node.outputs[0], g.tree.nodes.get('Material Output').inputs.get('Displacement'));
  }
  return mat;
}

function surfaceNodes(stage, g, m, stone) {
  const texture = m.texture?.amount === 0 ? undefined : m.texture;
  const hasPigment = texture && (scans.has(texture.source) || texture.source === 'artwork' ||
    stage.P.surfaces?.[texture.source]?.color);
  let base = shaderChannel(g, m, 'color', m.color ?? (hasPigment ? '#ffffff' : '#bbbbbb'), hex);
  const weights = finishWeights(g, m);
  let { roughness, metallic } = weights;
  const scan = stone && boulderMaps(stage, g, stone);
  let normal = scan?.normal, displacement;
  const underlying = scan && weather(g, scan, base, roughness);
  if (texture) {
    ({ base, roughness, metallic, normal, displacement } =
      mappedSurface(stage, g, m, base, roughness, metallic, normal, underlying));
  } else if (underlying) ({ base, roughness } = underlying);
  weights.roughness = roughness;
  weights.metallic = metallic;
  for (const layer of m.layers ?? []) {
    if (layer.material) break;
    const f = mask(stage, g, layer);
    if (layer.color) base = g.mix(f, base, hex(layer.color), (layer.blend ?? 'mix').toUpperCase());
    for (const [k, value] of Object.entries(weights)) {
      if (own(layer, k)) weights[k] = g.math('MULTIPLY_ADD', f, g.math('SUBTRACT', layer[k], value), value);
    }
    if (layer.bump) normal = g.n('Bump', { Height: f, Distance: Math.abs(layer.bump), ...(normal ? { Normal: normal } : {}) }, { invert: layer.bump < 0 }).outputs[0];
    if (layer.displace) {
      const delta = g.math('MULTIPLY', g.math('SUBTRACT', f, 0.5 * (layer.opacity ?? 1)), layer.displace);
      displacement = displacement ? g.math('ADD', displacement, delta) : delta;
    }
  }
  if (m.type === 'unlit') {
    return { surface: g.n('Emission', { Color: base, Strength: weights.strength }).outputs[0] };
  }
  roughness = weights.roughness;
  if (scan) ({ base, roughness } = wetLine(stage, g, base, roughness));
  else if (stage.P.scene.objects.some(o => o.type === 'stone' && o.material === m.id && o.relief > 0 && !usesBoulder(o, m))) {
    normal = stage.stoneNormal(g, normal);
  }
  let tangent;
  if (m.grain) {
    const c = stage.P.scene.camera;
    const lens = shaderChannel(g, c, 'lens', c.lens ?? 36, value => value);
    ({ base, roughness, normal, tangent } = surfaceGrain(stage, g, m.grain, base, roughness, normal, lens));
  }
  const mappedCoat = weights.coat && normal && (scan || texture || m.grain);
  if (mappedCoat && !own(m, 'coatRoughness') && !keyed(m, 'coatRoughness') && !m.layers?.some(l => own(l, 'coatRoughness'))) {
    weights.coatRoughness = g.math('MULTIPLY', roughness, 0.18);
  }
  const surface = g.n('BsdfPrincipled', {
    'Base Color': base, Roughness: roughness, Metallic: weights.metallic, IOR: m.ior ?? 1.5,
    'Transmission Weight': weights.transmission, 'Coat Weight': weights.coat, 'Coat Roughness': weights.coatRoughness,
    'Sheen Weight': weights.sheen, 'Subsurface Weight': weights.subsurface,
    ...(m.coatIor ? { 'Coat IOR': m.coatIor } : {}),
    ...(m.coatTint ? { 'Coat Tint': hex(m.coatTint) } : {}),
    ...(m.sheenTint ? { 'Sheen Tint': hex(m.sheenTint) } : {}),
    ...(own(m, 'sheenRoughness') ? { 'Sheen Roughness': m.sheenRoughness } : {}),
    ...(m.subsurfaceScale ? { 'Subsurface Scale': m.subsurfaceScale } : {}),
    ...(m.subsurfaceRadius ? { 'Subsurface Radius': m.subsurfaceRadius } : {}),
    ...(m.thinFilm ? { 'Thin Film Thickness': m.thinFilm.nm, 'Thin Film IOR': m.thinFilm.ior ?? 1.33 } : {}),
    Anisotropic: weights.anisotropy, Alpha: weights.alpha, ...(normal ? { Normal: normal } : {}),
    ...(mappedCoat ? { 'Coat Normal': normal } : {}),
    ...(tangent ? { Tangent: tangent } : {}),
    'Emission Color': m.emission ? hex(m.emission) : base, 'Emission Strength': weights.strength,
  });
  return { surface: surface.outputs[0], displacement };
}

// Profile rows are [radius, height, radial normal, axial normal]. Include
// exact tangencies so cap reflections stay planar all the way to a rolled lip.
function cylinder(o, n, draft) {
  const rows = cylinderRows(o, n);
  if (!o.bevel) return [[0, -0.5], ...Array.from({ length: rows + 1 }, (_, i) => [1, i / rows - 0.5]), [0, 0.5]];
  const [w, d, h] = o.size;
  const lip = 2 * o.bevel / Math.min(w,d), rise = o.bevel / h, steps = rimSteps(draft);
  const curve = [[0,-0.5,0,-1]];
  const rim = (side, i) => {
    const a = i * Math.PI / (2 * steps);
    curve.push([1 - lip * (1 - Math.cos(a)), side * (0.5 - rise * (1 - Math.sin(a))),
      Math.cos(a), side * Math.sin(a)]);
  };
  for (let i = steps; i >= 0; --i) rim(-1, i);
  for (let i = 1; i < rows; i++) curve.push([1, (1 - 2*rise) * (i/rows - 0.5), 1, 0]);
  for (let i = 0; i <= steps; i++) rim(1, i);
  curve.push([0,0.5,0,1]);
  return curve;
}

// A single editable mesh is shared by repeats and instances. Lathes accept any
// cross-section, including hollow vessels, castings, turned wood and rings.
function lathe(o, draft) {
  const fluted = o.flutes ? fluteLayout(o, draft) : null;
  const n = fluted?.n ?? o.segments ?? (draft ? 32 : 72);
  const [width, depth, height] = o.size ?? [2, 2, 2];
  let profile = o.profile;
  let pattern;
  if (fluted) {
    const { count, crest = 1 } = o.flutes;
    pattern = Array.from({ length: n }, (_, i) =>
      ((1 + Math.cos(2 * Math.PI * i * count / n)) / 2) ** crest);
    profile = [];
    const { rows } = fluted;
    for (let i = 0; i < rows.length; i++) {
      const b = rows[i], a = rows[i - 1] ?? b;
      for (let j = 1; j <= b.steps; j++) {
        const t = j / b.steps;
        const value = k => j === b.steps ? b[k] : a[k] * (1 - t) + b[k] * t;
        profile.push([value('r'), value('h'), 0, 0, value('angle'), value('relief')]);
      }
    }
  }
  if (o.type === 'cylinder') profile = cylinder(o, n, draft);
  if (o.type === 'sphere' || o.type === 'torus') {
    const sphere = o.type === 'sphere';
    const rings = sphere ? Math.ceil(n / 2) : Math.max(3, Math.ceil(n / 2));
    profile = Array.from({ length: rings + Number(sphere) }, (_, j) => {
      const a = (sphere ? -Math.PI / 2 : 0) + (sphere ? 1 : 2) * Math.PI * j / rings;
      return sphere ? [Math.cos(a), Math.sin(a) / 2] : [o.radius + o.tube * Math.cos(a), o.tube * Math.sin(a)];
    });
  }
  const verts = [], faces = [], normals = [];
  const rolled = o.type === 'cylinder' && o.bevel && o.smooth !== false;
  const rows = profile.map(([radius, z, nr, nz, turn = 0, relief = 0]) => {
    if (radius < 1e-9) {
      if (rolled) normals.push([0, 0, nz]);
      return [verts.push([0, 0, z * (o.size ? height : 1)]) - 1];
    }
    return Array.from({ length: n }, (_, i) => {
      const a = 2 * Math.PI * i / n + turn;
      const r = pattern ? radius + relief * pattern[i] : radius;
      if (rolled) {
        const radial = nr * Math.min(width, depth);
        const normal = [radial * Math.cos(a) / width, radial * Math.sin(a) / depth, nz];
        const length = Math.hypot(...normal);
        normals.push(normal.map(v => v / length));
      }
      return verts.push([r * Math.cos(a) * width / 2, r * Math.sin(a) * depth / 2, z * (o.size ? height : 1)]) - 1;
    });
  });
  if (o.type === 'torus') rows.push(rows[0]);
  for (let j = 1; j < rows.length; j++) {
    const a = rows[j - 1], b = rows[j];
    if (a.length === 1 && b.length === 1) continue;
    for (let i = 0; i < n; i++) {
      const k = (i + 1) % n;
      if (a.length === 1) faces.push([a[0], b[k], b[i]]);
      else if (b.length === 1) faces.push([a[i], a[k], b[0]]);
      else faces.push([a[i], a[k], b[k], b[i]]);
    }
  }
  return [verts, faces, normals];
}

function mesh(stage, o, mat) {
  const data = D.meshes.new(o.id);
  const [verts, faces, normals] = o.type === 'mesh' ? [o.vertices, o.faces] : lathe(o, stage.P.draft);
  data.from_pydata(verts, [], faces);
  if (o.uv) {
    // OBJ seams are split by the importer. Blender stores texture
    // coordinates per face corner, including repeated vertex indices.
    const layer = data.uv_layers.new({ name: 'UVMap', do_init: false });
    const coords = [];
    for (const face of faces) for (const vertex of face) coords.push(...o.uv[vertex]);
    layer.uv.foreach_set('vector', coords);
  }
  if (o.smooth ?? o.type !== 'mesh') {
    data.polygons.foreach_set('use_smooth', faces.map(f => o.type !== 'cylinder' || !!o.bevel || f.length === 4));
  }
  data.update();
  if (normals?.length) data.normals_split_custom_set_from_vertices(normals);
  return stage.link(o.id, data, mat);
}

function line(stage, o, mat) {
  const data = D.curves.new(o.id, 'CURVE');
  data.dimensions = '3D';
  data.bevel_depth = o.radius;
  data.bevel_resolution = stage.P.draft ? 2 : 4;
  data.use_fill_caps = !o.closed;
  const spline = data.splines.new(o.smooth ? 'BEZIER' : 'POLY');
  const points = o.smooth ? spline.bezier_points : spline.points;
  points.add(o.points.length - 1);
  for (let i = 0; i < o.points.length; i++) {
    const point = points[i];
    point.co = o.smooth ? o.points[i] : [...o.points[i], 1];
    if (o.taper) point.radius = o.taper[i];
    if (o.smooth) {
      point.handle_left_type = 'AUTO';
      point.handle_right_type = 'AUTO';
    }
  }
  spline.use_cyclic_u = o.closed ?? false;
  if (own(o, 'draw') || keyed(o, 'draw')) {
    // Use evaluated distance, so the pen keeps its speed across short and
    // long segments. Linked copies share this one editable data track.
    data.bevel_factor_mapping_end = 'SPLINE';
    channel(data, 'bevel_factor_end', o, 'draw', o.draw ?? 1);
  }
  return stage.link(o.id, data, mat);
}

async function build(stage, o, mat, seed) {
  let ob;
  switch (o.type) {
    case 'model': case 'group': return stage.link(o.id, null);
    case 'box': {
      const bevel = o.bevel ?? 0;
      ob = stage.box(o.id, o.size, origin, mat, bevel);
      if (!bevel) {
        ob.modifiers.remove(ob.modifiers.get('Bevel'));
        ob.data.shade_flat();
      } else {
        const normal = ob.modifiers.new('Planar reflections', 'WEIGHTED_NORMAL');
        normal.mode = 'FACE_AREA_WITH_ANGLE';
        normal.keep_sharp = true;
      }
      return ob;
    }
    case 'curve': return line(stage, o, mat);
    case 'letters': return stage.letters(o.text ?? stage.P.headline, { ...o, at: origin, look: mat });
    case 'liquid': return stage.liquid({ ...o, at: origin, seed, look: mat });
    case 'stone': {
      const m = stage.P.scene.materials?.find(m => m.id === o.material);
      if (usesBoulder(o, m)) {
        if (!mat || o.form !== 'boulder') {
          stage.stoneFinishes ??= new Map();
          const key = JSON.stringify([o.material, o.color, o.relief]);
          if (!stage.stoneFinishes.has(key)) {
            const slate = m ?? { id: 'Stone', color: o.color ?? '#4b4641', roughness: 0.64 };
            stage.stoneFinishes.set(key, shader(stage, slate, o));
          }
          mat = stage.stoneFinishes.get(key);
        }
        return boulder(stage, o, mat, seed);
      }
      const strata = !!mat && o.relief > 0 && m.type !== 'unlit';
      return await stage.stone(o.id, o.size, origin, { ...o, seed, surface: mat,
        strata, relief: o.relief ?? 0.7, tide: stage.P.scene.environment?.sea ? 0 : null });
    }
    case 'screen': stage.screen({ ...o, at: o.position, turn: (o.turn ?? 0) * deg }); break;
    case 'opening': stage.opening(o.id, { ...o, at: o.position, turn: (o.turn ?? 0) * deg }); break;
    case 'columns': await stage.columns(o.points, { ...o, seed }); break;
    case 'steps': stage.steps({ ...o, at: o.position, turn: (o.turn ?? 0) * deg }); break;
    case 'drift': stage.drift({ ...o, seed }); break;
    case 'birds': stage.birds({ ...o, seed }); break;
    case 'spark': stage.spark(o.points, o); break;
    case 'moon': stage.moon({ ...o, seed }); break;
    default: return mesh(stage, o, mat);
  }
}

function arrangement(stage, ob, o, seed) {
  const set = o.repeat;
  const any = random(set.seed ?? seed);
  const vary = random((set.seed ?? seed) + 631);
  const pivot = set.pivot ?? origin;
  const initial = Vector(o.position ?? origin).sub(Vector(pivot));
  const rotation = Euler((o.rotation ?? origin).map(a => a * deg));
  const extra = [];
  for (let i = 1; i < set.count; i++) {
    const instance = ob.copy();
    stage.scene.collection.objects.link(instance);
    const spin = Euler((set.rotation ?? origin).map(a => i * a * deg)).to_matrix();
    const position = spin.matmul(initial).toArray();
    instance.location = position.map((v, k) =>
      v + pivot[k] + i * (set.offset ?? origin)[k] + (any() * 2 - 1) * (set.jitter ?? origin)[k]);
    if (o.ground) instance.location.z += stage.level(instance.location.x, instance.location.y);
    if (set.variation) {
      const factor = 1 + (vary() * 2 - 1) * set.variation;
      instance.scale = (o.scale ?? one).map(v => v * factor);
    }
    instance.rotation_euler = spin.matmul(rotation.to_matrix()).to_euler();
    extra.push(instance);
  }
  return extra;
}

function bakeMotion(stage, ob, o, source, seed, index) {
  // Derive an independent stream for each copy so edits to unrelated actors
  // cannot reshuffle an established flight, even when shots render out of order.
  let hash = o.repeat?.seed ?? seed;
  for (const ch of o.id) hash = Math.imul(hash ^ ch.charCodeAt(0), 16777619);
  const rng = random(Math.imul(hash ^ index, 16777619));
  const path = trajectory(o, source, ob.location.toArray(), ob.rotation_euler.toArray(), ob.scale.toArray(), index, rng);
  const samples = path.samples(stage.elapsed, stage.P.frames, stage.P.fps);
  ob.location = samples[0].slice(1, 4);
  ob.rotation_euler = samples[0].slice(4, 7);
  for (let k = 1; k <= 6; k++) {
    if (samples.every(row => row[k] === samples[0][k])) continue;
    const anim = ob.animation_data_create();
    if (!anim.action) anim.action = D.actions.new(ob.name + ' flight');
    const channel = k <= 3 ? 'location' : 'rotation_euler';
    const curve = anim.action.fcurve_ensure_for_datablock(ob, channel, { index: (k - 1) % 3 });
    const points = curve.keyframe_points;
    points.add(samples.length);
    points.foreach_set('co', samples.flatMap(row => [row[0], row[k]]));
    for (const key of points) key.interpolation = 'LINEAR';
    // Already sorted. curve.update() would merge distinct subframe impacts.
    points.handles_recalc();
  }
}

// Evaluate the asset's real vertex bounds once. Rotating a local bounding box
// overestimates the height of a tilted prop and can leave it floating.
function measurePart(mesh, matrix, low, high) {
  const coords = new Float32Array(mesh.vertices.length * 3);
  mesh.vertices.foreach_get('co', coords);
  for (const [i, [a, b, c, d]] of matrix.toArray().slice(0, 3).entries()) {
    let lo = low[i], hi = high[i];
    for (let k = 0; k < coords.length; k += 3) {
      const value = a * coords[k] + b * coords[k + 1] + c * coords[k + 2] + d;
      lo = Math.min(lo, value);
      hi = Math.max(hi, value);
    }
    low[i] = lo;
    high[i] = hi;
  }
}

// GLB glass and absorption nodes sit outside the scene's material list.
// Inspect each bound material once, including texture-driven transmission.
function needsTransmission(parts) {
  const seen = new Set();
  for (const { mesh } of parts) for (const mat of mesh.materials) {
    if (!mat?.node_tree || seen.has(mat.name)) continue;
    seen.add(mat.name);
    for (const n of mat.node_tree.nodes) {
      if (n.type === 'VOLUME_ABSORPTION' || n.type === 'BSDF_GLASS') return true;
      if (n.type !== 'BSDF_PRINCIPLED') continue;
      const tx = n.inputs.get('Transmission Weight');
      if (tx && (tx.is_linked || tx.default_value > 0)) return true;
    }
  }
  return false;
}

function loadModel(id, file) {
  const label = 'model ' + id;
  need(typeof file.path === 'string' && /\.glb$/i.test(file.path), label, 'needs the verified project file. Reimport the model.');
  const before = new Set(D.objects.map(ob => ob.name));
  const images = new Set(D.images.map(i => i.name));
  let status;
  try {
    status = bpy.ops.import_scene.gltf({ filepath: file.path });
  } catch (error) {
    need(false, label, 'failed to load. ' + error.message);
  }
  need(status.includes('FINISHED'), label, 'could not be opened by the local importer.');
  bpy.context.view_layer.update();
  const imported = D.objects.filter(ob => !before.has(ob.name));
  const parts = [], low = [Infinity, Infinity, Infinity], high = low.map(v => -v);
  let triangles = 0;
  for (const ob of imported) {
    need(!ob.animation_data && (ob.type === 'MESH' || ob.type === 'EMPTY'), label, 'needs a static mesh export.');
    if (ob.type === 'EMPTY') continue;
    const mesh = ob.data, matrix = ob.matrix_world.copy();
    triangles += mesh.loop_triangles.length;
    measurePart(mesh, matrix, low, high);
    parts.push({ mesh, matrix });
  }
  need(parts.length === file.meshes && triangles === file.triangles, label,
    'geometry changed since import. Reimport the model.');
  for (const image of D.images) if (!images.has(image.name)) {
    need(image.packed_file, label, 'needs embedded textures. Export a self-contained GLB.');
  }
  // Discard all importer-created objects, including parent empties. The
  // component transforms, linked mesh data and PBR materials are retained.
  for (const ob of imported) D.objects.remove(ob, { do_unlink: true });
  const span = Math.max(...low.map((v, i) => high[i] - v));
  need(Number.isFinite(span) && span > 0, label, 'has no measurable extent.');
  return { parts, low, high, span, transmission: needsTransmission(parts) };
}

// One import per asset. A linked instance gets its own root motion; glTF
// nodes never become shot IDs. Parent matrices retain shear from rotated
// children under nonuniformly scaled parents without baking mesh vertices.
function mountModels(stage, plan, actors, extra, palette) {
  const models = new Map(plan.objects.filter(o => o.type === 'model').map(o => [o.id, o]));
  if (!models.size) return;
  const cache = new Map();
  for (const o of plan.objects) {
    const model = models.get(o.source ?? o.id);
    if (!model) continue;
    const file = stage.P.models[model.asset];
    if (!cache.has(file.path)) cache.set(file.path, loadModel(model.asset, file));
    const { parts, low, high, span, transmission } = cache.get(file.path);
    if (transmission) stage.modelTransmission = true;
    const finish = new Map((model.finishes ?? []).map(f => [f.slot, palette.get(f.material)]));
    const bound = new Set();
    const scale = model.span ? model.span / span : 1;
    const rows = low.map((v, i) => {
      const center = i === 2 && (model.origin ?? 'base') === 'base' ? v : (v + high[i]) / 2;
      const row = [0, 0, 0, model.origin === 'source' ? 0 : -center * scale];
      row[i] = scale;
      return row;
    });
    const fit = Matrix([...rows, [0, 0, 0, 1]]);
    for (const root of [actors.get(o.id), ...(extra.get(o.id) ?? [])]) {
      for (const part of parts) {
        const child = stage.link(root.name + ' part', part.mesh);
        child.parent = root;
        child.matrix_parent_inverse = fit.matmul(part.matrix);
        if (!model.material && !finish.size) continue;
        // The slots on the mesh keep the embedded materials, UVs and
        // packed images. Only this placement links to a new finish.
        if (model.material && !part.mesh.materials.length) part.mesh.materials.append(null);
        for (let i = 0; i < part.mesh.materials.length; ++i) {
          let material = palette.get(model.material);
          if (!material) {
            const name = part.mesh.materials[i]?.name;
            if (!file.slotPrefix || !name?.startsWith(file.slotPrefix)) continue;
            // Importers may give vertex-colour variants a numeric suffix.
            const tag = /^(\d+)(?:\.\d+)?$/.exec(name.slice(file.slotPrefix.length));
            if (!tag) continue;
            const slot = Number(tag[1]);
            material = finish.get(slot);
            if (!material) continue;
            bound.add(slot);
          }
          const binding = child.material_slots[i];
          binding.link = 'OBJECT';
          binding.material = material;
        }
      }
    }
    for (const slot of finish.keys()) need(bound.has(slot), model.id,
      'could not bind material slot ' + slot + ' on ' + model.asset + '. Check the imported model.');
  }
}

// Group instances share mesh datablocks and child actions. The new root has
// its own transform and keys. Snapshot children before linking copies so
// expanding one instance never causes another to multiply its children.
function linkGroups(stage, plan, actors, extra) {
  const roots = new Set(plan.objects.filter(o => o.type === 'group').map(o => o.id));
  const copies = plan.objects.filter(o => roots.has(o.source));
  if (!copies.length) return;
  const children = new Map();
  for (const ob of stage.scene.objects) if (ob.parent) {
    const key = ob.parent.name;
    if (!children.has(key)) children.set(key, []);
    children.get(key).push(ob);
  }
  function copy(from, into) {
    for (const ob of children.get(from.name) ?? []) {
      const child = ob.copy();
      stage.scene.collection.objects.link(child);
      child.parent = into;
      // Assigning parent resets the inverse. Model parts store their
      // original glTF transforms there, including nonuniform scale.
      child.matrix_parent_inverse = ob.matrix_parent_inverse;
      copy(ob, child);
    }
  }
  for (const o of copies) {
    copy(actors.get(o.source), actors.get(o.id));
    for (const root of extra.get(o.id) ?? []) copy(actors.get(o.source), root);
  }
}

async function populate(stage, plan, palette) {
  let neutral;
  const actors = new Map();
  const extra = new Map();
  const seed = plan.seed ?? 1;
  for (const o of plan.objects) {
    if (o.type === 'instance') continue;
    let mat = palette.get(o.material);
    if (!mat && isGeometry(o.type) && !['group', 'stone', 'model'].includes(o.type)) {
      if (!neutral) neutral = shader(stage, { id: 'Neutral' });
      mat = neutral;
    }
    const ob = await build(stage, o, mat, o.seed ?? seed);
    if (o.subdivide) {
      const level = Math.max(1, o.subdivide - (stage.P.draft ? 2 : stage.P.quality === 'preview' ? 1 : 0));
      const grid = ob.modifiers.new('Surface detail', 'SUBSURF');
      grid.subdivision_type = 'SIMPLE';
      grid.levels = Math.min(2, level);
      grid.render_levels = level;
    }
    if (ob) {
      ob.name = o.id;
      if (o.rays) {
        setLightPaths(ob, o.rays);
        ob.visible_camera = o.rays.camera ?? true;
        ob.visible_shadow = o.rays.shadow ?? true;
      }
      actors.set(o.id, ob);
    }
  }
  for (const o of plan.objects) if (o.type === 'instance') {
    const ob = actors.get(o.source).copy();
    stage.scene.collection.objects.link(ob);
    ob.name = o.id;
    actors.set(o.id, ob);
  }
  for (const o of plan.objects) {
    const ob = actors.get(o.id);
    if (!ob) continue;
    if (o.parent) ob.parent = actors.get(o.parent);
    const deformation = o.source ? plan.objects.find(base => base.id === o.source) : o;
    if (own(deformation, 'bend') || keyed(deformation, 'bend')) {
      const modifier = ob.modifiers.new('Bend', 'SIMPLE_DEFORM');
      modifier.deform_method = 'BEND';
      modifier.deform_axis = deformation.bendAxis ?? 'X';
      channel(modifier, 'angle', deformation, 'bend', deformation.bend ?? 0, v => v * deg, ob);
    }
    channel(ob, 'location', o, 'position', o.position ?? origin);
    if (o.ground) ob.location.z += stage.level(ob.location.x, ob.location.y);
    channel(ob, 'rotation_euler', o, 'rotation', o.rotation ?? origin,
      v => v.map((a, i) => (a + (o.type === 'letters' && i === 0 ? 90 : 0)) * deg));
    channel(ob, 'scale', o, 'scale', o.scale ?? one);
    if (o.repeat) extra.set(o.id, arrangement(stage, ob, o, seed));
    if (o.physics) {
      const bodies = [ob, ...(extra.get(o.id) ?? [])];
      bodies.forEach((body, i) => bakeMotion(stage, body, o, deformation, seed, i));
    }
  }
  mountModels(stage, plan, actors, extra, palette);
  linkGroups(stage, plan, actors, extra);
  return actors;
}

async function surround(stage, env, seed, materials) {
  if (env.sky) stage.sky({ seed, ...env.sky });
  else {
    const world = stage.dark(0);
    const g = nodes(world.node_tree);
    const back = world.node_tree.nodes.get('Background');
    const base = hex(env.color ?? '#000000');
    back.inputs.get('Strength').default_value = env.strength ?? 1;
    if (env.zenith) {
      const z = g.n('SeparateXYZ', { Vector: g.n('TexCoord').outputs.get('Generated') }).outputs.get('Z');
      g.link(g.mix(g.range(z, 0, 1), base, hex(env.zenith)), back.inputs.get('Color'));
    } else back.inputs.get('Color').default_value = base;
    if (env.panorama) lightPanorama(stage, g, back, env.panorama);
  }
  const palette = new Map(materials.map(m => [m.id, shader(stage, m)]));
  if (env.land) {
    const start = env.land.kind === 'peaks' ? 1 + seed % 4 : seed;
    await stage.land({ seed: start, ...env.land, turn: (env.land.turn ?? 28.65) * deg,
      ripples: env.land.ripples ?? 0.55, surface: palette.get(env.land.material) });
  }
  return palette;
}

function setLightPaths(ob, paths) {
  ob.visible_diffuse = paths.diffuse ?? true;
  ob.visible_glossy = paths.glossy ?? true;
  ob.visible_transmission = paths.transmission ?? true;
  ob.visible_volume_scatter = paths.volume ?? true;
}

function illuminate(stage, o) {
  const light = D.lights.new(o.id, o.type.toUpperCase());
  channel(light, 'energy', o, 'power', o.power);
  channel(light, 'color', o, 'color', o.color ?? '#ffffff', v => hex(v).slice(0, 3));
  if (o.type === 'area') {
    // Local Y is held upright by the aim constraint as the strip travels.
    // Preserve square area lights in previously saved scenes.
    if (o.height !== undefined) light.shape = o.round ? 'ELLIPSE' : 'RECTANGLE';
    else if (o.round) light.shape = 'DISK';
    light.size = o.size ?? 1;
    if (o.height !== undefined) light.size_y = o.height;
    if (o.spread !== undefined) light.spread = o.spread * deg;
  } else if (o.type === 'sun') light.angle = (o.size ?? 0.53) * deg;
  else light.shadow_soft_size = o.size ?? 0.05;
  if (o.type === 'spot') {
    light.spot_size = (o.cone ?? 45) * deg;
    light.spot_blend = o.blend ?? 0.5;
  }
  const lamp = stage.link(o.id, light);
  // Isolate a reflection strip, a refracted backlight or a shaft in fog
  // without also washing out the surrounding objects.
  if (o.rays) setLightPaths(lamp, o.rays);
  channel(lamp, 'location', o, 'position', o.position);
  if (o.type !== 'point') {
    const aim = stage.link(o.id + ' target', null);
    channel(aim, 'location', o, 'target', o.target ?? origin);
    const track = lamp.constraints.new('TRACK_TO');
    track.target = aim;
    track.track_axis = 'TRACK_NEGATIVE_Z';
    track.up_axis = 'UP_Y';
  }
}

// Monotone cubic Hermite. Ease into a reversal, pass through waypoints without
// a pause and never overshoot a hold. The same timebase drives gaze and camera.
function sample(o, key, base) {
  const knots = track(o, key, base);
  const eases = trackEase(o, key);
  if (knots.length === 1) return () => knots[0][1];
  const slope = (i, k) => (knots[i + 1][1][k] - knots[i][1][k]) / (knots[i + 1][0] - knots[i][0]);
  const tangent = (i, k) => {
    if (i === 0 || i === knots.length - 1) return 0;
    const a = slope(i - 1, k), b = slope(i, k);
    return a * b <= 0 ? 0 : 2 * a * b / (a + b);
  };
  return t => {
    let i = 0;
    while (i + 1 < knots.length && knots[i + 1][0] <= t) i++;
    const [start, a] = knots[i];
    const mode = eases[i] ?? o.ease ?? 'smooth';
    if (i === knots.length - 1 || mode === 'hold') return a;
    const [end, b] = knots[i + 1];
    const h = end - start, u = (t - start) / h;
    if (mode === 'linear') return a.map((v, k) => v + u * (b[k] - v));
    return a.map((v, k) => v + u * u * (3 - 2 * u) * (b[k] - v)
      + h * u * (1 - u) * ((1 - u) * tangent(i, k) - u * tangent(i + 1, k)));
  };
}

function photograph(s, c) {
  const data = D.cameras.new('Camera');
  data.sensor_width = c.sensor ?? 36;
  data.sensor_fit = 'HORIZONTAL';
  data.clip_start = 0.01;
  data.clip_end = 60000;
  if (c.ortho) { data.type = 'ORTHO'; data.ortho_scale = c.ortho; }
  channel(data, 'lens', c, 'lens', c.lens ?? 36);
  const cam = s.link('Camera', data);
  s.scene.camera = cam;
  s.zoom = data.lens / data.sensor_width;
  const position = sample(c, 'position', c.position);
  const target = sample(c, 'target', c.target);
  const roll = sample({
    ease: c.ease, keys: (c.keys ?? []).filter(k => own(k, 'roll')).map(k => ({ t: k.t, roll: [k.roll], ...(own(k, 'ease') ? { ease: k.ease } : own(k, 'easing') ? { ease: k.easing } : {}) })),
  }, 'roll', [c.roll ?? 0]);
  const seconds = (s.P.frames - 1) / s.P.fps;
  const count = s.through ? s.P.frames : !c.keys && !c.shake ? 1 : Math.min(s.P.frames, 1200);
  // Preserve each exact key time, even for a very long shot.
  const times = new Set(Array.from({ length: count }, (_, i) => count === 1 ? 0 : i / (count - 1)));
  if (c.keys && !s.through && s.P.frames > 1) for (const k of c.keys) times.add(k.t);
  const keys = [[], [], [], [], [], []];
  const focus = [];
  s.poses = [];
  let previous;
  for (const t of Array.from(times).sort((a, b) => a - b)) {
    const from = [...position(t)], to = [...target(t)];
    if (c.above) {
      from[2] += s.level(from[0], from[1]);
      to[2] += s.level(to[0], to[1]);
    }
    if (own(c, 'clear')) from[2] = Math.max(from[2], s.level(from[0], from[1]) + c.clear);
    const vector = Vector(to).sub(Vector(from));
    need(vector.length > 0.001, 'camera', 'meets its target. Separate target and position.');
    const angles = vector.to_track_quat('-Z', 'Y').to_euler();
    angles.rotate_axis('Z', roll(t)[0] * deg);
    const rotation = angles.toArray();
    if (c.shake) {
      const time = s.elapsed + seconds * t;
      for (let i = 0; i < 3; i++) rotation[i] += c.shake * deg
        * (0.6 * Math.sin(2.2 * (i + 1) * time + i) + 0.4 * Math.sin(6.1 * (i + 2) * time + i * 1.7));
    }
    if (previous) for (let i = 0; i < 3; i++) rotation[i] += Math.round((previous[i] - rotation[i]) / (2 * Math.PI)) * 2 * Math.PI;
    previous = rotation;
    if (s.through) s.poses.push(pose(from, rotation));
    for (let i = 0; i < 3; i++) {
      keys[i].push([frame(t), from[i]]);
      keys[i + 3].push([frame(t), rotation[i]]);
    }
    focus.push([frame(t), vector.length]);
  }
  cam.location = keys.slice(0, 3).map(k => k[0][1]);
  cam.rotation_euler = keys.slice(3).map(k => k[0][1]);
  const mode = c.ease === 'hold' ? 'CONSTANT' : 'LINEAR';
  keys.forEach((key, k) => {
    if (key.some(([, v]) => v !== key[0][1])) animate(cam, k > 2 ? 'rotation_euler' : 'location', k % 3, key, mode);
  });
  if (c.aperture) {
    data.dof.use_dof = true;
    channel(data.dof, 'aperture_fstop', c, 'aperture', c.aperture, v => v, data);
    const distances = keyed(c, 'focus') ? track(c, 'focus', c.focus ?? focus[0][1]).map(([t, v]) => [frame(t), v])
      : c.focus ? [[1, c.focus]] : focus;
    data.dof.focus_distance = distances[0][1];
    if (distances.length > 1 && s.P.frames > 1) animate(data, 'dof.focus_distance', null, distances, keyed(c, 'focus') ? trackEase(c, 'focus').map(easeMode) : mode);
  }
  return data;
}

// The requested fit is for the entire swept silhouette. Adjust the gate
// and offset once, leaving every authored lens, focus and pose key intact.
// Tracking the bounds frame by frame would cancel motion and cause breathing.
async function fitSubject(stage, c, root) {
  const last = stage.P.frames, data = stage.scene.camera.data;
  const step = Math.max(1, Math.ceil(last / 96));
  let left = Infinity, right = -Infinity, bottom = Infinity, top = -Infinity, checked = 0;
  async function sample(range) {
    const view = await ba.camera.project({ objects: [root.name], include_children: true, exact: true, ...range });
    const part = view.objects[0];
    need(part?.bounds && !part.frames_behind && !part.behind_camera && !part.clipped?.length &&
      part.bounds.every(Number.isFinite) && part.depth?.[0] > data.clip_start && part.depth[1] < data.clip_end,
      'camera.fit', 'cannot frame ' + c.subject + ' across a camera clipping plane. Reposition the subject or camera.');
    const [x0, y0, x1, y1] = part.bounds;
    left = Math.min(left, x0);
    right = Math.max(right, x1);
    bottom = Math.min(bottom, y0);
    top = Math.max(top, y1);
    checked += view.frame_count ?? 1;
  }
  await sample({ frame_start: 1, frame_end: last, frame_step: step });
  if (step > 1) {
    // For long takes include both ends and the nearest actual frame at
    // every authored camera and subject key (at most 65 extra projections).
    const subject = stage.P.scene.objects.find(o => o.id === c.subject);
    const keys = [...(c.keys ?? []), ...(subject.keys ?? [])];
    for (const at of new Set([last, ...keys.map(k => Math.round(frame(k.t)))])) {
      if ((at - 1) % step) await sample({ frame: at });
    }
  }
  const extent = Math.max(right - left, top - bottom);
  need(extent > 0, 'camera.fit', 'cannot measure ' + c.subject + '. Move closer or choose another subject.');
  const [field, min, max] = c.ortho ? ['ortho_scale', 0.0001, 10000] : ['sensor_width', 4, 100];
  const target = data[field] * extent / c.fit;
  const gate = Math.min(max, Math.max(min, target));
  const gain = data[field] / gate;
  // HORIZONTAL sensor fit makes both optical shifts fractions of width.
  const x = gain * (left + right - 1) / 2;
  const y = gain * (bottom + top - 1) / 2 * stage.P.height / stage.P.width;
  need(gain * extent <= 1 && Math.max(Math.abs(x), Math.abs(y)) <= 10,
    'camera.fit', 'cannot hold ' + c.subject + ' inside the optical limits. Back up or aim closer to the subject.');
  data[field] = gate;
  data.shift_x = x;
  data.shift_y = y;
  const limited = gate !== target ? ' Camera limits prevented the requested fit.' : '';
  return c.subject + ' · Fit ' + Math.round(gain * extent * 100) + '% over ' + checked + ' sampled ' +
    (checked === 1 ? 'frame' : 'frames') + '. Fixed framing at ' + gain.toFixed(2) + '×.' + limited;
}

// Only an explicit fit can centre a subject. The independent protection
// option can only widen the field of view, preserving the original axis.
async function review(stage, c, actors, passes) {
  const report = [];
  if (c.fit) report.push(await fitSubject(stage, c, actors.get(c.subject)));
  const health = await ba.scene.validate({});
  if (!health.ok) throw new Error('Baku scene · ' + health.issues.map(i => i.message).join(' '));
  if (health.warning_count) {
    // These two Stage meshes are particle emitters built entirely by nodes.
    // Their *input* mesh is always empty, even when the output is visible.
    const warnings = health.issues.filter(i => !(i.code === 'empty_mesh' && stage.generators.has(i.object)));
    if (warnings.length) report.push(warnings.map(i => i.message).join(' '));
  }
  if (!c.subject || !passes) return report.join(' ');
  const name = actors.get(c.subject).name;
  const last = stage.P.frames;
  const frames = new Set([1, Math.round((1 + last) / 2), last]);
  for (let i = 0; i < passes; i++) {
    let widen = 1;
    const messages = [];
    for (const at of frames) {
      const result = await ba.camera.project({ objects: [name], include_children: true, frame: at,
        exact: true, occlusion: passes > 1, occlusion_resolution: 192 });
      const subject = result.objects[0];
      if (!subject || subject.behind_camera || !subject.bounds) {
        messages.push('behind the camera at ' + at);
      } else {
        if (!subject.in_frame || subject.cropped.length) {
          const ratio = Math.max(...subject.bounds.map(v => Math.abs(v - 0.5) * 2));
          widen = Math.max(widen, ratio * 1.045);
          messages.push((subject.in_frame ? 'cropped' : 'outside') + ' at ' + at);
        }
        if (subject.occlusion?.unoccluded_fraction < 0.15) messages.push('possibly hidden at ' + at + ' (glass counts as solid)');
      }
    }
    report.push(c.subject + ' · ' + (messages.length ? messages.join(', ') : 'in frame throughout ' + frames.size + ' checks') + '.');
    if (!c.protect || passes < 2 || widen <= 1 || i > 0) break;
    const data = stage.scene.camera.data;
    const field = c.ortho ? 'ortho_scale' : 'sensor_width';
    const factor = Math.min(1.4, widen, (c.ortho ? 10000 : 100) / data[field]);
    if (factor <= 1) break;
    data[field] *= factor;
    report.push('Widened the view by ' + Math.round((factor - 1) * 100) + '% to protect the subject.');
  }
  return report.join(' ');
}

async function direct(params) {
  const plan = params.scene;
  validate(plan, params);
  const { finish = {}, environment = {}, camera } = plan;
  // Blood also labels preview clips as rough cuts. Preserve the richer mesh,
  // refraction and volume budgets for Preview and reserve low LOD for Draft.
  const draft = params.quality ? params.quality === 'draft' : params.draft;
  const stage = new Stage({ ...params, draft }, {
    exposure: finish.exposure ?? 0, contrast: finish.contrast ?? 1, blur: finish.shutter ?? 0,
  });
  stage.elapsed = environment.time ?? (params.elapsed_ms ?? 0) / 1000;
  const cycles = stage.scene.cycles;
  cycles.seed = plan.seed ?? 1;
  // Constant sampling pattern across frames, adaptive samples inside each.
  cycles.use_animated_seed = false;
  cycles.adaptive_threshold = params.quality === 'draft' ? 0.09 : params.quality === 'preview' ? 0.04
    : params.quality === 'auto' ? 0.026 : 0.012;
  stage.scene.view_settings.view_transform = finish.view ?? 'AgX';
  stage.groundPath = [camera.position, ...(camera.keys ?? []).filter(k => k.position).map(k => k.position)];
  const palette = await surround(stage, environment, plan.seed ?? 1, plan.materials ?? []);
  const actors = await populate(stage, plan, palette);
  if (stage.modelTransmission || (plan.materials ?? []).some(m => m.type === 'volume' || m.transmission ||
    keyed(m, 'transmission') || m.layers?.some(l => l.transmission))) {
    cycles.max_bounces = draft ? 6 : 12;
    cycles.transmission_bounces = draft ? 5 : 10;
    cycles.volume_bounces = draft ? 0 : 2;
  }
  if (environment.sea) {
    const rocks = new Set(plan.objects.filter(o => o.type === 'stone').map(o => actors.get(o.id).data.name));
    stage.breakers = stage.scene.objects.filter(ob => ob.type === 'MESH' && rocks.has(ob.data.name));
    const surface = palette.get(environment.sea.material);
    await stage.sea({ seed: plan.seed ?? 1, ...environment.sea, surface, ...(surface ? { foam: 0 } : {}) });
  }
  // Blender drops orphan materials when the GPU worker opens a scene copy.
  // Keep the set's palette editable, including colours reserved for later cuts.
  for (const mat of palette.values()) if (!mat.users) mat.use_fake_user = true;
  for (const light of plan.lights ?? []) illuminate(stage, light);
  photograph(stage, camera);
  if (stage.through || finish.bloom || finish.fringe || finish.distortion || finish.passes || stage.contrast !== 1) {
    stage.lens({ bloom: finish.bloom ?? 0, threshold: finish.threshold ?? 1.5, fringe: finish.fringe ?? 0,
      distortion: finish.distortion, finish: (g, image) => composite(stage, g, image, finish.passes) });
  }
  const result = stage.done();
  result.review = await review(stage, camera, actors, params.review ?? 0);
  return result;
}

return await direct(PARAMS);
