#!/usr/bin/env python3
"""Convert a static Wavefront prop to editable Crimson scene data for Baku or Blender."""
import argparse
from collections import defaultdict
import hashlib
from itertools import product
import json
import math
from pathlib import Path
import re
import sys
import unicodedata

UNITS = {"m": 1, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}
MAX_BYTES, MAX_LINE = 8 * 1024 * 1024, 8192
MAX_TRIANGLES, MAX_CORNERS, MAX_CHUNK = 20_000, 64, 4096
MAX_NODES, MAX_JSON = 100_000, 1_000_000
EPSILON = 1e-12


def local_path(path, extension):
    return (".." not in path.parts and not str(path).startswith(("//", "\\\\"))
            and path.suffix.lower() == extension and not path.is_symlink())


def records(path, extension):
    """Only the caller can select a file. Never resolve paths found in OBJ or MTL."""
    if not local_path(path, extension) or not path.is_file():
        raise ValueError(f"choose a regular local {extension} file")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"the {extension} file exceeds 8 MiB")
    with path.open("rb") as stream:
        total = 0
        for line in range(1, 200_002):
            raw = stream.readline(MAX_LINE + 1)
            if not raw:
                return
            total += len(raw)
            if total > MAX_BYTES or line > 200_000:
                raise ValueError(f"the {extension} file exceeds 8 MiB or 200,000 lines")
            where = f"{extension[1:].upper()} line {line}"
            if len(raw) > MAX_LINE or b"\0" in raw:
                raise ValueError(f"{where}: line too long or binary data")
            try:
                fields = raw.split(b"#", 1)[0].decode("utf-8-sig").split()
            except UnicodeDecodeError:
                raise ValueError(f"{where}: save as UTF-8") from None
            if fields:
                yield where, fields[0], fields[1:]


def numbers(fields, counts, where, low=-1e9, high=1e9):
    if len(fields) in counts and all(len(v) <= 48 for v in fields):
        try:
            values = [float(v) for v in fields]
            if all(low <= v <= high for v in values):
                return values
        except ValueError:
            pass
    raise ValueError(f"{where}: expected {' or '.join(map(str, counts))} finite values in {low}…{high}")


def name(parts, where):
    text = " ".join(parts)
    if not text or len(text) > 256:
        raise ValueError(f"{where}: give this part a name up to 256 characters")
    return text


def slug(text):
    ascii_name = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub("[^a-zA-Z0-9_-]+", "-", ascii_name).strip("-_") or "prop"


def component(root, kind, labels):
    # Hash the original labels, including their roles. Even two names mapping to
    # the same ASCII slug keep distinct IDs when the exporter reorders groups.
    tag = hashlib.sha256(json.dumps(labels, ensure_ascii=True).encode()).hexdigest()[:10]
    title = slug("-".join(label for label in labels if label) or "base")
    return f"{root}-{kind}-{title}"[:44].rstrip("-") + "-" + tag


def srgb(v):
    return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055


def materials(path, space, warnings):
    result = {}
    current = None
    channels = {"Pr": "roughness", "Pm": "metallic", "d": "alpha", "Tr": "alpha", "Ni": "ior"}
    for where, key, args in records(path, ".mtl"):
        if key == "newmtl":
            label = name(args, where)
            if label in result or len(result) >= 256:
                raise ValueError(f"{where}: duplicate material or more than 256 definitions")
            current = result[label] = {}
        elif key.startswith("map_") or key in {"bump", "disp", "decal", "refl", "norm"}:
            warnings.add("Texture maps were ignored. No linked files were opened.")
        elif key not in channels and key not in {"Kd", "Ns"}:
            warnings.add("Skipped unsupported MTL properties. Check the surface response.")
        elif current is None:
            raise ValueError(f"{where}: start a material with newmtl")
        elif key == "Kd":
            rgb = numbers(args, (3,), where, 0, 1)
            if space == "linear":
                rgb = map(srgb, rgb)
            current["color"] = "#" + "".join(f"{int(n * 255 + 0.5):02x}" for n in rgb)
        elif key == "Ns":
            gloss, = numbers(args, (1,), where, 0, 1e6)
            if "roughness" not in current:
                current["roughness"] = round(math.sqrt(2 / (gloss + 2)), 6)
                warnings.add("Approximated Phong gloss Ns as roughness. Pr takes precedence.")
        else:
            low, high = (1, 5) if key == "Ni" else (0, 1)
            value, = numbers(args, (1,), where, low, high)
            current[channels[key]] = 1 - value if key == "Tr" else value
    return result


