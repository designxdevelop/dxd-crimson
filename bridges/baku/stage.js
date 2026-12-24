// Crimson's film set for Baku: sky, sea, land, haze, light, things and a film camera, in metres.
// y goes away from the camera, z goes up. Everything returns what it made, so a scene can go on from there.
import bpy from 'bpy';
import { Vector } from 'mathutils';

const D = bpy.data;
const C = bpy.context;
const isSocket = (v) => v !== null && typeof v === 'object' && v.is_output === true;

/** Brand hex is display sRGB; shader inputs are scene linear. */
export function hex(value, alpha = 1) {
  const m = /^#?([0-9a-f]{6})$/i.exec(value);
  if (!m) throw new Error(`Bad colour "${value}": expected #rrggbb`);
  const c = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255);
  return [...c.map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)), alpha];
}

/** n('TexNoise', { Scale: 4, Vector: socket }, { noise_dimensions: '3D' }) makes a node with its inputs set or linked. */
export function nodes(tree) {
  const n = (type, inputs = {}, props = {}) => {
    const node = tree.nodes.new(/Node/.test(type) ? type : 'ShaderNode' + type);
    for (const [k, v] of Object.entries(props)) node[k] = v;
    for (const [k, v] of Object.entries(inputs)) {
      const socket = /^\d+$/.test(k) ? node.inputs[Number(k)] : node.inputs.get(k);
      if (!socket) throw new Error(`${type} has no input "${k}": ${node.inputs.map((i) => i.name).join(', ')}`);
      if (isSocket(v)) tree.links.new(v, socket);
      else socket.default_value = v;
    }
    return node;
  };
  const math = (op, a, b, c) => {
    const inputs = { 0: a };
    if (b !== undefined) inputs[1] = b;
    if (c !== undefined) inputs[2] = c;
    return n('Math', inputs, { operation: op }).outputs[0];
  };
  const vec = (op, a, b, scale) => {
    const inputs = { 0: a };
    if (b !== undefined) inputs[1] = b;
    const node = n('VectorMath', inputs, { operation: op });
    if (scale !== undefined) {
      if (isSocket(scale)) tree.links.new(scale, node.inputs.get('Scale'));
      else node.inputs.get('Scale').default_value = scale;
    }
    return node.outputs.get(['DOT_PRODUCT', 'LENGTH', 'DISTANCE'].includes(op) ? 'Value' : 'Vector');
  };
  const mix = (factor, a, b, blend = 'MIX') => {
    const node = tree.nodes.new('ShaderNodeMix');
    node.data_type = 'RGBA';
    node.blend_type = blend;
    for (const [k, v] of [['Factor', factor], ['A', a], ['B', b]]) {
      const socket = node.inputs.get(k);
      if (isSocket(v)) tree.links.new(v, socket);
      else socket.default_value = v;
    }
    return node.outputs.get('Result');
  };
  const range = (v, a, b, c = 0, d = 1, smooth = false) =>
    n('MapRange', { Value: v, 'From Min': a, 'From Max': b, 'To Min': c, 'To Max': d }, smooth ? { interpolation_type: 'SMOOTHSTEP' } : {}).outputs.get('Result');
  const link = (from, to) => tree.links.new(from, to);
  return { n, math, vec, mix, range, link, tree };
}

/** Keys: [[frame, value], ...] on one channel. */
export function animate(ob, path, index, keys, interpolation) {
  const anim = ob.animation_data_create();
  if (!anim.action) anim.action = D.actions.new(ob.name + ' motion');
  const curve = anim.action.fcurve_ensure_for_datablock(ob, path, index === null ? {} : { index });
  curve.keyframe_points.add(keys.length);
  curve.keyframe_points.foreach_set('co', keys.flat());
  if (interpolation) for (const k of curve.keyframe_points) k.interpolation = interpolation;
  curve.update();
  return curve;
}

export class Stage {
  constructor(params, options = {}) {
    const P = { width: 1920, height: 1080, fps: 24, frames: 96, samples: 64, primary_color: '#ff2e4c', accent_color: '#f4f4f8', bg_color: '#0b0b10' };
    for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') P[k] = v;
    this.P = P;
    this.seconds = P.frames / P.fps;
    const s = (this.scene = C.scene);
    const r = s.render;
    r.engine = options.engine || 'CYCLES';
    r.resolution_x = Math.round(P.width);
    r.resolution_y = Math.round(P.height);
    r.resolution_percentage = 100;
    r.fps = Math.round(P.fps);
    r.fps_base = 1;
    r.image_settings.file_format = 'PNG';
    s.frame_start = 1;
    s.frame_end = Math.max(1, Math.round(P.frames));
    r.use_persistent_data = true;
    r.use_motion_blur = options.blur !== 0;
    r.motion_blur_shutter = options.blur ?? 0.5;
    const c = s.cycles;
    c.samples = P.samples;
    c.use_adaptive_sampling = true;
    c.adaptive_threshold = 0.03;
    c.use_denoising = true;
    c.denoiser = 'OPENIMAGEDENOISE';
    c.denoising_use_gpu = true;
    c.max_bounces = 6;
    c.glossy_bounces = 4;
    c.diffuse_bounces = 2;
    c.transmission_bounces = 6;
    c.sample_clamp_indirect = 6;
    c.caustics_reflective = false;
    c.caustics_refractive = false;
    s.eevee.taa_render_samples = P.samples;
    s.eevee.use_raytracing = true;
    this.exposure = options.exposure ?? 0;
    s.view_settings.view_transform = 'AgX';
    s.view_settings.look = 'None';
    this.contrast = options.contrast ?? 1.2;
    s.view_settings.exposure = this.exposure;
    this.haze = 0;
  }

