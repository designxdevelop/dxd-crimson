"""A data-only scene builder. Paths, output settings and renderer choice belong to Crimson."""
from array import array
import hashlib
import json
import math
import random

import bmesh
import bpy
from mathutils import Euler, Vector, noise

from scene_look import atmosphere, finish, surface
from scene_motion import Trajectory
from scene_spec import sphere_radius, validate_scene


def random_stream(seed, name):
    """Inserting or reordering unrelated props must not change existing variation."""
    return random.Random(hashlib.blake2b(f"{seed}:{name}".encode(), digest_size=16).digest())


QUAD_UV = ((0, 0), (1, 0), (1, 1), (0, 1))


def mesh(name, points, faces, uv=None):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    if data.validate():
        raise ValueError(f"{name}: invalid mesh topology")
    if uv is not None:
        layer = data.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", [value for face in faces for index in face for value in uv[index]])
    data.update()
    return data


def revolve(spec, n):
    """Ring profiles can be closed to build elliptical tori, or capped as vessels."""
    closed = spec["type"] == "torus"
    if closed:
        x, y, z = (v * 0.5 for v in spec.get("size", (1, 1, 1)))
        thickness = spec.get("tube", 0.15)
        profile = [(1 - thickness + thickness * math.cos(math.tau * i / n), z * math.sin(math.tau * i / n))
                   for i in range(n)]
    else:
        x = y = 1
        profile = spec["profile"]
        if spec.get("profile_steps", 1) > 1:
            profile = list(spline([Vector(v) for v in profile], spec["profile_steps"]))
            if any(r <= 0 for r, _ in profile[1:-1]):
                raise ValueError(f"{spec['id']}: the curved profile crosses its axis. Add a control point or use profile_steps 1")
    # Each pole is one shared vertex. A coincident ring creates zero-area
    # faces, unstable normals and black highlights on polished, pointed forms.
    points, rows, faces = [], [], []
    circle = [(x * math.cos(math.tau * i / n), y * math.sin(math.tau * i / n)) for i in range(n)]
    for r, height in profile:
        rows.append(len(points))
        if r == 0:
            points.append((0, 0, height))
        else:
            points.extend((a * r, b * r, height) for a, b in circle)
    for j in range(len(profile) if closed else len(profile) - 1):
        next_j = (j + 1) % len(profile)
        a, b = rows[j], rows[next_j]
        for i in range(n):
            k = (i + 1) % n
            if profile[j][0] == 0:
                faces.append((a, b + k, b + i))
            elif profile[next_j][0] == 0:
                faces.append((a + i, a + k, b))
            else:
                faces.append((a + i, a + k, b + k, b + i))
    if not closed:
        if profile[0][0] > 0:
            faces.append(tuple(reversed(range(n))))
        if profile[-1][0] > 0:
            faces.append(tuple(range(rows[-1], len(points))))
    return mesh(spec["id"], points, faces)


def terrain(spec, n, rng):
    size = spec.get("size", (1, 1, 1))
    frequency = spec.get("frequency", 3)
    origin = rng.uniform(-1000, 1000)
    verts, faces = [], []
    for j in range(n + 1):
        for i in range(n + 1):
            x, y = i / n - 0.5, j / n - 0.5
            z = noise.fractal((x * frequency, y * frequency, origin), 0.94, 2, 6)
            verts.append((x * size[0], y * size[1], ((1 - min(1, abs(z))) ** 2 - 0.5) * size[2]))
            if i < n and j < n:
                k = j * (n + 1) + i
                faces.append((k, k + 1, k + n + 2, k + n + 1))
    return mesh(spec["id"], verts, faces)


def spline(points, steps, count=None):
    """Uniform Catmull-Rom with extrapolated end tangents, including both endpoints."""
    controls = [2 * points[0] - points[1], *points, 2 * points[-1] - points[-2]]
    intervals = (count - 1) if count else steps * (len(points) - 1)
    previous = None
    for i in range(intervals):
        index, remainder = divmod(i * (len(points) - 1), intervals)
        if index != previous:
            a, b, c, d = controls[index:index + 4]
            p, q, r = 0.5 * (c - a), a - 2.5 * b + 2 * c - 0.5 * d, 0.5 * (d - a + 3 * (b - c))
            previous = index
        u = remainder / intervals
        yield b + u * (p + u * (q + u * r))
    yield points[-1]


