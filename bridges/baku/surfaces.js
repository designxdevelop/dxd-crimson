// Pack maps into the editable scene. Asset paths come from Crimson or this
// module, never from a writer's scene. Keep color and linear data distinct
// even when two slots point to the very same file.
import bpy from 'bpy';
import { Matrix } from 'mathutils';
import { need, panoramaLights, scans } from './scene_spec.js';
const D = bpy.data;

function load(stage, path, linear) {
  stage.mapImages ??= new Map();
  const key = (linear ? 'data:' : 'color:') + path;
  if (!stage.mapImages.has(key)) {
    const image = D.images.load(path);
    if (linear) image.colorspace_settings.name = 'Non-Color';
    image.pack();
    stage.mapImages.set(key, image);
  }
  return stage.mapImages.get(key);
}

// Cycles samples the unclipped linear radiance for every non-camera ray,
// including diffuse bounces, mirror reflections and glass transmission.
// The camera can see the same map or the shot's existing colour world.
export function lightPanorama(stage, g, backdrop, p) {
  const builtin = panoramaLights.get(p.source);
  const file = builtin ? stage.P.kit + '/surfaces/' + builtin.file : stage.P.panorama_path;
  const label = 'environment.panorama ' + p.source;
  need(typeof file === 'string' && /^(?:\/(?!\/)|[A-Za-z]:[\\/])/.test(file) &&
    /\.hdr$/i.test(file) && !/(?:^|[\\/])\.\.(?:[\\/]|$)|[\x00-\x1f]/.test(file),
    label, 'needs a verified local HDR image. Reimport the panorama.');
  let image;
  try { image = load(stage, file, false); }
  catch { need(false, label, 'could not open the HDR image. Restore the map or reimport it.'); }
  need(image.is_float && image.size[1] > 0 && image.size[1] <= 4096 && image.size[0] === 2 * image.size[1],
    label, 'needs a 2:1 Radiance HDR panorama up to 8192 × 4096 pixels.');
  const direction = g.n('TexCoord').outputs.get('Generated');
  // World +Y points at the key by default. Rotate the sampling direction
  // opposite the physical rotation so a positive quarter turn points +X.
  const turn = ((p.turn ?? 0) - 90 - (builtin?.longitude ?? 0)) * Math.PI / 180;
  const rotated = g.n('Mapping', { Vector: direction, Rotation: [0, 0, turn] }, { vector_type: 'VECTOR' });
  const sky = g.n('TexEnvironment', { Vector: rotated.outputs[0] }, { image, projection: 'EQUIRECTANGULAR' });
  const light = g.n('Background', { Color: sky.outputs.get('Color'), Strength: p.strength ?? 1 });
  const shader = p.visible ? light : g.n('MixShader', {
    0: g.n('LightPath').outputs.get('Is Camera Ray'), 1: light.outputs[0], 2: backdrop.outputs[0],
  });
  g.link(shader.outputs[0], g.tree.nodes.get('World Output').inputs.get('Surface'));
}

function maps(stage, name, resolution = '1k') {
  const path = stage.P.kit + '/surfaces/' + name + '_';
  const file = channel => path + channel + '_' + resolution + '.jpg';
  return { color: file('diff'), arm: file('arm'), normal: file('nor_gl'),
    ...(name === 'boulder_01' ? {} : { height: file('disp') }) };
}

const tint = (g, a, b) => g.mix(1, a, b, 'MULTIPLY');
const scalar = (g, color, x) => tint(g, color, [x, x, x, 1]);
const add = (g, a, b) => g.math('ADD', a, b);
const mul = (g, a, b) => g.math('MULTIPLY', a, b);

function imageSampler(stage, g, files) {
  return (slot, point, props = {}) => {
    const image = load(stage, files[slot], slot !== 'color');
    return g.n('TexImage', { Vector: point }, { image, ...props }).outputs.get('Color');
  };
}

