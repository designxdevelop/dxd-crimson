// Crimson: extruded 3D headline with brand rim light on a reflective floor, cinematic push-in.
// Runs in Baku (Blender 5.3 Psychoscript) after session.reset, with `const PARAMS = {...};` prepended.
// ---- shared rig (kept identical in every template: the runner executes one self-contained file) ----
const P = {
  headline: '', subheadline: '', image_path: '', font_path: '',
  width: 1920, height: 1080, fps: 30, frames: 90, samples: 32,
};
for (const [k, v] of Object.entries(PARAMS)) if (v !== null && v !== undefined) P[k] = v;
for (const k of ['width', 'height', 'fps', 'frames', 'samples']) {
  P[k] = Math.round(Number(P[k]));
  if (!(P[k] >= 1)) throw new Error(`PARAMS.${k} must be a positive integer`);
}

// Brand hex is display sRGB; shader inputs are scene linear.
function hex(value, fallback) {
  const m = /^#?([0-9a-f]{6})$/i.exec(value || fallback);
  if (!m) throw new Error(`Bad colour "${value}": expected #rrggbb`);
  const c = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255);
  return [...c.map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)), 1];
}
const PRIMARY = hex(P.primary_color, '#ff2e4c');
const ACCENT = hex(P.accent_color, '#f4f4f8');
const BG = hex(P.bg_color, '#0b0b10');
const scaled = (c, k) => [c[0] * k, c[1] * k, c[2] * k, 1];

const scene = C.scene;
scene.render.engine = 'BLENDER_EEVEE';
scene.render.resolution_x = P.width;
scene.render.resolution_y = P.height;
scene.render.resolution_percentage = 100;
scene.render.fps = P.fps;
scene.render.fps_base = 1;
scene.render.image_settings.file_format = 'PNG';
scene.frame_start = 1;
scene.frame_end = P.frames;
scene.eevee.taa_render_samples = P.samples;
scene.eevee.use_raytracing = true;
// EEVEE only works with a graphics card. Without one that Baku can use, Cycles does it on the processor.
if (!(await ba.session.info({})).gpu.enabled) {
  scene.render.engine = 'CYCLES';
  scene.cycles.samples = P.samples;
  scene.cycles.use_denoising = true;
}
scene.view_settings.view_transform = 'Standard'; // AgX would shift brand colours and screenshots

const ASPECT = P.width / P.height;
const LANDSCAPE = ASPECT > 1.2;

function setWorld(strength) {
  const world = D.worlds.new('World');
  scene.world = world;
  const node = world.node_tree.nodes.get('Background');
  node.inputs.get('Color').default_value = BG;
  node.inputs.get('Strength').default_value = strength;
}

function principled(name, values) {
  const mat = D.materials.new(name);
  const node = mat.node_tree.nodes.get('Principled BSDF');
  for (const [socket, v] of Object.entries(values)) node.inputs.get(socket).default_value = v;
  return mat;
}

function emissive(name, color, strength) {
  return principled(name, {
    'Base Color': [0, 0, 0, 1], 'Specular IOR Level': 0, Roughness: 1,
    'Emission Color': color, 'Emission Strength': strength,
  });
}

function link(name, data, mat) {
  const ob = D.objects.new(name, data);
  scene.collection.objects.link(ob);
  if (mat) data.materials.append(mat);
  return ob;
}

function box(name, size, mat, bevel) {
  const [x, y, z] = size.map((v) => v / 2);
  const mesh = D.meshes.new(name);
  mesh.from_pydata(
    [[-x, -y, -z], [x, -y, -z], [x, y, -z], [-x, y, -z], [-x, -y, z], [x, -y, z], [x, y, z], [-x, y, z]],
    [],
    [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]],
  );
  mesh.polygons.foreach_set('use_smooth', [true, true, true, true, true, true]); // hardened by the bevel
  mesh.update();
  const ob = link(name, mesh, mat);
  if (bevel) {
    const mod = ob.modifiers.new('Bevel', 'BEVEL');
    mod.width = bevel;
    mod.segments = 4;
    mod.harden_normals = true;
  }
  return ob;
}

// Upright quad facing -Y with full 0..1 UVs, for images and screens.
function panel(name, w, h, mat) {
  const mesh = D.meshes.new(name);
  mesh.from_pydata([[-w / 2, 0, -h / 2], [w / 2, 0, -h / 2], [w / 2, 0, h / 2], [-w / 2, 0, h / 2]], [], [[0, 1, 2, 3]]);
  mesh.uv_layers.new({ name: 'UVMap' }).data.foreach_set('uv', [0, 0, 1, 0, 1, 1, 0, 1]);
  mesh.update();
  return link(name, mesh, mat);
}