def index(token, count, where):
    if re.fullmatch(r"[+-]?[0-9]{1,9}", token):
        i = int(token)
        if 0 < abs(i) <= count:
            return i - 1 if i > 0 else count + i
    raise ValueError(f"{where}: use a nonzero OBJ index referring to an earlier vertex, UV or normal")


def corner(token, counts, where):
    fields = token.split("/")
    if len(fields) > 3 or not fields[-1]:
        raise ValueError(f"{where}: expected v, v/vt, v//vn or v/vt/vn")
    vertex = index(fields[0], counts[0], where)
    texture = index(fields[1], counts[1], where) if len(fields) >= 2 and fields[1] else None
    normal = index(fields[2], counts[2], where) if len(fields) == 3 else None
    return vertex, texture, normal


def geometry(options, warnings):
    points, parts = [], defaultdict(list)
    obj = group = material = ""
    smoothing = None
    uv, normals, triangles = [], 0, 0
    for where, key, args in records(options.obj, ".obj"):
        if key == "v":
            values = numbers(args, (3, 4, 6, 7), where)
            if len(points) >= 32_768:
                raise ValueError(f"{where}: simplify to at most 32,768 input vertices")
            if len(values) == 4 and values[3] != 1:
                raise ValueError(f"{where}: bake weighted coordinates to ordinary XYZ first")
            if len(values) > 4:
                warnings.add("Vertex colours were omitted. Supply material colours with --mtl.")
            x, y, z = values[:3]
            # Each mapping is a rotation. A reflection would turn the mesh inside out.
            points.append({"Z": (x, y, z), "Y": (x, -z, y), "X": (-z, y, x)}[options.up])
        elif key == "vt":
            if len(uv) >= 65_536:
                raise ValueError(f"{where}: simplify to at most 65,536 texture coordinates")
            pair = numbers(args, (1, 2, 3), where)
            if not options.blender_uv:
                warnings.add("UV coordinates were omitted. Use --uv (formerly --blender-uv) to preserve the texture layout.")
            elif len(pair) == 3 and pair[2] != 0:
                warnings.add("The third texture coordinate was omitted. Crimson uses two-dimensional UVs.")
            uv.append([rounded(pair[0]), rounded(pair[1]) if len(pair) > 1 else 0])
        elif key == "vn":
            numbers(args, (3,), where)
            normals += 1
            warnings.add("Normals are recomputed. Auto shading keeps authored normal boundaries.")
        elif key == "o":
            obj = name(args, where)
        elif key == "g":
            group = name(args, where) if args else ""
        elif key == "usemtl":
            material = name(args, where)
        elif key == "s":
            smoothing = name(args, where)
            if smoothing == "on":
                smoothing = "1"
            elif smoothing in ("0", "off"):
                smoothing = ""
        elif key == "f":
            if not 3 <= len(args) <= MAX_CORNERS:
                raise ValueError(f"{where}: a face needs 3–{MAX_CORNERS} corners. Triangulate larger faces first.")
            triangles += len(args) - 2
            if triangles > MAX_TRIANGLES:
                raise ValueError(f"{where}: simplify to at most {MAX_TRIANGLES:,} triangles")
            face = [corner(token, (len(points), len(uv), normals), where) for token in args]
            if options.blender_uv:
                for _, texture, _ in face:
                    if texture is None:
                        raise ValueError(f"{where}: --uv needs a texture index on every face corner")
                    if any(abs(c) > 10_000 for c in uv[texture]):
                        raise ValueError(f"{where}: texture coordinates must be within ±10,000")
            smooth = bool(smoothing) if smoothing is not None else all(n is not None for _, _, n in face)
            if options.shading != "auto":
                smooth = options.shading == "smooth"
            # Smooth only across matching normal / smoothing islands, without
            # duplicating every vertex or creating a separate object per island.
            split = smooth and options.shading == "auto"
            keys = [(v, texture if options.blender_uv else None, n if split else None, smoothing if split else None)
                    for v, texture, n in face]
            if options.flip:
                keys.reverse()
            parts[obj, group, material, smooth].append((where, keys))
            if len(parts) >= 128:
                raise ValueError("merge groups or materials to fit the 127 mesh-part limit")
        elif key == "mtllib":
            if not options.mtl:
                warnings.add("No libraries were opened. Pass --mtl explicitly to import material colours.")
        else:
            warnings.add("Skipped non-mesh OBJ records. Export curves, lines and patches as polygon faces.")
    if not parts:
        raise ValueError("no polygon faces found. Export a static mesh with f records")
    return points, parts, uv if options.blender_uv else None


