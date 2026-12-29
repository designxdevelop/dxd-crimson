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
  if (Array.isArray(interpolation)) {
    for (let i = 0; i < curve.keyframe_points.length; i++) {
      if (interpolation[i]) curve.keyframe_points[i].interpolation = interpolation[i];
    }
  } else if (interpolation) for (const k of curve.keyframe_points) k.interpolation = interpolation;
  curve.update();
  return curve;
}

export class Stage {
  constructor(params, options = {}) {
    const P = { width: 1920, height: 1080, fps: 24, frames: 96, samples: 64, primary_color: '#ff2e4c', accent_color: '#f4f4f8', bg_color: '#0b0b10' };
    for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== '') P[k] = v;
    this.P = P;
    this.generators = new Set();
    this.seconds = P.frames / P.fps;
    const s = (this.scene = C.scene);
    const r = s.render;
    r.engine = (P.card !== false && options.engine) || 'CYCLES';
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
    // Five times as fast as the processor.
    c.device = P.card === false ? 'CPU' : 'GPU';
    c.samples = P.samples;
    c.use_adaptive_sampling = true;
    c.adaptive_threshold = 0.03;
    c.use_denoising = true;
    c.denoiser = 'OPENIMAGEDENOISE';
    c.denoising_use_gpu = P.card !== false;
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

  // Geometry Nodes starts a take at frame 1. Make the first sample land at
  // the exact set time, independent of this take's fps or render order.
  clock(g) {
    const seconds = g.n('GeometryNodeInputSceneTime').outputs.get('Seconds');
    return this.elapsed === undefined ? seconds : g.math('ADD', seconds, this.elapsed - 1 / this.P.fps);
  }

  // Keep legacy worlds' animation untouched. Directed shaders use ordinary
  // editable curves in the saved .blend, including a single-frame take.
  flow(tree, socket, speed) {
    if (this.elapsed === undefined) return drive(socket, `frame*${speed / this.P.fps}`);
    socket.default_value = this.elapsed * speed;
    if (speed && this.P.frames > 1) {
      const end = this.elapsed + (this.P.frames - 1) / this.P.fps;
      animate(tree, socket.path_from_id('default_value'), null,
        [[1, this.elapsed * speed], [this.P.frames, end * speed]], 'LINEAR');
    }
  }