// A material may be shared by differently scaled instances. Recover a
// rigid frame at the shading point. The transformed X tangent and Z normal
// remain perpendicular even with shear from a nonuniformly scaled parent.
// Dot products measure real metres, anchored at the moving object's pivot.
function metricFrame(g, geometry) {
  const axis = (v, type) => g.vec('NORMALIZE', g.n('VectorTransform', { Vector: v },
    { vector_type: type, convert_from: 'OBJECT', convert_to: 'WORLD' }).outputs[0]);
  const x = axis([1, 0, 0], 'VECTOR'), z = axis([0, 0, 1], 'NORMAL');
  const axes = [x, g.vec('CROSS_PRODUCT', z, x), z];
  const local = v => g.n('CombineXYZ', Object.fromEntries(axes.map((a, i) => [i, g.vec('DOT_PRODUCT', v, a)]))).outputs[0];
  const position = g.vec('SUBTRACT', geometry.get('Position'), g.n('ObjectInfo').outputs.get('Location'));
  const toWorld = v => {
    const values = g.n('SeparateXYZ', { Vector: v }).outputs;
    return g.vec('NORMALIZE', axes.map((a, i) => g.vec('SCALE', a, undefined, values[i]))
      .reduce((l, r) => g.vec('ADD', l, r)));
  };
  return { point: local(position), N: local(geometry.get('Normal')), toWorld };
}

// Grain lives on the object in metres. The same shader can be used on
// differently sized parts without resizing the pores or the brush marks.
// Smoothly retire detail below a pixel instead of letting high-contrast
// scratches sparkle across moving shots. Keep the broader roughness field.
export function surfaceGrain(stage, g, grain, base, roughness, normal, lens) {
  const geo = g.n('NewGeometry').outputs;
  const { point, toWorld } = metricFrame(g, geo);
  const { size, aspect = grain.rings ? 64 : 1 } = grain;
  const axis = grain.axis ?? (grain.rings ? [0, 0, 1] : [1, 0, 0]);
  const unit = axis.map(x => x / Math.hypot(...axis));
  const scaled = (v, k) => g.vec('SCALE', v, undefined, k);
  const projection = (v, d) => scaled(d, g.vec('DOT_PRODUCT', v, d));
  const subtract = (a, b) => g.vec('SUBTRACT', a, b);
  const normalize = v => g.vec('NORMALIZE', v);
  const along = g.vec('DOT_PRODUCT', point, unit);
  let field, tangent;
  if (grain.rings) {
    // A radial domain has no angular seam. A slow Cartesian drift keeps
    // adjacent grooves from matching along the full circumference.
    const radius = g.vec('LENGTH', subtract(point, scaled(unit, along)));
    const cylinder = g.n('CombineXYZ', { X: radius, Y: along }).outputs[0];
    field = g.vec('ADD', cylinder, scaled(point, 1 / aspect));
    tangent = toWorld(g.vec('CROSS_PRODUCT', unit, point));
  } else {
    field = subtract(point, scaled(unit, mul(g, along, 1 - 1 / aspect)));
    if (aspect !== 1 || grain.axis) tangent = toWorld(unit);
  }
  if (tangent) {
    const N = normal ?? geo.get('Normal');
    tangent = normalize(subtract(tangent, projection(tangent, N)));
  }
  const camera = stage.P.scene.camera;
  const pixel = camera.ortho ? camera.ortho / stage.P.width :
    g.math('DIVIDE', mul(g, g.n('CameraData').outputs.get('View Distance'),
      (camera.sensor ?? 36) / stage.P.width), lens);
  const slope = g.math('ABSOLUTE', g.vec('DOT_PRODUCT', geo.get('Normal'), geo.get('Incoming')));
  const coverage = mul(g, g.math('DIVIDE', size, pixel), g.math('SQRT', slope));
  const visible = g.range(coverage, 0.6, 2.6, 0, 1, true);
  const noise = (Vector, Scale, Detail) =>
    g.n('TexNoise', { Vector, Scale, Detail, Roughness: 0.54 }).outputs.get('Fac');
  const fine = noise(field, 1 / size, 1.5);
  const wide = noise(point, 0.095 / size, 2);
  const mid = value => g.math('SUBTRACT', value, 0.5);
  // Shared fields let colour, microfacet width and bump tell the same
  // story. The lower-frequency patina can survive after the grain softens.
  const variation = add(g, mul(g, mid(wide), 0.8), mul(g, mul(g, mid(fine), visible), 2.4));
  if (grain.contrast) base = g.vec('SCALE', Array.isArray(base) ? base.slice(0, 3) : base, undefined,
    g.math('MAXIMUM', 0, g.math('MULTIPLY_ADD', variation, grain.contrast, 1)));
  if (grain.roughness) {
    const r = g.math('MULTIPLY_ADD', variation, grain.roughness, roughness);
    roughness = g.math('MINIMUM', 1, g.math('MAXIMUM', 0, r));
  }
  if (grain.height) {
    normal = g.n('Bump', { Height: fine, Distance: Math.abs(grain.height), Strength: visible,
      ...(normal ? { Normal: normal } : {}) }, { invert: grain.height < 0 }).outputs[0];
  }
  return { base, roughness, normal, tangent };
}