  link(name, data, mat) {
    const ob = D.objects.new(name, data);
    this.scene.collection.objects.link(ob);
    if (mat) data.materials.append(mat);
    return ob;
  }

  /** A physical sky with clouds. sun: degrees over the horizon; turn: where it stands, 0 straight ahead, 90 to the right. */
  sky({ sun = 6, turn = 0, strength = 0.08, air = 1, dust = 1.2, ozone = 1, clouds = 0.5, cloudScale = 1, seed = 0, drift = 0.004, disc = true, haze = 0.0006 } = {}) {
    const rad = Math.PI / 180;
    const set = { sky_type: 'MULTIPLE_SCATTERING', sun_elevation: sun * rad, sun_rotation: turn * rad, sun_size: 0.6 * rad, sun_intensity: 1, altitude: 10, air_density: air, aerosol_density: dust, ozone_density: ozone };
    this.skySet = set;
    this.skyStrength = strength;
    this.haze = haze;
    const e = sun * rad;
    const t = turn * rad;
    this.sun = [Math.sin(t) * Math.cos(e), Math.cos(t) * Math.cos(e), Math.sin(e)];
    const world = D.worlds.new('Sky');
    this.scene.world = world;
    const tree = world.node_tree;
    const g = nodes(tree);
    const dir = g.n('TexCoord').outputs.get('Generated');
    let color = g.n('TexSky', disc ? {} : { Vector: dir }, { ...set, sun_disc: disc }).outputs.get('Color'); // with a sun disc it takes no direction
    if (clouds > 0) {
      const at = (x, y, z) => g.n('TexSky', { Vector: g.n('CombineXYZ', { X: x, Y: y, Z: z }).outputs[0] }, { ...set, sun_disc: false }).outputs.get('Color');
      const lit = at(this.sun[0], this.sun[1], Math.max(this.sun[2], 0) + 0.07); // the glow the sun throws on them
      const dark = at(-this.sun[0], -this.sun[1], 0.7);
      const xyz = g.n('SeparateXYZ', { Vector: dir }).outputs;
      const z = g.math('MAXIMUM', xyz.get('Z'), 0.0005);
      const flat = g.math('ADD', z, 0.1); // a layer of clouds seen from below: far ones are small and close together
      const x = g.math('ADD', g.math('DIVIDE', xyz.get('X'), flat), seed * 3.7);
      const wind = g.n('Value');
      drive(wind.outputs[0], `frame*${drift / this.P.fps}`);
      const y = g.math('ADD', g.math('DIVIDE', xyz.get('Y'), flat), wind.outputs[0]);
      const field = (dx, dy) =>
        g.n('TexNoise', { Vector: g.n('CombineXYZ', { X: g.math('ADD', x, dx), Y: g.math('ADD', y, dy), Z: seed * 1.3 }).outputs[0], Scale: 0.55 * cloudScale, Detail: 12, Roughness: 0.58, Lacunarity: 2.1, Distortion: 0.35 }).outputs[0];
      const here = field(0, 0);
      const sunward = field(this.sun[0] * 0.22, this.sun[1] * 0.22);
      const low = 0.66 - clouds * 0.3;
      const cover = g.math('MULTIPLY', g.range(here, low, low + 0.2, 0, 1, true), g.range(z, 0.005, 0.16, 0, 1, true));
      const relief = g.range(g.math('SUBTRACT', here, sunward), -0.06, 0.1, 0, 1, true);
      const toSun = g.vec('DOT_PRODUCT', dir, this.sun);
      const silver = g.math('POWER', g.math('MAXIMUM', toSun, 0), 6);
      const bright = g.vec('SCALE', lit, undefined, g.math('ADD', 0.35, g.math('MULTIPLY', silver, 0.9)));
      color = g.mix(cover, color, g.mix(relief, g.vec('SCALE', dark, undefined, 0.8), bright));
    }
    const back = tree.nodes.get('Background');
    g.link(color, back.inputs.get('Color'));
    back.inputs.get('Strength').default_value = strength;
    return world;
  }

  /** Mixes a shader with the air between it and the camera: the colour of the horizon in that direction. */
  air(g, shader, amount = 1) {
    const out = g.tree.nodes.get('Material Output') || g.n('OutputMaterial');
    if (!this.haze || !amount) {
      g.link(shader, out.inputs.get('Surface'));
      return;
    }
    const inward = g.vec('SCALE', g.n('NewGeometry').outputs.get('Incoming'), undefined, -1);
    const xyz = g.n('SeparateXYZ', { Vector: inward }).outputs;
    const level = g.n('CombineXYZ', { X: xyz.get('X'), Y: xyz.get('Y'), Z: 0.035 }).outputs[0];
    const sky = g.n('TexSky', { Vector: g.vec('NORMALIZE', level) }, { ...this.skySet, sun_disc: false }).outputs.get('Color');
    const color = g.vec('MINIMUM', sky, [1, 1, 1].map((v) => (v * 0.9) / this.skyStrength));
    const veil = g.n('Emission', { Color: color, Strength: this.skyStrength }).outputs[0];
    const far = g.n('CameraData').outputs.get('View Distance');
    const thick = g.math('SUBTRACT', 1, g.math('EXPONENT', g.math('MULTIPLY', far, -this.haze * amount)));
    const mixed = g.tree.nodes.new('ShaderNodeMixShader');
    g.link(thick, mixed.inputs[0]);
    g.link(shader, mixed.inputs[1]);
    g.link(veil, mixed.inputs[2]);
    g.link(mixed.outputs[0], out.inputs.get('Surface'));
  }