def rounded(v):
    return 0 if v == 0 else float(f"{v:.9g}")


def bounds(points):
    return [(min(axis), max(axis)) for axis in zip(*points)]


def place(points, parts, options, warnings):
    used = {key[0] for faces in parts.values() for _, keys in faces for key in keys}
    if len(used) < len(points):
        warnings.add("Removed unreferenced vertices from the prop and its framing bounds.")
    box = bounds([points[v] for v in used])
    pivot = [(lo + hi) / 2 for lo, hi in box]
    if options.origin == "base":
        pivot[2] = box[2][0]
    elif options.origin == "source":
        pivot = [0, 0, 0]
    scale = UNITS[options.unit] * options.scale
    placed = {v: [rounded((n - p) * scale) for n, p in zip(points[v], pivot)] for v in used}
    if any(abs(n) > 30_000 for xyz in placed.values() for n in xyz):
        raise ValueError("mesh exceeds ±30,000 m. Check --unit, --scale or --origin")
    return placed


def turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def crossing(a, b, c, d):
    for i in (0, 1):
        if max(min(a[i], b[i]), min(c[i], d[i])) > min(max(a[i], b[i]), max(c[i], d[i])) + EPSILON:
            return False
    return (turn(a, b, c) * turn(a, b, d) <= 0 and turn(c, d, a) * turn(c, d, b) <= 0)


def triangulate(points, where):
    """Clip ears in the dominant plane. Preserve winding on concave polygons."""
    n = len(points)
    if len({tuple(p) for p in points}) != n:
        raise ValueError(f"{where}: repeated face vertex")
    # Project relative to one corner before testing orientation so an offset
    # model does not lose small details to cancellation in the area sum.
    delta = [[x - ref for x, ref in zip(p, points[0])] for p in points]
    candidates = []
    for i in range(3):
        plane = [(p[i - 2], p[i - 1]) for p in delta]
        area = math.fsum(turn(plane[0], plane[j], plane[j + 1]) for j in range(1, n - 1))
        candidates.append((area, plane))
    area, plane = max(candidates, key=lambda item: abs(item[0]))
    scale = max(abs(c) for p in plane for c in p)
    if abs(area) <= EPSILON * scale * scale:
        raise ValueError(f"{where}: zero-area or crossing face. Clean the mesh before import.")
    if n == 3:
        yield 0, 1, 2
        return
    plane = [(x / scale, y / scale) for x, y in plane]
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if crossing(plane[i], plane[i + 1], plane[j], plane[(j + 1) % n]):
                raise ValueError(f"{where}: intersecting edges. Triangulate this face before import.")
    sign = 1 if area > 0 else -1
    ring = list(range(n))
    while len(ring) > 3:
        for i, b in enumerate(ring):
            a, c = ring[i - 1], ring[(i + 1) % len(ring)]
            u, v, w = plane[a], plane[b], plane[c]
            if sign * turn(u, v, w) <= EPSILON:
                continue
            if any(min(sign * turn(u, v, plane[p]), sign * turn(v, w, plane[p]),
                       sign * turn(w, u, plane[p])) >= -EPSILON for p in ring if p not in (a, b, c)):
                continue
            yield a, b, c
            del ring[i]
            break
        else:
            raise ValueError(f"{where}: cannot triangulate this face. Check winding and overlapping edges.")
    if sign * turn(*(plane[i] for i in ring)) <= EPSILON:
        raise ValueError(f"{where}: degenerate final triangle")
    yield tuple(ring)