function objectFrame(g, geometry) {
  const point = g.n('TexCoord').outputs.get('Generated');
  const N = g.n('VectorTransform', { Vector: geometry.get('Normal') },
    { vector_type: 'NORMAL', convert_from: 'WORLD', convert_to: 'OBJECT' }).outputs[0];
  const toWorld = v => g.n('VectorTransform', { Vector: v },
    { vector_type: 'NORMAL', convert_from: 'OBJECT', convert_to: 'WORLD' }).outputs[0];
  return { point, N, toWorld };
}

// Sampling turns opposite to the visible grain. The decoded tangent must
// follow the grain, including the sign of U on the back of each projection.
function rotate(g, vector, angle, center = 0) {
  if (!angle) return vector;
  return g.n('VectorRotate', { Vector: vector, Angle: angle, Center: [center, center, 0] },
    { rotation_type: 'Z_AXIS' }).outputs[0];
}

function projectedNormal(g, sample, planes, frame, turn) {
  const parts = planes.map(({ a, b, at, right, weight }) => {
    const color = rotate(g, sample('normal', at), turn, 0.5);
    const data = g.n('SeparateXYZ', { Vector: color }).outputs;
    const signed = i => g.math('MULTIPLY_ADD', data[i], 2, -1);
    let dx = signed(0), dy = signed(1);
    if (right) {
      const depth = g.math('MAXIMUM', 0.01, signed(2));
      dx = g.math('DIVIDE', mul(g, dx, right), depth);
      dy = g.math('DIVIDE', dy, depth);
    }
    const tilt = g.n('CombineXYZ', { [a]: dx, [b]: dy }).outputs[0];
    return g.vec('SCALE', tilt, undefined, weight);
  });
  const shift = parts.reduce((l, r) => g.vec('ADD', l, r));
  const { N, toWorld } = frame;
  const tangent = g.vec('SUBTRACT', shift, g.vec('SCALE', N, undefined, g.vec('DOT_PRODUCT', N, shift)));
  return amount => toWorld(g.vec('ADD', N, g.vec('SCALE', tangent, undefined, amount)));
}