  /** A surface out of Principled BSDF inputs. build(g) returns them, numbers or sockets; the air comes on top. */
  material(name, build, { air = 1 } = {}) {
    const mat = D.materials.new(name);
    const g = nodes(mat.node_tree);
    const bsdf = mat.node_tree.nodes.get('Principled BSDF');
    for (const [k, v] of Object.entries(typeof build === 'function' ? build(g) : build)) {
      const socket = bsdf.inputs.get(k);
      if (!socket) throw new Error(`Principled BSDF has no input "${k}"`);
      if (isSocket(v)) g.link(v, socket);
      else socket.default_value = v;
    }
    this.air(g, bsdf.outputs[0], air);
    return mat;
  }

  /** The sea out to the horizon. swell: metres; wind: m/s; along: how far the camera travels over it. */
  async sea({ swell = 0.9, wind = 9, choppy = 1.1, foam = 0.12, color = '#04161c', crest = '#1d6a6a', from = -12, along = 90, size = 140, seed = 1, speed = 1, rough = 0.09, fine = 0.11 } = {}) {
    // Points stand close together where the camera passes and thin out towards the horizon.
    const ys = [];
    for (let y = from; y < along + 14; y += fine) ys.push(y);
    for (let y = along + 14, d = fine; y < 9000; d *= 1.022) ys.push((y += d));
    const half = [];
    for (let x = 0, d = fine * 0.9; x < 7000; d *= 1.0145) { half.push(x); x += d; }
    const xs = [...half.slice(1).reverse().map((x) => -x), ...half];
    const W = xs.length;
    const H = ys.length;
    const at = new Float32Array(W * H * 3);
    for (let j = 0, i = 0; j < H; j++) for (let k = 0; k < W; k++) { at[i++] = xs[k]; at[i++] = ys[j]; at[i++] = 0; }
    const face = new Int32Array((W - 1) * (H - 1) * 4);
    for (let j = 0, i = 0; j < H - 1; j++) for (let k = 0; k < W - 1; k++) { const a = j * W + k; face[i++] = a; face[i++] = a + 1; face[i++] = a + W + 1; face[i++] = a + W; }
    const ob = this.link('Sea', D.meshes.new('Sea'));
    await ba.bulk.mesh_upload({ object: ob.name, positions: at, face_vertices: face, face_sizes: new Int32Array((W - 1) * (H - 1)).fill(4), smooth: true });
    this.waves(ob, { swell, wind, choppy, foam, seed, speed });
    this.level = swell * 0.6;
    ob.cycles.use_deform_motion = false; // the camera is what blurs; a second sea for every frame costs too much
    const deep = hex(color);
    const glow = hex(crest);
    ob.data.materials.append(this.material('Water', (g) => {
      const where = g.n('NewGeometry').outputs.get('Position');
      const height = g.n('SeparateXYZ', { Vector: where }).outputs.get('Z');
      const far = g.n('CameraData').outputs.get('View Distance');
      const tide = g.n('Value');
      drive(tide.outputs[0], `frame*${0.35 / this.P.fps}`);
      const ripple = (scale, detail) => g.n('TexNoise', { Vector: where, W: tide.outputs[0], Scale: scale, Detail: detail, Roughness: 0.62, Distortion: 0.4 }, { noise_dimensions: '4D' }).outputs[0];
      // Ripples finer than the waves. They fade out with distance, where they would only be noise.
      const near = g.range(far, 6, 220, 1, 0.25);
      const small = g.n('Bump', { Strength: g.math('MULTIPLY', near, 0.5), Distance: 0.05, Height: ripple(6.5, 8) }).outputs[0];
      const middle = g.n('Bump', { Strength: g.math('MULTIPLY', near, 0.5), Distance: 0.16, Height: ripple(1.9, 3), Normal: small }).outputs[0];
      const normal = g.n('Bump', { Strength: 0.35, Distance: 0.5, Height: ripple(0.35, 3), Normal: middle }).outputs[0];
      // Wind turns the sea into millions of small mirrors. Far out one pixel holds thousands of them: together they are
      // a rough surface, and that is what makes the wide path of light under a low sun.
      const mirrors = Math.min(0.5, 0.22 + wind * 0.02);
      const inputs = {
        'Base Color': g.mix(g.range(height, swell * 0.2, swell * 1.5, 0, 1, true), deep, glow),
        Roughness: g.math('POWER', g.range(far, 0, 240, rough ** 3, mirrors ** 3), 1 / 3),
        IOR: 1.333,
        Normal: normal,
      };
      if (foam > 0) {
        const raw = g.n('Attribute', {}, { attribute_name: 'foam' }).outputs.get('Fac');
        const bent = g.vec('ADD', where, g.vec('SCALE', g.n('TexNoise', { Vector: where, W: tide.outputs[0], Scale: 1.1, Detail: 5, Roughness: 0.6 }, { noise_dimensions: '4D' }).outputs.get('Color'), undefined, 0.9));
        const web = (scale, thick) => g.range(g.n('TexVoronoi', { Vector: bent, Scale: scale }, { feature: 'DISTANCE_TO_EDGE' }).outputs[0], 0, g.math('ADD', 0.004, g.math('MULTIPLY', raw, thick)), 1, 0, true);
        const lace = g.math('ADD', g.math('MULTIPLY', web(1.7, 0.3), 0.6), g.math('MULTIPLY', web(5.5, 0.42), 0.55));
        const bits = g.range(ripple(9, 6), 0.34, 0.6, 0.25, 1, true);
        const white = g.math('MINIMUM', g.math('MULTIPLY', g.math('MULTIPLY', lace, bits), g.range(raw, 0, 0.55, 0, 1, true)), 0.92);
        inputs['Base Color'] = g.mix(white, inputs['Base Color'], [0.62, 0.67, 0.69, 1]);
        inputs.Roughness = g.math('ADD', inputs.Roughness, g.math('MULTIPLY', white, 0.45));
      }
      return inputs;
    }));
    return ob;
  }

