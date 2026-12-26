"""Crimson: headless Blender 5.1+ renderer.

  blender -b --factory-startup --python render_scene.py -- \
      --config config.json --out shot.mp4 --template product_hero [--save-blend scene.blend]
  blender -b existing.blend --python render_scene.py -- \
      --config config.json --out shot.mp4 --mode render_blend

Config keys (all optional): headline, subheadline, droplet, primary_color, accent_color, bg_color, image_path,
width, height, fps, frames, samples, engine (BLENDER_EEVEE | CYCLES) and, for a PNG, frame.
Supply scene (SCENE.md) instead of a template to render a directed set with Cycles.
quality is draft, preview, final or custom. review=1 checks, review=2 allows opted-in repairs.
In render_blend mode only the keys that are present override the file's own settings.

MP4 output is always a PNG sequence encoded by FFmpeg, so it depends neither on Blender's video
output nor on a display. Prints one line prefixed CRIMSON_JSON: and exits non-zero on failure.
Blender may print after that line: scan for the prefix instead of reading the last line.
"""
import argparse
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

import bpy
from mathutils import Vector

DEFAULTS = {
    "headline": "", "subheadline": "", "droplet": False, "image_path": "", "font_path": "",
    "primary_color": "#ff2e4c", "accent_color": "#f4f4f8", "bg_color": "#0b0b10",
    "width": 1920, "height": 1080, "fps": 30, "frames": 90, "samples": 32,
}
FONTS = ("/System/Library/Fonts/Avenir Next.ttc", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
         str(Path(__file__).resolve().parents[2] / "fonts" / "NunitoSans-Bold.ttf"))
LENS = 40.0
HALF = 12 / LENS  # half of the frame's short side, per unit of distance


# ---------- configuration ----------

