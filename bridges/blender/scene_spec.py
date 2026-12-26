"""Validation of Crimson's directed-scene format, independent of Blender.

Keep this the first step. Neither Blender's RNA property setters nor the costs of
an evaluated dependency graph are an appropriate validator for model output.
"""
import json
import math
import re
import sys


def fail(path, message):
    raise ValueError(f"{path}: {message}")


def fields(value, path, allowed, required=()):
    if not isinstance(value, dict):
        fail(path, "expected an object")
    if allowed is not None:
        unknown = value.keys() - set(allowed)
        if unknown:
            fail(path, f"unsupported field {min(unknown)!r}. Check the Blender scene guide")
    missing = set(required) - value.keys()
    if missing:
        fail(path, f"missing {min(missing)!r}")


def number(x, path, low, high, integer=False):
    if type(x) not in ([int] if integer else [int, float]) or not low <= x <= high:
        fail(path, f"expected {'an integer' if integer else 'a number'} from {low} to {high}")


def array(x, path, low, high):
    if not isinstance(x, list) or not low <= len(x) <= high:
        fail(path, f"expected {low}" + (f"–{high}" if low != high else "") + " items")
    return x


def color(x, path):
    if not isinstance(x, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", x):
        fail(path, "expected #rrggbb")


def choices(*values):
    def check(x, path):
        if x not in values:
            fail(path, "choose " + ", ".join(values))
    return check


def vector(count=3, low=-1e5, high=1e5):
    def check(x, path):
        for i, value in enumerate(array(x, path, count, count)):
            number(value, f"{path}[{i}]", low, high)
    return check


def check_id(x, path):
    if not isinstance(x, str) or not re.fullmatch(r"[\w. -]{1,60}", x) or not x.strip() or len(x.encode()) > 60:
        fail(path, "use a short name with letters, numbers, spaces, dots, hyphens or underscores")


def boolean(x, path):
    if type(x) is not bool:
        fail(path, "expected true or false")


def check_values(item, path, attributes):
    for key, test in attributes.items():
        if key in item:
            if isinstance(test, tuple):
                number(item[key], path + "." + key, *test)
            else:
                test(item[key], path + "." + key)


def palette(x, path):
    for i, value in enumerate(array(x, path, 2, 8)):
        color(value, f"{path}[{i}]")


UNIT = (0, 1)
LENGTH = (1e-5, 1e5)
XYZ = vector()
SIZE = vector(3, *LENGTH)
TRANSFORM = {"position": XYZ, "rotation": XYZ, "scale": vector(3, 1e-5, 1000)}
CAMERA = {"position": XYZ, "target": XYZ, "lens": (1, 5000), "roll": (-36000, 36000),
          "focus": (0.001, 1e5), "aperture": (0.1, 1024)}
LIGHT = {"position": XYZ, "target": XYZ, "power": (0, 1e9), "color": color}
MAX_FACES = 2_000_000
MAX_INSTANCED_FACES = 20_000_000
MOTION_HZ = 120
MAX_IMPACTS = 64
MAX_BODIES = 256
MAX_POSES = 150_000


def animation(obj, path, channels):
    check_values(obj, path, {**channels, "ease": choices("smooth", "linear", "step")})
    last = -1
    for i, key in enumerate(array(obj.get("keys", []), path + ".keys", 0, 128)):
        field = f"{path}.keys[{i}]"
        fields(key, field, {"t", *channels}, {"t"})
        if len(key) == 1:
            fail(field, "add a property to animate")
        number(key["t"], field + ".t", 0, 1)
        if key["t"] <= last:
            fail(field + ".t", "key times must increase")
        check_values(key, field, channels)
        last = key["t"]


def check_aim(item, path):
    """Check known poses. Sparse keys on other channels can still be in transit."""
    position, target = item["position"], item.get("target", (0, 0, 0))
    keys = item.get("keys", [])
    if not keys or keys[0]["t"] > 0:
        if math.dist(position, target) < 1e-5:
            fail(path + ".target", "the target cannot coincide with the position")
    for i, key in enumerate(keys):
        position, target = key.get("position", position), key.get("target", target)
        if key["t"] == 0 or i == len(keys) - 1 or "position" in key and "target" in key:
            if math.dist(position, target) < 1e-5:
                fail(f"{path}.keys[{i}]", "the target cannot coincide with the position")


def sphere_radius(source, scale):
    if source["type"] == "sphere" and "displace" not in source:
        axes = [a * b for a, b in zip(source.get("size", (1, 1, 1)), scale)]
        if math.isclose(min(axes), max(axes), rel_tol=1e-6):
            return max(axes) / 2
    return None


def physics(obj, path, source, count):
    """Validate the whole event, independent of this shot's sample rate and start frame."""
    for key in ("parent", "keys", "ease"):
        if key in obj:
            fail(path + "." + key, "physics needs an unparented body without keys or ease. Animate its children instead")
    path += ".physics"
    p = obj["physics"]
    attrs = {"start": (-3600, 604800), "duration": (0.05, 60), "stagger": (0, 120),
             "velocity": vector(3, -100, 100), "scatter": vector(3, 0, 100), "gravity": (-100, 100),
             "mass": (0.001, 1000), "drag": (0, 100), "wind": vector(3, -100, 100),
             "ground": (-1e5, 1e5), "radius": (0, 1000), "restitution": (0, 0.9),
             "friction": UNIT, "slide": (0, 5), "spin": vector(3, -3600, 3600),
             "flutter": vector(3, 0, 180), "sway": vector(2, 0, 10), "frequency": (0.02, 10)}
    fields(p, path, attrs)
    check_values(p, path, attrs)
    if count == 1 and ("stagger" in p or "scatter" in p):
        fail(path, "stagger and scatter vary repeat copies. Add repeat or omit these fields")
    if "frequency" in p and not (any(p.get("flutter", ())) or any(p.get("sway", ()))):
        fail(path + ".frequency", "set a flutter or sway amplitude")
    drag = p.get("drag", 0) / p.get("mass", 1)
    if "wind" in p and not drag:
        fail(path + ".wind", "give the body positive drag so wind can act on it")
    if "ground" not in p:
        for key in ("radius", "restitution", "friction", "slide"):
            if key in p:
                fail(path + "." + key, "supply ground as a Z height in metres for contact")
        return
    if p.get("gravity", 9.81) <= drag * p.get("wind", (0, 0, 0))[2]:
        fail(path + ".ground", "contact requires net downward acceleration. Omit ground for free flight")
    scale = obj.get("scale", (1, 1, 1))
    radius = sphere_radius(source, scale)
    if "radius" in p:
        radius = p["radius"] * max(scale)
    if radius is None and (source["type"] == "group" or any(p.get("spin", ())[:2])):
        fail(path + ".radius", "set a contact proxy radius for a group or tumbling shape, or use only Z spin on a mesh")
    if radius is not None and obj.get("position", (0, 0, 0))[2] < p["ground"] + radius - 1e-6:
        fail(path + ".ground", "the body starts below the floor. Raise position.z or lower ground")


def geometry(obj, path, materials):
    """Return a conservative bound on mesh cost before instancing."""
    kind = obj["type"]
    extra = {"box": ["size", "bevel"], "plane": ["size"], "panel": ["size"],
             "sphere": ["size", "segments"], "torus": ["size", "segments", "tube"],
             "cylinder": ["size", "segments", "bevel"], "cone": ["size", "segments"],
             "lathe": ["profile", "segments", "profile_steps"], "mesh": ["vertices", "faces", "bevel", "uv"],
             "strip": ["profile", "depth", "bevel"],
             "terrain": ["size", "segments", "frequency"], "tube": ["radius", "points", "radii", "closed"],
             "patch": ["rows", "segments"],
             "text": ["height", "depth", "body"], "instance": ["source"], "group": []}
    choices(*extra)(kind, path + ".type")
    attrs = {"id", "type", "parent", "keys", "ease", *TRANSFORM, *extra[kind]}
    if kind != "group":
        attrs.update(("material", "repeat"))
    if kind not in {"tube", "text", "terrain"}:
        attrs.add("physics")
    if kind in {"mesh", "sphere", "torus", "lathe", "terrain", "patch"}:
        attrs.add("displace")
    if kind in {"sphere", "torus", "cylinder", "cone", "mesh", "terrain", "lathe", "tube", "patch"}:
        attrs.add("smooth")
    fields(obj, path, attrs)
    segments = (1, 16, True) if kind == "patch" else (3, 128, True)
    check_values(obj, path, {"size": SIZE, "bevel": (0, 1000), "segments": segments,
                            "frequency": (0.01, 1000), "tube": (0.001, 0.499), "parent": check_id,
                            "depth": (0, 100), "radius": LENGTH, "height": LENGTH, "smooth": boolean,
                            "material": check_id, "closed": boolean})
    animation(obj, path, TRANSFORM)
    if "material" in obj and obj["material"] not in materials:
        fail(path + ".material", f"unknown material {obj['material']!r}")
    if "displace" in obj:
        options = {"height": (-1000, 1000), "frequency": (0.001, 10000)}
        fields(obj["displace"], path + ".displace", options, ["height"])
        check_values(obj["displace"], path + ".displace", options)
    if "repeat" in obj:
        repeat = obj["repeat"]
        attrs = {"count": (1, 4096, True), "offset": XYZ, "turn": XYZ, "spin": XYZ, "spread": XYZ, "around": XYZ,
                 "variation": (0, 0.95)}
        fields(repeat, path + ".repeat", {*attrs, "along"}, ["count"])
        check_values(repeat, path + ".repeat", attrs)
        if "around" in repeat and not any(repeat.get("turn", [])):
            fail(path + ".repeat", "give radial copies a turn step")
        if "along" in repeat:
            points = array(repeat["along"], path + ".repeat.along", 2, 256)
            for i, v in enumerate(points):
                XYZ(v, f"{path}.repeat.along[{i}]")
            if any(points[0]) or not any(any(p) for p in points):
                fail(path + ".repeat.along", "start the offsets at [0,0,0] and add a nonzero point")
        # A petal or propeller blade may rotate about its own origin.
        if repeat["count"] > 1 and "along" not in repeat and not any(
                any(repeat.get(k, [])) for k in ("offset", "spread", "spin")) and not any(
                angle % 360 for angle in repeat.get("turn", [])):
            fail(path + ".repeat", "give repeated geometry a translation or rotation")
    seg = obj.get("segments", 64)
    if kind == "mesh":
        verts = array(obj.get("vertices"), path + ".vertices", 3, 32768)
        faces = array(obj.get("faces"), path + ".faces", 1, 32768)
        for i, v in enumerate(verts):
            XYZ(v, f"{path}.vertices[{i}]")
        if "uv" in obj:
            uv = array(obj["uv"], path + ".uv", len(verts), len(verts))
            for i, pair in enumerate(uv):
                vector(2, -10000, 10000)(pair, f"{path}.uv[{i}]")
        edges = 0
        for i, face in enumerate(faces):
            field = f"{path}.faces[{i}]"
            for v in array(face, field, 3, 32):
                number(v, field, 0, len(verts) - 1, True)
            if len(set(face)) != len(face):
                fail(field, "a face cannot repeat a vertex")
            edges += len(face)
        return edges * (32 if obj.get("bevel") else 1)
    if kind == "lathe":
        profile = array(obj.get("profile"), path + ".profile", 2, 512)
        for i, p in enumerate(profile):
            vector(2)(p, f"{path}.profile[{i}]")
            if p[0] < 0 or (p[0] == 0 and i not in (0, len(profile) - 1)):
                fail(path + ".profile", "use a positive radius except at either end of the axis")
            if i and p == profile[i - 1]:
                fail(path + ".profile", "each control point must differ from its previous point")
        if not any(p[0] > 0 for p in profile):
            fail(path + ".profile", "at least one radius must be positive")
        steps = obj.get("profile_steps", 1)
        number(steps, path + ".profile_steps", 1, 8, True)
        return len(profile) * seg * 2 * steps
    if kind == "strip":
        profile = array(obj.get("profile"), path + ".profile", 2, 1024)
        if not obj.get("depth", 0.1) > 0:
            fail(path + ".depth", "use a positive thickness")
        prev = -math.inf
        for i, point in enumerate(profile):
            XYZ(point, f"{path}.profile[{i}]")
            if point[0] <= prev or point[1] <= point[2]:
                fail(path + ".profile", "use [x,top,bottom] with increasing x and top above bottom")
            prev = point[0]
        return len(profile) * (256 if obj.get("bevel") else 8)
    if kind == "tube":
        points = array(obj.get("points"), path + ".points", 3 if obj.get("closed") else 2, 2048)
        for i, v in enumerate(points):
            XYZ(v, f"{path}.points[{i}]")
        if "radii" in obj:
            vector(len(points), 0.001, 1000)(obj["radii"], path + ".radii")
        return len(points) * (256 if obj.get("smooth", True) else 32)
    if kind == "patch":
        rows = array(obj.get("rows"), path + ".rows", 2, 32)
        width = len(array(rows[0], path + ".rows[0]", 2, 32))
        for i, row in enumerate(rows):
            label = f"{path}.rows[{i}]"
            for j, point in enumerate(array(row, label, width, width)):
                XYZ(point, f"{label}[{j}]")
        return 2 * (len(rows) - 1) * (width - 1) * obj.get("segments", 5) ** 2
    if kind == "text":
        if not isinstance(obj.get("body"), str) or not 1 <= len(obj["body"]) <= 256 or "\0" in obj["body"]:
            fail(path + ".body", "provide up to 256 characters")
        return 1500 * len(obj["body"])
    if kind == "instance":
        check_id(obj.get("source"), path + ".source")
        return 0
    if kind in {"sphere", "torus", "terrain"}:
        return seg * seg * 2
    if kind == "box" or kind == "cylinder":
        return (512 if kind == "box" else seg * 32) if obj.get("bevel") else (12 if kind == "box" else seg * 4)
    return seg * 2 if kind == "cone" else 2


def material(mat, path, has_image):
    shader = mat.get("shader", "principled")
    choices("principled", "toon", "unlit", "diffuse")(shader, path + ".shader")
    attrs = {"id": check_id}
    channels = {"color": color}
    if shader in ("principled", "unlit"):
        channels["strength"] = (0, 1e6)
    if shader == "principled":
        attrs.update(roughness=UNIT, metallic=UNIT, transmission=UNIT, coat=UNIT, sheen=UNIT, anisotropy=UNIT,
                     subsurface=UNIT, translucency=UNIT, alpha=UNIT, ior=(1, 10), subsurface_scale=LENGTH,
                     emission=(0, 1e6), emission_color=color)
    elif shader == "unlit":
        attrs["emission"] = (0, 1e6)
    elif shader == "toon":
        attrs.update(toon_size=UNIT, toon_smooth=UNIT)
    else:
        attrs.update(roughness=UNIT, translucency=UNIT)
    fields(mat, path, {"shader", "layers", "keys", "ease", *attrs, *channels})
    check_values(mat, path, attrs)
    animation(mat, path, channels)
    if "emission" in mat and ("strength" in mat or any("strength" in k for k in mat.get("keys", []))):
        fail(path, "set strength instead of emission when animating glow")
    for i, layer in enumerate(array(mat.get("layers", []), path + ".layers", 0, 8)):
        label = f"{path}.layers[{i}]"
        fields(layer, label, None, ["pattern"])
        pattern = layer["pattern"]
        choices("noise", "wave", "rings", "cells", "gradient", "facing", "ambient", "random", "image", "normal")(
            pattern, label + ".pattern")
        attrs = {}
        if pattern in {"noise", "wave", "rings", "cells", "gradient"}:
            attrs.update(scale=(1e-5, 1e5), stretch=SIZE, offset=XYZ, rotation=XYZ, flow=XYZ,
                         space=choices("object", "generated", "world", "uv"))
            if pattern != "gradient":
                attrs["detail"] = (0, 15)
            if pattern in {"noise", "wave", "rings"}:
                attrs["distortion"] = (-100, 100)
        elif pattern == "ambient":
            attrs["distance"] = LENGTH
        elif pattern in ("image", "normal"):
            if not has_image:
                fail(label, "attach an image to the shot first")
            attrs["wrap"] = choices("extend", "repeat", "mirror", "clip")
        if pattern == "normal":
            if i != 0 or shader == "unlit":
                fail(label, "use a normal map first on a lit material")
            attrs["strength"] = (0, 10)
            fields(layer, label, {"pattern", *attrs})
            check_values(layer, label, attrs)
            continue
        if shader != "unlit":
            attrs["bump"] = (-10, 10)
        if shader in {"diffuse", "principled"}:
            attrs["roughness"] = vector(2, 0, 1)
        if shader == "principled":
            attrs["metallic"] = vector(2, 0, 1)
        if pattern != "image":
            attrs["range"] = vector(2, -1e5, 1e5)
        if "colors" in layer or pattern == "image":
            attrs.update(blend=choices("mix", "multiply", "add", "overlay"), amount=UNIT)
        if "colors" in layer:
            attrs.update(colors=palette, interpolation=choices("linear", "constant", "smooth"))
        elif pattern != "image" and not layer.keys() & {"roughness", "bump", "metallic"}:
            fail(label, "give the pattern colors, roughness, metallic or bump")
        fields(layer, label, {"pattern", *attrs} | ({"stops"} if "colors" in layer else set()))
        check_values(layer, label, attrs)
        if "range" in layer and layer["range"][0] >= layer["range"][1]:
            fail(label + ".range", "give increasing mask endpoints")
        if "stops" in layer:
            vector(len(layer["colors"]), 0, 1)(layer["stops"], label + ".stops")
            if sorted(set(layer["stops"])) != layer["stops"]:
                fail(label + ".stops", "positions must increase")


def light(item, path, objects):
    kind = item["type"]
    choices("area", "spot", "point", "sun")(kind, path + ".type")
    attrs = {"id": check_id, "parent": check_id}
    channels = LIGHT.copy()
    if kind == "area":
        attrs["size"] = vector(2, *LENGTH)
    if kind in {"spot", "point"}:
        attrs["radius"] = (0, 1e4)
    if kind in {"spot", "sun"}:
        attrs["angle"] = (0.01 if kind == "sun" else 1, 180)
    if kind == "spot":
        attrs["softness"] = UNIT
    if kind == "point":
        del channels["target"]
    fields(item, path, {"keys", "ease", "type", *channels, *attrs}, ["position"])
    check_values(item, path, attrs)
    animation(item, path, channels)
    if kind != "point":
        check_aim(item, path)
    if "parent" in item and item["parent"] not in objects:
        fail(path + ".parent", "unknown object")


def validate_scene(scene, has_image=False):
    fields(scene, "scene", {"version", "intent", "seed", "objects", "materials", "lights", "camera",
                            "environment", "finish", "review"}, {"version", "objects", "camera"})
    number(scene["version"], "scene.version", 1, 1, True)
    number(scene.get("seed", 0), "scene.seed", 0, 2**31 - 1, True)
    if "intent" in scene and (not isinstance(scene["intent"], str) or len(scene["intent"]) > 4096):
        fail("scene.intent", "expected a short description up to 4096 characters")
    tables = {}
    for name, limit in (("objects", 512), ("lights", 64), ("materials", 128)):
        items = tables[name] = {}
        for i, item in enumerate(array(scene.get(name, []), name, int(name == "objects"), limit)):
            path = f"{name}[{i}]"
            fields(item, path, None, ["id"] if name == "materials" else ["id", "type"])
            check_id(item["id"], path + ".id")
            if item["id"] in items:
                fail(path, f"duplicate {name} ID {item['id']!r}")
            items[item["id"]] = item
    for key, item in tables["materials"].items():
        material(item, f"materials[{key}]", has_image)
    objects = tables["objects"]
    costs = {key: geometry(obj, f"objects[{key}]", tables["materials"]) for key, obj in objects.items()}
    scales = {}
    for key, obj in objects.items():
        values = list(obj.get("scale", (1, 1, 1)))
        for pose in obj.get("keys", []):
            values.extend(pose.get("scale", []))
        scales[key] = min(values), max(values)
    total, count, bodies, poses, contacts = 0, 0, 0, 0, 0
    for key, obj in objects.items():
        owner = obj
        depth = 0
        smallest, largest = scales[key]
        while "parent" in owner:
            depth += 1
            if depth > 32:
                fail(f"objects[{key}].parent", "cycle or hierarchy deeper than 32")
            if owner["parent"] not in objects:
                fail(f"objects[{key}].parent", f"unknown parent {owner['parent']!r}")
            owner = objects[owner["parent"]]
            low, high = scales[owner["id"]]
            smallest *= low
            largest *= high
            if smallest < 1e-10 or largest > 1e10:
                fail(f"objects[{key}].scale", "extreme combined parent scale. Bake scale into size")
        source = obj.get("source", key)
        if "source" in obj and (source not in objects or objects[source]["type"] in {"instance", "group"}):
            fail(f"objects[{key}].source", "choose a mesh, tube or text object in this scene")
        mat = tables["materials"].get(obj.get("material", objects[source].get("material")), {})
        if any(layer["pattern"] in ("image", "normal") or layer.get("space") == "uv"
               for layer in mat.get("layers", [])):
            if objects[source]["type"] not in {"plane", "panel", "patch", "sphere", "cylinder", "cone"} and "uv" not in objects[source]:
                fail(f"objects[{key}]", "this texture needs a plane, panel, patch, sphere, cylinder, cone or a mesh with UVs")
        n = obj.get("repeat", {}).get("count", 1)
        total += costs[source] * n
        count += n
        if "physics" in obj:
            if objects[source]["type"] in {"tube", "text"}:
                fail(f"objects[{key}].physics", "put the tube or text under a moving group instead")
            physics(obj, f"objects[{key}]", objects[source], n)
            event = obj["physics"]
            bodies += n
            poses += n * (math.ceil(event.get("duration", 4) * MOTION_HZ) + MAX_IMPACTS + 4)
            if "ground" in event and "radius" not in event and sphere_radius(objects[source], obj.get("scale", (1, 1, 1))) is None:
                contacts += n * (costs[source] + len(objects[source].get("vertices", ())))
            path = f"objects[{key}].physics"
            if bodies > MAX_BODIES or poses > MAX_POSES:
                fail(path, "reduce repeat count or event duration to fit 256 bodies and 150000 motion samples")
            if contacts > MAX_FACES:
                fail(path, "too much contact geometry. Use a proxy radius or reduce mesh segments and repeats")
    if count > 4096 or sum(costs.values()) > MAX_FACES or total > MAX_INSTANCED_FACES:
        fail("scene.objects", "reduce repeats or mesh segments to fit the local geometry budget")
    for key, item in tables["lights"].items():
        light(item, f"lights[{key}]", objects)
    cam = scene["camera"]
    attrs = {"sensor": (1, 1000), "shift": vector(2, -5, 5), "blades": (3, 16, True), "ratio": (0.01, 100),
             "shake": (0, 10), "ortho": LENGTH}
    fields(cam, "camera", {"keys", "ease", *CAMERA, *attrs}, {"position", "target"})
    check_values(cam, "camera", attrs)
    animation(cam, "camera", CAMERA)
    check_aim(cam, "camera")
    if "ortho" in cam and ("lens" in cam or any("lens" in key for key in cam.get("keys", []))):
        fail("camera.ortho", "choose either an orthographic width or a lens")
    if not ("aperture" in cam or any("aperture" in key for key in cam.get("keys", []))) and (
            {"focus", "ratio", "blades"} & cam.keys() or any("focus" in key for key in cam.get("keys", []))):
        fail("camera.aperture", "set an f-number to use focus or bokeh")
    env = scene.get("environment", {})
    fields(env, "environment", {"color", "strength", "sky", "fog"})
    check_values(env, "environment", {"color": color, "strength": (0, 1e4)})
    if "sky" in env:
        if "color" in env:
            fail("environment", "choose either sky or color")
        attrs = {"elevation": (-90, 90), "rotation": (-3600, 3600), "intensity": (0, 1000)}
        fields(env["sky"], "environment.sky", attrs, ["elevation", "rotation"])
        check_values(env["sky"], "environment.sky", attrs)
    if "fog" in env:
        attrs = {"density": (0, 100), "color": color, "position": XYZ, "size": SIZE, "anisotropy": (-0.99, 0.99)}
        fields(env["fog"], "environment.fog", attrs, ["density"])
        check_values(env["fog"], "environment.fog", attrs)
    finish = scene.get("finish", {})
    attrs = {"tone": choices("agx", "standard", "filmic", "neutral"), "exposure": (-20, 20), "contrast": (-1, 1),
             "saturation": (0, 2), "gain": vector(3, 0, 10), "bloom": UNIT, "threshold": (0, 1000),
             "distortion": (-1, 1), "dispersion": UNIT, "grain": UNIT, "ink": UNIT, "palette": palette, "paint": (0, 16),
             "shutter": (0, 360), "denoise": boolean, "bounces": (0, 64, True)}
    fields(finish, "finish", attrs)
    check_values(finish, "finish", attrs)
    if "threshold" in finish and not finish.get("bloom"):
        fail("finish.threshold", "set bloom strength to use its threshold")
    review = scene.get("review", {})
    attrs = {"subject": check_id, "frame_subject": boolean, "exposure": boolean}
    fields(review, "review", attrs)
    check_values(review, "review", attrs)
    if ("subject" in review or review.get("frame_subject")) and review.get("subject") not in objects:
        fail("review.subject", "name an existing subject to check its framing")


def main(argv):
    """One lightweight preflight per proposal. Never open supplied media or import Blender."""
    label = "Blender"
    try:
        if len(argv) != 1:
            raise ValueError("usage: python3 scene_spec.py shots.json")
        with open(argv[0], encoding="utf-8") as source:
            batch = json.load(source)
        if not isinstance(batch, list):
            raise ValueError("expected a list of resolved shots")
        for i, shot in enumerate(batch):
            label = f"Blender shot {i + 1}"
            fields(shot, "shot", {"id", "scene", "has_image"}, {"id", "scene"})
            if not isinstance(shot["id"], str) or not shot["id"].strip():
                fail("shot.id", "expected a nonempty ID")
            label = f"Blender shot {shot['id'][:120]!r}"
            attached = shot.get("has_image", False)
            boolean(attached, "shot.has_image")
            validate_scene(shot["scene"], attached)
    except (OSError, ValueError, RecursionError) as err:
        print(f"{label} · {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