  /**
   * Wind waves on a flat mesh: many long and short ones over each other, each as fast as its length makes it in deep
   * water. (Blender's own Ocean is a simulation, and Baku renders those without the graphics chip.)
   */
  waves(ob, { swell = 0.9, wind = 9, choppy = 1, foam = 0.12, seed = 1, speed = 1, count = 56 } = {}) {
    const any = random(seed * 977 + 13);
    const g0 = 9.81;
    const peak = (0.855 * g0) / wind * 1.25;
    const lows = 0.62 * peak;
    const highs = Math.sqrt((2 * Math.PI * g0) / 0.55); // the shortest is half a metre long; ripples below that are in the water's surface
    const list = [];
    let energy = 0;
    for (let i = 0; i < count; i++) {
      const step = (n) => lows * (highs / lows) ** (n / count);
      const w = step(i + any());
      const width = step(i + 1) - step(i);
      const spectrum = ((0.0081 * g0 * g0) / w ** 5) * Math.exp(-1.25 * (peak / w) ** 4);
      const a = Math.sqrt(2 * spectrum * width);
      energy += (a * a) / 2;
      const spread = 0.35 + 0.75 * Math.min(1, w / peak / 5); // long waves follow the wind, short ones go where they like
      const turn = -Math.PI / 2 + 0.35 + (any() + any() + any() - 1.5) * spread * 1.6;
      list.push({ a, k: (w * w) / g0, w, x: Math.cos(turn), y: Math.sin(turn), p: any() * 2 * Math.PI });
    }
    const scale = swell / (4 * Math.sqrt(energy)); // swell is the height from trough to crest that a sailor would name
    const tree = D.node_groups.new('Waves', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const input = tree.nodes.new('NodeGroupInput');
    const seconds = g.math('MULTIPLY', g.n('GeometryNodeInputSceneTime').outputs.get('Seconds'), speed);
    const where = g.n('GeometryNodeInputPosition').outputs[0];
    const reach = g.vec('LENGTH', where);
    let sum = null;
    let fold = null;
    for (const o of list) {
      const a = o.a * scale;
      const phase = g.math('ADD', g.vec('DOT_PRODUCT', where, [o.k * o.x, o.k * o.y, 0]), g.math('MULTIPLY_ADD', seconds, -o.w, o.p));
      // Far out the points stand too wide apart for the short waves: they would only flicker.
      const keep = o.k > 0.25 ? g.range(reach, 160 / o.k ** 0.5, 420 / o.k ** 0.5, 1, 0) : 1;
      const up = g.math('MULTIPLY', g.math('COSINE', phase), keep);
      const along = g.math('MULTIPLY', g.math('SINE', phase), keep);
      const q = -choppy * a;
      const move = g.n('CombineXYZ', { X: g.math('MULTIPLY', along, q * o.x), Y: g.math('MULTIPLY', along, q * o.y), Z: g.math('MULTIPLY', up, a) }).outputs[0];
      sum = sum ? g.vec('ADD', sum, move) : move;
      const steep = g.math('MULTIPLY', up, a * o.k);
      fold = fold ? g.math('ADD', fold, steep) : steep;
    }
    let shape = g.n('GeometryNodeSetPosition', { Geometry: input.outputs[0], Offset: sum }).outputs[0];
    if (foam > 0) {
      let white = g.range(g.math('MULTIPLY', fold, choppy), 0.62 - foam * 1.6, 0.95 - foam * 1.2, 0, 1, true);
      // Where the sea breaks against something it is white too: more so when a wave comes in.
      const things = this.scene.objects.filter((o) => o.name.startsWith('Rock') || o.name.startsWith('Stone'));
      if (things.length) {
        const join = tree.nodes.new('GeometryNodeJoinGeometry');
        for (const o of things) g.link(g.n('GeometryNodeObjectInfo', { Object: o }, { transform_space: 'RELATIVE' }).outputs.get('Geometry'), join.inputs[0]);
        const near = g.n('GeometryNodeProximity', {}, { target_element: 'FACES' });
        g.link(join.outputs[0], near.inputs[0]);
        const wash = g.math('ADD', 0.75, g.math('MULTIPLY', g.n('SeparateXYZ', { Vector: sum }).outputs.get('Z'), 0.9 / swell));
        white = g.math('MAXIMUM', white, g.range(g.math('DIVIDE', near.outputs.get('Distance'), g.math('MAXIMUM', wash, 0.15)), 0.25, 2.2, 1, 0, true));
      }
      const keep = g.n('GeometryNodeStoreNamedAttribute', {}, { data_type: 'FLOAT', domain: 'POINT' });
      g.link(shape, keep.inputs.get('Geometry'));
      keep.inputs.get('Name').default_value = 'foam';
      g.link(white, keep.inputs.get('Value'));
      shape = keep.outputs[0];
    }
    g.link(shape, tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Waves', 'NODES').node_group = tree;
  }

  box(name, size, at, mat, bevel = 0.04) {
    const [x, y, z] = size.map((v) => v / 2);
    const mesh = D.meshes.new(name);
    mesh.from_pydata(
      [[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z], [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]], [],
      [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]],
    );
    mesh.polygons.foreach_set('use_smooth', [true, true, true, true, true, true]);
    mesh.update();
    const ob = this.link(name, mesh, mat);
    ob.location = at;
    const mod = ob.modifiers.new('Bevel', 'BEVEL');
    mod.width = bevel;
    mod.segments = 4;
    mod.harden_normals = true;
    return ob;
  }

  /** A hewn block of stone: worn edges, dents and layers you can see from close by. It is dark and wet at the foot. */
  async stone(name, size, at, { color = '#4b4641', wear = 0.35, seed = 1, tide = 0, step = 0.16, turn = 0, round: worn = 0.16 } = {}) {
    if (!this.rock) this.rock = new Map();
    const key = `${color}|${tide}`;
    if (!this.rock.has(key)) this.rock.set(key, this.material('Stone', (g) => {
      const where = g.n('NewGeometry').outputs.get('Position');
      const grain = g.n('TexNoise', { Vector: where, Scale: 0.9, Detail: 12, Roughness: 0.66 }).outputs[0];
      const layers = g.n('TexNoise', { Vector: g.n('Mapping', { Vector: where, Scale: [0.16, 0.16, 1.1] }).outputs[0], Scale: 1, Detail: 9, Roughness: 0.6, Distortion: 0.6 }).outputs[0];
      const runs = g.n('TexNoise', { Vector: g.n('Mapping', { Vector: where, Scale: [1.6, 1.6, 0.05] }).outputs[0], Scale: 1, Detail: 8, Roughness: 0.6 }).outputs[0];
      const cracks = g.n('TexVoronoi', { Vector: g.n('Mapping', { Vector: where, Scale: [0.5, 0.5, 0.32] }).outputs[0], Scale: 1, Detail: 3, Roughness: 0.55 }, { feature: 'DISTANCE_TO_EDGE' }).outputs[0];
      const z = g.n('SeparateXYZ', { Vector: where }).outputs.get('Z');
      const wet = tide === null ? 0 : g.range(g.math('ADD', z, g.math('MULTIPLY', runs, -3)), tide - 0.6, tide + 1.6, 1, 0, true);
      const base = hex(color);
      const by = (k) => [base[0] * k, base[1] * k, base[2] * k, 1];
      let tone = g.mix(g.range(layers, 0.35, 0.65, 0, 1, true), by(0.55), by(1.25));
      tone = g.mix(g.range(runs, 0.5, 0.72, 0, 0.75, true), tone, by(0.22));
      tone = g.mix(g.range(cracks, 0, 0.03, 0.7, 0, true), tone, by(0.12));
      if (tide !== null) tone = g.mix(wet, tone, by(0.16));
      const height = g.math('ADD', g.math('MULTIPLY', grain, 0.7), g.math('MULTIPLY', g.range(cracks, 0, 0.05), 0.3));
      return {
        'Base Color': tone,
        Roughness: tide === null ? 0.85 : g.range(wet, 0, 1, 0.82, 0.24),
        'Specular IOR Level': 0.4,
        Normal: g.n('Bump', { Strength: 0.55, Distance: 0.12, Height: height }).outputs[0],
      };
    }));
    const [x, y, z] = size;
    const n = [x, y, z].map((v) => Math.max(2, Math.round(v / step)));
    const verts = [];
    const faces = [];
    // Six grids that share no points: the wear below moves equal points equally, so they stay closed.
    for (const [u, v, w, flip] of [[0, 1, 2, 1], [0, 1, 2, -1], [1, 2, 0, 1], [1, 2, 0, -1], [2, 0, 1, 1], [2, 0, 1, -1]]) {
      const start = verts.length / 3;
      for (let j = 0; j <= n[v]; j++) for (let i = 0; i <= n[u]; i++) {
        const p = [0, 0, 0];
        p[u] = (i / n[u] - 0.5) * size[u];
        p[v] = (j / n[v] - 0.5) * size[v];
        p[w] = flip * size[w] / 2;
        verts.push(p[0], p[1], p[2]);
      }
      const row = n[u] + 1;
      for (let j = 0; j < n[v]; j++) for (let i = 0; i < n[u]; i++) {
        const a = start + j * row + i;
        faces.push(...(flip > 0 ? [a, a + 1, a + row + 1, a + row] : [a, a + row, a + row + 1, a + 1]));
      }
    }
    const ob = this.link(name, D.meshes.new(name), this.rock.get(key));
    await ba.bulk.mesh_upload({ object: ob.name, positions: new Float32Array(verts), face_vertices: new Int32Array(faces), face_sizes: new Int32Array(faces.length / 4).fill(4), smooth: true });
    if (!ob.data.materials.length) ob.data.materials.append(this.rock.get(key));
    ob.location = at;
    ob.rotation_euler = [0, 0, turn];
    const tree = D.node_groups.new('Wear', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const weld = g.n('GeometryNodeMergeByDistance', { Geometry: tree.nodes.new('NodeGroupInput').outputs[0], Distance: 0.001 }).outputs[0];
    const where = g.n('GeometryNodeInputPosition').outputs[0];
    const from = g.vec('ADD', where, [seed * 17.3, seed * 5.1, seed * 9.7]);
    // Corners and edges are rounded off first, then dented.
    const half = size.map((v) => v / 2);
    const round = Math.min(...half) * worn + 0.05 * (1 - worn);
    const inner = g.vec('MINIMUM', g.vec('MAXIMUM', where, half.map((v) => -(v - round))), half.map((v) => v - round));
    const out = g.vec('NORMALIZE', g.vec('SUBTRACT', where, inner));
    const soft = g.vec('ADD', inner, g.vec('SCALE', out, undefined, round));
    const big = g.math('SUBTRACT', g.n('TexNoise', { Vector: from, Scale: 0.22, Detail: 3, Roughness: 0.5 }).outputs[0], 0.5);
    const mid = g.math('SUBTRACT', g.n('TexNoise', { Vector: g.vec('MULTIPLY', from, [1, 1, 2.2]), Scale: 0.8, Detail: 7, Roughness: 0.6 }).outputs[0], 0.5);
    const dent = g.math('ADD', g.math('MULTIPLY', big, 2.2 * wear), g.math('MULTIPLY', mid, 1.1 * wear));
    const moved = g.vec('ADD', soft, g.vec('SCALE', out, undefined, dent));
    g.link(g.n('GeometryNodeSetPosition', { Geometry: weld, Position: moved }).outputs[0], tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Wear', 'NODES').node_group = tree;
    return ob;
  }

  /** A flock on its way: birds the size of gulls, beating their wings each in its own time. */
  birds({ count = 24, from = [-30, 90, 26], to = [40, 120, 34], spread = 16, size = 1.3, seed = 5, color = '#1a1c20' } = {}) {
    const any = random(seed);
    const mat = this.material('Feathers', { 'Base Color': hex(color), Roughness: 0.8 });
    const last = this.scene.frame_end;
    const dir = [0, 1, 2].map((i) => to[i] - from[i]);
    const yaw = Math.atan2(dir[1], dir[0]) - Math.PI / 2;
    for (let i = 0; i < count; i++) {
      const s = size * (0.8 + any() * 0.4);
      const mesh = D.meshes.new('Bird');
      const [b, w] = [0.09 * s, 0.5 * s];
      // Body, then each wing in two parts so that it can bend.
      mesh.from_pydata(
        [[0, 0.42 * s, 0], [b, 0.05 * s, 0.02], [0, -0.4 * s, 0], [-b, 0.05 * s, 0.02], [0, 0.05 * s, -b],
          [w * 0.5, 0.13 * s, 0], [w * 0.5, -0.1 * s, 0], [w, -0.02 * s, 0], [w * 0.98, -0.12 * s, 0],
          [-w * 0.5, 0.13 * s, 0], [-w * 0.5, -0.1 * s, 0], [-w, -0.02 * s, 0], [-w * 0.98, -0.12 * s, 0], [0, 0.2 * s, 0.03], [0, -0.08 * s, 0.03]], [],
        [[0, 1, 2, 3], [0, 4, 1], [1, 4, 2], [2, 4, 3], [3, 4, 0], [13, 14, 6, 5], [5, 6, 8, 7], [14, 13, 9, 10], [10, 9, 11, 12]],
      );
      mesh.update();
      const ob = this.link('Bird', mesh, mat);
      ob.shape_key_add({ name: 'Basis' });
      const down = ob.shape_key_add({ name: 'Down' });
      for (const v of [5, 6, 9, 10]) down.data[v].co = Vector(mesh.vertices[v].co).add(Vector([0, 0, -0.16 * s]));
      for (const v of [7, 8, 11, 12]) down.data[v].co = Vector(mesh.vertices[v].co).add(Vector([0, 0, -0.5 * s]));
      down.slider_min = -1;
      const at = [0, 1, 2].map((k) => from[k] + (any() - 0.5) * spread * [1.6, 1, 0.5][k]);
      const pace = 0.9 + any() * 0.25;
      for (let k = 0; k < 3; k++) animate(ob, 'location', k, [[1, at[k]], [last, at[k] + dir[k] * pace]], 'LINEAR');
      ob.rotation_euler = [0, 0, yaw + (any() - 0.5) * 0.25];
      const beat = 2.6 + any() * 1.2;
      const fc = down.driver_add('value');
      fc.driver.type = 'SCRIPTED';
      fc.driver.expression = `${(0.55).toFixed(2)}*sin(frame*${((2 * Math.PI * beat) / this.P.fps).toFixed(4)}+${(any() * 6.28).toFixed(2)})-0.1`;
    }
  }

  /**
   * An opening you look through into a clip or a picture (path). The place in it
   * lies `depth` metres behind it, so it does not look like a screen, and it grows as you come closer. When the
   * edges of the opening have left the frame, the frame is the clip itself, pixel for pixel: the cut into it cannot be
   * seen. Call fly() and then lens() after it.
   */
  opening(name, { width = 16, height = 9, at = [0, 60, 4.5], turn = 0, depth = 70, path, start = 1, frames = 1, spill = 1 }) {
    const mat = D.materials.new(name);
    const g = nodes(mat.node_tree);
    const image = path ? D.images.load(path) : D.images.new(name, 8, 8);
    image.colorspace_settings.name = 'AgX Base sRGB'; // back to the light that would look like this
    const play = (user) => {
      if (frames < 2) return;
      user.frame_duration = frames;
      user.frame_start = start;
      user.use_auto_refresh = true;
    };
    const tex = g.n('TexImage', { Vector: g.n('TexCoord').outputs.get('Window') }, { image, extension: 'EXTEND' });
    play(tex.image_user);
    // The camera sees a hole here, and lens() lays the clip under it. This is only its light on the scene. A picture's
    // bright, strong colours are far stronger as light: what falls on the scene is paler and never blinding.
    const seen = tex.outputs.get('Color');
    const pale = g.vec('MINIMUM', g.mix(0.45, seen, g.n('RGBToBW', { Color: seen }).outputs[0]), [3, 3, 3]);
    const both = mat.node_tree.nodes.new('ShaderNodeMixShader');
    g.link(g.n('LightPath').outputs.get('Is Camera Ray'), both.inputs[0]);
    g.link(g.n('Emission', { Color: pale, Strength: spill * 2 ** -this.exposure }).outputs[0], both.inputs[1]);
    g.link(mat.node_tree.nodes.new('ShaderNodeHoldout').outputs[0], both.inputs[2]);
    g.link(both.outputs[0], mat.node_tree.nodes.get('Material Output').inputs.get('Surface'));
    const [w, h] = [width / 2, height / 2];
    const mesh = D.meshes.new(name);
    mesh.from_pydata([[-w, 0, -h], [w, 0, -h], [w, 0, h], [-w, 0, h]], [], [[0, 1, 2, 3]]);
    mesh.update();
    const ob = this.link(name, mesh, mat);
    ob.location = at;
    ob.rotation_euler = [0, 0, turn];
    this.through = { image, play, at, turn, depth, w, h };
    return ob;
  }

  /** Flies through points [x, y, z]. pace: how fast it is at the start and at the end, against each other; ease: from standstill to standstill. look: one point, or one for each. */
  fly(points, { look, lens = 24, shake = 0.4, roll = 0, pace = [1, 1], ease = false, fstop = 0, focus } = {}) {
    const data = D.cameras.new('Camera');
    data.sensor_width = 36;
    data.sensor_fit = 'HORIZONTAL';
    data.lens = lens;
    data.clip_start = 0.05;
    data.clip_end = 20000;
    const cam = this.link('Camera', data);
    this.scene.camera = cam;
    if (fstop) {
      data.dof.use_dof = true;
      data.dof.aperture_fstop = fstop;
      data.dof.focus_distance = focus;
    }
    const last = this.scene.frame_end;
    const looks = Array.isArray(look[0]) ? look : [look];
    const track = curve(points);
    const gaze = curve(looks);
    const keys = [[], [], [], [], [], []];
    this.poses = [];
    this.zoom = lens / 36;
    const wobble = (f, k) => Math.sin(f * 0.031 * (k + 2) + k * 1.7) * 0.6 + Math.sin(f * 0.083 * (k + 1.3) + k * 4.1) * 0.4;
    let before = null;
    for (let f = 1; f <= last; f++) {
      const u = last > 1 ? (f - 1) / (last - 1) : 0;
      const w = ease ? u * u * (3 - 2 * u) : (pace[0] * u + ((pace[1] - pace[0]) * u * u) / 2) / ((pace[0] + pace[1]) / 2);
      const p = track(w);
      const turn = Vector(gaze(w)).sub(Vector(p)).to_track_quat('-Z', 'Y').to_euler();
      const deg = Math.PI / 180;
      const e = [turn.x + wobble(f, 0) * shake * 0.35 * deg, turn.y + (wobble(f, 1) * shake * 0.5 + roll) * deg, turn.z + wobble(f, 2) * shake * 0.35 * deg];
      if (before) for (let i = 0; i < 3; i++) while (Math.abs(e[i] - before[i]) > Math.PI) e[i] += e[i] < before[i] ? 2 * Math.PI : -2 * Math.PI;
      before = e;
      this.poses.push(pose(p, e));
      for (let i = 0; i < 3; i++) { keys[i].push([f, p[i]]); keys[i + 3].push([f, e[i]]); }
    }
    for (let i = 0; i < 3; i++) { animate(cam, 'location', i, keys[i], 'LINEAR'); animate(cam, 'rotation_euler', i, keys[i + 3], 'LINEAR'); }
    return cam;
  }

  /** The first frame in which the opening fills the whole picture. */
  arrival() {
    const { at, turn, w, h } = this.through;
    const low = Math.max(-h, (this.level ?? -Infinity) - at[2]); // the sea hides what is below it
    const wide = 0.5 / this.zoom;
    const tall = (wide * this.P.height) / this.P.width;
    const inside = (cam) => [[-1, -1], [1, -1], [1, 1], [-1, 1]].every(([x, y]) => {
      const d = [0, 1, 2].map((k) => cam.fwd[k] + cam.right[k] * x * wide + cam.up[k] * y * tall);
      const n = [-Math.sin(turn), Math.cos(turn), 0];
      const far = dot([0, 1, 2].map((k) => at[k] - cam.at[k]), n) / dot(d, n);
      if (!(far > 0)) return false;
      const hit = [0, 1, 2].map((k) => cam.at[k] + d[k] * far - at[k]);
      const side = hit[0] * Math.cos(turn) + hit[1] * Math.sin(turn);
      return Math.abs(side) < w && hit[2] > low && hit[2] < h;
    });
    const f = this.poses.findIndex((_, i) => this.poses.slice(i).every(inside));
    return f < 0 ? 0 : f + 1;
  }

  /** What the lens does to the picture: contrast, a glow around bright things, a trace of colour at the edges. */
  lens({ bloom = 0.35, threshold = 1.2, size = 0.6, fringe = 0.006 } = {}) {
    const tree = D.node_groups.new('Lens', 'CompositorNodeTree');
    this.scene.compositing_node_group = tree;
    this.scene.render.use_compositing = true;
    tree.interface.new_socket({ name: 'Image', in_out: 'OUTPUT', socket_type: 'NodeSocketColor' });
    const g = nodes(tree);
    let image = g.n('CompositorNodeRLayers', {}, { scene: this.scene }).outputs.get('Image');
    if (bloom > 0) image = g.n('CompositorNodeGlare', { Image: image, Type: 'Bloom', Quality: 'High', Threshold: threshold, Strength: bloom, Size: size }).outputs.get('Image');
    if (this.contrast !== 1) {
      const p = this.contrast;
      const v = 0.18 ** (1 / p - 1); // middle grey stays where it is
      const node = tree.nodes.new('CompositorNodeColorBalance');
      node.inputs.get('Type').default_value = 'Offset/Power/Slope (ASC-CDL)';
      g.link(image, node.inputs.get('Image'));
      for (const i of node.inputs) if (i.type === 'RGBA' && i.name === 'Power') i.default_value = [p, p, p, 1]; else if (i.type === 'RGBA' && i.name === 'Slope') i.default_value = [v, v, v, 1];
      image = node.outputs[0];
    }
    if (fringe > 0) image = g.n('CompositorNodeLensdist', { Image: image, Dispersion: fringe }).outputs.get('Image');
    if (this.through) {
      const clip = tree.nodes.new('CompositorNodeImage');
      clip.image = this.through.image;
      this.through.play(clip);
      const light = g.n('CompositorNodeExposure', { Image: clip.outputs[0], Exposure: -this.exposure }).outputs[0];
      const soft = g.n('CompositorNodeBlur', { Image: light, Size: [this.P.width / 24, this.P.width / 96] }, {}).outputs[0];
      const pins = [['Around', soft, 'Extend', 'Bilinear'], ['Place', light, 'Clip', 'Bicubic']].map(([name, from, beyond, Interpolation]) => {
        const node = g.n('CompositorNodeCornerPin', { Image: from, 'Extension X': beyond, 'Extension Y': beyond, Interpolation });
        node.name = name;
        return node;
      });
      const arrival = (this.through.arrival = this.arrival());
      const end = this.poses[(arrival || this.poses.length) - 1];
      const wide = (0.5 / this.zoom) * this.through.depth;
      const tall = (wide * this.P.height) / this.P.width;
      ['Upper Left', 'Upper Right', 'Lower Left', 'Lower Right'].forEach((corner, i) => {
        const [x, y] = [i % 2 ? 1 : 0, i < 2 ? 1 : 0];
        const spot = [0, 1, 2].map((k) => end.at[k] + end.fwd[k] * this.through.depth + end.right[k] * (2 * x - 1) * wide + end.up[k] * (2 * y - 1) * tall);
        const seen = this.poses.map((cam, f) => (arrival && f + 1 >= arrival ? [x, y] : this.seen(cam, spot)));
        // It has been growing all the way, and stops as you arrive: slowly, over the last frames, not at once.
        const calm = Math.min(24, arrival - 1);
        const path = seen.map((p, f) => {
          const s = (f + 1 - (arrival - calm)) / calm;
          if (!(s > 0 && s < 1)) return p;
          const t = arrival - calm + calm * (s + s * s - s * s * s) - 1;
          const [a, b] = [seen[Math.floor(t)], seen[Math.min(seen.length - 1, Math.floor(t) + 1)]];
          return [0, 1].map((k) => a[k] + (b[k] - a[k]) * (t - Math.floor(t)));
        });
        if (!i) this.through.path = path.map((p) => p[0]);
        const n = pins[0].inputs.map((s) => s.name).indexOf(corner);
        for (const { name } of pins) for (const k of [0, 1]) animate(tree, `nodes["${name}"].inputs[${n}].default_value`, k, path.map((p, f) => [f + 1, p[k]]), 'LINEAR');
      });
      const behind = g.n('CompositorNodeAlphaOver', { Background: pins[0].outputs[0], Foreground: pins[1].outputs[0] }).outputs[0];
      image = g.n('CompositorNodeAlphaOver', { Background: behind, Foreground: image }).outputs[0];
    }
    g.link(image, tree.nodes.new('NodeGroupOutput').inputs[0]);
  }

  /** Where a point of the world stands in the frame, from 0 to 1, from the bottom left. */
  seen(cam, p) {
    const d = [0, 1, 2].map((k) => p[k] - cam.at[k]);
    const far = dot(d, cam.fwd);
    return [0.5 + (dot(d, cam.right) / far) * this.zoom, 0.5 + ((dot(d, cam.up) / far) * this.zoom * this.P.width) / this.P.height];
  }

  done() {
    this.scene.frame_set(1);
    return { template: 'scene', objects: this.scene.objects.length, frames: this.P.frames, camera: this.scene.camera ? this.scene.camera.name : '', arrival: this.through ? this.through.arrival : undefined };
  }
}

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** Where a camera stands and which way it looks, from its place and Euler angles. */
function pose(at, [x, y, z]) {
  const [a, b, c, d, e, f] = [Math.cos(x), Math.sin(x), Math.cos(y), Math.sin(y), Math.cos(z), Math.sin(z)];
  const right = [c * e, c * f, -d];
  const up = [b * d * e - a * f, b * d * f + a * e, b * c];
  const back = [a * d * e + b * f, a * d * f - b * e, a * c];
  return { at, right, up, fwd: back.map((v) => -v) };
}

/** The same numbers for the same seed, between 0 and 1. */
export function random(seed) {
  let s = Math.floor(seed) >>> 0 || 1;
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = Math.imul(s ^ (s >>> 15), 1 | s);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function drive(socket, expression) {
  const fc = socket.driver_add('default_value');
  fc.driver.type = 'SCRIPTED';
  fc.driver.expression = expression;
}

/** A smooth line through points, walked at an even pace: 0 is the first point, 1 the last. */
export function curve(points) {
  if (points.length === 1) return () => points[0];
  const p = (i) => points[Math.max(0, Math.min(points.length - 1, i))];
  const spot = (u) => {
    const i = Math.min(points.length - 2, Math.floor(u));
    const t = u - i;
    return [0, 1, 2].map((k) => {
      const [a, b, c, d] = [p(i - 1)[k], p(i)[k], p(i + 1)[k], p(i + 2)[k]];
      return 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t * t * t);
    });
  };
  const N = 400;
  const steps = [0];
  let from = spot(0);
  for (let i = 1; i <= N; i++) {
    const to = spot((i / N) * (points.length - 1));
    steps.push(steps[i - 1] + Math.hypot(to[0] - from[0], to[1] - from[1], to[2] - from[2]));
    from = to;
  }
  return (w) => {
    const want = w * steps[N];
    if (!steps[N]) return points[0];
    let i = 1;
    while (i < N && steps[i] < want) i++;
    const t = (want - steps[i - 1]) / Math.max(1e-9, steps[i] - steps[i - 1]);
    return spot(((i - 1 + Math.max(0, Math.min(1, t))) / N) * (points.length - 1));
  };
}