// All channels, including the normal and displacement maps, use exactly the
// same texture coordinates. Keep the old generated coordinates and UV maps
// unless the artist chooses a physical tile size.
function projection(g, sample, t) {
  const turn = (t.turn ?? 0) * Math.PI / 180;
  const scale = t.tile ? 1 / t.tile : t.scale ?? 1;
  const stretch = t.stretch ?? [1, 1, 1], offset = t.offset ?? [0, 0, 0];
  const place = (v, a, b) => g.n('Mapping', {
    Vector: rotate(g, v, -turn), Location: [offset[a], offset[b], 0],
    Scale: [scale * stretch[a], scale * stretch[b], 1],
  }).outputs[0];
  if (t.projection === 'uv') {
    const point = place(g.n('UVMap', {}, { uv_map: 'UVMap' }).outputs[0], 0, 1);
    const read = slot => sample(slot, point, { extension: 'REPEAT' });
    let normal;
    const normalAt = strength => g.n('NormalMap', { Color: normal ??= rotate(g, read('normal'), turn, 0.5), Strength: strength },
      { space: 'TANGENT', uv_map: 'UVMap' }).outputs[0];
    return { read, normalAt };
  }
  const geometry = g.n('NewGeometry').outputs;
  const frame = t.tile ? metricFrame(g, geometry) : objectFrame(g, geometry);
  const { point, N } = frame;
  // Legacy box projections share just one mapping before the axis split.
  // A turned or handed projection needs the transform on each plane.
  const perPlane = t.tile || turn;
  const mapped = perPlane ? point : g.n('Mapping', {
    Vector: point, Location: offset, Scale: stretch.map(v => scale * v),
  }).outputs[0];
  const xyz = g.n('SeparateXYZ', { Vector: mapped }).outputs;
  const square = g.vec('MULTIPLY', N, N);
  const weights = g.n('SeparateXYZ', { Vector: g.vec('MULTIPLY', square, square) }).outputs;
  const inv = g.math('DIVIDE', 1, g.math('MAXIMUM', 1e-6, add(g, add(g, weights[0], weights[1]), weights[2])));
  const components = t.tile && g.n('SeparateXYZ', { Vector: N }).outputs;
  const planes = [[1, 2], [0, 2], [0, 1]].map(([a, b], i) => {
    // Y×Z = X, X×Z = -Y, X×Y = Z. Keep metric maps right-handed
    // on all six sides without mirroring legacy artwork.
    const right = t.tile && g.math('SIGN', i === 1 ? mul(g, components[i], -1) : components[i]);
    const uv = g.n('CombineXYZ', { X: right ? mul(g, xyz[a], right) : xyz[a], Y: xyz[b] }).outputs[0];
    return { a, b, at: perPlane ? place(uv, a, b) : uv, right, weight: mul(g, weights[i], inv) };
  });
  const read = slot => planes.map(({ at, weight }) => g.vec('SCALE', sample(slot, at), undefined, weight))
    .reduce((l, r) => g.vec('ADD', l, r));
  let normal;
  return { read, normalAt: strength => (normal ??= projectedNormal(g, sample, planes, frame, turn))(strength) };
}

// A different finish needn't sample the same grain again. Keep sockets
// local to one material tree. Different placements never share coordinates.
// This also lets an artist move the grain once across the wet and dry parts.
function projectOnce(stage, g, files, layout) {
  const { source, projection: mode, scale, tile, turn, stretch, offset } = layout;
  const key = JSON.stringify([source, mode ?? 'triplanar', scale, tile, turn, stretch, offset]);
  g.projections ??= new Map();
  if (!g.projections.has(key)) {
    const map = projection(g, imageSampler(stage, g, files), layout);
    const channels = new Map(), normals = new Map();
    const cached = (nodes, sample) => slot => {
      if (!nodes.has(slot)) nodes.set(slot, sample(slot));
      return nodes.get(slot);
    };
    g.projections.set(key, { read: cached(channels, map.read), normalAt: cached(normals, map.normalAt) });
  }
  return g.projections.get(key);
}