// Floor that sweeps up into a backdrop.
function cyclorama(mat, back, radius) {
  const profile = [[-30, 0], [back - radius, 0]];
  for (let i = 1; i <= 16; i++) {
    const a = (i / 16) * Math.PI / 2;
    profile.push([back - radius + Math.sin(a) * radius, radius - Math.cos(a) * radius]);
  }
  profile.push([back, 30]);
  const verts = profile.flatMap(([y, z]) => [[-40, y, z], [40, y, z]]);
  const faces = profile.slice(1).map((_, i) => [2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2]);
  const mesh = D.meshes.new('Cyclorama');
  mesh.from_pydata(verts, [], faces);
  mesh.polygons.foreach_set('use_smooth', faces.map(() => true));
  mesh.update();
  return link('Cyclorama', mesh, mat);
}

function imageMaterial(path, strength) {
  const mat = emissive('Image', [1, 1, 1, 1], strength);
  const image = D.images.load(path); // throws a clear error when the file is missing
  const tex = mat.node_tree.nodes.new('ShaderNodeTexImage');
  tex.image = image;
  tex.extension = 'EXTEND';
  const shader = mat.node_tree.nodes.get('Principled BSDF');
  mat.node_tree.links.new(tex.outputs.get('Color'), shader.inputs.get('Emission Color'));
  return { mat, aspect: image.size[0] / image.size[1] };
}

function aim(ob, target) {
  ob.rotation_euler = Vector(target).sub(ob.location).to_track_quat('-Z', 'Y').to_euler();
}

function area(name, location, target, size, energy, color) {
  const data = D.lights.new(name, 'AREA');
  data.shape = 'RECTANGLE';
  [data.size, data.size_y] = size;
  data.energy = energy;
  data.color = color.slice(0, 3);
  const ob = link(name, data);
  ob.location = location;
  aim(ob, target);
  return ob;
}

// Keys: [[frame, value], ...] on one channel, through the Blender 5 action-slot API.
function animate(ob, path, index, keys) {
  const anim = ob.animation_data_create();
  if (!anim.action) anim.action = D.actions.new(ob.name + ' motion');
  const curve = anim.action.fcurve_ensure_for_datablock(ob, path, { index });
  curve.keyframe_points.add(keys.length);
  curve.keyframe_points.foreach_set('co', keys.flat());
  curve.update();
}
const LAST = Math.max(2, P.frames); // a one-frame shot still gets a valid two-key curve

const LENS = 40;
const HALF = 12 / LENS; // half of the frame's short side, per unit of distance
function camera() {
  const data = D.cameras.new('Camera');
  data.sensor_width = data.sensor_height = 24;
  data.sensor_fit = ASPECT >= 1 ? 'VERTICAL' : 'HORIZONTAL'; // the short side always sees the same span
  data.lens = LENS;
  data.clip_start = 0.05;
  const ob = link('Camera', data);
  scene.camera = ob;
  return ob;
}

function font() {
  for (const path of [P.font_path, '/System/Library/Fonts/Avenir Next.ttc', '/System/Library/Fonts/Supplemental/Arial Bold.ttf'].filter(Boolean)) {
    try { return D.fonts.load(path); } catch (e) { /* next; else Blender's built-in font */ }
  }
  return null;
}
const FONT = font();

function text(name, body, size, mat, wrap) {
  const data = D.curves.new(name, 'FONT');
  data.body = body;
  data.size = size;
  data.space_line = 0.74; // tight display leading
  if (FONT) data.font = FONT;
  if (wrap) data.text_boxes[0].width = wrap;
  return link(name, data, mat);
}

function bounds(ob) {
  C.view_layer.update();
  const pts = ob.bound_box.map((p) => [p[0], p[1], p[2]]);
  const pick = (f, i) => f(...pts.map((p) => p[i]));
  return { x0: pick(Math.min, 0), x1: pick(Math.max, 0), y0: pick(Math.min, 1), y1: pick(Math.max, 1) };
}
// A drop of blood after a line of type, on its baseline. It moves with the line.
function droplet(line) {
  const h = line.data.size * 0.5;
  const x = bounds(line).x1 + h * 0.85;
  const turns = Array.from({ length: 64 }, (_, i) => (i / 32) * Math.PI);
  const mesh = D.meshes.new('Droplet');
  mesh.from_pydata(
    turns.map((t) => [x - (Math.sin(t) * Math.sin(t / 2) ** 1.5 * h) / 2, ((Math.cos(t) + 1) * h) / 2, 0]), [], [turns.map((_, i) => i)],
  );
  mesh.update();
  const ob = link('Droplet', mesh, emissive('Blood', PRIMARY, 1));
  ob.parent = line;
  return ob;
}
// ---- end shared rig ----

setWorld(0.5);
cyclorama(principled('Dark floor', { 'Base Color': scaled(BG, 0.6), Roughness: 0.24, 'Specular IOR Level': 0.5 }), 9, 5);