def meshes(root, points, parts, uv, library, warnings):
    objects = [{"id": root, "type": "group"}]
    palette = {}
    for (obj, group, mat, smooth), source in parts.items():
        if mat not in palette:
            if len(palette) >= 48:
                raise ValueError("merge materials to fit the 48-material limit")
            if mat and mat not in library:
                warnings.add("Unresolved materials use neutral grey. Check usemtl names and --mtl.")
            palette[mat] = {"id": component(root, "mat", [mat]), "color": "#999999", **library.get(mat, {})}
        prefix = component(root, "part", [obj, group, mat, "soft" if smooth else "flat"])
        chunk = 0
        indices, vertices, faces = {}, [], []
        for where, keys in source:
            for corners in triangulate([points[key[0]] for key in keys], where):
                triangle = [keys[i] for i in corners]
                if not indices or len(faces) >= MAX_CHUNK or len(indices) + sum(k not in indices for k in triangle) > MAX_CHUNK:
                    if chunk:
                        warnings.add("Split large meshes into 4,096-vertex / face parts. Inspect smooth seams.")
                    if len(objects) >= 128:
                        raise ValueError("reduce face groups or geometry to fit 127 mesh parts")
                    chunk += 1
                    indices, vertices, faces = {}, [], []
                    objects.append({"id": prefix if chunk == 1 else f"{prefix}-{chunk}", "type": "mesh",
                                    "parent": root, "material": palette[mat]["id"], "smooth": smooth,
                                    "vertices": vertices, "faces": faces})
                    if uv is not None:
                        objects[-1]["uv"] = []
                for key in triangle:
                    if key not in indices:
                        indices[key] = len(vertices)
                        vertices.append(points[key[0]])
                        if uv is not None:
                            objects[-1]["uv"].append(uv[key[1]])
                faces.append([indices[key] for key in triangle])
    return {"objects": objects, "materials": list(palette.values())}


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def frame(scene, root, box, aspect):
    """Fit all eight bounds corners on a horizontal 36 mm gate, including near ones."""
    center = [(lo + hi) / 2 for lo, hi in box]
    back = [v / math.hypot(4, 9, 3) for v in (4, -9, 3)]
    right = [-back[1] / math.hypot(*back[:2]), back[0] / math.hypot(*back[:2]), 0]
    up = [-back[2] * right[1], back[2] * right[0], math.hypot(*back[:2])]
    distance = 0
    for vertex in product(*box):
        corner = [x - y for x, y in zip(vertex, center)]
        extent = max(abs(dot(corner, right)), abs(dot(corner, up)) * aspect)
        distance = max(distance, dot(corner, back) + max(0.02, extent * 50 / (18 * 0.82)))
    position = [rounded(x + d * distance) for x, d in zip(center, back)]
    if max(abs(x) for x in position) > 30_000:
        raise ValueError("camera would exceed ±30,000 m. Check --scale or --origin")
    scene.update(version=1, camera={"position": position, "target": list(map(rounded, center)), "lens": 50},
                 environment={"color": "#a4b4ca", "strength": 0.45},
                 lights=[{"id": root + "-key", "type": "sun", "power": 3, "color": "#ffe7ce",
                          "position": [-3, -4, 5], "target": [0, 0, 0]},
                         {"id": root + "-edge", "type": "sun", "power": 2, "color": "#d8e8ff",
                          "position": [3, 2, 2], "target": [0, 0, 0]}])