def patch(spec, draft):
    """A control net can describe a folded sheet, curved roof or an organic blade."""
    n = spec.get("segments", 5)
    if draft:
        n = min(n, 3)
    rows = [list(spline([Vector(v) for v in row], n)) for row in spec["rows"]]
    width, height = len(rows[0]), (len(rows) - 1) * n + 1
    columns = [spline(column, n) for column in zip(*rows)]
    points = [v for row in zip(*columns) for v in row]
    faces = [(k, k + 1, k + 1 + width, k + width)
             for k in range(len(points) - width) if k % width < width - 1]
    data = mesh(spec["id"], points, faces)
    uv = data.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [value for face in faces for i in face
                               for value in ((i % width) / (width - 1), (i // width) / (height - 1))])
    return data


def strip(spec):
    """Paired contours produce a watertight, editable ribbon or extruded silhouette."""
    verts, faces = [], []
    depth = spec.get("depth", 0.1) / 2
    for i, (x, high, low) in enumerate(spec["profile"]):
        verts.extend([(x, -depth, low), (x, -depth, high), (x, depth, low), (x, depth, high)])
        if i:
            a = (i - 1) * 4
            faces.extend([(a, a+4, a+5, a+1), (a+2, a+3, a+7, a+6),
                          (a+1, a+5, a+7, a+3), (a, a+2, a+6, a+4)])
    n = len(verts) - 4
    faces.extend([(0, 1, 3, 2), (n, n+2, n+3, n+1)])
    return mesh(spec["id"], verts, faces)


def bevel(data, width, draft):
    """Bake once on shared mesh data so repeats don't evaluate thousands of modifiers."""
    bm = bmesh.new()
    try:
        bm.from_mesh(data)
        bm.normal_update()
        edges = [e for e in bm.edges if e.calc_face_angle(0) > 0.52]
        result = bmesh.ops.bevel(bm, geom=edges, offset=width, segments=2 if draft else 5,
                                 profile=0.5, affect="EDGES", clamp_overlap=True)
        for face in result["faces"]:
            face.smooth = True
        bm.to_mesh(data)
    finally:
        bm.free()


def geometry(spec, seed, draft, font):
    kind, name = spec["type"], spec["id"]
    x, y, z = (v * 0.5 for v in spec.get("size", (1, 1, 1)))
    n = spec.get("segments", 64)
    if draft and kind != "terrain":
        n = min(n, 32)
    if kind == "group":
        return None
    if kind == "tube":
        data = bpy.data.curves.new(name, "CURVE")
        data.dimensions, data.resolution_u = "3D", 4 if draft else 8
        data.bevel_depth, data.bevel_resolution, data.use_fill_caps = spec.get("radius", 0.04), 2 if draft else 4, True
        smooth = spec.get("smooth", True)
        path = data.splines.new("BEZIER" if smooth else "POLY")
        path.use_cyclic_u = spec.get("closed", False)
        points = path.bezier_points if smooth else path.points
        points.add(len(spec["points"]) - 1)
        for i, (point, position) in enumerate(zip(points, spec["points"])):
            if smooth:
                point.co = position
                point.handle_left_type = point.handle_right_type = "AUTO"
            else:
                point.co = (*position, 1)
            if "radii" in spec:
                point.radius = spec["radii"][i]
        return data
    if kind == "text":
        data = bpy.data.curves.new(name, "FONT")
        data.body, data.size = spec["body"], spec.get("height", 1)
        data.align_x, data.align_y, data.extrude = "CENTER", "CENTER", spec.get("depth", 0.04) * 0.5
        if font:
            data.font = font
        return data
    if kind == "mesh":
        data = mesh(name, spec["vertices"], spec["faces"], spec.get("uv"))
    elif kind == "strip":
        data = strip(spec)
    elif kind == "box":
        verts = [(a, b, height) for height in (-z, z) for a, b in ((-x, -y), (x, -y), (x, y), (-x, y))]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        data = mesh(name, verts, faces)
    elif kind == "plane":
        data = mesh(name, [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [(0, 1, 2, 3)], QUAD_UV)
    elif kind == "panel":
        data = mesh(name, [(-x, 0, -z), (x, 0, -z), (x, 0, z), (-x, 0, z)], [(0, 1, 2, 3)], QUAD_UV)
    elif kind in {"torus", "lathe"}:
        data = revolve(spec, n)
    elif kind == "terrain":
        data = terrain(spec, n, random_stream(seed, "terrain:" + name))
    elif kind == "patch":
        data = patch(spec, draft)
    else:
        data = bpy.data.meshes.new(name)
        bm = bmesh.new()
        try:
            if kind == "sphere":
                bmesh.ops.create_uvsphere(bm, u_segments=n, v_segments=max(3, n // 2), radius=1, calc_uvs=True)
            else:
                bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=n, radius1=1,
                                      radius2=int(kind == "cylinder"), depth=2, calc_uvs=True)
            bmesh.ops.scale(bm, vec=Vector((x, y, z)), verts=bm.verts)
            bm.to_mesh(data)
        finally:
            bm.free()
    if spec.get("smooth", kind in {"sphere", "torus", "lathe", "terrain", "cylinder", "cone", "patch"}):
        for face in data.polygons:
            face.use_smooth = len(face.vertices) < 5
    if spec.get("bevel"):
        bevel(data, spec["bevel"], draft)
    if "displace" in spec:
        detail = spec["displace"]
        frequency = detail.get("frequency", 3)
        origin = random_stream(seed, "displace:" + name).uniform(-1000, 1000)
        data.update()
        # Freeze normals before moving vertices to keep the result independent of traversal order.
        normals = [vertex.normal.copy() for vertex in data.vertices]
        for vertex, normal in zip(data.vertices, normals):
            point = vertex.co * frequency + Vector((origin, 0, 0))
            vertex.co += normal * detail["height"] * noise.fractal(point, 0.85, 2, 4)
        data.update()
    return data


def rotation(values):
    return [math.radians(v) for v in values]


def channel(scene, item, key, dest, attr, default, convert=lambda v: v):
    """Insert only keys on this channel. Unrelated transforms keep their original timing."""
    keys = [(k["t"], k[key]) for k in item.get("keys", []) if key in k]
    initial = item.get(key, default)
    if not keys:
        setattr(dest, attr, convert(initial))
        return
    if keys[0][0] > 0:
        keys.insert(0, (0, initial))
    for t, value in keys:
        setattr(dest, attr, convert(value))
        dest.keyframe_insert(data_path=attr, frame=1 + t * max(1, scene.frame_end - 1))


def easing(entity, spec, linear=()):
    if not entity.animation_data or not entity.animation_data.action:
        return
    interpolation = {"smooth": "BEZIER", "linear": "LINEAR", "step": "CONSTANT"}[spec.get("ease", "smooth")]
    for layer in entity.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    mode = "LINEAR" if curve.data_path in linear else interpolation
                    for point in curve.keyframe_points:
                        point.interpolation = mode
                        if mode == "BEZIER":
                            point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"
                    curve.update()


def support(ob, source, options):
    """Rest height above the contact plane and a conservative lever arm for flutter."""
    if "ground" not in options:
        return None, 0
    ground = options["ground"]
    if "radius" in options:
        return ground + options["radius"] * max(ob.scale), 0
    radius = sphere_radius(source, ob.scale)
    if radius is not None:
        return ground + radius, 0
    # A Z spin never changes these rest heights. For a tilted mesh, measure
    # actual vertices rather than the empty corners of its bounding box.
    axis = Vector([a * b for a, b in zip(ob.rotation_euler.to_matrix()[2], ob.scale)])
    low, reach = math.inf, 0
    for v in ob.data.vertices:
        low = min(low, axis.dot(v.co))
        reach = max(reach, v.co.length_squared)
    return ground - low, math.sqrt(reach) * max(ob.scale)


def bake_motion(scene, ob, item, source, index, seed):
    # Fold repeat offsets into independent starting transforms. The mesh
    # remains linked, but every copy gets its own editable action.
    ob.location += ob.delta_location
    ob.rotation_euler = (ob.delta_rotation_euler.to_matrix() @ ob.rotation_euler.to_matrix()).to_euler()
    ob.scale = [a * b for a, b in zip(ob.scale, ob.delta_scale)]
    ob.delta_location = ob.delta_rotation_euler = (0, 0, 0)
    ob.delta_scale = (1, 1, 1)
    floor, reach = support(ob, source, item["physics"])
    rng = random_stream(seed, f"physics:{item['id']}:{index}")
    try:
        path = Trajectory(item["physics"], tuple(ob.location), tuple(ob.rotation_euler), rng, index, floor, reach)
    except ValueError as error:
        raise ValueError(f"objects[{item['id']}].physics: {error}") from error
    samples = path.samples(scene["crimson_elapsed_ms"] / 1000, scene.frame_end, scene.render.fps)
    # Blender stores frame times as float32. On long takes only ties in the
    # actual storage format need resolving. Prefer the lowest pose on contact.
    unique = {}
    for frame, sample in zip(array("f", (s[0] for s in samples)), samples):
        if frame not in unique or floor is None or sample[1][2] <= unique[frame][1][2]:
            unique[frame] = sample
    samples = list(unique.values())
    ob.location, ob.rotation_euler = samples[0][1:]
    if len(samples) == 1:
        return
    # Create animation slots once. Assign samples in bulk to avoid quadratic
    # insertion costs on longer takes and arrays of independently moving props.
    for i, attr in enumerate(("location", "rotation_euler"), 1):
        for axis in range(3):
            if any(s[i][axis] != samples[0][i][axis] for s in samples[1:]):
                ob.keyframe_insert(data_path=attr, index=axis, frame=samples[0][0])
    if not ob.animation_data:
        return
    for layer in ob.animation_data.action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for curve in bag.fcurves:
                    i, axis = (1 if curve.data_path == "location" else 2), curve.array_index
                    points = curve.keyframe_points
                    points.add(len(samples) - 1)
                    points.foreach_set("co", [n for s in samples for n in (s[0], s[i][axis])])
                    for point in points:
                        point.interpolation = "LINEAR"
                    # Already ordered and unique. FCurve.update() combines
                    # distinct keys less than 0.01 frames apart, shifting
                    # impacts that happen just after a regular sample.
                    points.handles_recalc()


def populate(rig, spec, draft):
    mats, images = {}, {}
    for item in spec.get("materials", []):
        mat = mats[item["id"]] = surface(item, rig, images)
        tree = mat.node_tree
        if "Pigment" in tree.nodes:
            channel(rig.scene, item, "color", tree.nodes["Pigment"].outputs[0], "default_value", "#808080", rig.rgba)
        if "Glow" in tree.nodes:
            initial = 1 if item.get("shader") == "unlit" else 0
            channel(rig.scene, item, "strength", tree.nodes["Glow"].outputs[0], "default_value", initial)
        flowing = {n.inputs["Location"].path_from_id("default_value") for n in tree.nodes if n.type == "MAPPING"}
        easing(tree, item, flowing)
    mats[None] = surface({"id": "Unpainted"}, rig, images)
    items = {item["id"]: item for item in spec["objects"]}
    seed = spec.get("seed", 0)
    data, objects = {}, {}
    for name, item in items.items():
        source = items.get(item.get("source"), item)
        shape = source["id"]
        if shape not in data:
            data[shape] = geometry(source, seed, draft, rig.font)
            if data[shape] is not None:
                data[shape].materials.append(mats[source.get("material")])
        ob = objects[name] = rig.link(name, data[shape])
        if "material" in item and "source" in item:
            ob.material_slots[0].link = "OBJECT"
            ob.material_slots[0].material = mats[item["material"]]
        if source["type"] == "text":
            ob.delta_rotation_euler.x = math.pi / 2
        channel(rig.scene, item, "position", ob, "location", (0, 0, 0))
        channel(rig.scene, item, "rotation", ob, "rotation_euler", (0, 0, 0), rotation)
        channel(rig.scene, item, "scale", ob, "scale", (1, 1, 1))
        easing(ob, item)
    bodies = []
    for name, item in items.items():
        ob = objects[name]
        if "physics" in item:
            bodies.append((ob, item, 0))
        if "parent" in item:
            ob.parent = objects[item["parent"]]
        if "repeat" not in item:
            continue
        repeat = item["repeat"]
        rng = random_stream(seed, "copies:" + name)
        offsets = None
        if "along" in repeat:
            offsets = spline([Vector(v) for v in repeat["along"]], 1, repeat["count"])
            next(offsets)  # The original occupies the first point.
        for i in range(1, repeat["count"]):
            copy = ob.copy()
            rig.scene.collection.objects.link(copy)
            copy.delta_location = [i * step + rng.uniform(-spread, spread) for step, spread in
                                   zip(repeat.get("offset", (0, 0, 0)), repeat.get("spread", (0, 0, 0)))]
            if offsets is not None:
                copy.delta_location += next(offsets)
            copy.delta_rotation_euler = rotation([i * turn + rng.uniform(-spin, spin) for turn, spin in
                                                  zip(repeat.get("turn", (0, 0, 0)), repeat.get("spin", (0, 0, 0)))])
            if ob.type == "FONT":
                # A font's local XY plane is mounted upright. Apply array
                # rotations around that mount without flattening its copies.
                copy.delta_rotation_euler = (copy.delta_rotation_euler.to_matrix()
                                             @ ob.delta_rotation_euler.to_matrix()).to_euler()
            if "around" in repeat:
                radial = Vector(item.get("position", (0, 0, 0))) - Vector(repeat["around"])
                turn = Euler(rotation([step * i for step in repeat["turn"]]))
                copy.delta_location += turn.to_matrix() @ radial - radial
            copy.delta_scale = (1 + rng.uniform(-1, 1) * repeat.get("variation", 0),) * 3
            if "physics" in item:
                bodies.append((copy, item, i))
    for ob, item, index in bodies:
        bake_motion(rig.scene, ob, item, items.get(item.get("source"), item), index, seed)
    return objects


def aim(rig, ob, spec):
    """Tracking an animated target avoids Euler flips and keeps a physical focus point."""
    target = rig.link(ob.name + " aim", None)
    target.parent = ob.parent
    channel(rig.scene, spec, "target", target, "location", (0, 0, 0))
    easing(target, spec)
    track = ob.constraints.new("TRACK_TO")
    track.track_axis, track.up_axis, track.target = "TRACK_NEGATIVE_Z", "UP_Y", target
    if abs((Vector(spec.get("target", (0, 0, 0))) - Vector(spec["position"])).normalized().z) > 0.999:
        target.rotation_euler.x = -math.pi / 2
        track.use_target_z = True
    return target


def lighting(rig, spec, objects):
    for item in spec.get("lights", []):
        kind = item["type"]
        light = bpy.data.lights.new(item["id"], kind.upper())
        ob = rig.link(item["id"], light)
        if "parent" in item:
            ob.parent = objects[item["parent"]]
        channel(rig.scene, item, "position", ob, "location", (0, 0, 0))
        channel(rig.scene, item, "power", light, "energy", 3 if kind == "sun" else 100)
        channel(rig.scene, item, "color", light, "color", "#ffffff", lambda v: rig.rgba(v)[:3])
        easing(ob, item)
        easing(light, item)
        if kind != "point":
            aim(rig, ob, item)
        if kind == "area":
            light.shape = "RECTANGLE"
            light.size, light.size_y = item.get("size", (1, 1))
        if kind in {"spot", "point"}:
            light.shadow_soft_size = item.get("radius", 0.05)
        if kind == "spot":
            light.spot_size = math.radians(item.get("angle", 45))
            light.spot_blend = item.get("softness", 0.25)
        if kind == "sun":
            light.angle = math.radians(item.get("angle", 0.526))


def camera(rig, item, seed):
    scene = rig.scene
    mount = rig.link("Camera rig", None)
    channel(scene, item, "position", mount, "location", (0, 0, 0))
    target = aim(rig, mount, item)
    data = bpy.data.cameras.new("Taking lens")
    lens = scene.camera = rig.link("Taking lens", data)
    lens.parent = mount
    data.sensor_fit, data.sensor_width = "HORIZONTAL", item.get("sensor", 36)
    data.clip_start, data.clip_end = 0.005, 200000
    if "ortho" in item:
        data.type, data.ortho_scale = "ORTHO", item["ortho"]
    data.shift_x, data.shift_y = item.get("shift", (0, 0))
    channel(scene, item, "lens", data, "lens", 50)
    channel(scene, item, "roll", lens, "rotation_euler", 0, lambda v: (0, 0, math.radians(v)))
    if item.get("shake"):
        rng = random_stream(seed, "operator")
        offsets = [rng.uniform(0, math.tau) for _ in range(4)]
        amp = math.radians(item["shake"])
        stride = max(1, round(scene.render.fps / 12), math.ceil(scene.frame_end / 4096))
        for frame in range(1, scene.frame_end + stride, stride):
            t = scene["crimson_elapsed_ms"] / 1000 + (frame - 1) / scene.render.fps
            lens.delta_rotation_euler = tuple(
                amp * (0.7 * math.sin(t * (4 + i * 0.7) + offsets[i]) +
                       0.3 * math.sin(t * (12 - i * 0.7) + offsets[i + 2])) for i in range(2)) + (0,)
            lens.keyframe_insert(data_path="delta_rotation_euler", frame=frame)
    if "aperture" in item or any("aperture" in k for k in item.get("keys", [])):
        data.dof.use_dof = True
        data.dof.aperture_blades, data.dof.aperture_ratio = item.get("blades", 0), item.get("ratio", 1)
        channel(scene, item, "aperture", data.dof, "aperture_fstop", 2.8)
        if "focus" in item or any("focus" in k for k in item.get("keys", [])):
            channel(scene, item, "focus", data.dof, "focus_distance", math.dist(item["position"], item["target"]))
        else:
            data.dof.focus_object = target
    for part in (mount, lens, data):
        easing(part, item)


def build(rig, cfg):
    spec, quality = cfg["scene"], cfg.get("quality", "preview")
    validate_scene(spec, bool(rig.image_path))
    if quality not in ("draft", "preview", "final", "custom"):
        raise ValueError("quality must be draft, preview, final or custom")
    if type(cfg.get("review", 0)) is not int or not 0 <= cfg.get("review", 0) <= 2:
        raise ValueError("review must be 0, 1 or 2")
    scene = rig.scene
    scene["crimson_scene"] = json.dumps(spec, ensure_ascii=False, separators=(",", ":"))
    scene["crimson_elapsed_ms"] = cfg.get("elapsed_ms", 0)
    objects = populate(rig, spec, quality == "draft")
    atmosphere(rig, spec.get("environment", {}))
    lighting(rig, spec, objects)
    camera(rig, spec["camera"], spec.get("seed", 0))
    post = spec.get("finish", {})
    finish(rig, post)
    cycles = scene.cycles
    cycles.seed, cycles.use_animated_seed = spec.get("seed", 0), False
    cycles.use_adaptive_sampling, cycles.use_light_tree = True, True
    cycles.adaptive_threshold = {"draft": 0.15, "preview": 0.055, "final": 0.009, "custom": 0.01}[quality]
    cycles.adaptive_min_samples = min(cycles.samples, 4 if quality == "draft" else 8)
    cycles.max_bounces = post.get("bounces", {"draft": 4, "preview": 7, "final": 14, "custom": 12}[quality])
    cycles.diffuse_bounces = min(cycles.max_bounces, 6)
    cycles.glossy_bounces = min(cycles.max_bounces, 8)
    cycles.transmission_bounces = cycles.max_bounces
    cycles.volume_bounces = min(cycles.max_bounces, 1 if quality == "draft" else 2)
    cycles.use_denoising = post.get("denoise", True)
    scene.frame_set(1)
    return objects