const face = principled('Type face', { 'Base Color': ACCENT, Roughness: 0.32, 'Coat Weight': 0.6, 'Coat Roughness': 0.1 });
const thin = principled('Subhead face', {
  'Base Color': ACCENT, Roughness: 0.4, 'Emission Color': ACCENT, 'Emission Strength': 0.35,
});

const cam = camera();
const DIST = 9;
const END = DIST * 0.9; // closest point of the push-in: lay the type out for this framing
const spanW = 2 * HALF * END * Math.max(1, ASPECT);
const fitW = spanW * (LANDSCAPE ? 0.8 : 0.84);
const fitH = 2 * HALF * END * 0.55;

// Stands the type up on its baseline, centred on x, with its lowest point at z. Returns its top.
function stand(ob, z) {
  const b = bounds(ob);
  ob.rotation_euler = [Math.PI / 2, 0, 0];
  ob.location = [-(b.x0 + b.x1) / 2, 0, z - b.y0];
  return z + b.y1 - b.y0;
}

// Greedy wrap by word; every line count is tried and the one giving the largest type wins.
function layout(body) {
  const words = body.trim().split(/\s+/);
  let best = null;
  for (let lines = 1; lines <= Math.min(words.length, 4); lines++) {
    const target = body.length / lines;
    const rows = [''];
    for (const word of words) {
      const row = rows[rows.length - 1];
      if (row && rows.length < lines && row.length + word.length / 2 > target) rows.push(word);
      else rows[rows.length - 1] = row ? row + ' ' + word : word;
    }
    const probe = text('probe', rows.join('\n'), 1, face);
    const b = bounds(probe);
    const size = Math.min(fitW / (b.x1 - b.x0), fitH / (b.y1 - b.y0), 1.9);
    D.objects.remove(probe);
    if (!best || size > best.size * 1.15) best = { size, body: rows.join('\n') };
  }
  return best;
}

const headline = P.headline.trim() || 'Crimson by DXD';
let top = 0;
if (P.subheadline) {
  const sub = text('Subheadline', P.subheadline, 0.3, thin);
  sub.data.extrude = 0.02;
  const b = bounds(sub);
  sub.data.size *= Math.min(1, fitW / (b.x1 - b.x0));
  top = stand(sub, 0.02) + 0.28;
  if (P.droplet) {
    droplet(sub).location = [0, 0, 0.02]; // level with the front of the extruded type
    sub.location.x -= sub.data.size * 0.3; // the line and its drop are centred together
  }
}
const best = layout(headline);
const title = text('Headline', best.body, best.size, face);
title.data.align_x = 'CENTER';
title.data.extrude = best.size * 0.16;
title.data.bevel_depth = best.size * 0.012;
title.data.bevel_resolution = 3;
top = stand(title, top || 0.02);
const mid = [0, 0, Math.max(top, 0.6) / 2];

if (P.image_path) {
  const { mat, aspect } = imageMaterial(P.image_path, 0.12); // dimmed so the type stays the subject
  const far = DIST * 1.12 + 5;
  const w = 2.8 * HALF * far * Math.max(1, ASPECT, aspect * Math.max(1, 1 / ASPECT)); // covers the whole frame
  panel('Backdrop image', w, w / aspect, mat).location = [0, 5, mid[2]];
}

area('Key', [-4.5, -6, 5.5], mid, [3, 3], 1100, ACCENT);
area('Rim left', [-8, 2, 2.6], mid, [0.8, 5], 1000, PRIMARY); // outside the frame, so no hotspots on the floor
area('Rim right', [8, 2, 2.6], mid, [0.8, 5], 1000, PRIMARY);
area('Top edge', [0, 2, 6], mid, [7, 0.4], 380, PRIMARY);
area('Backdrop glow', [0, 5, 0.3], [0, 9, 2.4], [9, 0.5], 320, PRIMARY);

const look = link('Look target', null);
look.location = [0, 0, mid[2] + (LANDSCAPE ? 0.12 : 0.25)];
const track = cam.constraints.new('TRACK_TO');
track.target = look;
track.track_axis = 'TRACK_NEGATIVE_Z';
track.up_axis = 'UP_Y';
const z = Math.max(0.55, mid[2] * 0.7); // low angle, always above the floor
cam.location = [-1.5, -DIST * 1.12, z];
animate(cam, 'location', 0, [[1, -1.5], [LAST, 0.25]]);
animate(cam, 'location', 1, [[1, -DIST * 1.12], [LAST, -DIST * 0.95]]);
animate(cam, 'location', 2, [[1, z], [LAST, z + 0.35]]);

scene.frame_set(1);
return { template: 'title_monolith', objects: scene.objects.length, frames: P.frames, camera: cam.name };