def nodes(data):
    if isinstance(data, list):
        return 1 + sum(nodes(v) for v in data)
    if isinstance(data, dict):
        return 1 + sum(nodes(v) for v in data.values())
    return 1


def convert(options):
    root = options.id if options.id is not None else slug(options.obj.stem)[:24]
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]{0,23}", root):
        raise ValueError("use an ID of 1–24 letters, digits, underscores or hyphens, beginning with a letter or digit")
    if not 0 < options.scale <= 1e6:
        raise ValueError("--scale must be positive and no greater than one million")
    warnings = set()
    library = materials(options.mtl, options.mtl_color, warnings) if options.mtl else {}
    raw, parts, uv = geometry(options, warnings)
    points = place(raw, parts, options, warnings)
    scene = meshes(root, points, parts, uv, library, warnings)
    if options.standalone:
        match = re.fullmatch(r"([0-9]{1,5}):([0-9]{1,5})", options.aspect)
        if not match or not int(match[2]) or not 0.1 <= (aspect := int(match[1]) / int(match[2])) <= 10:
            raise ValueError("use --aspect W:H between 1:10 and 10:1")
        frame(scene, root, bounds(list(points.values())), aspect)
    ids = [item["id"] for key in ("objects", "materials", "lights") for item in scene.get(key, [])]
    if len(ids) != len(set(ids)):
        raise ValueError("ID collision. Give parts distinct names and try a different --id.")
    text = json.dumps(scene, allow_nan=False, separators=(",", ":"))
    if nodes(scene) > MAX_NODES or len(text) > MAX_JSON:
        raise ValueError("prop exceeds the 100,000-value or 1 MB scene budget. Simplify the model first.")
    return text, sorted(warnings)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("obj", type=Path, help="user-selected local .obj file")
    parser.add_argument("-o", "--output", type=Path, help="new JSON file, otherwise stdout")
    parser.add_argument("--id", help="stable prop ID for patching or animation, default from the file stem")
    parser.add_argument("--mtl", type=Path, help="one explicit .mtl file. No referenced paths are opened")
    parser.add_argument("--mtl-color", choices=("linear", "srgb"), default="linear", help="input space of Kd, default linear")
    parser.add_argument("--unit", choices=UNITS, default="m", help="source units, default m")
    parser.add_argument("--scale", type=float, default=1, help="additional positive size multiplier")
    parser.add_argument("--up", type=str.upper, choices=("X", "Y", "Z"), default="Y", help="source up axis, default Y")
    parser.add_argument("--origin", choices=("base", "center", "source"), default="base", help="pivot placement, default base")
    parser.add_argument("--shading", choices=("auto", "flat", "smooth"), default="auto")
    parser.add_argument("--uv", "--blender-uv", dest="blender_uv", action="store_true",
                        help="preserve the texture layout and split seams for Baku or Blender")
    parser.add_argument("--flip", action="store_true", help="reverse face winding for inside-out models")
    parser.add_argument("--standalone", action="store_true", help="include an inspection camera and two sun lights")
    parser.add_argument("--aspect", default="16:9", help="standalone camera W:H, default 16:9")
    options = parser.parse_args(argv)
    try:
        text, warnings = convert(options)
        if options.output:
            if not local_path(options.output, ".json"):
                raise ValueError("choose a new local .json file")
            with options.output.open("x", encoding="utf-8") as destination:
                destination.write(text + "\n")
        else:
            print(text)
        for warning in warnings:
            print("Warning:", warning, file=sys.stderr)
    except FileExistsError:
        parser.error("the output already exists. Choose a new JSON filename")
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