export function mappedSurface(stage, g, m, color, finish, metallic, underlying, rock) {
  const t = m.texture;
  const scan = scans.get(t.source);
  const files = scan ? maps(stage, scan.name, scan.resolution)
    : t.source === 'artwork' ? { color: stage.P.image_path } : stage.P.surfaces[t.source];
  // A metre of cloth should have the same thread count on every prop.
  // Artist-authored UVs, explicit tile widths and existing layouts win.
  const natural = scan?.tile && !t.tile && t.projection !== 'uv';
  const layout = natural ? { ...t, tile: scan.tile / (t.scale ?? 1) } : t;
  const { read, normalAt } = projectOnce(stage, g, files, layout);
  const amount = t.amount ?? 1;
  const lerp = (a, b) => amount === 1 ? b : g.math('MULTIPLY_ADD', amount, g.math('SUBTRACT', b, a), a);
  // Mix each map into the underlying surface only once. For example, a
  // half-strength pigment fades from the scan to the tinted new image.
  let base = rock?.base ?? color, roughness = rock?.roughness ?? finish;
  let normal = underlying, displacement;
  if (files.color) {
    const albedo = read('color');
    // A dark scan multiplied by an already dark pigment can lose several
    // stops. Match the specified colour at the scan's mean luminance and
    // keep the spatial contrast. The derived lightness is shared by RGB.
    const pigment = t.matchColor
      ? g.math('DIVIDE', g.n('RGBToBW', { Color: albedo }).outputs[0], scan.mean)
      : albedo;
    const painted = tint(g, pigment, color);
    base = g.mix(amount, base, t.matchColor ? g.vec('MINIMUM', painted, [1, 1, 1]) : painted);
  }
  if (m.type !== 'unlit') {
    const arm = files.arm ? g.n('SeparateXYZ', { Vector: read('arm') }).outputs : null;
    if (arm || files.ao) base = g.mix(amount, base, tint(g, base, arm ? arm[0] : read('ao')));
    if (arm || files.roughness) {
      const rough = arm ? arm[1] : read('roughness');
      roughness = lerp(roughness, g.math('MINIMUM', 1, mul(g, rough, typeof finish === 'number' ? 2 * finish : mul(g, finish, 2))));
    }
    if (files.metallic || scan?.metal) {
      const metal = scan?.metal ? arm[2] : read('metallic');
      metallic = lerp(metallic, mul(g, metal, typeof metallic === 'number' ? (m.metallic ?? 1) : metallic));
    }
    if (files.normal && amount && t.relief !== 0) {
      const strength = (underlying ? 1 : amount) * (t.relief ?? scan?.relief ?? 1);
      normal = normalAt(strength);
      if (underlying && amount < 1) {
        const scale = (v, a) => g.vec('SCALE', v, undefined, a);
        normal = g.vec('NORMALIZE', g.vec('ADD', scale(underlying, 1 - amount), scale(normal, amount)));
      }
    }
    const bump = t.height ?? (t.displace ? 0 : scan?.bump ?? 0.018);
    if (files.height && amount && (bump || t.displace)) {
      const height = read('height');
      if (t.displace) displacement = mul(g, g.math('SUBTRACT', height, 0.5), amount * t.displace);
      if (bump) normal = g.n('Bump', {
        Height: height, Distance: Math.abs(bump), Strength: amount, ...(normal ? { Normal: normal } : {}),
      }, { invert: bump < 0 }).outputs[0];
    }
  }
  return { base, roughness, metallic, normal, displacement };
}

// Use the scan's native UVs for fine structure. Apply the artist's optional
// bump layers on top of this normal before making the final BSDF.
export function boulderMaps(stage, g, o) {
  const sample = imageSampler(stage, g, maps(stage, 'boulder_01', '2k'));
  const uv = g.n('TexCoord').outputs.get('UV');
  const read = slot => sample(slot, uv, { extension: 'EXTEND' });
  const arm = g.n('SeparateXYZ', { Vector: read('arm') }).outputs;
  const normal = g.n('NormalMap', {
    Color: read('normal'), Strength: 0.45 + (o.relief ?? 0.55),
  }).outputs[0];
  return { normal, color: read('color'), ao: arm[0], roughness: arm[1] };
}

export function weather(g, scan, base, roughness) {
  // The capture is warm brown. Preserve its mineral variation and local
  // contrast, but let the directed color determine the hue of the stone.
  // The scan has mean linear luminance 0.12 (roughly 1/8).
  const value = g.n('RGBToBW', { Color: scan.color }).outputs[0];
  const pigment = g.mix(0.22, value, scan.color);
  const coord = g.n('TexCoord').outputs.get('Generated');
  const dust = g.n('TexNoise', { Vector: coord, Scale: 148, Roughness: 0.65, Detail: 2.5 }).outputs[0];
  const mottling = g.range(dust, 0.25, 0.75, 0.53, 1.54, true);
  const grains = g.mix(1, pigment, mottling, 'MULTIPLY');
  const rock = tint(g, scalar(g, grains, 8.25), base);
  roughness = mul(g, roughness, g.range(dust, 0.25, 0.75, 0.78, 1.24, true));
  base = g.mix(g.range(scan.ao, 0, 1, 0.9, 0), rock, scalar(g, rock, 0.25));
  const dry = g.math('MULTIPLY_ADD', scan.roughness, mul(g, roughness, 0.92), mul(g, roughness, 0.51));
  roughness = g.math('MINIMUM', dry, 1);
  return { base, roughness };
}