class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parse_args(argv):
    p = Parser(prog="render_scene.py", add_help=False)
    p.add_argument("--config", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--mode", choices=("template", "render_blend"), default="template")
    p.add_argument("--template", choices=sorted(TEMPLATES), default="product_hero")
    p.add_argument("--save-blend", default="")
    return p.parse_args(argv)


def load_config(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    if not isinstance(cfg, dict):
        raise ValueError("config must be a JSON object")
    cfg = {k: v for k, v in cfg.items() if v is not None}
    if "scene" in cfg:
        for key, maximum in {"width": 16384, "height": 16384, "fps": 240, "frames": 864000,
                             "samples": 65536}.items():
            x = cfg.get(key, DEFAULTS[key])
            if type(x) is not int or not 1 <= x <= maximum:
                raise ValueError(f"config.{key} must be an integer from 1 to {maximum}")
        if cfg.get("engine", "CYCLES") != "CYCLES":
            raise ValueError("Directed Blender shots use Cycles")
        if "frame" in cfg and (type(cfg["frame"]) is not int or not 1 <= cfg["frame"] <= cfg.get("frames", DEFAULTS["frames"])):
            raise ValueError("config.frame must be a frame number in this shot")
        if type(cfg.get("elapsed_ms", 0)) is not int or not 0 <= cfg.get("elapsed_ms", 0) <= 10**12:
            raise ValueError("config.elapsed_ms must be a nonnegative world clock in milliseconds")
        cache_id = cfg.get("cache_id", "")
        if not isinstance(cache_id, str) or not re.fullmatch(r"[a-zA-Z0-9._-]{0,120}", cache_id):
            raise ValueError("config.cache_id must be a short identifier, without paths")
    for key in ("width", "height", "fps", "frames", "samples"):
        if key in cfg:
            cfg[key] = int(cfg[key])
            if cfg[key] < 1:
                raise ValueError(f"config.{key} must be a positive integer")
    return cfg


def rgba(value):
    """Brand hex is display sRGB; shader inputs are scene linear."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", value or "")
    if not m:
        raise ValueError(f"bad colour {value!r}: expected #rrggbb")
    srgb = [int(m[1][i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return (*(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb), 1.0)


# ---------- scene helpers ----------

class Rig:
    """The config plus the helpers every template builds with."""

    rgba = staticmethod(rgba)

    def __init__(self, cfg):
        c = {**DEFAULTS, **cfg}
        for key in ("primary_color", "accent_color", "bg_color"):
            c[key] = c[key] or DEFAULTS[key]
        self.headline, self.subheadline = str(c["headline"]).strip(), str(c["subheadline"]).strip()
        self.drop = bool(c["droplet"])
        self.image_path = c["image_path"]
        self.primary, self.accent, self.bg = (rgba(c[k]) for k in ("primary_color", "accent_color", "bg_color"))
        self.width, self.height = c["width"], c["height"]
        self.aspect = self.width / self.height
        self.landscape = self.aspect > 1.2
        self.last = max(2, c["frames"])  # a one-frame shot still gets a valid two-key move

        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.scene = s = bpy.context.scene
        # Match Crimson's template default. Headless EEVEE may abort before Python can catch a missing EGL driver.
        s.render.engine = c.get("engine") or "CYCLES"
        s.eevee.use_raytracing = True
        s.render.resolution_x, s.render.resolution_y = self.width, self.height
        s.render.resolution_percentage = 100
        s.render.fps, s.render.fps_base = c["fps"], 1.0
        s.frame_start, s.frame_end = 1, c["frames"]
        s.eevee.taa_render_samples = s.cycles.samples = c["samples"]
        s.view_settings.view_transform = "Standard"  # AgX would shift brand colours and screenshots
        self.font = None
        for path in (c["font_path"], *FONTS):
            if not path or not os.path.isfile(path):
                continue
            try:
                self.font = bpy.data.fonts.load(path)
                break
            except RuntimeError:
                pass  # last resort is Blender's built-in font

    def world(self, strength):
        w = self.scene.world = bpy.data.worlds.new("World")
        node = w.node_tree.nodes["Background"]
        node.inputs["Color"].default_value = self.bg
        node.inputs["Strength"].default_value = strength

    def material(self, name, **sockets):
        m = bpy.data.materials.new(name)
        node = m.node_tree.nodes["Principled BSDF"]
        for key, value in sockets.items():
            node.inputs[key.replace("_", " ")].default_value = value
        return m

    def emissive(self, name, color, strength=1.0):
        return self.material(name, Base_Color=(0, 0, 0, 1), Roughness=1.0, Specular_IOR_Level=0.0,
                             Emission_Color=color, Emission_Strength=strength)

    def link(self, name, data, mat=None):
        ob = bpy.data.objects.new(name, data)
        self.scene.collection.objects.link(ob)
        if mat:
            data.materials.append(mat)
        return ob

    def mesh(self, name, verts, faces, mat, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        me.polygons.foreach_set("use_smooth", [smooth] * len(faces))
        me.update()
        return self.link(name, me, mat)

    def lathe(self, name, profile, mat, segments=128):
        """Revolves (radius, z) points around z, then bevels the hard edges."""
        n = segments
        verts = [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n), z)
                 for r, z in profile for i in range(n)]
        faces = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
                 for j in range(len(profile) - 1) for i in range(n)]
        faces += [tuple(range(n))[::-1], tuple(range((len(profile) - 1) * n, len(profile) * n))]
        ob = self.mesh(name, verts, faces, mat, smooth=True)
        mod = ob.modifiers.new("Bevel", "BEVEL")
        mod.width, mod.segments, mod.harden_normals = 0.03, 4, True
        return ob

    def panel(self, name, w, h, mat):
        """Upright quad facing -Y with full UVs."""
        ob = self.mesh(name, [(-w / 2, 0, -h / 2), (w / 2, 0, -h / 2), (w / 2, 0, h / 2), (-w / 2, 0, h / 2)],
                       [(0, 1, 2, 3)], mat)
        ob.data.uv_layers.new(name="UVMap").data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
        return ob

    def cyclorama(self, mat, back=7.0, radius=4.0):
        arc = [(back - radius + math.sin(a) * radius, radius - math.cos(a) * radius)
               for a in (i / 16 * math.pi / 2 for i in range(17))]
        profile = [(-30, 0), *arc, (back, 30)]
        verts = [(x, y, z) for y, z in profile for x in (-40, 40)]
        faces = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(profile) - 1)]
        return self.mesh("Cyclorama", verts, faces, mat, smooth=True)

    def image_material(self, strength=0.95):
        """Emissive picture, or a brand gradient without one. Returns (material, aspect)."""
        mat = self.emissive("Picture", self.primary, strength)
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        if self.image_path:
            image = bpy.data.images.load(os.path.abspath(self.image_path))
            if not image.size[1]:
                raise RuntimeError(f"cannot decode image: {self.image_path}")
            tex = nodes.new("ShaderNodeTexImage")
            tex.image, tex.extension = image, "EXTEND"
            color, aspect = tex.outputs["Color"], image.size[0] / image.size[1]
        else:
            coord, split = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
            ramp = nodes.new("ShaderNodeValToRGB")
            low, high = ramp.color_ramp.elements
            low.position, low.color = 0.1, self.primary
            high.position, high.color = 0.85, self.bg
            links.new(coord.outputs["UV"], split.inputs["Vector"])
            links.new(split.outputs["Y"], ramp.inputs[0])
            color, aspect = ramp.outputs["Color"], 1.5 if self.landscape else 0.8
        links.new(color, nodes["Principled BSDF"].inputs["Emission Color"])
        return mat, aspect

    def area(self, name, loc, target, size, energy, color):
        data = bpy.data.lights.new(name, "AREA")
        data.shape, (data.size, data.size_y) = "RECTANGLE", size
        data.energy, data.color = energy, color[:3]
        ob = self.link(name, data)
        ob.location = loc
        ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()
        return ob

    def camera(self):
        data = bpy.data.cameras.new("Camera")
        data.sensor_width = data.sensor_height = 24
        # The short side always sees the same span, so one layout serves 16:9, 9:16 and 1:1.
        data.sensor_fit = "VERTICAL" if self.aspect >= 1 else "HORIZONTAL"
        data.lens, data.clip_start = LENS, 0.05
        cam = self.scene.camera = self.link("Camera", data)
        return cam

    def animate(self, ob, path, index, start, end, until=None):
        for frame, value in ((1, start), (until or self.last, end)):
            getattr(ob, path)[index] = value
            ob.keyframe_insert(path, index=index, frame=frame)

    def text(self, name, body, size, mat, wrap):
        data = bpy.data.curves.new(name, "FONT")
        data.body, data.size, data.space_line = body, size, 0.74
        if self.font:
            data.font = self.font
        data.text_boxes[0].width = wrap
        return self.link(name, data, mat)

    def bounds(self, ob):
        bpy.context.view_layer.update()
        xs, ys, _ = zip(*(tuple(p) for p in ob.bound_box))
        return min(xs), max(xs), min(ys), max(ys)

    def droplet(self, line):
        """A drop of blood after a line of type, on its baseline. It moves with the line."""
        h = line.data.size * 0.5
        x = self.bounds(line)[1] + h * 0.85
        turns = [i / 32 * math.pi for i in range(64)]
        ob = self.mesh("Droplet", [(x - math.sin(t) * math.sin(t / 2) ** 1.5 * h / 2, (math.cos(t) + 1) * h / 2, 0) for t in turns],
                       [tuple(range(64))], self.emissive("Blood", self.primary))
        ob.parent = line
        return ob

    def type_block(self, cam, d, size, max_w, max_h, centered=False):
        """Headline over subheadline in camera space at distance d, lower left or centred vertically.

        Returns the placed objects with the block's left edge and top."""
        short = HALF * d
        half_w, half_h = short * max(1, self.aspect), short * max(1, 1 / self.aspect)
        margin = short * 0.16
        rows, total = [], 0.0
        for name, body, em, color, limit in (
            ("Subheadline", self.subheadline, size * 0.32, 0.55, max_h * 0.3),
            ("Headline", self.headline, size, 1.0, max_h),
        ):
            if not body:
                continue
            ob = self.text(name, body, em, self.emissive(name, self.accent, color), max_w)
            # Wrapped text can still overflow (one long word, many lines): shrink until it fits.
            for _ in range(24):
                x0, x1, y0, y1 = self.bounds(ob)
                if x1 - x0 <= max_w * 1.001 and y1 - y0 <= limit:
                    break
                ob.data.size *= 0.92
            x0, x1, y0, y1 = self.bounds(ob)
            rows.append((ob, x0, y0, y1 - y0))
            total += y1 - y0
        gap = size * 0.34
        total += gap * max(0, len(rows) - 1)
        y = -total / 2 if centered else -half_h + margin
        for ob, x0, y0, h in rows:
            ob.parent = cam
            ob.location = (-half_w + margin - x0, y - y0, -d)
            for part in [ob] + ([self.droplet(ob)] if self.drop and ob.name == "Subheadline" else []):
                part.visible_shadow = part.visible_glossy = part.visible_diffuse = False
            y += h + gap
        return [r[0] for r in rows], -half_w + margin, y - gap

    def lower_left(self, cam):
        half_w = HALF * max(1, self.aspect)
        margin = HALF * 0.16
        self.type_block(cam, 1.0, HALF * (0.27 if self.landscape else 0.23),
                        (half_w if self.landscape else 2 * half_w - margin) - margin,
                        HALF * (1.1 if self.landscape else 0.5))


# ---------- templates ----------

def product_hero(r):
    """Polished sphere seated on a stepped plinth, ringed by brand light."""
    r.world(0.6)
    r.cyclorama(r.material("Studio", Base_Color=r.bg, Roughness=0.6, Specular_IOR_Level=0.25))
    stone = r.material("Plinth", Base_Color=(0.012, 0.012, 0.014, 1), Roughness=0.35)
    chrome = r.material("Hero", Base_Color=(0.05, 0.05, 0.055, 1), Metallic=1.0, Roughness=0.14, Coat_Weight=1.0)
    r.lathe("Plinth", [(1.75, 0), (1.75, 0.32), (1.3, 0.32), (1.3, 0.62)], stone)
    radius = 0.98
    n = 48
    profile = [(max(1e-3, radius * math.sin(math.pi * i / n)), -radius * math.cos(math.pi * i / n)) for i in range(n + 1)]
    hero = r.lathe("Hero", profile, chrome)
    hero.modifiers.clear()
    centre = (0, 0, 0.6 + radius)
    hero.location = centre
    bpy.ops.mesh.primitive_torus_add(major_radius=1.53, minor_radius=0.02, major_segments=192, minor_segments=16,
                                     location=(0, 0, 0.36))
    ring = bpy.context.object
    ring.name = "Accent ring"
    ring.data.materials.append(r.emissive("Glow", r.primary, 1.4))
    if r.image_path:
        mat, aspect = r.image_material()
        h = min(2.4, 3.2 / aspect)
        r.panel("Backdrop picture", h * aspect, h, mat).location = (0, 2.2, 1.9)
    r.area("Key strip", (-3.4, -3.4, 3.8), centre, (0.6, 4), 260, r.accent)
    r.area("Rim brand", (3.4, 2.2, 2.6), centre, (0.8, 5), 620, r.primary)
    r.area("Rim cool", (-2.6, 2.4, 4.6), centre, (0.4, 3), 110, r.accent)
    r.area("Backdrop glow", (0, 3.4, 0.4), (0, 7, 2.6), (4, 0.6), 130, r.primary)

    cam, rig = r.camera(), r.link("Orbit", None)
    cam.parent = rig
    dist, tilt = 8.4, 0.14
    cam.rotation_euler = (math.pi / 2 - tilt, 0, 0)
    side = -0.42 * HALF * dist * max(1, r.aspect) if r.landscape else 0
    drop = 0 if r.landscape else -0.34 * HALF * dist
    cam.location = (side, -dist, 1.3 + dist * math.tan(tilt) + drop)
    r.animate(cam, "location", 1, -dist * 1.12, -dist * 0.96)
    r.animate(rig, "rotation_euler", 2, -0.3, 0.3)
    r.lower_left(cam)


def title_card(r):
    """Flat kinetic type: rule draws on, headline settles, slow push. The fastest template."""
    r.world(1.0)
    cam = r.camera()
    d, short = 4.0, HALF * 4.0
    half_w = short * max(1, r.aspect)
    margin = short * 0.16
    backdrop = r.panel("Background", 40, 40, r.emissive("Background", r.bg))
    backdrop.parent, backdrop.rotation_euler, backdrop.location = cam, (-math.pi / 2, 0, 0), (0, 0, -d - 1)
    if r.image_path:
        mat, aspect = r.image_material(0.18)  # dimmed so the type stays the subject
        far = d + 0.5
        w = 2.1 * HALF * far * max(1, r.aspect, aspect * max(1, 1 / r.aspect))
        plate = r.panel("Picture", w, w / aspect, mat)
        plate.parent, plate.rotation_euler, plate.location = cam, (-math.pi / 2, 0, 0), (0, 0, -far)
    rows, left, top = r.type_block(cam, d, short * (0.46 if r.landscape else 0.32),
                                   2 * half_w - 2 * margin, short * 1.1, centered=True)
    settle = min(r.last, max(2, round(r.scene.render.fps * 0.6)))
    for i, ob in enumerate(rows):
        x, y, _ = ob.location
        r.animate(ob, "location", 1, y - short * (0.05 + 0.03 * i), y, settle)
        r.animate(ob, "location", 2, -d, -d * 0.96)
    # Anchored at its left end so it draws left to right.
    rule = r.mesh("Rule", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [(0, 1, 2, 3)], r.emissive("Rule", r.primary))
    rule.parent, rule.location = cam, (left, top + short * 0.16, -d)
    rule.scale = (short * 0.1, short * 0.022, 1)
    r.animate(rule, "scale", 0, short * 0.1, short * 0.5, settle)
    r.animate(rule, "location", 2, -d, -d * 0.96)  # same push as the type, so they stay aligned


def image_card_3d(r):
    """A picture on a floating card, turning to camera over the studio floor."""
    r.world(0.6)
    r.cyclorama(r.material("Studio", Base_Color=r.bg, Roughness=0.6, Specular_IOR_Level=0.25))
    mat, aspect = r.image_material()
    # Words need room on the left. Without them the card has the picture to itself.
    words = bool(r.headline or r.subheadline)
    w = min((5.0 if words else 6.2) if r.landscape else 3.1, (3.4 if r.landscape else 3.0) * aspect)
    h = w / aspect
    pivot = r.link("Card pivot", None)
    pivot.location = (0, 0, h / 2 + 0.4)
    edge = r.material("Card edge", Base_Color=(0.02, 0.02, 0.024, 1), Metallic=1.0, Roughness=0.3)
    x, y, z = w / 2 + 0.03, 0.05, h / 2 + 0.03
    card = r.mesh("Card", [(sx * x, sy * y, sz * z) for sz in (-1, 1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))],
                  [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], edge, smooth=True)
    mod = card.modifiers.new("Bevel", "BEVEL")
    mod.width, mod.segments, mod.harden_normals = 0.02, 4, True
    face = r.panel("Picture", w, h, mat)
    face.location = (0, -0.052, 0)
    card.parent = face.parent = pivot
    mid = tuple(pivot.location)
    r.area("Key", (-4, -5, 5), mid, (2.5, 2.5), 160, r.accent)
    r.area("Edge brand", (3.8, 2.2, 3), mid, (0.6, 5), 620, r.primary)
    r.area("Edge cool", (-3.6, 1.8, 3.6), mid, (0.4, 4), 150, r.accent)
    r.area("Backdrop glow", (0, 3.2, 0.4), (0, 7, 2.6), (4, 0.6), 130, r.primary)

    cam = r.camera()
    dist, tilt = 8.6, 0.06
    cam.rotation_euler = (math.pi / 2 - tilt, 0, 0)
    cam.location = (-0.34 * HALF * dist * max(1, r.aspect) if r.landscape and words else 0, -dist,
                    mid[2] + dist * math.tan(tilt) - (0 if r.landscape else 0.3 * HALF * dist))
    r.animate(cam, "location", 1, -dist * 1.1, -dist)
    r.animate(pivot, "rotation_euler", 2, 0.55, 0.16)
    r.animate(pivot, "rotation_euler", 0, -0.14, -0.03)
    r.lower_left(cam)


TEMPLATES = {"product_hero": product_hero, "title_card": title_card, "image_card_3d": image_card_3d}


# ---------- render ----------

def progress(message):
    """Small events for the editor. A closed parent cannot spoil a take."""
    try:
        print("CRIMSON_STEP:" + message, flush=True)
    except OSError:
        pass


def configure_device(scene):
    """Use actual Cycles devices. No preferences are saved outside this process."""
    if scene.render.engine != "CYCLES":
        return "scene"
    scene.render.use_persistent_data = True
    requested = os.environ.get("CRIMSON_BLENDER_DEVICE", "AUTO").upper()
    if requested != "CPU":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            available = {kind for kind, *_ in prefs.get_device_types(bpy.context)}
            for kind in ("METAL", "OPTIX", "CUDA", "HIP", "ONEAPI"):
                if kind not in available or requested not in ("AUTO", "GPU", kind):
                    continue
                prefs.compute_device_type = kind
                prefs.refresh_devices()
                names = [d.name for d in prefs.devices if d.type == kind]
                if names:
                    for device in prefs.devices:
                        device.use = device.type == kind
                    scene.cycles.device = "GPU"
                    scene.cycles.denoising_use_gpu = True
                    return f"{kind} · {', '.join(names)}"
        except (KeyError, RuntimeError, TypeError, AttributeError) as err:
            print(f"Cycles device unavailable ({err}). Using CPU.", flush=True)
    scene.cycles.device = "CPU"
    scene.cycles.denoising_use_gpu = False
    return "CPU"


def find_ffmpeg():
    path = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg") or next(
        (p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg") if os.access(p, os.X_OK)), None)
    if not path:
        raise RuntimeError("ffmpeg not found: set FFMPEG_BIN to one")
    return path


def apply_overrides(scene, cfg):
    r = scene.render
    if "width" in cfg or "height" in cfg:
        r.resolution_percentage = 100
    r.resolution_x = cfg.get("width", r.resolution_x)
    r.resolution_y = cfg.get("height", r.resolution_y)
    if "fps" in cfg:
        r.fps, r.fps_base = cfg["fps"], 1.0
    if "frames" in cfg:
        scene.frame_end = scene.frame_start + cfg["frames"] - 1
    if cfg.get("engine"):
        r.engine = cfg["engine"]
    if "samples" in cfg:
        scene.eevee.taa_render_samples = scene.cycles.samples = cfg["samples"]


def shoot(scene, on_retry=None, **options):
    try:
        result = bpy.ops.render.render(**options)
    except RuntimeError as err:
        if scene.render.engine == "CYCLES" and scene.cycles.device == "GPU":
            print(f"Cycles GPU failed ({err}). Retrying locally on CPU.", flush=True)
            scene.cycles.device = "CPU"
            scene.cycles.denoising_use_gpu = False
        elif scene.render.engine != "CYCLES":
            print(f"{scene.render.engine} failed ({err}). Retrying locally in Cycles.", flush=True)
            scene.render.engine = "CYCLES"
        else:
            raise
        if on_retry:
            on_retry()
        result = bpy.ops.render.render(**options)
    if "FINISHED" not in result:
        raise RuntimeError("Blender cancelled this render")


def render_still(scene, path):
    scene.render.filepath = path
    shoot(scene, write_still=True)
    if not os.path.isfile(path):
        raise RuntimeError(f"Blender wrote no image at frame {scene.frame_current}")


def directed_animation(scene, cfg, device, out, tmp, cleanup):
    from scene_cache import checkpoint

    r = scene.render
    assets = set()
    if any(o["type"] == "text" for o in cfg["scene"]["objects"]):
        assets.update(bpy.path.abspath(font.filepath) for font in bpy.data.fonts
                      if font.users and os.path.isfile(bpy.path.abspath(font.filepath)))
    if any(layer["pattern"] in ("normal", "image") for mat in cfg["scene"].get("materials", [])
           for layer in mat.get("layers", [])):
        assets.add(cfg["image_path"])
    runtime = {
        "blender": bpy.app.build_hash.decode(), "device": "CPU" if scene.cycles.device == "CPU" else device,
        "raster": [r.resolution_x, r.resolution_y, int(r.image_settings.color_depth), scene.frame_end],
        "review": [scene.camera.data.shift_x, scene.camera.data.shift_y, scene.view_settings.exposure],
    }
    cache = cleanup.enter_context(checkpoint(out, cfg, runtime, sorted(assets), tmp))
    resumed = cache.count
    r.filepath = str(cache.folder / "f######")
    if r.filepath != str(cache.folder / "f######"):
        raise ValueError("Choose a shorter local output path for this Blender render")

    def restart():
        nonlocal resumed
        resumed = 0
        cache.invalidate()
        scene.frame_start = 1
        progress("cpu")

    def started(current, *_):
        progress(f"frame {current.frame_current} {current.frame_end}")

    if resumed < scene.frame_end:
        # Keep Cycles' persistent acceleration structures and shaders across the shot.
        scene.frame_start = resumed + 1
        if resumed:
            progress(f"resumed {resumed}")
        bpy.app.handlers.render_pre.append(started)
        bpy.app.handlers.render_write.append(cache.written)
        try:
            shoot(scene, animation=True, on_retry=restart)
        finally:
            bpy.app.handlers.render_write.remove(cache.written)
            bpy.app.handlers.render_pre.remove(started)
            scene.frame_start = 1
    for frame in range(1, scene.frame_end + 1):
        if not (cache.folder / f"f{frame:06d}.png").is_file():
            raise RuntimeError(f"Blender did not finish frame {frame}")
    return str(cache.folder), resumed


def render(scene, cfg, out, default_frame, device):
    r = scene.render
    # A .blend saved for video output only offers movie formats until the media type changes.
    r.image_settings.media_type = "IMAGE"
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "16" if "scene" in cfg and cfg.get("quality") == "final" else "8"
    if "scene" in cfg:
        r.image_settings.compression = 15
    r.use_file_extension = True
    r.use_multiview = False
    if not scene.camera:
        raise RuntimeError("the scene has no active camera")
    width, height = (n * r.resolution_percentage // 100 for n in (r.resolution_x, r.resolution_y))

    resumed = 0
    with tempfile.TemporaryDirectory(prefix="crimson-") as tmp, ExitStack() as cleanup:
        if out.lower().endswith(".png"):
            count = 1
            scene.frame_set(int(cfg.get("frame", default_frame)))
            done = os.path.join(tmp, "still.png")
            render_still(scene, done)
        else:
            ffmpeg = find_ffmpeg()
            frames = range(scene.frame_start, scene.frame_end + 1)
            count = len(frames)
            if not count:
                raise RuntimeError("the frame range is empty")
            if "scene" in cfg:
                folder, resumed = directed_animation(scene, cfg, device, out, tmp, cleanup)
                pattern = "f%06d.png"
            else:
                folder = tmp
                for i, frame in enumerate(frames):
                    progress(f"frame {i + 1} {count}")
                    scene.frame_set(frame)
                    render_still(scene, os.path.join(tmp, f"f{i:05d}.png"))
                pattern = "f%05d.png"
            width, height = width // 2 * 2, height // 2 * 2  # yuv420p needs even sides
            done = os.path.join(tmp, "clip.mp4")
            progress("encode")
            run = subprocess.run(
                [ffmpeg, "-v", "error", "-nostdin", "-y", "-xerror", "-framerate", f"{r.fps / r.fps_base:.6f}",
                 "-start_number", str(frames[0] if "scene" in cfg else 0), "-i", os.path.join(folder, pattern),
                 # setparams: the sRGB label of Blender's PNGs would win over the options below.
                 "-vf", f"crop={width}:{height}:0:0,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_trc=bt709",
                 "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                 "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-movflags", "+faststart", done],
                capture_output=True, text=True)
            if run.returncode:
                raise RuntimeError(f"ffmpeg failed: {run.stderr.strip()[-800:]}")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        shutil.move(done, out)  # only a finished file ever replaces the previous render
    return {"frames": count, "width": width, "height": height, "engine": r.engine, "resumed_frames": resumed}


def main():
    started = time.perf_counter()
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_args(argv)
    out = os.path.abspath(args.out)
    if not out.lower().endswith((".png", ".mp4")):
        raise ValueError("--out must end in .png or .mp4")
    cfg = load_config(args.config)

    review, device = [], "scene"
    if args.mode == "template":
        rig = Rig(cfg)
        scene = rig.scene
        if "scene" in cfg:
            # Resolve only siblings of this trusted bridge, never a project or asset directory.
            sys.dont_write_bytecode = True
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from directed_scene import build
            objects = build(rig, cfg)
        else:
            TEMPLATES[args.template](rig)
        device = configure_device(scene)
        print(f"Crimson Blender · {device}", flush=True)
        progress("device " + device.split(" · ")[0])
        if "scene" in cfg and cfg.get("review"):
            from scene_review import evaluate
            progress("inspect")
            review = evaluate(scene, cfg, objects, render_still)
            if scene.cycles.device == "CPU" and device != "CPU":
                progress("cpu")
            scene["crimson_review"] = json.dumps(review)
        default_frame = (scene.frame_start + scene.frame_end) // 2
        blend = os.path.abspath(args.save_blend) if args.save_blend else ""
    else:
        if "scene" in cfg:
            raise ValueError("Choose either a directed scene or an existing .blend for this shot")
        if not bpy.data.filepath:
            raise ValueError("render_blend needs a .blend: blender -b file.blend --python render_scene.py -- ...")
        scene = bpy.context.scene
        apply_overrides(scene, cfg)
        default_frame = scene.frame_current
        blend = os.path.abspath(args.save_blend) if args.save_blend else bpy.data.filepath
    if args.save_blend:
        os.makedirs(os.path.dirname(blend), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
    ready = time.perf_counter()
    media = render(scene, cfg, out, default_frame, device)
    if scene.render.engine == "CYCLES" and scene.cycles.device == "CPU":
        device = "CPU"
    return {"ok": True, "out": out, "blend": blend, "device": device, "review": review,
            "build_seconds": round(ready - started, 3), "render_seconds": round(time.perf_counter() - ready, 3),
            **media}


if __name__ == "__main__":
    try:
        result = main()
    except Exception as err:  # the caller reads JSON, never a traceback
        result = {"ok": False, "error": f"{type(err).__name__}: {err}"}
    print("CRIMSON_JSON:" + json.dumps(result), flush=True)
    if not result["ok"]:
        sys.exit(1)