  framesFor(cue, relative) {
    return cue ? cue.map(t => 1 + (t - this.elapsed) * this.P.fps)
      : relative.map(t => 1 + t * (this.scene.frame_end - 1));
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
      this.flow(tree, wind.outputs[0], drift);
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

  /** A flat ground out to the horizon. Points stand close together where the camera passes and thin out behind that. */
  async ground(name, { from, along, fine, deep = 1.022, wide = 1.0145, reach = 9000, side = 7000 }) {
    let ys = [], xs;
    if (this.groundPath) {
      // Put detail under the whole move, not just world zero. Build the grid
      // once for all frames: the advancing camera cannot reveal a moving seam.
      const water = name === 'Sea';
      const draft = this.P.quality === 'draft';
      const slope = (draft ? 0.064 : this.P.quality === 'preview' ? 0.036 : 0.019) * (water ? 1 : 0.76);
      const axis = (k, extent) => {
        const path = this.groundPath.map(p => p[k]);
        const lo = Math.min(...path) - 4, hi = Math.max(...path) + 4;
        const count = Math.min(draft ? 192 : 520, Math.ceil((hi - lo) / fine));
        const centre = Array.from({ length: count + 1 }, (_, i) => lo + (hi - lo) * i / count);
        const outer = [];
        // Keep smoothing short waves until they attenuate in waves(). Growth
        // can be faster beyond that, where normals come from shader detail.
        for (let x = 0, d = fine; x < extent;) {
          outer.push(x += d);
          d *= 1 + slope * (x < along ? 0.85 : x > (water ? 130 : 850) ? 2.5 : 1);
        }
        return [...outer.slice().reverse().map(v => lo - v), ...centre, ...outer.map(v => hi + v)];
      };
      xs = axis(0, side);
      ys = axis(1, reach);
    } else {
      for (let y = from; y < along; y += fine) ys.push(y);
      for (let y = along, d = fine; y < reach; d *= deep) ys.push((y += d));
      const half = [];
      for (let x = 0, d = fine * 0.9; x < side; d *= wide) { half.push(x); x += d; }
      xs = [...half.slice(1).reverse().map((x) => -x), ...half];
    }
    const W = xs.length;
    const H = ys.length;
    const at = new Float32Array(W * H * 3);
    for (let j = 0, i = 0; j < H; j++) for (let k = 0; k < W; k++) { at[i++] = xs[k]; at[i++] = ys[j]; at[i++] = 0; }
    const face = new Int32Array((W - 1) * (H - 1) * 4);
    for (let j = 0, i = 0; j < H - 1; j++) for (let k = 0; k < W - 1; k++) { const a = j * W + k; face[i++] = a; face[i++] = a + 1; face[i++] = a + W + 1; face[i++] = a + W; }
    const ob = this.link(name, D.meshes.new(name));
    await ba.bulk.mesh_upload({ object: ob.name, positions: at, face_vertices: face, face_sizes: new Int32Array((W - 1) * (H - 1)).fill(4), smooth: true });
    return ob;
  }

  /**
   * Land out to the horizon. kind: 'dunes' (sand with sharp crests; scale: metres from crest to crest, turn: where the
   * wind comes from) or 'peaks' (an alpine valley ahead, 12 km long, with the highest summit at its end; seed 1 to 4 are
   * four different views, snow: 0 to 1, lake: metres of water in the valley). height: metres from the lowest to the
   * highest. Ask level(x, y) how high it is somewhere and valley(y) where the valley's middle lies, and
   * fly({ above: true }) counts from the ground.
   */
  async land({ kind = 'dunes', height, scale, seed = 1, color, turn = 0.5, snow = 0.5, lake = 0, from = -30, along = 160, fine = 0.3, ripples = 0, surface } = {}) {
    const dunes = kind === 'dunes';
    if (!dunes && kind !== 'peaks') throw new Error(`Unknown land "${kind}": dunes or peaks`);
    const tall = height ?? (dunes ? 15 : 2900);
    if (this.P.draft) fine *= 2;
    if (dunes && ripples && !this.P.draft) fine = this.P.quality === 'preview' ? 0.12 : 0.065;
    const ob = await this.ground('Land', dunes ? { from, along, fine, deep: 1.012, wide: 1.009, reach: 7000, side: 5000 } : { from: from - 40, along, fine: Math.max(fine, 1.6), deep: 1.0055, wide: 1.007, reach: 15000, side: 8800 });
    const tree = D.node_groups.new('Land', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const flat = tree.nodes.new('NodeGroupInput').outputs[0];
    const lift = (geometry, z) => g.n('GeometryNodeSetPosition', { Geometry: geometry, Offset: g.n('CombineXYZ', { Z: z }).outputs[0] }).outputs[0];
    const done = dunes ? lift(flat, this.dunes(g, seed, scale ?? 95, turn, tall, ripples)) : this.peaks(g, flat, lift, seed, tall, lake);
    g.link(done, tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Land', 'NODES').node_group = tree;
    ob.data.materials.append(surface ?? (dunes ? this.sand(color || '#c08a52', turn, ripples) : this.rocky(color || '#57524b', tall, snow)));
    this.land_ = ob;
    return ob;
  }

  /** The wind pushes sand up a long slope until it falls down a short, steep one. The line between them wanders. */
  dunes(g, seed, far, turn, tall, ripples) {
    const spot = g.vec('ADD', g.n('GeometryNodeInputPosition').outputs[0], [seed * 531.7, seed * 217.3, 0]);
    const noise = (size, inputs = {}) => g.n('TexNoise', { Vector: spot, Scale: 1 / size, Detail: 3, Roughness: 0.5, ...inputs }).outputs[0];
    const ridge = (length, angle, wander, other) => {
      const run = g.math('DIVIDE', g.vec('DOT_PRODUCT', spot, [Math.cos(angle), Math.sin(angle), 0]), length);
      const bend = g.math('MULTIPLY', g.math('SUBTRACT', noise(length * 2.1, { Detail: 2, Vector: g.vec('ADD', spot, [other * 91, 0, 0]) }), 0.5), wander);
      const part = g.math('FRACT', g.math('ADD', run, bend));
      return g.math('MINIMUM', g.range(part, 0, 0.72, 0, 1, true), g.range(part, 0.72, 1, 1, 0));
    };
    const lift = g.range(noise(far * 2.7, { Detail: 1 }), 0.3, 0.7, 0.3, 1, true);
    const big = g.math('MULTIPLY', ridge(far, turn, 2.6, 1), g.math('MULTIPLY', lift, tall));
    const small = g.math('MULTIPLY', ridge(far / 4.3, turn + 0.5, 2.1, 2), g.math('MULTIPLY', g.range(noise(far * 0.8, { Detail: 1 }), 0.42, 0.7, 0, 1, true), tall / 9));
    const base = g.math('MULTIPLY', g.math('SUBTRACT', noise(far * 5, { Detail: 2 }), 0.5), tall * 1.6);
    const dune = g.math('ADD', g.math('ADD', big, small), base);
    if (!ripples || this.P.draft) return dune;
    // The last few centimetres cast their own shadows. Attenuate as the
    // ground grid opens out. Undersampled ripples will alias on a dolly.
    const area = g.n('GeometryNodeInputMeshFaceArea').outputs[0];
    const amplitude = g.range(area, 0.006, 0.042, Math.min(0.033, tall / 20) * ripples, 0, true);
    const folds = ridge(0.82, turn + 0.04, 1.1, 8);
    return g.math('ADD', dune, g.math('MULTIPLY', folds, amplitude));
  }

  /** Mountains from a height map that rivers and rockslides made (scripts/build-mountains.mjs), 20.48 km wide. */
  peaks(g, flat, lift, seed, tall, lake) {
    const map = D.images.load(`${this.P.kit}/mountains.png`);
    map.colorspace_settings.name = 'Non-Color';
    const mirror = seed % 2 ? 1 : -1;
    const back = Math.floor((seed - 1) / 2) % 2; // the valley the other way round
    const side = 20480;
    this.valley_ = (y) => {
      const m = Math.min(14.999, Math.max(0, (back ? 12500 - y : 6000 + y) / 1000));
      const k = Math.floor(m);
      return mirror * (back ? -1 : 1) * (VALLEY[k] + (VALLEY[k + 1] - VALLEY[k]) * (m - k));
    };
    const shift = this.valley_(0);
    const at = g.n('GeometryNodeInputPosition').outputs[0];
    const wild = g.vec('SCALE', g.vec('SUBTRACT', g.n('TexNoise', { Vector: at, Scale: 1 / 170, Detail: 3 }).outputs.get('Color'), [0.5, 0.5, 0.5]), undefined, 60);
    const spot = g.vec('ADD', at, wild);
    const height = (dx, dy) => {
      const turn = back ? -1 : 1;
      const uv = g.vec('ADD', g.vec('MULTIPLY', g.vec('ADD', spot, [dx + shift, dy, 0]), [(mirror * turn) / side, turn / side, 0]), [0.5, (back ? 12500 : 6000) / side, 0]);
      const image = g.n('GeometryNodeImageTexture', { Vector: uv }, { interpolation: 'Cubic', extension: 'EXTEND' });
      image.inputs.get('Image').default_value = map;
      return g.math('MULTIPLY', g.n('SeparateXYZ', { Vector: image.outputs[0] }).outputs[0], tall / 0.99);
    };
    const here = height(0, 0);
    const around = [[95, 0], [-95, 0], [0, 95], [0, -95]].map(([x, y]) => height(x, y)).reduce((a, b) => g.math('ADD', a, b));
    const hollow = g.math('SUBTRACT', g.math('DIVIDE', around, 4), here); // metres below what lies around it: gullies
    const keep = g.n('GeometryNodeStoreNamedAttribute', { Geometry: lift(flat, lake ? g.math('SUBTRACT', here, lake) : here), Name: 'hollow', Value: hollow }, { data_type: 'FLOAT', domain: 'POINT' }).outputs[0];
    // Broken rock on what is steep.
    const now = g.n('GeometryNodeInputPosition').outputs[0];
    const normal = g.n('GeometryNodeInputNormal').outputs[0];
    const up = g.n('SeparateXYZ', { Vector: normal }).outputs.get('Z');
    const crag = g.n('TexNoise', { Vector: now, Scale: 1 / 120, Detail: 8, Roughness: 0.56, Lacunarity: 2.1, Offset: 0.9, Gain: 1.5 }, { noise_type: 'RIDGED_MULTIFRACTAL', normalize: true }).outputs[0];
    const by = g.math('MULTIPLY', g.math('SUBTRACT', crag, 0.4), g.range(up, 0.86, 0.55, 0.3, 13, true));
    return g.n('GeometryNodeSetPosition', { Geometry: keep, Offset: g.vec('SCALE', normal, undefined, by) }).outputs[0];
  }

  /** Where the middle of the valley lies at a distance y, for land({ kind: 'peaks' }). */
  valley(y) {
    return this.valley_ ? this.valley_(y) - this.valley_(0) : 0;
  }

  /** Sand in the wind's own ripples. */
  sand(color, turn = 0.5, ripples = 0) {
    return this.material('Sand', (g) => {
      const where = g.n('NewGeometry').outputs.get('Position');
      const far = g.n('CameraData').outputs.get('View Distance');
      const base = hex(color);
      const by = (k, blue = 1) => [base[0] * k, base[1] * k, base[2] * k * blue, 1];
      const patch = g.n('TexNoise', { Vector: where, Scale: 0.045, Detail: 6, Roughness: 0.6 }).outputs[0];
      const grain = g.n('TexNoise', { Vector: where, Scale: 210, Detail: 2, Roughness: 0.7 }).outputs[0];
      const bent = g.vec('ADD', where, g.vec('SCALE', g.n('TexNoise', { Vector: where, Scale: 0.9, Detail: 3 }).outputs.get('Color'), undefined, 0.5));
      const across = g.n('Mapping', { Vector: bent, Rotation: [0, 0, -turn] }).outputs[0];
      const ripple = g.n('TexWave', { Vector: across, Scale: 2.1, Distortion: 2.2, Detail: 2, 'Detail Scale': 1.4, 'Detail Roughness': 0.55 }, { wave_type: 'BANDS', bands_direction: 'X', wave_profile: 'SIN' }).outputs.get('Fac');
      const wide = g.n('TexWave', { Vector: across, Scale: 0.19, Distortion: 3, Detail: 2, 'Detail Scale': 0.9 }, { wave_type: 'BANDS', bands_direction: 'X' }).outputs.get('Fac');
      const near = g.range(far, 4, 42, 1, 0, true);
      const low = g.n('Bump', { Strength: g.math('MULTIPLY', g.range(far, 20, 220, 1, 0.15), 0.35), Distance: 0.12, Height: wide }).outputs[0];
      // Exposed sand alternates between wind-combed pockets and smooth
      // blowouts. Register colour, fine ridges and glints to the same patch.
      const wind = ripples ? g.n('TexNoise', { Vector: across, Scale: 0.23, Detail: 5, Roughness: 0.57 }).outputs[0] : null;
      const comb = ripples ? g.math('MULTIPLY', near, g.range(wind, 0.33, 0.63, 1 - ripples, 1, true)) : near;
      const fine = g.n('Bump', { Strength: g.math('MULTIPLY', comb, 0.75), Distance: 0.022, Height: ripple, Normal: low }).outputs[0];
      const speck = g.n('Bump', { Strength: g.math('MULTIPLY', g.range(far, 0.5, 9, 1, 0), 0.5), Distance: 0.0016, Height: grain, Normal: fine }).outputs[0];
      let tone = g.mix(g.range(patch, 0.3, 0.7), by(0.82, 0.92), by(1.12, 1.05));
      tone = g.mix(g.math('MULTIPLY', comb, g.range(ripple, 0.2, 0.8, 0.28, 0)), tone, by(0.5, 0.9)); // dark, heavy grains lie between the ripples
      tone = g.mix(g.math('MULTIPLY', g.range(far, 0.5, 14, 0.5, 0), g.range(grain, 0.45, 0.62)), tone, by(1.7, 1.25));
      if (ripples) {
        const grit = g.n('TexNoise', { Vector: where, Scale: 31, Detail: 4, Roughness: 0.76 }).outputs[0];
        const heavy = g.math('MULTIPLY', g.range(far, 0, 12, ripples, 0), g.range(grit, 0.38, 0.3));
        const glint = g.math('MULTIPLY', g.range(far, 1, 8, ripples, 0), g.range(grit, 0.64, 0.71));
        tone = g.mix(g.range(wind, 0.33, 0.67, 0, 0.22 * ripples), tone, by(1.6, 1.35));
        tone = g.mix(glint, g.mix(heavy, tone, by(0.27)), by(2.4, 1.8));
        return { 'Base Color': tone, Roughness: g.range(glint, 0, 1, 0.87, 0.17),
          'Specular IOR Level': 0.36, 'Sheen Weight': 0.1, 'Sheen Roughness': 0.6, 'Sheen Tint': by(1.5),
          Normal: g.n('Bump', { Strength: g.range(far, 0, 12, 0.72 * ripples, 0), Distance: 0.007, Height: grit, Normal: speck }).outputs[0] };
      }
      return { 'Base Color': tone, Roughness: 0.92, 'Specular IOR Level': 0.22, 'Sheen Weight': 0.12, 'Sheen Roughness': 0.6, 'Sheen Tint': by(1.5), Normal: speck };
    });
  }

  /** Bare rock, scree below it, meadows and woods in the valley, and snow wherever it can lie. */
  rocky(color, tall, snow) {
    return this.material('Mountain', (g) => {
      const geo = g.n('NewGeometry').outputs;
      const where = geo.get('Position');
      const z = g.math('DIVIDE', g.n('SeparateXYZ', { Vector: where }).outputs.get('Z'), tall);
      const up = g.n('SeparateXYZ', { Vector: geo.get('Normal') }).outputs.get('Z');
      const hollow = g.n('Attribute', {}, { attribute_name: 'hollow' }).outputs.get('Fac');
      const base = hex(color);
      const by = (k, blue = 1) => [base[0] * k, base[1] * k, base[2] * k * blue, 1];
      const noise = (size, detail, rough = 0.6, more = {}) => g.n('TexNoise', { Vector: where, Scale: 1 / size, Detail: detail, Roughness: rough, ...more }).outputs[0];
      const grain = noise(38, 14, 0.7);
      const large = noise(620, 6);
      const rock = g.mix(g.range(grain, 0.36, 0.64, 0, 1, true), by(0.42, 1.06), g.mix(g.range(large, 0.35, 0.65, 0, 1, true), by(1.15), by(1.6, 0.9)));
      const scree = g.mix(g.range(noise(7, 5), 0.3, 0.7), by(1.0, 1.04), by(1.75, 1));
      const wood = noise(16, 6, 0.75);
      const grass = g.mix(g.range(noise(120, 10, 0.65), 0.35, 0.65, 0, 1, true), [0.042, 0.05, 0.016, 1], [0.13, 0.115, 0.045, 1]);
      const trees = g.mix(g.range(wood, 0.38, 0.62, 0, 1, true), [0.004, 0.0075, 0.0035, 1], [0.022, 0.034, 0.014, 1]);
      const rough = g.math('MULTIPLY', g.math('SUBTRACT', large, 0.5), 0.35);
      const steep = g.range(up, 0.62, 0.74, 1, 0, true);
      const gully = g.range(hollow, -6, 16, 0, 1, true);
      const green = g.range(g.math('ADD', z, rough), 0.3, 0.42, 1, 0, true);
      const wooded = g.math('MULTIPLY', g.math('MULTIPLY', g.range(g.math('ADD', z, rough), 0.2, 0.26, 1, 0, true), g.range(up, 0.6, 0.68, 0, 1, true)), g.math('MULTIPLY', g.range(noise(330, 7), 0.44, 0.5, 0, 1, true), g.range(up, 0.985, 0.965, 0, 1, true)));
      let tone = g.mix(steep, g.mix(green, scree, grass), rock);
      tone = g.mix(g.math('MULTIPLY', gully, g.range(up, 0.55, 0.7, 0, 0.75, true)), tone, scree); // rubble fills the gullies
      tone = g.mix(wooded, tone, trees);
      const line = 1 - snow;
      const high = g.math('ADD', g.math('ADD', z, rough), g.math('MULTIPLY', gully, 0.16));
      const lies = snow > 0 ? g.math('MULTIPLY', g.range(high, line - 0.12, line + 0.12, 0, 1, true), g.range(g.math('ADD', g.math('ADD', up, g.math('MULTIPLY', gully, 0.12)), g.math('MULTIPLY', g.math('SUBTRACT', grain, 0.5), 0.55)), 0.6, 0.72, 0, 1, true)) : 0;
      const stones = g.n('Bump', { Strength: 0.55, Distance: 5, Height: grain }).outputs[0];
      return {
        'Base Color': g.mix(lies, tone, [0.8, 0.84, 0.9, 1]),
        Roughness: g.range(lies, 0, 1, 0.92, 0.55),
        'Specular IOR Level': 0.25,
        Normal: g.n('Bump', { Strength: g.math('MULTIPLY', wooded, 0.9), Distance: 9, Height: wood, Normal: stones }).outputs[0],
      };
    });
  }

  /** How high the land is at a place. The sea counts with its highest waves. */
  level(x, y) {
    const sea = this.water ?? -Infinity;
    if (!this.land_) return Number.isFinite(sea) ? sea : 0;
    if (!this.graph) { C.view_layer.update(); this.graph = C.evaluated_depsgraph_get(); }
    const [hit, at] = this.land_.evaluated_get(this.graph).ray_cast([x, y, 20000], [0, 0, -1]);
    return Math.max(hit ? at[2] : 0, sea);
  }

  // Follow the moving water rather than projecting foam onto a fixed plane.
  // The wave mesh remembers each water parcel's rest position. Advect the
  // broad lace with that parcel and let the thin film inside it break up.
  surf(g, raw, where, time, far, foam) {
    const blend = (a, b, f) => g.vec('ADD', a, g.vec('SCALE', g.vec('SUBTRACT', b, a), undefined, f));
    const rest = g.n('Attribute', {}, { attribute_name: 'Surface rest' }).outputs.get('Vector');
    const pos = blend(where, rest, 0.72);
    const noise = (v, scale, detail) => g.n('TexNoise',
      { Vector: v, W: time, Scale: scale, Detail: detail, Roughness: 0.61 },
      { noise_dimensions: '4D' }).outputs;
    const eddy = noise(pos, 2.8, 4);
    const bent = g.vec('ADD', pos, g.vec('SCALE', eddy.get('Color'), undefined, 0.32));
    const line = scale => g.n('TexVoronoi', { Vector: bent, Scale: scale },
      { feature: 'DISTANCE_TO_EDGE' }).outputs[0];
    const width = g.range(raw, 0.1, 0.96, 0.015, 0.17, true);
    const threads = g.range(line(6), 0, width, 1, 0, true);
    const bubbles = g.range(line(24), 0, width, 1, 0, true);
    const detail = g.range(far, 4, 32, 1, 0, true);
    const broken = g.math('MULTIPLY_ADD', eddy[0], 2.25, g.math('SUBTRACT', raw, 1.125));
    const film = g.range(broken, 0.35, 0.99, 0, 1, true);
    const froth = g.math('MULTIPLY_ADD', bubbles, g.math('MULTIPLY', detail, 0.54), film);
    const pockets = g.range(noise(bent, 16, 2)[0], 0.29, 0.62, 0.08, 1, true);
    const lace = g.math('MULTIPLY', pockets, g.math('MULTIPLY_ADD', threads, 0.94, froth));
    const amount = g.range(raw, 0.04, 0.65, 0, Math.min(1, foam * 3.5), true);
    return g.math('MULTIPLY', amount, g.math('MINIMUM', 1, lace));
  }

  /** The sea out to the horizon. swell: metres; wind: m/s; along: how far the camera travels over it. */
  async sea({ swell = 0.9, wind = 9, turn, choppy = 1.1, foam = 0.12, foamColor, color = '#04161c', crest = '#1d6a6a', from = -12, along = 90, seed = 1, speed = 1, rough = 0.09, fine = 0.11, surface } = {}) {
    if (this.P.draft) fine *= 2.2;
    const ob = await this.ground('Sea', { from, along: along + 14, fine });
    this.waves(ob, { swell, wind, turn, choppy, foam, seed, speed });
    this.water = swell * 0.6;
    ob.cycles.use_deform_motion = false; // the camera is what blurs; a second sea for every frame costs too much
    if (surface) {
      ob.data.materials.append(surface);
      return ob;
    }
    const deep = hex(color);
    const glow = hex(crest);
    ob.data.materials.append(this.material('Water', (g) => {
      const where = g.n('NewGeometry').outputs.get('Position');
      const height = g.n('SeparateXYZ', { Vector: where }).outputs.get('Z');
      const far = g.n('CameraData').outputs.get('View Distance');
      const tide = g.n('Value');
      this.flow(g.tree, tide.outputs[0], 0.35 * (this.elapsed === undefined ? 1 : speed));
      const ripple = (scale, detail) => g.n('TexNoise', { Vector: where, W: tide.outputs[0], Scale: scale, Detail: detail, Roughness: 0.62, Distortion: 0.4 }, { noise_dimensions: '4D' }).outputs[0];
      // Ripples finer than the waves. They fade out with distance, where they would only be noise.
      const near = g.math('MULTIPLY', g.range(far, 6, 220, 1, 0.25), Math.min(1, 0.12 + wind / 8));
      const small = g.n('Bump', { Strength: g.math('MULTIPLY', near, 0.5), Distance: 0.05, Height: ripple(6.5, 8) }).outputs[0];
      const middle = g.n('Bump', { Strength: g.math('MULTIPLY', near, 0.5), Distance: 0.16, Height: ripple(1.9, 3), Normal: small }).outputs[0];
      const normal = g.n('Bump', { Strength: 0.35 * Math.min(1, 0.12 + wind / 8), Distance: 0.5, Height: ripple(0.35, 3), Normal: middle }).outputs[0];
      // Wind turns the sea into millions of small mirrors. Far out one pixel holds thousands of them: together they are
      // a rough surface, and that is what makes the wide path of light under a low sun.
      const mirrors = 0.42 * (1 - Math.exp(-((wind / 5) ** 2)));
      rough = Math.min(rough, mirrors);
      const inputs = {
        'Base Color': g.mix(g.range(height, swell * 0.2, swell * 1.5, 0, 1, true), deep, glow),
        Roughness: g.math('POWER', g.range(far, 0, 240, rough ** 3, mirrors ** 3), 1 / 3),
        IOR: 1.333,
        Normal: normal,
      };
      if (foam > 0) {
        const raw = g.n('Attribute', {}, { attribute_name: 'foam' }).outputs.get('Fac');
        let white;
        if (this.breakers?.length) {
          white = this.surf(g, raw, where, tide.outputs[0], far, foam);
        } else {
          const bent = g.vec('ADD', where, g.vec('SCALE', g.n('TexNoise', { Vector: where, W: tide.outputs[0], Scale: 1.1, Detail: 5, Roughness: 0.6 }, { noise_dimensions: '4D' }).outputs.get('Color'), undefined, 0.9));
          const web = (scale, thick) => g.range(g.n('TexVoronoi', { Vector: bent, Scale: scale }, { feature: 'DISTANCE_TO_EDGE' }).outputs[0], 0, g.math('ADD', 0.004, g.math('MULTIPLY', raw, thick)), 1, 0, true);
          const lace = g.math('ADD', g.math('MULTIPLY', web(1.7, 0.3), 0.6), g.math('MULTIPLY', web(5.5, 0.42), 0.55));
          const bits = g.range(ripple(9, 6), 0.34, 0.6, 0.25, 1, true);
          const curls = g.math('MULTIPLY', g.math('MULTIPLY', lace, bits), g.range(raw, 0, 0.55, 0, 1, true));
          white = g.math('MINIMUM', curls, 0.92);
        }
        inputs['Base Color'] = g.mix(white, inputs['Base Color'], foamColor ? hex(foamColor) : [0.62, 0.67, 0.69, 1]);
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
  waves(ob, { swell = 0.9, wind = 9, turn: heading, choppy = 1, foam = 0.12, seed = 1, speed = 1, count = 56 } = {}) {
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
      const centre = heading === undefined ? -Math.PI / 2 + 0.35 : (90 - heading) * Math.PI / 180;
      const turn = centre + (any() + any() + any() - 1.5) * spread * 1.6;
      list.push({ a, k: (w * w) / g0, w, x: Math.cos(turn), y: Math.sin(turn), p: any() * 2 * Math.PI });
    }
    const scale = swell / (4 * Math.sqrt(energy)); // swell is the height from trough to crest that a sailor would name
    const tree = D.node_groups.new('Waves', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const input = tree.nodes.new('NodeGroupInput');
    // Don't dirty a still ocean on every camera frame. Moving obstacles
    // remain live through the object inputs of the contact graph.
    const seconds = speed === 0 ? 0 : g.math('MULTIPLY', this.clock(g), speed);
    const where = g.n('GeometryNodeInputPosition').outputs[0];
    const reach = g.vec('LENGTH', where);
    let sum = null;
    let fold = null;
    // Keep the same phase and spectrum at every quality. The smaller modes
    // skip only the lowest-energy terms, never re-seed the wave field.
    const terms = this.groundPath && ['draft', 'preview'].includes(this.P.quality)
      ? list.sort((a, b) => b.a - a.a).slice(0, this.P.quality === 'draft' ? 20 : 36) : list;
    for (const o of terms) {
      const a = o.a * scale;
      const phase = g.math('ADD', g.vec('DOT_PRODUCT', where, [o.k * o.x, o.k * o.y, 0]), g.math('MULTIPLY_ADD', seconds, -o.w, o.p));
      // Far out the points stand too wide apart for the short waves: they would only flicker.
      const keep = o.k > 0.25 ? g.range(reach, 160 / o.k ** 0.5, 420 / o.k ** 0.5, 1, 0) : 1;
      const up = g.math('MULTIPLY', g.math('COSINE', phase), keep);
      const along = g.math('MULTIPLY', g.math('SINE', phase), keep);
      const q = -choppy * a;
      const move = g.n('CombineXYZ', { X: g.math('MULTIPLY', along, q * o.x), Y: g.math('MULTIPLY', along, q * o.y), Z: g.math('MULTIPLY', up, a) }).outputs[0];
      sum = sum ? g.vec('ADD', sum, move) : move;
      if (foam > 0) {
        const steep = g.math('MULTIPLY', up, a * o.k);
        fold = fold ? g.math('ADD', fold, steep) : steep;
      }
    }
    const surface = foam > 0 && this.breakers?.length
      ? g.n('GeometryNodeStoreNamedAttribute', { Geometry: input.outputs[0], Name: 'Surface rest', Value: where },
        { data_type: 'FLOAT_VECTOR', domain: 'POINT' }).outputs[0] : input.outputs[0];
    let shape = g.n('GeometryNodeSetPosition', { Geometry: surface, Offset: sum }).outputs[0];
    if (foam > 0) {
      let white = g.range(g.math('MULTIPLY', fold, choppy), 0.62 - foam * 1.6, 0.95 - foam * 1.2, 0, 1, true);
      // Where the sea breaks against something it is white too: more so when a wave comes in.
      const things = this.breakers ?? this.scene.objects.filter((o) => o.name.startsWith('Rock') || o.name.startsWith('Stone'));
      if (things.length) {
        const join = tree.nodes.new('GeometryNodeJoinGeometry');
        for (const o of things) g.link(g.n('GeometryNodeObjectInfo', { Object: o }, { transform_space: 'RELATIVE' }).outputs.get('Geometry'), join.inputs[0]);
        const near = g.n('GeometryNodeProximity', {}, { target_element: 'FACES' });
        g.link(join.outputs[0], near.inputs[0]);
        const baseline = 0.75, strength = 0.9 / swell;
        const wash = g.math('ADD', baseline, g.math('MULTIPLY', g.n('SeparateXYZ', { Vector: sum }).outputs.get('Z'), strength));
        // A shallow swell should leave a narrow, bright fringe near contact,
        // not wash a uniform sheet of foam over every sheltered inlet.
        const width = this.breakers ? Math.min(2.2, Math.max(0.24, 1.8 * swell)) : 2.2;
        const edge = g.range(g.math('DIVIDE', near.outputs.get('Distance'), g.math('MAXIMUM', wash, 0.15)),
          this.breakers ? 0.11 * width : 0.25, width, 1, 0, true);
        if (this.breakers) {
          // Bound the maximum wash even if all wave crests coincide. The
          // distance to the moving bounds is never greater than the distance
          // to the nearest face. Beyond this limit Contact is exactly zero.
          const crestHeight = terms.reduce((sum, o) => sum + o.a * scale, 0);
          const limit = width * (baseline + strength * crestHeight) + 0.001;
          const bounds = g.n('GeometryNodeBoundBox', { Geometry: join.outputs[0] });
          const closest = g.vec('MAXIMUM', bounds.outputs.get('Min'), g.vec('MINIMUM', bounds.outputs.get('Max'), where));
          const nearby = g.math('LESS_THAN', g.vec('DISTANCE', where, closest), limit);
          // Resolve contact once, on the incoming surface. Let the crest
          // climb the rock, leaving pockets where it has fallen away.
          shape = g.n('GeometryNodeStoreNamedAttribute', { Geometry: shape, Selection: nearby, Name: 'Contact', Value: edge },
            { data_type: 'FLOAT', domain: 'POINT' }).outputs[0];
          const touch = g.n('GeometryNodeInputNamedAttribute', { Name: 'Contact' }, { data_type: 'FLOAT' }).outputs[0];
          const ripple = g.n('TexNoise', { Vector: where, W: g.math('MULTIPLY', seconds, 0.84),
            Scale: 1.65 / width, Detail: 2, Roughness: 0.61 }, { noise_dimensions: '4D' }).outputs[0];
          const rise = Math.min(0.16, 0.31 * swell, foam * swell);
          const crest = g.range(ripple, 0.26, 0.71, -0.21 * rise, rise, true);
          const lift = g.math('MULTIPLY', g.math('MULTIPLY', touch, touch), crest);
          shape = g.n('GeometryNodeSetPosition', { Geometry: shape, Selection: g.math('GREATER_THAN', touch, 0),
            Offset: g.n('CombineXYZ', { Z: lift }).outputs[0] }).outputs[0];
          white = g.math('MAXIMUM', white, touch);
        } else {
          white = g.math('MAXIMUM', white, edge);
        }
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

  // A custom surface keeps all its authored colours, roughness and layers.
  // Only a stone with explicit relief supplies the named attributes. For
  // other users of this material the strength attribute reads as zero.
  stoneNormal(g, normal) {
    const strata = g.n('Attribute', {}, { attribute_name: 'Stone strata' }).outputs.get('Vector');
    const data = g.n('Attribute', {}, { attribute_name: 'Stone relief' }).outputs.get('Vector');
    const detail = g.n('SeparateXYZ', { Vector: data }).outputs;
    const view = g.n('CameraData').outputs.get('View Distance');
    const near = g.math('MULTIPLY', g.range(view, 3, 35, 1, 0, true), detail.get('X'));
    const split = g.range(detail.get('Y'), 0.2, 0.78, 0, 1, true);
    const fine = g.n('TexNoise', { Vector: strata, Scale: 3.5, Detail: 3, Roughness: 0.6 }).outputs[0];
    const ridge = g.range(fine, 0.39, 0.62, -0.24, 0.28, true);
    const chipped = g.math('MULTIPLY_ADD', split, -0.85, ridge);
    return g.n('Bump', { Height: chipped, Distance: 0.08, Strength: near, ...(normal ? { Normal: normal } : {}) }).outputs[0];
  }

  /** Weathered stone. tide: the height up to which it is wet, or null. */
  rockOf(color = '#4b4641', tide = null, relief = 0) {
    if (!this.rock) this.rock = new Map();
    const key = `${color}|${tide}|${relief}`;
    if (!this.rock.has(key)) this.rock.set(key, this.material('Stone', (g) => {
      const location = g.n('NewGeometry').outputs.get('Position');
      // Surface grain follows the stone, the waterline stays in the world.
      const where = this.groundPath ? g.n('TexCoord').outputs.get('Object') : location;
      const grain = g.n('TexNoise', { Vector: where, Scale: 0.9, Detail: 12, Roughness: 0.66 }).outputs[0];
      const layers = g.n('TexNoise', { Vector: g.n('Mapping', { Vector: where, Scale: [0.16, 0.16, 1.1] }).outputs[0], Scale: 1, Detail: 9, Roughness: 0.6, Distortion: 0.6 }).outputs[0];
      const runs = g.n('TexNoise', { Vector: g.n('Mapping', { Vector: where, Scale: [1.6, 1.6, 0.05] }).outputs[0], Scale: 1, Detail: 8, Roughness: 0.6 }).outputs[0];
      const cracks = g.n('TexVoronoi', { Vector: g.n('Mapping', { Vector: where, Scale: [0.5, 0.5, 0.32] }).outputs[0], Scale: 1, Detail: 3, Roughness: 0.55 }, { feature: 'DISTANCE_TO_EDGE' }).outputs[0];
      const z = g.n('SeparateXYZ', { Vector: location }).outputs.get('Z');
      const wet = tide === null ? 0 : g.range(g.math('ADD', z, g.math('MULTIPLY', runs, -3)), tide - 0.6, tide + 1.6, 1, 0, true);
      const base = hex(color);
      const by = (k) => [base[0] * k, base[1] * k, base[2] * k, 1];
      let tone = g.mix(g.range(layers, 0.35, 0.65, 0, 1, true), by(0.55), by(1.25));
      tone = g.mix(g.range(runs, 0.5, 0.72, 0, 0.75, true), tone, by(0.22));
      const split = g.math('MULTIPLY', g.range(cracks, 0, 0.018, 0.65, 0, true), g.range(grain, 0.47, 0.6, 0, 1, true));
      tone = g.mix(split, tone, by(0.14));
      if (tide !== null) tone = g.mix(wet, tone, by(0.16));
      let height = g.math('ADD', g.math('MULTIPLY', grain, 0.7), g.math('MULTIPLY', split, -0.25));
      let rough = tide === null ? 0.85 : g.range(wet, 0, 1, 0.82, 0.24);
      if (relief) {
        // Bedding bends over the scale of the whole outcrop. The exposed
        // seam, surface colour and roughness share a map so they agree when
        // the key rakes across it. Fine pits die off before they can shimmer.
        const view = g.n('CameraData').outputs.get('View Distance');
        const near = g.range(view, 6, 75, relief, 0);
        const p = g.vec('MULTIPLY', where, [0.72, 0.95, 3.6]);
        const seams = g.n('TexNoise', { Vector: p, Scale: 0.85, Detail: 6, Roughness: 0.62, Distortion: 0.36 }).outputs[0];
        const fissure = g.math('MULTIPLY', g.range(seams, 0.48, 0.39, 0, relief, true), g.range(grain, 0.27, 0.65));
        const vein = g.math('MULTIPLY', g.range(seams, 0.53, 0.66, 0, relief, true), g.range(layers, 0.3, 0.65));
        const pit = g.n('TexNoise', { Vector: where, Scale: 12, Detail: 3, Roughness: 0.76 }).outputs[0];
        const grit = g.math('MULTIPLY', g.math('SUBTRACT', pit, 0.5), near);
        height = g.math('ADD', height, g.math('ADD', g.math('MULTIPLY', fissure, -0.8), g.math('MULTIPLY', grit, 0.65)));
        tone = g.mix(vein, g.mix(fissure, tone, by(0.07)), by(2.4));
        rough = g.math('ADD', rough, g.math('MULTIPLY', grit, 0.33));
      }
      return {
        'Base Color': tone,
        Roughness: rough,
        'Specular IOR Level': 0.4,
        Normal: g.n('Bump', { Strength: 0.55, Distance: 0.12, Height: height }).outputs[0],
      };
    }));
    return this.rock.get(key);
  }

  /** A hewn block of stone: worn edges, dents and layers you can see from close by. It is dark and wet at the foot. */
  async stone(name, size, at, { color = '#4b4641', wear = 0.35, seed = 1, tide = 0, step = 0.16, turn = 0, round: worn = 0.16, relief = 0, surface, strata = false } = {}) {
    const mat = surface ?? this.rockOf(color, tide, relief);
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
    const ob = this.link(name, D.meshes.new(name), mat);
    await ba.bulk.mesh_upload({ object: ob.name, positions: new Float32Array(verts), face_vertices: new Int32Array(faces), face_sizes: new Int32Array(faces.length / 4).fill(4), smooth: true });
    if (!ob.data.materials.length) ob.data.materials.append(mat);
    ob.location = at;
    ob.rotation_euler = [0, 0, turn];
    const tree = D.node_groups.new('Wear', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    let weld = g.n('GeometryNodeMergeByDistance', { Geometry: tree.nodes.new('NodeGroupInput').outputs[0], Distance: Math.min(0.001, ...size.map(v => v * 0.1)) }).outputs[0];
    const where = g.n('GeometryNodeInputPosition').outputs[0];
    const from = g.vec('ADD', where, [seed * 17.3, seed * 5.1, seed * 9.7]);
    // Corners and edges are rounded off first, then dented.
    const half = size.map((v) => v / 2);
    const round = Math.min(...half) * worn + Math.min(0.05, ...half) * (1 - worn);
    const inner = g.vec('MINIMUM', g.vec('MAXIMUM', where, half.map((v) => -(v - round))), half.map((v) => v - round));
    const out = g.vec('NORMALIZE', g.vec('SUBTRACT', where, inner));
    const soft = g.vec('ADD', inner, g.vec('SCALE', out, undefined, round));
    const big = g.math('SUBTRACT', g.n('TexNoise', { Vector: from, Scale: 0.22, Detail: 3, Roughness: 0.5 }).outputs[0], 0.5);
    const mid = g.math('SUBTRACT', g.n('TexNoise', { Vector: g.vec('MULTIPLY', from, [1, 1, 2.2]), Scale: 0.8, Detail: 7, Roughness: 0.6 }).outputs[0], 0.5);
    let dent = g.math('ADD', g.math('MULTIPLY', big, 2.2 * wear), g.math('MULTIPLY', mid, 1.1 * wear));
    let direction = out, core = soft;
    if (relief && surface && !strata) {
      // Preserve the silhouette of unlit art and existing material overrides
      // whose authors did not ask for the additional rock relief.
      const fault = g.n('TexVoronoi', { Vector: g.vec('MULTIPLY', from, [0.65, 0.85, 1.6]), Scale: 1.1 }, { feature: 'DISTANCE_TO_EDGE' }).outputs[0];
      dent = g.math('SUBTRACT', dent, g.range(fault, 0.16, 0, 0, Math.min(0.2, Math.min(...half) * 0.24) * relief * wear));
    } else if (relief) {
      // Fracture along tilted beds of varying thickness. Preserve rest
      // coordinates before displacement so the texture stays on each chip.
      const any = random(seed + 167);
      const offset = [any() * 31, any() * 31, any() * 31];
      const tilt = g.vec('DOT_PRODUCT', where, [(any() - 0.5) * 0.65, (any() - 0.5) * 0.82, 0]);
      const layer = g.vec('ADD', where, g.n('CombineXYZ', { Z: tilt }).outputs[0]);
      const bent = g.vec('ADD', layer, g.vec('SCALE', g.n('TexNoise', { Vector: layer, Scale: 1.1, Detail: 3, Roughness: 0.56 }).outputs.get('Color'), undefined, 0.19));
      const beds = g.vec('ADD', g.vec('MULTIPLY', bent, [1.25, 1.45, 3.6]), offset);
      // Evaluate both Voronoi distances once per vertex, not per path-traced
      // sample. A small distance difference marks the joint between slabs.
      const input = { Vector: beds, Scale: 1 };
      const first = g.n('TexVoronoi', input);
      const second = g.n('TexVoronoi', input, { feature: 'F2' });
      const edge = g.math('SUBTRACT', second.outputs[0], first.outputs[0]);
      const joint = g.range(edge, 0.016, 0.24, 1, 0, true);
      if (strata) {
        const store = (name, type, value) => g.n('GeometryNodeStoreNamedAttribute', {
          Geometry: weld, Name: name, Value: value,
        }, { data_type: type, domain: 'POINT' }).outputs[0];
        weld = store('Stone strata', 'FLOAT_VECTOR', beds);
        weld = store('Stone relief', 'FLOAT_VECTOR', g.n('CombineXYZ', { X: relief, Y: joint }).outputs[0]);
      }
      const ledge = g.n('SeparateXYZ', { Vector: first.outputs.get('Color') }).outputs.get('X');
      const cut = g.math('SUBTRACT', g.math('SUBTRACT', ledge, 0.42), joint);
      const radius = Math.min(...half);
      const rock = Math.min(0.3, radius * 0.42) * relief * wear * (1 - 0.65 * worn);
      const slope = g.vec('DOT_PRODUCT', where, [(any() - 0.5) * 1.7 / half[0], (any() - 0.5) / half[1], 0.72 / half[2]]);
      const erosion = Math.min(1, relief * wear);
      const shear = g.math('MULTIPLY', g.math('MAXIMUM', g.math('SUBTRACT', slope, 0.38), 0), -radius * erosion * 0.55);
      const height = g.n('SeparateXYZ', { Vector: where }).outputs.get('Z');
      const retreat = g.range(height, -0.1 * half[2], half[2], 0, -erosion * 0.52);
      const shoulder = g.vec('SCALE', g.vec('MULTIPLY', soft, [1, 0.85, 0]), undefined, retreat);
      core = g.vec('ADD', g.vec('ADD', soft, shoulder), g.n('CombineXYZ', { Z: shear }).outputs[0]);
      const wornCut = g.n('GeometryNodeBlurAttribute', { Value: cut, Iterations: 1, Weight: 0.8 }, { data_type: 'FLOAT' }).outputs[0];
      dent = g.math('ADD', g.math('MULTIPLY', dent, 1 - 0.7 * relief), g.math('MULTIPLY', wornCut, rock));
      // Avoid folded faces at the edge when wear cuts deeper than the bevel.
      dent = g.math('MAXIMUM', -radius * 0.58, g.math('MINIMUM', dent, radius * 0.62));
      direction = g.vec('NORMALIZE', g.vec('ADD', g.vec('NORMALIZE', where), g.vec('SCALE', out, undefined, 0.34)));
    }
    const moved = g.vec('ADD', core, g.vec('SCALE', direction, undefined, dent));
    g.link(g.n('GeometryNodeSetPosition', { Geometry: weld, Position: moved }).outputs[0], tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Wear', 'NODES').node_group = tree;
    return ob;
  }

  /** A look for box(), slab(), letters() and liquid(): 'chrome', 'gold', 'glass', 'black', 'stone', 'light' or a colour such as '#8d0f1c'. */
  finish(look = 'chrome', { shimmer = 0 } = {}) {
    if (look && look.name) return look;
    if (look === 'stone') return this.rockOf();
    if (look === 'light') {
      const mat = D.materials.new('Light');
      const g = nodes(mat.node_tree);
      this.air(g, g.n('Emission', { Color: hex(this.P.primary_color), Strength: 6 }).outputs[0]);
      return mat;
    }
    const kinds = {
      chrome: { 'Base Color': [0.93, 0.94, 0.95, 1], Metallic: 1, Roughness: 0.035 },
      gold: { 'Base Color': [1, 0.68, 0.28, 1], Metallic: 1, Roughness: 0.12 },
      glass: { 'Base Color': [0.97, 0.99, 1, 1], Roughness: 0, IOR: 1.45, 'Transmission Weight': 1 },
      black: { 'Base Color': [0.004, 0.004, 0.005, 1], Roughness: 0.06, 'Specular IOR Level': 0.6 },
    };
    const set = kinds[look] || { 'Base Color': hex(look), Roughness: 0.07, 'Specular IOR Level': 0.6, 'Coat Weight': 1, 'Coat Roughness': 0.02 };
    return this.material(`Finish ${look}`, (g) => {
      const inputs = { ...set };
      if (shimmer) {
        const tide = g.n('Value');
        drive(tide.outputs[0], `frame*${0.3 / this.P.fps}`);
        const flow = g.n('TexNoise', { Vector: g.n('TexCoord').outputs.get('Object'), W: tide.outputs[0], Scale: 0.9, Detail: 2, Roughness: 0.4 }, { noise_dimensions: '4D' }).outputs[0];
        inputs.Normal = g.n('Bump', { Strength: 0.35 * shimmer, Distance: 0.5, Height: flow }).outputs[0];
      }
      return inputs;
    });
  }

  /** Something that should not be here: a tall slab, smooth as glass. look: see finish(). */
  slab(name, size, at, { look = 'black', turn = 0, bevel = 0.03 } = {}) {
    const ob = this.box(name, size, at, this.finish(look), bevel);
    ob.rotation_euler = [0, 0, turn];
    return ob;
  }

  /** A picture as a huge, thin screen that shines by itself: the clip's own picture unless you name a path. at: the middle of its foot. */
  screen({ width = 16, at = [0, 40, 0], turn = 0, path = this.P.image_path, bright = 1.2 } = {}) {
    if (!path) throw new Error('screen() needs a picture: this clip has none, so name a path');
    const image = D.images.load(path);
    const height = (width * image.size[1]) / image.size[0];
    const back = this.slab('Screen', [width + 0.3, 0.3, height + 0.3], [at[0] + 0.16 * -Math.sin(turn), at[1] + 0.16 * Math.cos(turn), at[2] + height / 2], { look: 'black', turn });
    const mat = D.materials.new('Picture');
    const g = nodes(mat.node_tree);
    const seen = g.n('TexImage', { Vector: g.n('TexCoord').outputs.get('UV') }, { image, extension: 'EXTEND' }).outputs.get('Color');
    this.air(g, g.n('Emission', { Color: seen, Strength: bright * 2 ** -this.exposure }).outputs[0]);
    const mesh = D.meshes.new('Picture');
    mesh.from_pydata([[-width / 2, 0, 0], [width / 2, 0, 0], [width / 2, 0, height], [-width / 2, 0, height]], [], [[0, 1, 2, 3]]);
    const uv = mesh.uv_layers.new();
    [[0, 0], [1, 0], [1, 1], [0, 1]].forEach((p, i) => { uv.data[i].uv = p; });
    mesh.update();
    const ob = this.link('Picture', mesh, mat);
    ob.location = at;
    ob.rotation_euler = [0, 0, turn];
    return [ob, back];
  }

  /** Columns of worn stone at spots [x, y, z] of their feet. */
  async columns(spots, { height = 16, radius = 1.05, color = '#8a7f70', wear = 0.5, broken = [], seed = 3 } = {}) {
    const mat = this.rockOf(color, null);
    const around = 96;
    // From the foot up: [height, radius], as parts of the column's own.
    const outline = [[0, 1.45], [0.022, 1.45], [0.024, 1.36], [0.034, 1.42], [0.044, 1.3], [0.05, 1.12], [0.056, 1.0]];
    for (let i = 1; i <= 60; i++) outline.push([0.056 + (0.874 * i) / 60, 1 - 0.14 * (i / 60) ** 1.7]);
    outline.push([0.936, 0.9], [0.944, 0.98], [0.958, 1.22], [0.968, 1.36], [0.97, 1.5], [1, 1.5]);
    const build = (outline, stump) => {
      const verts = [];
      const faces = [];
      outline.forEach(([z, r], j) => {
        const shaft = z > 0.056 && z < 0.932;
        for (let i = 0; i < around; i++) {
          const a = (i / around) * 2 * Math.PI;
          const flute = shaft ? 1 - 0.055 * Math.abs(Math.sin(a * 10)) ** 0.7 : 1;
          const jag = stump && j > outline.length - 6 ? (Math.sin(a * 2 + stump) * 0.5 + Math.sin(a * 5 + stump * 3) * 0.2) * radius * 0.7 * (1 - Math.min(1, r / 0.9) * 0.2) : 0;
          verts.push([Math.cos(a) * r * radius * flute, Math.sin(a) * r * radius * flute, z * height + jag]);
          if (j) { const b = (j - 1) * around; const c = j * around; const k = (i + 1) % around; faces.push([b + i, b + k, c + k, c + i]); }
        }
      });
      faces.push(Array.from({ length: around }, (_, i) => (outline.length - 1) * around + i));
      const mesh = D.meshes.new('Column');
      mesh.from_pydata(verts, [], faces);
      mesh.polygons.foreach_set('use_smooth', new Array(faces.length).fill(true));
      mesh.materials.append(mat);
      mesh.update();
      return mesh;
    };
    const mesh = build(outline, 0);
    const tree = D.node_groups.new('Age', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'INPUT', socket_type: 'NodeSocketGeometry' });
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const self = g.n('GeometryNodeObjectInfo', { Object: null }, { transform_space: 'ORIGINAL' });
    g.link(g.n('GeometryNodeSelfObject').outputs[0], self.inputs.get('Object'));
    const from = g.vec('ADD', g.vec('ADD', g.n('GeometryNodeInputPosition').outputs[0], self.outputs.get('Location')), [seed * 7.1, 0, seed * 3.3]);
    const dent = g.math('ADD', g.math('MULTIPLY', g.math('SUBTRACT', g.n('TexNoise', { Vector: from, Scale: 0.5, Detail: 5, Roughness: 0.55 }).outputs[0], 0.5), 0.35 * wear), g.math('MULTIPLY', g.range(g.n('TexNoise', { Vector: from, Scale: 1.9, Detail: 6, Roughness: 0.6 }).outputs[0], 0.28, 0.42, -1, 0, true), 0.12 * wear));
    g.link(g.n('GeometryNodeSetPosition', { Geometry: tree.nodes.new('NodeGroupInput').outputs[0], Offset: g.vec('SCALE', g.n('GeometryNodeInputNormal').outputs[0], undefined, dent) }).outputs[0], tree.nodes.new('NodeGroupOutput').inputs[0]);
    const any = random(seed);
    return spots.map(([x, y, z = 0], i) => {
      const cut = 0.25 + any() * 0.45;
      const rest = outline.filter(([z]) => z < cut);
      const ob = this.link('Stone column', broken.includes(i) ? build([...rest, [cut, 0.95], [cut + 0.004, 0.8], [cut + 0.002, 0.55], [cut - 0.004, 0.3], [cut, 0.02]], 1 + any() * 5) : mesh);
      ob.location = [x, y, z];
      ob.rotation_euler = [(any() - 0.5) * 0.02, (any() - 0.5) * 0.02, any() * 6.28];
      ob.modifiers.new('Age', 'NODES').node_group = tree;
      return ob;
    });
  }

  /** Stairs of stone going up and away. at: the middle of the lowest step's front edge. */
  steps({ count = 24, width = 8, rise = 0.32, run = 0.7, at = [0, 20, 0], turn = 0, color = '#8a7f70', look } = {}) {
    const mat = look ? this.finish(look) : this.rockOf(color, null);
    const [c, s] = [Math.cos(turn), Math.sin(turn)];
    const all = [];
    for (let i = 0; i < count; i++) {
      const deep = (i + 0.5) * run;
      const ob = this.box('Stone step', [width, run + 0.04, rise], [at[0] - s * deep, at[1] + c * deep, at[2] + (i + 0.5) * rise], mat, 0.025);
      ob.rotation_euler = [0, 0, turn];
      all.push(ob);
    }
    return all;
  }

  /** Words as tall as houses, standing on the ground. They face the camera's start. at: the middle of their foot. */
  letters(text, { height = 9, depth = 2, at = [0, 60, 0], turn = 0, look = 'stone', bevel = 0.05, spacing = 1 } = {}) {
    const data = D.curves.new('Letters', 'FONT');
    data.body = text;
    const path = this.P.font_path;
    if (path) {
      // Keep Blender handles scoped to the current scene. Every label gets
      // its own editable text curve but shares a single loaded typeface.
      this.letterFonts ??= new Map();
      if (!this.letterFonts.has(path)) {
        try { this.letterFonts.set(path, D.fonts.load(path)); }
        catch (e) { this.letterFonts.set(path, null); } // Use the built-in face.
      }
      const font = this.letterFonts.get(path);
      if (font) data.font = font;
    }
    data.align_x = 'CENTER';
    data.size = height / 0.7;
    data.space_character = spacing;
    data.extrude = depth / 2;
    data.bevel_depth = bevel;
    data.bevel_resolution = 3;
    data.resolution_u = 16;
    data.materials.append(typeof look === 'string' ? this.finish(look) : look);
    const ob = D.objects.new('Letters', data);
    this.scene.collection.objects.link(ob);
    ob.location = at;
    ob.rotation_euler = [Math.PI / 2, 0, turn];
    return ob;
  }

  /** Night: nothing is lit but what a lamp, or a thing that shines, reaches. In the place of sky(). */
  dark(level = 0) {
    const world = this.scene.world || D.worlds.new('Dark');
    this.scene.world = world;
    world.node_tree.nodes.get('Background').inputs.get('Color').default_value = [level, level, level, 1];
    return world;
  }

  /** A softbox: at and to are points, size [w, h] in metres, power in watts. The camera does not see it. */
  lamp(name, at, to, size, power, color = '#ffffff') {
    const data = D.lights.new(name, 'AREA');
    data.shape = 'RECTANGLE';
    [data.size, data.size_y] = size;
    data.energy = power;
    data.color = hex(color).slice(0, 3);
    const ob = this.link(name, data);
    ob.location = at;
    ob.rotation_euler = Vector(to.map((v, i) => v - at[i])).to_track_quat('-Z', 'Y').to_euler();
    ob.visible_camera = false;
    return ob;
  }

  /**
   * The words of the clip as a block around the origin, facing -y and as large as wide x high metres allow. They break
   * into lines where the block gets largest. face: a font file, unless the brand has a typeface. Returns the letters
   * and the small line below them, or none: that one is plain light, which comes on when the title can be read.
   */
  title({ wide, high, depth = 0.2, bevel = 0.02, spacing = 1, leading = 1.12, face, caps = false }) {
    const P = this.P;
    const say = (t) => (caps ? String(t).toUpperCase() : String(t));
    const font = (() => { for (const path of [P.font_path, face]) { if (path) { try { return D.fonts.load(path); } catch (e) { /* the next one */ } } } return null; })();
    const line = (name, text, size, deep, space) => {
      const data = D.curves.new(name, 'FONT');
      data.body = text;
      if (font) data.font = font;
      data.align_x = 'CENTER';
      data.size = size;
      data.space_character = space;
      data.extrude = deep / 2;
      data.bevel_depth = bevel;
      data.bevel_resolution = 3;
      data.resolution_u = 24;
      const ob = D.objects.new(name, data);
      this.scene.collection.objects.link(ob);
      ob.rotation_euler = [Math.PI / 2, 0, 0];
      return ob;
    };
    const measure = (text, space) => { // [width, top, bottom] of size 1
      const ob = line('Measure', text, 1, 0, space);
      ob.data.bevel_depth = 0;
      C.view_layer.update();
      const box = ob.bound_box.map((c) => [c[0], c[1]]);
      D.objects.remove(ob);
      return [Math.max(...box.map((c) => c[0])) - Math.min(...box.map((c) => c[0])), Math.max(...box.map((c) => c[1])), Math.min(...box.map((c) => c[1]))];
    };
    const text = say(P.headline || ' ').trim();
    const words = text.split(/\s+/);
    const cap = measure('H', 1)[1];
    const ways = text.includes('\n') ? [text.split('\n').map((l) => l.trim())] : [1, 2, 3, 4].filter((n) => n <= words.length).map((n) => {
      const most = Math.max(text.length / n, ...words.map((w) => w.length));
      const out = [''];
      for (const w of words) { if (out.at(-1) && out.length < n && out.at(-1).length + 1 + w.length / 2 > most) out.push(w); else out[out.length - 1] += (out.at(-1) ? ' ' : '') + w; }
      return out;
    });
    const under = say(P.subheadline || '').trim();
    const foot = under ? 0.68 : 0;
    const sizes = ways.map((lines) => {
      const w = Math.max(...lines.map((l) => measure(l, spacing)[0]));
      const h = cap * (1 + (lines.length - 1) * leading);
      return Math.min(wide / w, (high - foot) / h);
    });
    const best = sizes.indexOf(Math.max(...sizes));
    const size = sizes[best];
    const lines = ways[best];
    const step = size * cap * leading;
    const block = size * cap * (1 + (lines.length - 1) * leading);
    const top = (block + foot) / 2 - size * cap;
    const letters = lines.map((l, i) => { const ob = line('Title', l, size, depth, spacing); ob.location = [0, 0, top - i * step]; return ob; });
    let below = null;
    if (under) {
      below = line('Below', under, Math.min(0.19 / cap, wide / measure(under, 1.25)[0]), 0, 1.25);
      below.data.bevel_depth = 0;
      below.location = [0, -0.03, -(block + foot) / 2];
      const lit = this.material('Below', { 'Base Color': [0, 0, 0, 1], 'Specular IOR Level': 0, 'Emission Color': hex(P.accent_color || '#ffffff') }, { air: 0 });
      animate(lit.node_tree, 'nodes["Principled BSDF"].inputs["Emission Strength"].default_value', null, [[1, 0], [1 + P.frames * 0.4, 0], [1 + P.frames * 0.65, 1]]);
      below.data.materials.append(lit);
    }
    C.view_layer.update();
    const width = Math.max(...letters.map((o) => o.dimensions.x));
    return { letters, below, width, height: block + foot, size: size * cap };
  }

  /** Cuts the letters of title() into a wall whose front is y = 0. They themselves come to lie `depth` metres deep in it. */
  press(wall, words, depth) {
    wall.modifiers.clear();
    wall.data.polygons.foreach_set('use_smooth', new Array(6).fill(false));
    const cuts = [];
    const tools = words.letters.map((ob, i) => {
      const cut = ob.copy();
      cut.data = ob.data.copy();
      cut.data.extrude = depth;
      cut.data.bevel_depth = 0;
      cut.data.resolution_u = 8;
      this.scene.collection.objects.link(cut);
      C.view_layer.update();
      const tool = this.link(`Cut ${i}`, D.meshes.new_from_object(cut.evaluated_get(C.evaluated_depsgraph_get())));
      tool.matrix_world = cut.matrix_world;
      D.objects.remove(cut);
      const weld = tool.modifiers.new('Weld', 'WELD');
      weld.merge_threshold = 0.0001;
      const mod = wall.modifiers.new(`Cut ${i}`, 'BOOLEAN');
      mod.operation = 'DIFFERENCE';
      mod.solver = 'MANIFOLD';
      cuts.push(mod);
      mod.object = tool;
      ob.location = [ob.location.x, depth + ob.data.extrude - 0.01, ob.location.z]; // a hair above the floor
      return tool;
    });
    // The result is kept, so that no frame has to cut again.
    C.view_layer.update();
    let mesh = D.meshes.new_from_object(wall.evaluated_get(C.evaluated_depsgraph_get()));
    // Some fonts have overlapping contours. The fast boolean can lose the entire wall.
    if (mesh.vertices.length <= 8) {
      D.meshes.remove(mesh);
      for (const cut of cuts) {
        cut.solver = 'EXACT';
        cut.use_self = true;
        cut.use_hole_tolerant = true;
      }
      C.view_layer.update();
      mesh = D.meshes.new_from_object(wall.evaluated_get(C.evaluated_depsgraph_get()));
    }
    wall.modifiers.clear();
    wall.data = mesh;
    for (const tool of tools) D.objects.remove(tool);
  }

  /** A body of liquid that hangs in the air and never keeps its shape. size: metres across. look: see finish(). */
  liquid({ at = [0, 30, 6], size = 5, look = 'chrome', drops = 10, speed = 1, seed = 1 } = {}) {
    const any = random(seed * 31 + 7);
    const data = D.metaballs.new('Liquid');
    data.threshold = 0.35;
    data.resolution = size / 22;
    data.render_resolution = size / (this.P.draft ? 40 : 90);
    data.materials.append(this.finish(look, { shimmer: 1 }));
    const ob = this.link('Liquid', data);
    ob.location = at;
    const last = this.scene.frame_end;
    const turnOf = (2 * Math.PI) / this.P.fps;
    for (let i = 0; i < drops; i++) {
      const e = data.elements.new();
      const far = i ? size * (0.16 + 0.24 * any()) : 0;
      e.radius = size * (i ? 0.2 + 0.16 * any() : 0.42);
      const [a, b, c] = [any() * 6.28, any() * 6.28, any() * 6.28];
      const [u, v, w] = [0.05 + any() * 0.11, 0.05 + any() * 0.11, 0.04 + any() * 0.09].map((k) => k * speed * turnOf);
      const spot = (f) => {
        const at = this.elapsed === undefined ? f : f - 1 + this.elapsed * this.P.fps;
        return [Math.cos(a + u * at) * far, Math.sin(b + v * at) * far, Math.sin(c + w * at) * far * 0.9];
      };
      const keys = [[], [], []];
      for (let f = 1; f <= last; f += 2) spot(f).forEach((p, k) => keys[k].push([f, p]));
      if (this.elapsed !== undefined && last % 2 === 0) spot(last).forEach((p, k) => keys[k].push([last, p]));
      keys.forEach((k, n) => animate(data, `elements[${i}].co`, n, k));
    }
    return ob;
  }

  /**
   * A moon or a planet behind everything. size: degrees across (the real moon has 0.5); up and turn: where it stands, in
   * degrees. broken: 0 to 1, how wide a chasm splits it from the top; light the colour of glow stands in it and runs
   * through cracks across its face, further and further during the part of the shot that wakes gives.
   */
  moon({ size = 16, up = 14, turn = 8, color = '#e2dccf', seed = 1, bright = 0.9, full = 0.45, broken = 0, glow = '#ffc84a', wakes = [0, 0.8], cue } = {}) {
    const rad = Math.PI / 180;
    const dir = [Math.sin(turn * rad) * Math.cos(up * rad), Math.cos(turn * rad) * Math.cos(up * rad), Math.sin(up * rad)];
    const away = Math.max(15000, 11000 / (1 - Math.tan((size / 2) * rad))); // a huge one must not reach into the clouds
    const mesh = D.meshes.new('Moon');
    const [rows, cols] = [96, 192];
    const verts = [];
    const faces = [];
    for (let j = 0; j <= rows; j++) for (let i = 0; i < cols; i++) { const [a, b] = [(j / rows) * Math.PI, (i / cols) * 2 * Math.PI]; verts.push([Math.sin(a) * Math.cos(b), Math.sin(a) * Math.sin(b), Math.cos(a)]); }
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) { const k = (i + 1) % cols; faces.push([j * cols + i, (j + 1) * cols + i, (j + 1) * cols + k, j * cols + k]); }
    mesh.from_pydata(verts, [], faces);
    mesh.polygons.foreach_set('use_smooth', new Array(faces.length).fill(true));
    mesh.update();
    const mat = D.materials.new('Moon');
    const g = nodes(mat.node_tree);
    const where = g.vec('ADD', g.n('TexCoord').outputs.get('Object'), [seed * 3.1, seed * 1.7, 0]);
    // Lit from where the sun is, but never seen from its dark side only.
    const sun = this.sun || [0.6, -0.6, 0.5];
    const from = [0, 1, 2].map((k) => sun[k] * (1 - full * 0.55) - dir[k] * full);
    const len = Math.hypot(...from);
    const plains = g.n('TexNoise', { Vector: where, Scale: 1.5, Detail: 8, Roughness: 0.58, Distortion: 0.6 }).outputs[0];
    const crater = (scale) => { const d = g.n('TexVoronoi', { Vector: g.vec('ADD', where, g.vec('SCALE', g.n('TexNoise', { Vector: where, Scale: scale * 1.5, Detail: 3 }).outputs.get('Color'), undefined, 0.16 / scale)), Scale: scale, Randomness: 1 }).outputs.get('Distance'); return g.math('SUBTRACT', g.range(d, 0.02, 0.24, 0, 1, true), g.math('MULTIPLY', g.range(d, 0.22, 0.42, 0, 1, true), 0.35)); };
    const relief = g.math('ADD', g.math('ADD', g.math('MULTIPLY', crater(4), 0.6), g.math('MULTIPLY', crater(11), 0.3)), g.math('ADD', g.math('MULTIPLY', crater(27), 0.14), g.math('MULTIPLY', plains, 0.5)));
    const r = away * Math.tan((size / 2) * rad);
    const normal = g.n('Bump', { Strength: 1, Distance: 0.05 * r, Height: relief }).outputs[0];
    const lit = g.math('POWER', g.math('MAXIMUM', g.vec('DOT_PRODUCT', normal, from.map((v) => v / len)), 0), 0.8);
    const base = hex(color);
    const tone = g.mix(g.range(plains, 0.4, 0.6, 0, 1, true), base.map((v, i) => (i < 3 ? v * 0.3 : 1)), base);
    let face = g.vec('SCALE', tone, undefined, g.math('MULTIPLY', lit, bright));
    let sky = [1, 1, 1, 1];
    if (broken) [face, sky] = this.chasm(mat, g, face, { dir, seed, broken, glow: hex(glow), wakes, cue });
    const add = mat.node_tree.nodes.new('ShaderNodeAddShader'); // the sky stands in front of it, as it does by day
    g.link(g.n('Emission', { Color: face, Strength: 1 }).outputs[0], add.inputs[0]);
    g.link(g.n('BsdfTransparent', { Color: sky }).outputs[0], add.inputs[1]);
    g.link(add.outputs[0], mat.node_tree.nodes.get('Material Output').inputs.get('Surface'));
    const ob = this.link('Moon', mesh, mat);
    ob.scale = [r, r, r];
    ob.location = dir.map((v) => v * away);
    ob.visible_shadow = false;
    if (broken) this.rubble(dir, r, away, broken, seed);
    return ob;
  }

  /** The break in a moon: a torn chasm from its top down, light deep in it, and cracks that run out of it. */
  chasm(mat, g, face, { dir, seed, broken, glow, wakes, cue }) {
    const right = [dir[1], -dir[0], 0].map((v) => v / Math.hypot(dir[0], dir[1]));
    const above = [right[1] * dir[2] - right[2] * dir[1], right[2] * dir[0] - right[0] * dir[2], right[0] * dir[1] - right[1] * dir[0]];
    const p = g.n('TexCoord').outputs.get('Object');
    const from = g.vec('ADD', p, [seed * 5.3, 0, seed * 2.1]);
    const torn = (v, scale, much) => g.vec('ADD', v, g.vec('SCALE', g.vec('SUBTRACT', g.n('TexNoise', { Vector: from, Scale: scale, Detail: 6, Roughness: 0.62 }).outputs.get('Color'), [0.5, 0.5, 0.5]), undefined, much));
    // How far through the shot the light has come: it starts in the chasm and runs outwards.
    const wake = g.n('Value');
    wake.name = 'Wake';
    const [a, b] = this.framesFor(cue, wakes);
    if (b > a) animate(mat.node_tree, 'nodes["Wake"].outputs[0].default_value', null, [[a, 0], [b, 1]]);
    else wake.outputs[0].default_value = 1;
    const on = wake.outputs[0];
    const across = g.vec('DOT_PRODUCT', torn(torn(p, 1.7, 0.62), 11, 0.075), right);
    const height = g.vec('DOT_PRODUCT', p, above);
    const off = g.math('ABSOLUTE', across);
    const wide = g.math('MULTIPLY', g.range(height, -0.85, 1, 0.012, 0.26 * broken), g.range(g.n('TexNoise', { Vector: from, Scale: 3.2, Detail: 2 }).outputs[0], 0.3, 0.7, 0.55, 1.35));
    const deep = g.math('SUBTRACT', 1, g.math('DIVIDE', off, wide)); // 0 at its edge, 1 in its middle, below 0 beside it
    const hole = g.range(deep, 0, 0.05, 0, 1, true);
    const rock = g.n('TexNoise', { Vector: from, Scale: 16, Detail: 8, Roughness: 0.7 }).outputs[0];
    // Broken rock reaches into the chasm from both sides, and what lies deep in it shines past that.
    const ledges = g.n('TexVoronoi', { Vector: torn(from, 9, 0.12), Scale: 7, Randomness: 1 }).outputs.get('Distance');
    const depth = g.math('ADD', deep, g.math('ADD', g.math('MULTIPLY', g.math('SUBTRACT', ledges, 0.45), 0.55), g.math('MULTIPLY', g.math('SUBTRACT', rock, 0.5), 0.35)));
    const heat = g.math('MULTIPLY', g.math('ADD', g.range(depth, 0.02, 0.5, 0, 0.12), g.range(depth, 0.42, 0.95, 0, 1, true)), g.range(on, 0, 0.3, 0, 1, true));
    // Cracks lie between plates, large ones everywhere and small ones near the chasm. The light finds the near ones first.
    const crack = (scale, width, near) => {
      const edge = g.n('TexVoronoi', { Vector: torn(torn(p, 3, 0.3), 13, 0.05), Scale: scale, Randomness: 1 }, { feature: 'DISTANCE_TO_EDGE' }).outputs.get('Distance');
      const w = g.math('ADD', 0.0015, g.math('MULTIPLY', width, g.range(off, 0, near, 1, 0)));
      const there = g.range(off, near * 0.7, near, 1, 0, true);
      return [w, g.math('MULTIPLY', w, 9)].map((far) => g.math('MULTIPLY', there, g.math('SUBTRACT', 1, g.range(edge, 0, far, 0, 1, true))));
    };
    const [[wideOnes, wideGlow], [smallOnes, smallGlow]] = [crack(1.55, 0.032, 1.6), crack(4.2, 0.04, 0.55)];
    const cracks = g.math('MAXIMUM', wideOnes, smallOnes);
    const halo = g.math('POWER', g.math('MAXIMUM', wideGlow, smallGlow), 2.5);
    const reached = g.range(g.math('SUBTRACT', g.math('MULTIPLY', on, 1.7), g.math('ADD', off, g.math('MULTIPLY', rock, 0.35))), 0, 0.22, 0, 1, true);
    const beside = g.math('MULTIPLY', g.math('EXPONENT', g.math('MULTIPLY', off, -7)), g.range(on, 0, 0.5, 0, 0.55, true)); // light that falls on the ground around
    const ground = g.vec('ADD', g.vec('SCALE', face, undefined, g.math('SUBTRACT', 1, g.math('MULTIPLY', cracks, 0.75))), g.vec('MULTIPLY', face, g.vec('SCALE', glow.slice(0, 3), undefined, g.math('MULTIPLY', beside, 6))));
    const warm = g.math('MULTIPLY', g.math('ADD', g.math('MULTIPLY', g.math('POWER', cracks, 2), 3), g.math('MULTIPLY', halo, 0.4)), reached);
    const outside = g.vec('ADD', ground, g.vec('SCALE', glow.slice(0, 3), undefined, warm));
    const walls = g.vec('SCALE', face, undefined, g.math('MULTIPLY', g.range(depth, 0, 0.6, 0.5, 0), g.range(ledges, 0.1, 0.6, 0.2, 1)));
    const inside = g.vec('ADD', walls, g.vec('ADD', g.vec('SCALE', glow.slice(0, 3), undefined, g.math('MULTIPLY', heat, 4.5)), g.vec('SCALE', [1, 0.72, 0.36], undefined, g.math('MULTIPLY', g.math('POWER', heat, 4), 7))));
    // Its own light outshines the sky in front of it, which would turn gold into pink.
    const strong = g.mix(hole, g.n('CombineColor', { Red: warm, Green: warm, Blue: warm }).outputs[0], g.n('CombineColor', { Red: heat, Green: heat, Blue: heat }).outputs[0]);
    return [g.mix(hole, outside, inside), g.vec('SUBTRACT', [1, 1, 1], g.vec('MINIMUM', g.vec('SCALE', strong, undefined, 1.6), [1, 1, 1]))];
  }

  /** What broke off a moon: rocks of every size in front of its chasm and beyond its rim, turning slowly. */
  rubble(dir, r, away, broken, seed) {
    const any = random(seed * 57 + 11);
    const right = [dir[1], -dir[0], 0].map((v) => v / Math.hypot(dir[0], dir[1]));
    const above = [right[1] * dir[2] - right[2] * dir[1], right[2] * dir[0] - right[0] * dir[2], right[0] * dir[1] - right[1] * dir[0]];
    const mat = this.material('Moon rubble', { 'Base Color': hex('#a59b8c'), Roughness: 0.95 }, { air: 0.5 });
    const ob = this.link('Moon rubble', D.meshes.new('Moon rubble'));
    const tree = D.node_groups.new('Moon rubble', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const all = tree.nodes.new('GeometryNodeJoinGeometry');
    const time = this.clock(g);
    for (let i = 0; i < 46; i++) {
      const v = 1.12 - any() * 1.5;
      const out = v > -0.2 && any() < 0.35; // beyond the rim, but never down among the hills
      const u = (out ? 0.95 + 0.4 * any() : 0.1 + 0.5 * any() * any()) * (any() < 0.5 ? -1 : 1) * (0.6 + broken * 0.7);
      const big = r * (0.004 + 0.045 * any() ** 4) * (0.6 + broken * 0.8);
      const at = [0, 1, 2].map((k) => (dir[k] * (away - r * 1.15) + right[k] * u * r + above[k] * v * r) * 0.5);
      const ball = g.n('GeometryNodeMeshIcoSphere', { Radius: big * 0.5, Subdivisions: 4 }).outputs[0];
      const where = g.n('GeometryNodeInputPosition').outputs[0];
      const cut = g.n('TexVoronoi', { Vector: g.vec('ADD', g.vec('SCALE', where, undefined, 1.5 / big), [i * 3.1, i, 0]), Scale: 1 }).outputs.get('Distance');
      const fine = g.n('TexNoise', { Vector: g.vec('SCALE', where, undefined, 7 / big), Scale: 1, Detail: 5 }).outputs[0];
      const shaped = g.n('GeometryNodeSetPosition', { Geometry: ball, Offset: g.vec('SCALE', where, undefined, g.math('ADD', g.math('MULTIPLY', cut, 0.7), g.math('SUBTRACT', g.math('MULTIPLY', fine, 0.3), 0.55))) }).outputs[0];
      const turn = g.n('CombineXYZ', { X: any() * 6, Y: g.math('MULTIPLY_ADD', time, (any() - 0.5) * 0.35, any() * 6), Z: any() * 6 }).outputs[0];
      const rise = g.vec('ADD', at, g.vec('SCALE', [0, 1, 2].map((k) => (right[k] * Math.sign(u) * 0.6 + above[k] * 0.5) * r * 0.006), undefined, time));
      g.link(g.n('GeometryNodeTransform', { Geometry: shaped, Translation: rise, Rotation: turn, Scale: [1, 0.55 + any() * 0.45, 0.6 + any() * 0.4] }).outputs[0], all.inputs[0]);
    }
    g.link(g.n('GeometryNodeSetMaterial', { Geometry: all.outputs[0], Material: mat }).outputs[0], tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Rubble', 'NODES').node_group = tree;
    this.generators.add(ob.name);
    ob.visible_shadow = false;
    return ob;
  }

  /**
   * A small light that flies through points [x, y, z] during a part of the shot, slowly at first and then faster, and
   * draws a thread of light as long as its last quarter of a second.
   */
  spark(points, { size = 0.2, during = [0, 0.6], color = '#ffc267', tail = 0.25, rush = 3, cue } = {}) {
    const track = curve(points);
    const last = this.scene.frame_end;
    const [a, b] = this.framesFor(cue, during);
    const shine = (name, strength) => {
      const mat = D.materials.new(name);
      const g = nodes(mat.node_tree);
      g.link(g.n('Emission', { Color: hex(color), Strength: strength }).outputs[0], mat.node_tree.nodes.get('Material Output').inputs.get('Surface'));
      return mat;
    };
    const mesh = D.meshes.new('Spark');
    const [verts, faces] = [[[0, 0, 1], [0, 0, -1]], []];
    for (let j = 1; j < 8; j++) for (let i = 0; i < 12; i++) { const [u, v] = [(j / 8) * Math.PI, (i / 12) * 2 * Math.PI]; verts.push([Math.sin(u) * Math.cos(v), Math.sin(u) * Math.sin(v), Math.cos(u)]); }
    for (let i = 0; i < 12; i++) {
      const k = (i + 1) % 12;
      faces.push([0, 2 + i, 2 + k], [1, 74 + k, 74 + i]);
      for (let j = 0; j < 6; j++) faces.push([2 + j * 12 + i, 14 + j * 12 + i, 14 + j * 12 + k, 2 + j * 12 + k]);
    }
    mesh.from_pydata(verts, [], faces);
    mesh.update();
    const ob = this.link('Spark', mesh, shine('Spark', 90));
    const when = (f) => Math.max(0, Math.min(1, (f - a) / Math.max(1, b - a)));
    const way = (t) => track(t ** rush);
    // Far away it stays a point of light, not less.
    const wide = (p) => Math.max(size / 2, Math.hypot(...p) * 0.0028);
    const keys = [[], [], [], []];
    for (let f = 1; f <= last; f++) {
      const p = way(when(f));
      for (let k = 0; k < 3; k++) keys[k].push([f, p[k]]);
      keys[3].push([f, f < a - 1 || f > b ? 0 : wide(p)]);
    }
    for (let k = 0; k < 3; k++) { animate(ob, 'location', k, keys[k], 'LINEAR'); animate(ob, 'scale', k, keys[3], 'LINEAR'); }
    const data = D.curves.new('Spark tail', 'CURVE');
    data.dimensions = '3D';
    data.bevel_depth = 1;
    data.bevel_resolution = 2;
    data.bevel_factor_mapping_start = data.bevel_factor_mapping_end = 'RESOLUTION';
    const line = data.splines.new('POLY');
    // Equal steps in time, not in length: close together where the light is still slow, so that the tail bends without corners.
    const n = 240;
    line.points.add(n - 1);
    for (let i = 0; i < n; i++) { const p = way(i / (n - 1)); line.points[i].co = [...p, 1]; line.points[i].radius = wide(p) * 0.08; }
    data.materials.append(shine('Spark tail', 9));
    const thread = D.objects.new('Spark tail', data);
    this.scene.collection.objects.link(thread);
    const [heads, ends] = [[], []];
    for (let f = 1; f <= last; f++) { heads.push([f, when(f)]); ends.push([f, when(f - tail * this.P.fps)]); }
    animate(data, 'bevel_factor_end', null, heads, 'LINEAR');
    animate(data, 'bevel_factor_start', null, ends, 'LINEAR');
    return ob;
  }

  /** Small things in the air around the way of the camera: 'snow', 'sand', 'embers' or 'seeds'. */
  drift({ kind = 'snow', count = 9000, along = 90, from = -10, wide = 40, tall = 16, wind = [1.2, -0.6], seed = 1, color, size, fall, glow } = {}) {
    const set = { snow: ['#f4f7fb', 0.016, -1.1, 0], sand: ['#d9b27c', 0.007, -0.15, 0], embers: ['#ff7a2a', 0.012, 0.9, 14], seeds: ['#f1e6cf', 0.013, -0.12, 0] }[kind];
    if (!set) throw new Error(`Unknown drift "${kind}": snow, sand, embers or seeds`);
    color ??= set[0];
    size ??= set[1];
    fall ??= set[2];
    glow ??= set[3];
    const mat = this.material(`Drift ${kind}`, glow ? { 'Base Color': [0, 0, 0, 1], 'Emission Color': hex(color), 'Emission Strength': glow } : { 'Base Color': hex(color), Roughness: 0.8, 'Transmission Weight': 0 }, { air: 0 });
    const ob = this.link('Drift', D.meshes.new('Drift'));
    const tree = D.node_groups.new('Drift', 'GeometryNodeTree');
    tree.interface.new_socket({ name: 'Geometry', in_out: 'OUTPUT', socket_type: 'NodeSocketGeometry' });
    const g = nodes(tree);
    const id = g.n('GeometryNodeInputIndex').outputs[0];
    const pick = (lo, hi, k) => { const r = g.n('FunctionNodeRandomValue', {}, { data_type: 'FLOAT' }); r.inputs.filter((i) => i.name === 'Min' && i.type === 'VALUE')[0].default_value = lo; r.inputs.filter((i) => i.name === 'Max' && i.type === 'VALUE')[0].default_value = hi; r.inputs.get('Seed').default_value = seed * 100 + k; g.link(id, r.inputs.get('ID')); return r.outputs.filter((o) => o.type === 'VALUE')[0]; };
    const time = this.clock(g);
    const sway = (k) => g.math('MULTIPLY', g.math('SINE', g.math('MULTIPLY_ADD', time, pick(0.5, 1.6, 10 + k), pick(0, 6.28, 20 + k))), 0.35);
    const lane = (k, lo, hi, speed) => g.math('ADD', g.math('ADD', lo, g.math('FLOORED_MODULO', g.math('MULTIPLY_ADD', time, g.math('MULTIPLY', pick(0.6, 1.3, 30 + k), speed), pick(0, hi - lo, 40 + k)), hi - lo)), sway(k));
    const points = g.n('GeometryNodePoints', { Count: count, Position: g.n('CombineXYZ', { X: lane(1, -wide / 2, wide / 2, wind[0]), Y: lane(2, from, along, wind[1]), Z: lane(3, 0, tall, fall) }).outputs[0] }).outputs[0];
    const flake = g.n('GeometryNodeMeshIcoSphere', { Radius: size, Subdivisions: 1 }).outputs[0];
    const many = g.n('GeometryNodeInstanceOnPoints', { Points: points, Instance: g.n('GeometryNodeSetMaterial', { Geometry: flake, Material: mat }).outputs[0] });
    many.inputs.get('Scale').default_value = [1, 1, 1];
    g.link(pick(0.4, 1.7, 50), many.inputs.get('Scale'));
    g.link(many.outputs[0], tree.nodes.new('NodeGroupOutput').inputs[0]);
    ob.modifiers.new('Drift', 'NODES').node_group = tree;
    this.generators.add(ob.name);
    return ob;
  }

  /** A flock on its way: birds the size of gulls, beating their wings each in its own time. */
  birds({ count = 24, from = [-30, 90, 26], to = [40, 120, 34], spread = 16, size = 1.3, seed = 5, color = '#1a1c20', cue } = {}) {
    const any = random(seed);
    const mat = this.material('Feathers', { 'Base Color': hex(color), Roughness: 0.8 });
    const last = this.scene.frame_end;
    const [start, end] = this.framesFor(cue, [0, 1]);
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
      for (let k = 0; k < 3; k++) {
        const atFrame = f => at[k] + dir[k] * pace * (f - start) / (end - start || 1);
        if (last === 1) ob.location[k] = atFrame(1);
        else animate(ob, 'location', k, [[1, atFrame(1)], [last, atFrame(last)]], 'LINEAR');
      }
      ob.rotation_euler = [0, 0, yaw + (any() - 0.5) * 0.25];
      const beat = 2.6 + any() * 1.2;
      const fc = down.driver_add('value');
      fc.driver.type = 'SCRIPTED';
      const phase = any() * 6.28 + (this.elapsed === undefined ? 0 : 2 * Math.PI * beat * (this.elapsed - 1 / this.P.fps));
      const precision = this.elapsed === undefined ? 2 : 8;
      fc.driver.expression = `0.55*sin(frame*${((2 * Math.PI * beat) / this.P.fps).toFixed(precision + 2)}+${phase.toFixed(precision)})-0.1`;
    }
  }

  /**
   * An opening you look through into the next clip, or into a picture (path). The place in it
   * lies `depth` metres behind it, so it does not look like a screen, and it grows as you come closer. When the
   * edges of the opening have left the frame, the frame is the clip itself, pixel for pixel: the cut into it cannot be
   * seen. Call fly() and then lens() after it.
   */
  opening(name, { width = 16, height = 9, at = [0, 60, 4.5], turn = 0, depth = 70, path, start = 1, frames = 1, spill = 1 } = {}) {
    if (!path && this.P.clip) ({ path, start, frames } = this.P.clip);
    const mat = D.materials.new(name);
    const g = nodes(mat.node_tree);
    // While the next clip is not made yet, there is pale light behind it.
    const image = path ? D.images.load(path) : D.images.new(name, this.P.width, this.P.height);
    if (!path) image.generated_color = [0.6, 0.68, 0.76, 1];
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

  /**
   * Flies through points [x, y, z]. look: one point, or several, spread over the flight. pace: how fast it is at the
   * start and at the end, against each other; ease: from standstill to standstill. above: heights count from the land.
   * It never goes lower than `clear` metres over land and sea.
   */
  fly(points, { look, lens = 24, shake = 0.4, roll = 0, pace = [1, 1], ease = false, fstop = 0, focus, above = false, clear = 0.6 } = {}) {
    const data = D.cameras.new('Camera');
    data.sensor_width = 36;
    data.sensor_fit = 'HORIZONTAL';
    data.lens = lens;
    data.clip_start = 0.05;
    data.clip_end = 40000;
    const cam = this.link('Camera', data);
    this.scene.camera = cam;
    if (fstop) {
      data.dof.use_dof = true;
      data.dof.aperture_fstop = fstop;
      data.dof.focus_distance = focus;
    }
    const last = this.scene.frame_end;
    const looks = Array.isArray(look[0]) ? look : [look];
    const over = (p) => (above ? [p[0], p[1], p[2] + this.level(p[0], p[1])] : p);
    const track = curve(points.map(over));
    const gaze = curve(looks.map(over));
    const keys = [[], [], [], [], [], []];
    this.poses = [];
    this.zoom = lens / 36;
    const wobble = (f, k) => Math.sin(f * 0.031 * (k + 2) + k * 1.7) * 0.6 + Math.sin(f * 0.083 * (k + 1.3) + k * 4.1) * 0.4;
    let before = null;
    const way = [];
    for (let f = 1; f <= last; f++) {
      const u = last > 1 ? (f - 1) / (last - 1) : 0;
      way.push(track(ease ? u * u * (3 - 2 * u) : (pace[0] * u + ((pace[1] - pace[0]) * u * u) / 2) / ((pace[0] + pace[1]) / 2)));
    }
    if (this.land_ || this.water !== undefined) {
      // What is missing to a safe height, spread out over a second before and after it, so that the camera rises gently.
      const short = way.map((p) => Math.max(0, this.level(p[0], p[1]) + clear - p[2]));
      const r = Math.max(1, Math.round(this.P.fps));
      const most = short.map((_, i) => Math.max(...short.slice(Math.max(0, i - r), i + r + 1)));
      if (most.some((v) => v > 0)) way.forEach((p, i) => { const near = most.slice(Math.max(0, i - r), i + r + 1); way[i] = [p[0], p[1], p[2] + near.reduce((a, b) => a + b, 0) / near.length]; });
    }
    for (let f = 1; f <= last; f++) {
      const u = last > 1 ? (f - 1) / (last - 1) : 0;
      const w = ease ? u * u * (3 - 2 * u) : (pace[0] * u + ((pace[1] - pace[0]) * u * u) / 2) / ((pace[0] + pace[1]) / 2);
      const p = way[f - 1];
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
    const low = Math.max(-h, (this.water ?? -Infinity) - at[2]); // the sea hides what is below it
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
  lens({ bloom = 0.35, threshold = 1.2, size = 0.6, fringe = 0.006, distortion = 0, finish } = {}) {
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
    if (fringe > 0 || distortion) image = g.n('CompositorNodeLensdist', {
      Image: image, Dispersion: fringe, Distortion: distortion, Fit: !!distortion,
    }).outputs.get('Image');
    if (finish) image = finish(g, image);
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

/** Where the middle of the valley in mountains.png lies, every 1000 m. */
const VALLEY = [-76,-23,16,66,242,389,141,-172,-466,-488,-254,104,429,616,632,264];

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

/** Where a camera stands and which way it looks, from its place and Euler angles. */
export function pose(at, [x, y, z]) {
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