export function wetLine(stage, g, base, roughness) {
  if (stage.P.scene.environment?.sea) {
    // Only geometry near the waterline picks up a wet sheen. Evaluate in
    // set coordinates so consecutive camera angles see the same tide mark.
    const point = g.n('NewGeometry').outputs.get('Position');
    const z = g.n('SeparateXYZ', { Vector: point }).outputs[2];
    const grit = g.n('TexNoise', { Vector: point, Scale: 7, Detail: 3 }).outputs[0];
    const wet = g.range(add(g, z, g.math('MULTIPLY_ADD', grit, 0.2, -0.1)), -0.06, 0.38, 1, 0, true);
    base = g.mix(wet, base, scalar(g, base, 0.68));
    roughness = mul(g, roughness, g.math('MULTIPLY_ADD', wet, -0.33, 1));
  }
  return { base, roughness };
}

// A stripped, bundled glTF contains only one mesh, its UVs and a local
// buffer. Normalize the mesh once; every copy, even in a different material,
// references the same datablock. Authored transforms remain editable.
export function boulder(stage, o, mat, seed) {
  if (!stage.boulderMesh) {
    // Headless glTF imports can leave the selection empty or unchanged.
    const before = new Set(D.objects.map(ob => ob.name));
    const status = bpy.ops.import_scene.gltf({ filepath: stage.P.kit + '/surfaces/rock.gltf' });
    bpy.context.view_layer.update();
    const imported = D.objects.filter(ob => !before.has(ob.name));
    if (!status.includes('FINISHED') || imported.length !== 1 || imported[0].type !== 'MESH') {
      throw new Error('Baku scene: could not load the bundled rock mesh.');
    }
    const ob = imported[0];
    const mesh = ob.data;
    const a = ob.bound_box[0], b = ob.bound_box[6];
    const rows = [0, 1, 2].map(i => {
      const row = [0, 0, 0, -0.5 * (b[i] + a[i]) / (b[i] - a[i])];
      row[i] = 1 / (b[i] - a[i]);
      return row;
    });
    mesh.transform(Matrix([...rows, [0, 0, 0, 1]]));
    mesh.materials.append(mat);
    D.objects.remove(ob, { do_unlink: true });
    stage.boulderMesh = mesh;
  }
  const ob = stage.link(o.id, stage.boulderMesh);
  ob.material_slots[0].link = 'OBJECT';
  ob.material_slots[0].material = mat;
  // A scene seed alone would line up every fracture. Derive a stable spin
  // from the asset ID, independent of the camera or order of construction.
  // Explicit seeds and linked copies intentionally share the same silhouette.
  if (o.seed === undefined) {
    for (let i = 0; i < o.id.length; ++i) seed = Math.imul(seed ^ o.id.charCodeAt(i), 16777619);
  }
  const turn = (Math.imul(seed ^ 0x52adf18, 0x45d9f3b) >>> 28) % 4;
  const rand = n => (Math.imul(seed ^ n, 0x9e3779b1) >>> 0) / 4294967296 - 0.5;
  const slope = 0.65 * (1 - (o.round ?? 0.16)) * Math.min(1.25, o.wear ?? 1);
  ob.delta_rotation_euler = [rand(1507) * slope, rand(127) * slope, turn * Math.PI / 2 + rand(4433) * 1.4];
  ob.delta_scale = turn % 2 ? [o.size[1], o.size[0], o.size[2]] : o.size;
  return ob;
}
