// Crimson: studio cyclorama, obsidian product monolith, glowing ring, orbiting camera.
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

// Headline block locked to the camera, lower left: always legible whatever the move.
function overlay(cam) {
  const d = 1;
  const short = HALF * d;
  const halfW = short * Math.max(1, ASPECT);
  const halfH = short * Math.max(1, 1 / ASPECT);
  const margin = short * 0.16;
  const maxW = (LANDSCAPE ? halfW : 2 * halfW) - (LANDSCAPE ? margin : 2 * margin);
  const maxH = short * (LANDSCAPE ? 1.1 : 0.5);
  const mat = emissive('Type', ACCENT, 1);
  const dim = emissive('Type secondary', ACCENT, 0.55);
  let y = -halfH + margin;
  for (const [name, body, size, material, limit] of [
    ['Subheadline', P.subheadline, short * 0.085, dim, maxH * 0.3],
    ['Headline', P.headline, short * (LANDSCAPE ? 0.27 : 0.23), mat, maxH],
  ]) {
    if (!body) continue;
    const ob = text(name, body, size, material, maxW);
    // Wrapped text can still overflow (one long word, many lines): shrink the em until it fits.
    for (let i = 0; i < 24; i++) {
      const b = bounds(ob);
      if (b.x1 - b.x0 <= maxW * 1.001 && b.y1 - b.y0 <= limit) break;
      ob.data.size *= 0.92;
    }
    const b = bounds(ob);
    ob.parent = cam;
    ob.location = [-halfW + margin - b.x0, y - b.y0, -d];
    for (const part of [ob, name === 'Subheadline' && P.droplet && droplet(ob)].filter(Boolean)) {
      part.visible_shadow = false;
      part.visible_glossy = false;
      part.visible_diffuse = false;
    }
    y += b.y1 - b.y0 + short * 0.09;
  }
}

setWorld(0.6);
cyclorama(principled('Studio', { 'Base Color': BG, Roughness: 0.6, 'Specular IOR Level': 0.25 }), 7, 4);

const H = 3;
const obsidian = principled('Obsidian', {
  'Base Color': [0.006, 0.006, 0.008, 1], Roughness: 0.16, 'Specular IOR Level': 0.6,
  'Coat Weight': 1, 'Coat Roughness': 0.04,
});
const hero = box('Monolith', [1.5, 0.34, H], obsidian, 0.05);
hero.location = [0, 0, H / 2 + 0.12];

if (P.image_path) {
  const { mat, aspect } = imageMaterial(P.image_path, 0.95);
  const w = Math.min(1.3, 2.8 * aspect);
  const face = panel('Product image', w, w / aspect, mat);
  face.parent = hero;
  face.location = [0, -0.176, 0];
}

const RING = 1.5;
bpy.ops.mesh.primitive_torus_add({ major_radius: RING, minor_radius: 0.022, major_segments: 192, minor_segments: 16 });
const ring = C.active_object;
ring.name = 'Accent ring';
ring.data.materials.append(emissive('Glow', PRIMARY, 1.3));
ring.location = [0, 0, 0.1];
bpy.ops.object.shade_smooth();

const mid = [0, 0, H / 2];
area('Key strip', [-3.4, -3.2, 3.6], mid, [0.5, 5], 200, ACCENT);
area('Rim brand', [3.6, 2.6, 2.6], mid, [0.7, 5], 620, PRIMARY);
area('Rim cool', [-2.6, 2.4, 5], mid, [0.4, 3], 90, ACCENT);
area('Sweep', [-0.6, -11, 2.6], mid, [1.4, 6], 260, ACCENT); // glides across the glossy face mid-orbit
area('Backdrop glow', [0, 3.2, 0.4], [0, 7, 2.6], [4, 0.6], 130, PRIMARY);

// The camera hangs off a turntable empty, so the product holds its place in frame through the orbit.
const rig = link('Orbit', null);
const cam = camera();
cam.parent = rig;
const dist = LANDSCAPE ? 8.4 : 8.8;
const halfW = HALF * dist * Math.max(1, ASPECT);
const tilt = 0.09;
cam.rotation_euler = [Math.PI / 2 - tilt, 0, 0];
const side = LANDSCAPE ? -0.42 * halfW : 0;
const drop = LANDSCAPE ? 0 : -0.34 * HALF * dist;
cam.location = [side, -dist, H / 2 + 0.12 + dist * Math.tan(tilt) + drop];
animate(rig, 'rotation_euler', 2, [[1, -0.5], [LAST, 0.42]]);
animate(cam, 'location', 1, [[1, -dist * 1.06], [LAST, -dist * 0.97]]);
animate(ring, 'location', 2, [[1, 0.1], [LAST, 1.1]]);
overlay(cam);

scene.frame_set(1);
return { template: 'product_turntable', objects: scene.objects.length, frames: P.frames, camera: cam.name };
