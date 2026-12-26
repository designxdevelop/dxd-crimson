"""Real, local Baku contract checks. Run with python3 tests/test_directed_baku.py."""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import uuid
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()
BRIDGE = ROOT / "bridges/baku"
BA = shutil.which("ba") or str(Path.home() / ".local/bin/ba")
NODE = shutil.which("node")
CHECKERS = [[NODE, str(BRIDGE / "validate.mjs")]] if NODE else []
if sys.platform == "darwin":
    CHECKERS.append(["/usr/bin/osascript", "-l", "JavaScript", str(BRIDGE / "validate.jxa"), str(BRIDGE / "scene_spec.js")])
CAMERA = {"position": [0, -6, 1], "target": [0, 0, 1]}
BOX = {"id": "body", "type": "box", "position": [0, 0, 1], "size": [1, 1, 1]}


def texture_png(path, pixel):
    """An RGB reference image, in row order from the top."""
    def chunk(name, data):
        return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))
    rows = b"".join(b"\0" + b"".join(bytes(pixel(x, y)) for x in range(96)) for y in range(96))
    header = struct.pack(">IIBBBBB", 96, 96, 8, 2, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) +
                     chunk(b"IEND", b""))
    return str(path)


def offline_check(path):
    """An identical verdict on both hosts. Neither can start a rendering tool."""
    results = []
    for command in CHECKERS:
        run = subprocess.run([*command, str(path)], cwd=path.parent, env={**os.environ, "PATH": ""},
                             text=True, capture_output=True, timeout=10)
        results.append((run.returncode, run.stdout, run.stderr))
    if len(set(results)) != 1:
        raise AssertionError(f"Offline Baku checks disagree: {results!r}")
    return run


@unittest.skipUnless(CHECKERS, "needs macOS or Node to validate scenes offline")
class OfflineBaku(unittest.TestCase):
    def preflight(self, batch, error=None):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "shots.json"
            path.write_text(json.dumps(batch))
            run = offline_check(path)
        self.assertEqual(run.stdout, "")
        if error:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(error, run.stderr)
            self.assertEqual(len(run.stderr.splitlines()), 1)
        else:
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(run.stderr, "")
        return run.stderr

    def test_all_examples_preflight_offline(self):
        shots = [{"id": p.stem, "scene": json.loads(p.read_text()), "frames": 72}
                 for p in (ROOT / "examples/direction/baku").glob("*.json")]
        self.assertGreaterEqual(len(shots), 3)
        self.preflight(shots)
        shots.append({"id": "bad-shot", "scene": {"version": 1, "objects": [BOX],
                      "camera": {**CAMERA, "keys": [{"t": 0.5, "wrong": 12}]}}})
        self.assertIn("bad-shot", self.preflight(shots, "camera.keys[0].wrong"))

    def test_preflight_validates_context_without_reading_assets(self):
        scene = {"version": 1, "camera": CAMERA, "objects": [
            {"id": "a", "type": "screen"}, {"id": "b", "type": "letters"}]}
        item = {"id": "coverage", "scene": scene, "frames": 8, "headline": "Waves", "image_path": True}
        self.preflight([item])
        self.preflight([{**item, "image_path": "/never/open-this.png"}])
        self.preflight([{**item, "image_path": ""}], "picture")
        self.preflight([{**item, "headline": ""}], "headline")
        self.preflight([{**item, "clip": True}], "opening")
        self.preflight([{**item, "frames": 0}], "frames")
        self.preflight([{**item, "scene": {**scene, "__proto__": {"code": "no"}}}], "__proto__")
        self.preflight([{**item, "scene": {**scene, "objects": [{"id": "a", "type": "liquid", "drops": 20}]},
                         "frames": 6000}], "budget")

    def test_map_ids_are_data_and_only_available_channels_are_accepted(self):
        def shot(texture, **ctx):
            material = {"id": "finish", "texture": texture}
            return [{"id": "view", "scene": {"version": 1, "camera": CAMERA, "materials": [material],
                     "objects": [{**BOX, "material": "finish"}]}, **ctx}]

        self.preflight(shot({"source": "dark_rock", "scale": 2, "stretch": [1, 1, 1.5], "height": -0.02}))
        self.preflight(shot({"source": "artwork"}), "artwork on this shot")
        self.preflight(shot({"source": "artwork", "relief": 1}, image_path=True), "normal map")
        self.preflight(shot({"source": "artwork"}, image_path=True))
        self.preflight(shot({"source": "slip"}), "imported surface")
        self.preflight(shot({"source": "slip", "height": 0.01}, surfaces={"slip": {"color": True}}), "height map")
        self.preflight(shot({"source": "slip", "displace": 0.02}, surfaces={"slip": {"color": True}}), "height map")
        self.preflight(shot({"source": "slip", "displace": 0.02}, surfaces={"slip": {"height": True}}))
        self.preflight(shot({"source": "dark_rock", "displace": 2}), "displace")
        data = shot({"source": "dark_rock", "displace": 0.04})
        data[0]["scene"]["materials"][0]["layers"] = [{"type": "facing", "displace": 0.03}]
        self.preflight(data, "displace")
        data[0]["scene"]["materials"][0]["layers"] = [{"type": "noise", "displace": -0.03}]
        data[0]["scene"]["objects"][0].update(subdivide=8)
        self.preflight(data)
        data[0]["scene"]["objects"] += [{"id": "more", "type": "instance", "source": "body",
                                       "repeat": {"count": 6, "offset": [1, 1, 0]}}]
        self.preflight(data, "geometry or motion budget")
        self.preflight(shot({"source": "slip", "amount": 0.3}, surfaces={"slip": {"color": True}}))
        for url in ["../private", "/tmp/image", "file:a", "https://example.com/map.png", "__proto__"]:
            self.preflight(shot({"source": url}), "surface ID")
        self.preflight(shot({"source": "constructor"}), "imported surface")
        self.preflight(shot({"source": "dark_rock", "path": "a.jpg"}), "unsupported")
        stones = [{"id": f"stone{i}", "type": "stone", "size": [1, 1, 1], "form": "boulder"} for i in range(32)]
        # Count the geometry once, and the evaluated triangle budget per copy.
        scene = {"version": 1, "camera": CAMERA, "objects": stones[:6]}
        self.preflight([{"id": "wide", "scene": scene}])
        self.preflight([{"id": "wide", "scene": {**scene, "objects": stones}}], "budget")

    def test_masked_channels_require_meaningful_inputs(self):
        def setup(**material):
            return [{"id": "wear", "scene": {"version": 1, "camera": CAMERA,
                     "materials": [{"id": "shell", **material}], "objects": [{**BOX, "material": "shell"}]}}]
        self.preflight(setup(keys=[{"t": 0.3, "roughness": 0.6}, {"t": 1, "coat": 1}],
                             layers=[{"type": "random", "color": "#401008", "blend": "multiply"},
                                     {"type": "cavity", "local": True, "distance": 0.2, "metallic": 0}]))
        self.preflight(setup(type="unlit", keys=[{"t": 1, "coat": 0.5}]), "coat")
        self.preflight(setup(type="unlit", layers=[{"type": "wave", "coat": 1}]), "coat")
        self.preflight(setup(layers=[{"type": "noise", "blend": "add", "metallic": 1}]), "colour")
        self.preflight(setup(layers=[{"type": "cavity", "displace": 0.04}]), "displace")
        self.preflight(setup(layers=[{"type": "cavity", "distance": -1, "roughness": 0}]), "distance")
        self.preflight(setup(layers=[{"type": "random", "color": "#aabbcc", "blend": "unsupported"}]), "blend")
        self.preflight(setup(keys=[{"t": 0.5, "transmission": 2}]), "transmission")

    def test_sparse_tracks_and_invalid_input(self):
        shot = {"id": "look", "scene": {"version": 1, "objects": [BOX], "camera": {**CAMERA,
                "keys": [{"t": 1, "position": CAMERA["target"]}]}}}
        self.preflight([shot], "camera meets its target")
        shot["scene"]["camera"]["keys"].insert(0, {"t": 0.25, "target": [0, 1, 1]})
        self.preflight([shot])
        shot["scene"]["finish"] = {"meter": {"at": 0.25, "range": [0.1, 0.23], "limit": 0.75}}
        self.preflight([shot])
        shot["scene"]["finish"]["meter"]["limit"] = 3
        self.preflight([shot], "limit")
        shot["scene"]["finish"]["meter"] = {"range": [0.7, 0.5]}
        self.preflight([shot], "range")
        self.preflight(shot, "list")
        self.preflight([{}], "ID")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.json"
            path.write_text('[{"id": "a"')
            run = offline_check(path)
            self.assertNotEqual(run.returncode, 0)
            self.assertEqual(run.stderr, "Baku expected valid JSON.\n")

    def test_strip_lights_only_apply_to_area_emitters(self):
        source = {"id": "rim", "type": "area", "position": [1,2,3], "power": 90,
                  "size": .15, "height": 2, "round": True, "spread": 60}
        def check(error=None, **changes):
            self.preflight([{"id": "profile", "scene": {"version": 1, "camera": CAMERA,
                "objects": [BOX], "lights": [{**source, **changes}]}}], error)
        check()
        check("height", type="spot")
        check("height", height=-1)
        check("round", round="true")
        check("spread", spread=181)

    def test_fluted_surfaces_validate_weights_rim_and_expansion_before_build(self):
        rings = [[.9, 0], [1, 2], [.93, 2], [.84, .1]]
        def check(flutes, *, profile=rings, error=None, **extra):
            shape = {"id": "shell", "type": "lathe", "profile": profile, "flutes": flutes, **extra}
            self.preflight([{"id": "glass", "scene": {"version": 1, "camera": CAMERA, "objects": [shape]}}], error)
        spec = {"count": 24, "depth": .09, "twist": 48}
        check({**spec, "weights": [0, 1, 1, 0], "crest": 2, "phase": -14})
        check({"count": 24}, error="depth")
        check({**spec, "count": 2.5}, error="count")
        check({**spec, "depth": 0}, error="depth")
        check({**spec, "twist": 361}, error="twist")
        check({**spec, "weights": [1]}, error="weights")
        check({**spec, "weights": [1, 0, 1, 1]}, error="rim")
        check({**spec, "weights": [0, 0, 0, 0]}, error="weights")
        check(spec, profile=[[1, 0], [2, 0]], error="height")
        check({**spec, "twist": 360, "count": 72}, repeat={"count": 96, "offset": [4,0,0]}, subdivide=3, error="budget")

    def test_only_open_strokes_have_a_draw_channel(self):
        curve = {"id": "line", "type": "curve", "radius": .03, "points": [[0,0,0],[1,0,0],[2,0,1]],
                 "draw": 0, "keys": [{"t": 1, "draw": 1}]}
        def check(part, error=None):
            self.preflight([{"id": "ink", "scene": {"version": 1, "camera": CAMERA, "objects": [part]}}], error)
        check(curve)
        check({**curve, "draw": 1.2}, "draw")
        check({**curve, "keys": [{"t": .5, "draw": -.2}]}, "draw")
        check({**curve, "closed": True}, "open curve")
        check({**BOX, "keys": curve["keys"]}, "draw")

    def test_uv_projection_requires_a_usable_layout_for_every_surface(self):
        texture = {"projection": "uv", "source": "dark_rock"}
        mesh = {"id": "tile", "type": "mesh", "material": "finish", "vertices": [[0, 0, 0], [1, 0, 0], [1, 0, 1]],
                "faces": [[0, 1, 2]], "uv": [[-1, 0], [1, 0], [1, 2]]}

        def check(error=None, maps=texture, parts=None, **fields):
            plan = {"version": 1, "camera": CAMERA, "objects": parts if parts is not None else [mesh],
                    "materials": [{"id": "finish", "texture": maps}], **fields}
            self.preflight([{"id": "close", "scene": plan}], error)

        check()
        check(maps={**texture, "stretch": [1, 2], "offset": [0, 0, 0]})
        check(maps={**texture, "stretch": [1, 2, 1], "offset": [0.5, -.25]})
        check("projection", maps={**texture, "projection": "planar"})
        check("stretch", maps={**texture, "stretch": [1, 2, 3]})
        check("offset", maps={**texture, "offset": [0, 0, .2]})
        check("offset", maps={**texture, "projection": "triplanar", "offset": [1, 2]})
        missing = {k: v for k, v in mesh.items() if k != "uv"}
        check("mesh.uv", parts=[missing])
        check("mesh.uv", parts=[mesh, {**BOX, "material": "finish"}])
        check("UV projection", environment={"sea": {"material": "finish"}})
        check("UV projection", environment={"land": {"kind": "dunes", "material": "finish"}})
        check("unsupported", parts=[{**BOX, "uv": mesh["uv"]}])
        check(parts=[missing], maps={**texture, "projection": "triplanar"})
        check(parts=[mesh, {"id": "copy", "type": "instance", "source": "tile"}])
        check("zero UV area", parts=[{**mesh, "uv": [[0, 1], [0, 0], [0, .6]]}])
        check("zero UV area", parts=[{**mesh, "uv": [[9900, 0], [9900.000001, 0], [9900, 1]]}])
        for bad in ([], [[0, 0], [1, 0]], mesh["uv"] + [[0, 1]], [[0, 0, 0]] * 3, [[0, "a"]] * 3,
                    [[10001, 0]] * 3, [[1, 0]] * 4097):
            check(".uv", parts=[{**mesh, "uv": bad}])


@unittest.skipUnless(os.access(BA, os.X_OK), "needs the local Baku renderer")
class DirectedBaku(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = "crimson-scene-" + uuid.uuid4().hex[:12]
        folder = tempfile.TemporaryDirectory(prefix="crimson-scene-")
        cls.addClassCleanup(folder.cleanup)
        cls.dir = Path(folder.name).resolve()
        cls.addClassCleanup(cls.ba, "session.shutdown")
        shutil.copyfile(BRIDGE / "stage.js", cls.dir / "stage.js")
        shutil.copyfile(BRIDGE / "scene_spec.js", cls.dir / "scene_spec.js")
        shutil.copyfile(BRIDGE / "surfaces.js", cls.dir / "surfaces.js")
        shutil.copyfile(BRIDGE / "finish.js", cls.dir / "finish.js")

    @classmethod
    def ba(cls, *args, error=False):
        run = subprocess.run([BA, "--session", cls.session, *args], text=True, capture_output=True, timeout=180)
        if (run.returncode != 0) != error:
            raise AssertionError(run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(run.stderr if error else run.stdout)

    def build(self, scene, error=False, **options):
        self.ba("session.reset", "--width", "256", "--height", "144", "--fps", "24", "--samples", "3")
        params = {"width": 256, "height": 144, "fps": 24, "frames": 9, "samples": 3, "card": False,
                  "quality": "draft", "draft": True, "review": 2, "kit": str(BRIDGE), "scene": scene, **options}
        script = self.dir / "directed.js"
        source = (BRIDGE / "directed.js").read_text()
        script.write_text("const PARAMS = JSON.parse(" + json.dumps(json.dumps(params)) + "); " + source)
        result = self.ba("script.run", "--path", str(script), error=error)
        if error:
            self.assertEqual(result["error"]["code"], "SCRIPT_ERROR")
            self.assertIn("Baku scene", result["error"]["message"])
            return result["error"]["message"]
        return result["result"]

    def probe(self, source):
        return self.ba("script.run", "--code", 'import bpy from "bpy"; const s=bpy.context.scene; ' + source)["result"]

    def test_product_lights_survive_reopening_the_scene(self):
        lamps = [{"id": name, "type": "area", "position": [2, -1, 2], "size": .25, "power": 150,
                  "target": [0,0,1], "keys": [{"t":1,"position":[0,-2,1]}], **shape}
                 for name, shape in [("Softbox", {}), ("Aperture", {"round": True}),
                                     ("Rim", {"height": 2.4, "spread": 60}),
                                     ("Snoot", {"height": .86, "round": True})]]
        self.build({"version": 1, "camera": CAMERA, "objects": [BOX], "lights": lamps})
        saved = str(self.dir / "strip.blend")
        self.ba("session.save", "--path", saved)
        self.ba("session.open", "--path", saved)
        values = self.probe("""
            s.frame_set(9);
            const main = s.objects.get("Rim"), rim = main.data;
            return {types: ["Softbox", "Aperture", "Rim", "Snoot"].map(k => s.objects.get(k).data.shape),
                width: rim.size, height: rim.size_y, spread: rim.spread*180/Math.PI,
                up: main.constraints[0].up_axis, position: main.location[1]};
        """)
        self.assertEqual(values["types"], ["SQUARE", "DISK", "RECTANGLE", "ELLIPSE"])
        self.assertAlmostEqual(values["width"], .25)
        self.assertAlmostEqual(values["height"], 2.4, places=5)
        self.assertAlmostEqual(values["spread"], 60, places=4)
        self.assertEqual(values["up"], "UP_Y")
        self.assertAlmostEqual(values["position"], -2)

    def test_fluted_helix_has_real_relief_a_taper_and_a_closed_profile(self):
        # Cross-section from the base axis, around the outside of an
        # open vessel and back to the axis on the other side of the foot.
        vase = {"id": "Vase", "type": "lathe", "profile": [[0,0],[1,0],[1,2],[.85,2],[.85,.2],[0,.2]],
                "flutes": {"count": 20, "depth": .08, "weights": [0,0,1,1,0,0], "twist": 90}}
        for quality in ("draft", "final"):
            self.build({"version": 1, "camera": CAMERA, "objects": [vase]}, quality=quality, draft=quality=="draft")
            shape = self.probe("""
                const mesh = s.objects.get('Vase').data;
                let peak = 0, floor = 0, middle = 0, top = 0, first = null;
                for(const v of mesh.vertices) {
                    const [x,y,z] = v.co, r = Math.hypot(x,y);
                    if (z < 1e-6) floor = Math.max(floor, r);
                    if (z > 0 && z < 2 && r > 1) middle++;
                    if (z === 2 && r > 0.99) {
                        top++;
                        if (!first) first = [x,y];
                        if (r > 1.0799) peak++;
                    }
                }
                return {peak, floor, middle, top, first};
            """)
            self.assertEqual(shape["peak"], 20)
            self.assertGreaterEqual(shape["top"], 20 * (8 if quality == "draft" else 12))
            self.assertAlmostEqual(shape["floor"], 1.0, places=5)
            self.assertGreater(shape["middle"], 200)
            self.assertAlmostEqual(shape["first"][0], 0, places=5)
            self.assertAlmostEqual(shape["first"][1], 1.08, places=5)

    def test_every_example_builds(self):
        samples = sorted((ROOT / "examples/direction/baku").glob("*.json"))
        self.assertTrue(samples)
        for path in samples:
            with self.subTest(path.stem):
                result = self.build(json.loads(path.read_text()))
                self.assertEqual(result["camera"], "Camera")
                self.assertGreater(result["objects"], 3)
                self.assertNotIn("no geometry", result["review"])
                if path.stem == "ink":
                    self.assertTrue(self.probe("""
                        const drift=s.objects.get("Drift");
                        return Array.from(drift.modifiers[0].node_group.nodes).some(n=>n.type==="INSTANCE_ON_POINTS");
                    """))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for movie checks")
    def test_pen_advances_by_distance_over_unequal_curve_segments(self):
        curve = {"id": "stroke", "type": "curve", "radius": .052, "material": "ink",
                 "points": [[-1.5,0,1],[-1.25,0,1],[1.5,0,1]], "draw": 0, "ease": "linear",
                 "keys": [{"t": 1, "draw": 1}]}
        scene = {"version": 1, "camera": {**CAMERA, "ortho": 4}, "objects": [curve],
                 "materials": [{"id": "ink", "type": "unlit", "color": "#ffffff"}],
                 "environment": {"color": "#000000"}, "finish": {"view": "Standard", "shutter": 0}}
        self.build(scene, review=0, samples=4)
        saved = str(self.dir / "draw.blend")
        self.ba("session.save", "--path", saved)
        self.ba("session.open", "--path", saved)
        for frame, count in [(1, 0), (3, 48), (5, 96), (9, 192)]:
            file = self.dir / ("stroke-%d.png" % frame)
            self.ba("render.frame", "--frame", str(frame), "--path", str(file), "--attach", "none", "--device", "CPU")
            rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-i", file, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
            stroke = [x for x in range(256) if rgb[(72*256+x)*3] > 128]
            self.assertAlmostEqual(len(stroke), count, delta=3, msg=(frame,stroke[:1],stroke[-1:]))
            if count:
                self.assertAlmostEqual(stroke[0], 32, delta=2)

    def test_shot_inputs_and_keyed_geometry_survive_a_save(self):
        plan = {
            "version": 1, "intent": "Keep the first mark still.",
            "materials": [{"id": "paper", "type": "unlit", "color": "#d94f30", "strength": 0.7,
                           "ease": "linear", "keys": [{"t": 1, "strength": 1.3, "color": "#115599"}],
                           "layers": [{"type": "wave", "axis": "Z", "color": "#320d1a", "bands": 3}]}],
            "objects": [
                {"id": "rig", "type": "group", "position": [-1, 0, 1]},
                {"id": "arm", "parent": "rig", "type": "cylinder", "size": [0.5, 0.5, 1.3],
                 "bend": 0, "keys": [{"t": 0.4, "position": [0.4, 0, 0]}, {"t": 1, "bend": 60}],
                 "material": "paper"},
                {"id": "other", "type": "instance", "source": "rig", "position": [1, 0, 1]},
            ],
            "camera": {**CAMERA, "aperture": 2, "focus": 6, "lens": 36,
                       "keys": [{"t": 1, "lens": 42, "focus": 5, "aperture": 4}]},
            "lights": [{"id": "key", "type": "area", "position": [0, -2, 2], "power": 50,
                        "keys": [{"t": 1, "power": 100, "color": "#44aabb"}]}],
        }
        result = self.build(plan)
        self.assertGreaterEqual(result["objects"], 7)
        path = str(self.dir / "take.blend")
        self.assertGreater(self.ba("session.save", "--path", path)["bytes"], 0)
        self.ba("session.open", "--path", path)
        values = self.probe("""
            s.frame_set(9);
            const a=s.objects.get('arm'), b=s.objects.get('other').children[0];
            return [a.data === b.data, a.location.x, a.modifiers.get('Bend').angle,
                    s.camera.data.lens, s.camera.data.dof.aperture_fstop, s.camera.data.dof.focus_distance,
                    s.objects.get('key').data.energy, b.modifiers.get('Bend').angle];
        """)
        self.assertEqual(values[0], True)
        for measured, expected in zip(values[1:], [0.4, 1.0472, 42, 4, 5, 100, 1.0472]):
            self.assertAlmostEqual(measured, expected, places=4)
        for n in (1, 9):
            result = self.ba("render.frame", "--frame", str(n), "--device", "CPU", "--attach", "none",
                             "--path", str(self.dir / f"{n}.png"))
            self.assertFalse(result["stats"]["is_blank"])
            self.assertEqual((result["width"], result["height"]), (256, 144))
        self.assertNotEqual((self.dir / "1.png").read_bytes(), (self.dir / "9.png").read_bytes())

    def test_opt_in_composition_check(self):
        camera = {**CAMERA, "lens": 36, "subject": "body"}
        plan = {"version": 1, "objects": [{**BOX, "position": [2.5, 0, 1]}], "camera": camera}
        self.assertIn("cropped", self.build(plan)["review"])
        self.assertEqual(self.probe("return s.camera.data.sensor_width;"), 36)
        camera["protect"] = True
        self.assertNotIn("Widened", self.build(plan, review=1)["review"])
        self.assertEqual(self.probe("return s.camera.data.sensor_width;"), 36)
        review = self.build(plan)["review"]
        self.assertIn("Widened", review)
        self.assertIn("in frame", review)
        self.assertGreater(self.probe("return s.camera.data.sensor_width;"), 36)
        self.assertNotIn("Widened", self.build(plan, review=0)["review"])
        self.assertEqual(self.probe("return s.camera.data.sensor_width;"), 36)

    def test_terrain_placement_and_alternative_shaders(self):
        plan = {
            "version": 1, "camera": {**CAMERA, "above": True},
            "environment": {"land": {"kind": "dunes", "material": "cut"},
                            "sea": {"material": "gloss"}},
            "materials": [
                {"id": "cut", "type": "unlit", "color": "#293155", "layers": [
                    {"type": "light", "direction": [0, 1, 1], "color": "#eeb444", "bands": 4}]},
                {"id": "gloss", "transmission": 0.7, "coat": 0.15, "roughness": 0.05},
                {"id": "haze", "type": "volume", "density": 0.005, "anisotropy": 0.2},
            ],
            "objects": [
                {"id": "stalk", "type": "group", "ground": True},
                {"id": "crown", "type": "sphere", "size": [1, 1, 1], "parent": "stalk"},
                {"id": "field", "type": "instance", "source": "stalk", "ground": True,
                 "position": [4, 0, 0], "repeat": {"count": 4, "offset": [6, 1, 0], "variation": 0.5}},
                {"id": "mist", "type": "box", "size": [2, 2, 2], "material": "haze"}
            ],
        }
        self.build(plan, quality="preview", draft=True)
        values = self.probe("""
            const field=s.objects.filter(o=>o.name.startsWith("field"));
            return [s.objects.get("Land").active_material.name, s.objects.get("Sea").active_material.name,
                s.cycles.volume_bounces, s.cycles.transmission_bounces,
                field.map(o=>[o.location.z, o.scale.x, o.children[0].data.name])];
        """)
        self.assertEqual(values[:4], ["cut", "gloss", 2, 10])
        plants = values[4]
        self.assertEqual(len(plants), 4)
        self.assertEqual(len(set(p[0] for p in plants)), 4)
        self.assertEqual(len(set(p[1] for p in plants)), 4)
        self.assertEqual({p[2] for p in plants}, {"crown"})

    def test_stone_relief_stays_on_its_mesh_and_preserves_authored_materials(self):
        stone = {"type": "stone", "size": [1.5, 1, 1], "step": 0.08, "material": "slate", "seed": 17}
        self.build({
            "version": 1, "camera": CAMERA, "materials": [
                {"id": "slate", "roughness": 0.44, "coat": 0.12, "layers": [{"type": "noise", "bump": 0.003}]},
                {"id": "ink", "type": "unlit", "color": "#134678"},
            ], "objects": [
                {**stone, "id": "face", "relief": 0.55},
                {"id": "repeat", "type": "instance", "source": "face", "position": [2, 0, 0]},
                {**stone, "id": "prior"}, {**stone, "id": "off", "relief": 0},
                {**stone, "id": "flat", "material": "ink", "relief": 0.55},
                {**BOX, "material": "slate"},
            ],
        }, review=0)
        values = self.probe("""
            const graph=bpy.context.evaluated_depsgraph_get();
            const parts=["face","repeat","prior","off","flat","body"].map(id=>{
                const mesh=s.objects.get(id).evaluated_get(graph).data;
                const a=mesh.attributes.get('Stone relief'), b=mesh.attributes.get('Stone strata');
                return a && b ? [a.data[0].vector[0], b.data[0].vector.toArray()] : null;
            });
            const nodes=Array.from(bpy.data.materials.get('slate').node_tree.nodes);
            const surface=nodes.find(n=>n.type==='BSDF_PRINCIPLED'&&n.outputs[0].is_linked);
            return [parts, surface.inputs.get('Roughness').default_value,
                surface.inputs.get('Coat Weight').default_value,
                nodes.filter(n=>n.type==='BUMP'&&n.outputs[0].is_linked).length,
                Array.from(bpy.data.materials.get('ink').node_tree.nodes).some(n=>n.type==='BUMP')];
        """)
        parts, roughness, coat, bumps, unlit_bump = values
        self.assertAlmostEqual(parts[0][0], 0.55, places=5)
        self.assertEqual(parts[1], parts[0])
        self.assertEqual(parts[2:], [None] * 4)
        self.assertAlmostEqual(roughness, 0.44, places=5)
        self.assertAlmostEqual(coat, 0.12, places=5)
        self.assertEqual(bumps, 2)
        self.assertFalse(unlit_bump)

    def test_eroded_rock_uses_one_packed_scan_without_overwriting_other_surfaces(self):
        stone = {"type": "stone", "size": [2, 2, 1], "wear": 1, "relief": 0.4, "material": "slate"}
        self.build({
            "version": 1, "camera": CAMERA, "materials": [
                {"id": "slate", "coat": 0.25, "layers": [{"type": "noise", "bump": 0.002}]},
                {"id": "chalk", "type": "unlit", "color": "#f7f7f1"},
            ], "objects": [
                {**stone, "id": "outcrop", "seed": 21}, {**stone, "id": "lip", "seed": 35},
                {**stone, "id": "reef"}, {**stone, "id": "spit"},
                {"id": "copy", "type": "instance", "source": "lip", "position": [-2, 0, 0]},
                {**stone, "id": "wall", "form": "block"},
                {**stone, "id": "flat", "material": "chalk"},
                {**stone, "id": "silhouette", "material": "chalk", "form": "boulder"},
                {**BOX, "material": "slate"},
            ],
        }, review=0)
        result = self.probe("""
            const a = s.objects.get('outcrop'), b = s.objects.get('lip');
            const m = a.material_slots[0].material;
            const nodes = m.node_tree.nodes;
            const p = nodes.find(n=>n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked);
            return [a.data.polygons.length, a.data.uv_layers.length, a.data.users,
              s.objects.get('reef').delta_rotation_euler.z !== s.objects.get('spit').delta_rotation_euler.z,
              a.delta_rotation_euler.z !== b.delta_rotation_euler.z, b.delta_rotation_euler.z === s.objects.get('copy').delta_rotation_euler.z,
              ['wall','flat'].every(id=>s.objects.get(id).data.name!==a.data.name),
              s.objects.get('silhouette').material_slots[0].material.name, s.objects.get('body').active_material.name,
              p.inputs.get('Normal').is_linked, p.inputs.get('Coat Normal').is_linked,
              nodes.filter(n=>['BUMP','NORMAL_MAP'].includes(n.type) && n.outputs[0].is_linked).length,
              bpy.data.images.filter(i=>i.name.startsWith('boulder_01')).map(i=>[!!i.packed_file,i.colorspace_settings.name])];
        """)
        self.assertEqual(result[:-1], [66122, 1, 6, True, True, True, True, "chalk", "slate", True, True, 2])
        self.assertCountEqual(result[-1], [[True, "sRGB"], [True, "Non-Color"], [True, "Non-Color"]])

    @unittest.skipUnless(BIN.is_file() and shutil.which("ffmpeg") and NODE, "needs a local build, Node and ffmpeg")
    def test_meter_measures_actual_pixels_and_saves_one_choice_for_the_whole_take(self):
        root = self.dir / "meter"
        root.mkdir()
        scene = root / "spec.json"
        scene.write_text(json.dumps({
            "version": 1, "camera": CAMERA,
            "materials": [{"id": "matte", "type": "unlit", "color": "#e4dfd4"}],
            "objects": [{**BOX, "material": "matte", "size": [3.2, 0.3, 2]}],
            "finish": {"exposure": -3, "view": "Standard", "meter": {"range": [0.49, 0.7], "limit": 1}},
        }))
        env = dict(os.environ, CRIMSON_ROOT=str(ROOT), CRIMSON_HOME=str(root), CRIMSON_NO_UPDATE_CHECK="1")

        def cli(*args):
            result = subprocess.run([BIN, *args], cwd=root, env=env, capture_output=True, text=True, timeout=240)
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout

        cli("init", "Meter", "--id", "take", "--empty", "--size", "320x180", "--fps", "24")
        cli("direction", "take", "--local", "--quality", "draft", "--review", "2")
        cli("shot", "add", "take", "--name", "Light", "--kind", "baku_3d", "--duration-ms", "500", "--scene", scene)
        cli("render", "take", "--shot", "shot-01", "--budget", "0")
        shot = json.loads((root / "projects/take/project.json").read_text())["shots"][0]
        self.assertIn("Trial", shot["render_notes"])
        self.assertIn("Kept the closer exposure", shot["render_notes"])
        self.assertEqual(shot["scene"]["finish"]["exposure"], -3)
        self.assertTrue(Path(shot["video_path"]).is_file())
        self.ba("session.open", "--path", shot["blend_path"])
        self.assertEqual(self.probe("return [s.view_settings.exposure,s.frame_end];"), [-2, 4])

        # A known finish can be restored after a draft. Decode the entire
        # cached movie, including timing, before trusting its key.
        def render(mode):
            cli("direction", "take", "--quality", mode, *(["--samples", "2", "--fps", "8"] if mode == "custom" else []))
            report = cli("render", "take", "--shot", "shot-01", "--budget", "0")
            return report, json.loads((root / "projects/take/project.json").read_text())["shots"][0]

        _, final = render("custom")
        _, rough = render("draft")
        self.assertNotEqual(rough["video_path"], final["video_path"])
        report, again = render("custom")
        self.assertIn("Reusing a verified local take", report)
        self.assertEqual(again["video_path"], final["video_path"])
        self.assertEqual(again["blend_path"], final["blend_path"])
        self.assertEqual(len(again["takes"]), 1)
        render("draft")
        Path(final["video_path"]).write_bytes(b"truncated")
        report, replaced = render("custom")
        self.assertNotIn("Reusing a verified local take", report)
        self.assertNotEqual(replaced["video_path"], final["video_path"])

        # The first committed frame arrives before the remaining batches.
        if __package__:
            from .render_monitor import check_monitor
        else:
            from render_monitor import check_monitor
        cli("direction", "take", "--quality", "final")
        check_monitor(BIN, env, root / "projects/take/project.json", 12)

    def test_displacement_uses_real_surface_detail_and_respects_the_quality_budget(self):
        scene = {
            "version": 1, "camera": CAMERA, "materials": [
                {"id": "slab", "texture": {"source": "dark_rock", "displace": 0.125},
                 "layers": [{"type": "noise", "scale": 3, "displace": 0.01, "bump": 0.005}]},
            ], "objects": [
                {**BOX, "material": "slab", "subdivide": 5},
                {"type": "instance", "id": "copy", "source": "body", "position": [2, 0, 0]},
            ],
        }
        for mode, levels in [("draft", 3), ("preview", 4), ("final", 5)]:
            self.build(scene, quality=mode)
            data = self.probe("""
                const mat = bpy.data.materials.get('slab');
                const tree = mat.node_tree, link = tree.nodes.get('Material Output').inputs.get('Displacement').links[0];
                const mods = ['copy','body'].map(id => s.objects.get(id).modifiers.get('Surface detail'));
                return [mat.displacement_method,link.from_node.space,link.from_node.inputs.get('Height').is_linked,
                    mods.map(m => [m.subdivision_type, m.render_levels])];
            """)
            self.assertEqual(data, ["BOTH", "WORLD", True, [["SIMPLE", levels]] * 2])
        image = str(self.dir / "relief.png")
        frame = self.ba("render.frame", "--frame", "4", "--path", image, "--attach", "none", "--device", "CPU")
        self.assertFalse(frame["stats"]["is_blank"])

    def test_project_map_sharing_projection_and_artwork(self):
        color = str(BRIDGE / "surfaces" / "dark_rock_diff_2k.jpg")
        maps = {"color": color, "normal": str(BRIDGE / "surfaces" / "dark_rock_nor_gl_2k.jpg"),
                "metallic": color, "roughness": color, "height": color, "ao": color}
        self.build({
            "version": 1, "camera": CAMERA, "materials": [
                {"id": "paste", "texture": {"source": "studio", "height": -0.003, "amount": 0.6}},
                {"id": "flat", "type": "unlit", "texture": {"source": "artwork"}},
                {"id": "bed", "texture": {"source": "dark_rock"}},
            ], "objects": [{**BOX, "id": f"p{i}", "material": m} for i, m in enumerate(["paste", "flat", "bed"])],
        }, review=0, surfaces={"studio": maps}, image_path=color)
        result = self.probe("""
            const nodes = id=>Array.from(bpy.data.materials.get(id).node_tree.nodes);
            const p = nodes('paste').find(n=>n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked);
            return [bpy.data.images.filter(i=>i.name.startsWith('dark_rock')).map(i=>[!!i.packed_file,i.colorspace_settings.name]),
                ['Base Color','Metallic','Roughness','Normal'].every(k=>p.inputs.get(k).is_linked),
                nodes('flat').some(n=>n.type==='EMISSION' && n.inputs.get('Color').is_linked),
                nodes('bed').some(n=>n.type==='BUMP' && n.inputs.get('Normal').is_linked)];
        """)
        self.assertCountEqual(result[0], [[True, "sRGB"]] + [[True, "Non-Color"]] * 4)
        self.assertEqual(result[1:], [True, True, True])

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg to sample rendered pixels")
    def test_obj_seams_uv_artwork_and_tangent_normals_on_a_linked_copy(self):
        # Two flat faces share an edge in XYZ. The left face samples the
        # right side of the image with U reversed. Generated coordinates
        # would give the wrong colors AND identical normals across the seam.
        source = self.dir / "proof.obj"
        source.write_text("""v -.875 0 .125
v 0 0 .125
v .875 0 .125
v -.875 0 1.875
v 0 0 1.875
v .875 0 1.875
vt 1 0
vt .5 0
vt 1 1
vt .5 1
vt 0 0
vt 0 1
f 1/1 2/2 5/4 4/3
f 2/5 3/2 6/4 5/6
""")
        data = subprocess.check_output([sys.executable, ROOT / "scripts/import_mesh.py", source, "--uv",
                                        "--id", "plate", "--origin", "source", "--up", "Z"], timeout=20)
        plan = json.loads(data)
        plan.update(version=1, camera={**CAMERA, "ortho": 4}, finish={"view": "Standard"})
        plan["objects"][0]["position"] = [-1, 0, 0]
        plan["objects"].append({"id": "right", "type": "instance", "source": "plate", "position": [1, 0, 0],
                                "keys": [{"t": 1, "position": [1, 0, .1875]}]})
        material = plan["materials"][0]
        colors = [(245, 15, 9), (10, 231, 15), (11, 12, 235), (231, 218, 5)]
        art = texture_png(self.dir / "quadrants.png", lambda x, y: colors[2 * (y >= 48) + (x >= 48)])
        material.update(type="unlit", color="#ffffff", texture={"source": "artwork", "projection": "uv"})
        self.build(plan, image_path=art, review=0)
        saved = str(self.dir / "uv.blend")
        self.ba("session.save", "--path", saved)
        Path(art).unlink()
        self.ba("session.open", "--path", saved)
        self.assertEqual(self.probe("""
            const a=s.objects.get('plate').children[0].data, b=s.objects.get('right').children[0].data;
            return [a===b, a.vertices.length, a.uv_layers.active.name, a.uv_layers.active.uv.length,
                Array.from(bpy.data.images).some(i=>i.name.startsWith('quadrants') && !!i.packed_file)];
        """), [True, 8, "UVMap", 12, True])

        def render(name, frame=1):
            path = str(self.dir / name)
            report = self.ba("render.frame", "--frame", str(frame), "--path", path, "--attach", "none", "--device", "CPU")
            self.assertEqual(report["device"], "CPU")
            rgb = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo",
                                           "-pix_fmt", "rgb24", "-"], timeout=20)
            self.assertEqual(len(rgb), 256 * 144 * 3)
            return lambda x, y: rgb[3 * (256 * y + x):3 * (256 * y + x + 1)]

        sample = render("uv-color.png")
        for x in (32, 160):
            for (dx, y), index in zip([(0, 42), (64, 42), (0, 102), (64, 102)], [1, 0, 3, 2]):
                for actual, expected in zip(sample(x + dx, y), colors[index]):
                    self.assertLess(abs(actual - expected), 12)
        # At the cut the right-hand copy has risen by 12 px. Its printed
        # seam should move with it, leaving the source untouched.
        end = render("uv-end.png", 9)
        for x in (32, 160):
            self.assertLess(sample(x, 66)[0], 30)
        self.assertLess(end(32, 66)[0], 30)
        self.assertGreater(end(160, 66)[0], 200)

        def solid(name, color):
            return texture_png(self.dir / (name + ".png"), lambda x, y: color)

        maps = {"color": solid("white", (255, 255, 255)), "metallic": solid("black", (0, 0, 0)),
                "normal": solid("tilt", (216, 128, 218)), "roughness": solid("mid", (128, 128, 128))}
        maps.update(ao=maps["color"], height=maps["roughness"])
        material.update(type="surface", texture={"source": "print", "projection": "uv", "scale": 2,
                                                 "stretch": [.5, 1], "offset": [.15, .25], "height": .001})
        plan["lights"] = [{"id": "side", "type": "sun", "position": [-3, -1, 1], "target": [0, 0, 1], "power": 3}]
        self.build(plan, surfaces={"print": maps}, review=0)
        self.assertEqual(self.probe("""
            const m=s.objects.get("plate").children[0].active_material;
            const nodes=Array.from(m.node_tree.nodes), images=nodes.filter(n=>n.type==="TEX_IMAGE");
            const mapping=nodes.find(n=>n.type==="MAPPING"), normal=nodes.find(n=>n.type==="NORMAL_MAP");
            return [images.length,images.every(n=>n.inputs.get("Vector").links[0].from_node===mapping),
                    mapping.inputs.get("Scale").default_value.toArray(),
                    normal.space,normal.uv_map,normal.outputs[0].is_linked];
        """), [6, True, [1, 2, 1], "TANGENT", "UVMap", True])
        light = render("uv-tangent.png")
        for x in (32, 160):
            self.assertGreater(light(x, 72)[0], light(x + 64, 72)[0] + 80)

    def test_texture_strength_preserves_the_channels_the_map_does_not_replace(self):
        stone = {"type": "stone", "size": [2, 2, 1], "wear": 1, "relief": 0.4}
        normal = str(BRIDGE / "surfaces" / "dark_rock_nor_gl_2k.jpg")
        self.build({
            "version": 1, "camera": CAMERA,
            "materials": [
                {"id": "plain"}, {"id": "off", "texture": {"source": "dark_rock", "amount": 0}},
                {"id": "grit", "texture": {"source": "grain", "amount": 0.5}},
                {"id": "unlit", "type": "unlit", "texture": {"source": "dark_rock", "amount": 0}},
            ],
            "objects": [{**BOX, "id": "box" + m, "material": m} for m in ("plain", "off", "grit", "unlit")] +
                       [{**stone, "id": "rock" + m, "material": m} for m in ("off", "grit")],
        }, review=0, surfaces={"grain": {"normal": normal}})
        actual = self.probe("""
            const nodes = id => s.objects.get(id).material_slots[0].material.node_tree.nodes;
            const color = id => nodes(id).find(n => n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked)
                .inputs.get('Base Color').default_value[0];
            function channels(id, k) {
                const p = nodes(id).find(n => n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked);
                const paths = new Set(), visited = new Set();
                function visit(input) {
                    for (const link of input.links) {
                        const node = link.from_node;
                        if (visited.has(node.name)) continue;
                        visited.add(node.name);
                        if (node.type==='TEX_IMAGE') paths.add(node.image.name.split('_')[0]);
                        for (const source of node.inputs) visit(source);
                    }
                }
                visit(p.inputs.get(k));
                return [...paths].sort();
            }
            return [color('boxplain'), color('boxoff'), color('boxgrit'),
                ['boxoff','boxunlit'].every(id=>!Array.from(nodes(id)).some(n=>n.type==='TEX_IMAGE')),
                channels('rockoff','Normal'), channels('rockgrit','Normal'),
                channels('rockgrit','Base Color'), channels('rockgrit','Roughness')];
        """)
        self.assertAlmostEqual(actual[0], actual[1])
        self.assertAlmostEqual(actual[0], actual[2])
        self.assertEqual(actual[3:], [True, ["boulder"], ["boulder", "dark"], ["boulder"], ["boulder"]])

    def test_coated_materials_link_masks_tracks_and_pbr_maps(self):
        grey = str(BRIDGE / "surfaces" / "dark_rock_disp_2k.jpg")
        self.build({
            "version": 1, "camera": CAMERA,
            "objects": [{**BOX, "material": "fixture"}],
            "materials": [{"id": "fixture", "texture": {"source": "greys"},
                "coat": 0.1, "keys": [{"t": 0, "roughness": 0.81, "metallic": 0, "sheen": 0.8},
                                      {"t": 1, "roughness": 0.23, "metallic": 1, "sheen": 0.2}],
                "layers": [{"type": "noise", "coat": 1, "coatRoughness": 0.05, "metallic": 0,
                            "roughness": 0.45, "color": "#873456", "blend": "screen"},
                           {"type": "cavity", "distance": 0.2, "local": True, "transmission": 0.3},
                           {"type": "random", "opacity": 0.3, "color": "#00ffbb", "blend": "multiply"}]}],
        }, surfaces={"greys": {"roughness": grey, "metallic": grey}}, review=0, draft=False, quality="final")
        result = self.probe("""
            const nodes=Array.from(bpy.data.materials.get('fixture').node_tree.nodes);
            const bsdf=nodes.find(n=>n.type==='BSDF_PRINCIPLED' && n.outputs[0].is_linked);
            const weight=k=>bsdf.inputs.get(k).links[0].from_node;
            const ao=nodes.find(n=>n.type==='AMBIENT_OCCLUSION');
            function value(frame) {
                s.frame_set(frame);
                return weight('Sheen Weight').outputs[0].default_value;
            }
            return [value(1),value(9),s.cycles.transmission_bounces,ao.only_local,ao.samples,
                nodes.some(n=>n.type==='OBJECT_INFO'),nodes.some(n=>n.type==='MIX' && n.blend_type==='SCREEN'),
                ['Metallic','Coat Weight','Coat Roughness','Roughness','Transmission Weight']
                    .map(k=>weight(k).operation),
                nodes.filter(n=>n.type==='TEX_IMAGE').length];
        """)
        self.assertAlmostEqual(result[0], 0.8, places=4)
        self.assertAlmostEqual(result[1], 0.2, places=4)
        self.assertEqual(result[2:7], [10, True, 8, True, True])
        self.assertEqual(result[7], ["MULTIPLY_ADD"] * 5)
        self.assertGreaterEqual(result[8], 2)

    def test_breaker_contact_follows_the_set_clock_and_honors_still_water(self):
        water = {"turn": 35, "foam": 0.4, "foamColor": "#c4b5fa", "swell": 0.23, "along": 8}
        plan = {"version": 1, "camera": CAMERA, "seed": 2, "environment": {"sea": water},
                "objects": [{"id": "edge", "type": "stone", "form": "block", "step": 0.12,
                             "size": [1.6, 1.6, 1.2], "position": [0, 0, 0]}]}

        def edge(frame):
            return self.probe(f"s.frame_set({frame});" + """
              const sea=s.objects.get('Sea').evaluated_get(bpy.context.evaluated_depsgraph_get());
              const data=sea.data, contact=data.attributes.get('Contact');
              if (!contact) return null;
              const rest=data.attributes.get('Surface rest');
              const mask=data.attributes.get('foam'), count=data.vertices.length;
              // Sample contact points, including the displaced height and rest coordinates.
              const out=[];
              for (let i=0; i<count && out.length<100; i++) {
                const weight=contact.data[i].value;
                if (weight>0.15) out.push(weight,rest.data[i].vector.x,data.vertices[i].co.z,mask.data[i].value);
              }
              return out;
            """)

        self.build(plan)
        a, b = edge(1), edge(7)
        self.assertGreater(len(a), 8)
        self.assertNotEqual(a, b)
        self.build(plan, elapsed_ms=250, fps=30)
        c = edge(1)
        self.assertEqual(len(b), len(c))
        for left, right in zip(b, c):
            self.assertAlmostEqual(left, right, places=5)

        water["speed"] = 0
        self.build(plan)
        self.assertEqual(a, edge(9))
        water.update(speed=1, turn=215)
        self.build(plan)
        self.assertNotEqual(a, edge(1))
        water.pop("foamColor")
        water["foam"] = 0
        self.build(plan)
        self.assertIsNone(edge(1))

    def test_set_time_survives_a_cut_and_a_frame_rate_change(self):
        # Compare evaluated geometry and shader values at precisely t=0.25s.
        plan = {
            "version": 1, "camera": CAMERA, "seed": 42,
            "environment": {"sea": {"swell": 0.7, "foam": 0}, "sky": {"drift": 0.25}},
            "materials": [{"id": "ink", "type": "unlit", "layers": [
                {"type": "wave", "color": "#432100", "flow": [0.8, 0, 0]}]}],
            "objects": [{**BOX, "material": "ink"},
                        {"type": "birds", "id": "flock", "count": 1, "cue": [0, 2]},
                        {"type": "liquid", "id": "drops", "drops": 2},
                        {"type": "spark", "id": "glint", "cue": [0, 1],
                         "points": [[0, 1, 1], [5, 1, 1]], "rush": 1}],
        }
        def instant(frame):
            return self.probe(f"s.frame_set({frame});" + """
                const sea=s.objects.get("Sea").evaluated_get(bpy.context.evaluated_depsgraph_get());
                const verts=sea.data.vertices;
                const b=s.objects.get("Bird"), ink=bpy.data.materials.get("ink");
                return [
                    ink.node_tree.nodes.get("Mapping").inputs.get("Location").default_value[0],
                    s.world.node_tree.nodes.get("Value").outputs[0].default_value,
                    b.location.x, b.data.shape_keys.key_blocks.get("Down").value,
                    s.objects.get("drops").data.elements[1].co.z,
                    s.objects.get("Spark").location.x, verts[Math.floor(verts.length/2)].co.z
                ];
            """)
        self.build(plan)
        first, cut = instant(1), instant(7)
        self.assertAlmostEqual(cut[0], 0.2, places=5)
        self.assertAlmostEqual(cut[1], 0.0625, places=5)
        for before, after in zip(first, cut):
            self.assertNotAlmostEqual(before, after, places=6)
        self.build(plan, elapsed_ms=250, fps=30)
        for before, after in zip(cut, instant(1)):
            self.assertAlmostEqual(before, after, places=5)
        plan["environment"]["time"] = 0
        self.build(plan, elapsed_ms=250)
        for before, after in zip(first, instant(1)):
            self.assertAlmostEqual(before, after, places=5)

    def test_opening_reports_the_actual_arrival(self):
        plan = {"version": 1, "objects": [{"id": "gate", "type": "opening", "width": 3, "height": 3,
                                           "position": [0, 0, 1]}],
                "camera": {"position": [0, -8, 1], "target": [0, 3, 1], "lens": 36,
                           "keys": [{"t": 1, "position": [0, -1, 1]}]}}
        self.assertIn(self.build(plan)["arrival"], range(2, 10))
        plan["camera"]["keys"][0]["position"] = [0, -6, 1]
        self.assertEqual(self.build(plan)["arrival"], 0)

    def test_cold_checkpoint_keeps_every_sample_of_a_moving_draft(self):
        # The graphics worker opens the authoring session's saved copy.
        # A changed pose or missing key would be visible in the first draft.
        self.build({"version": 1,
                    "objects": [{**BOX, "keys": [{"t": 0.5, "position": [1, 0, 1]},
                                                  {"t": 1, "position": [-1, 0, 1]}]}],
                    "camera": {**CAMERA, "lens": 36, "keys": [{"t": 1, "lens": 52}]},
                    "lights": [{"id": "lamp", "type": "point", "position": [1, -2, 2],
                                "power": 120, "keys": [{"t": 1, "power": 40}]}]},
                   card=True, review=0)
        sample = """
            const rows = [];
            for (let i = 1; i <= s.frame_end; i++) {
                s.frame_set(i);
                rows.push([s.objects.get('body').location.x, s.camera.data.lens,
                           s.objects.get('lamp').data.energy]);
            }
            s.frame_set(1);
            return rows;
        """
        live = self.probe(sample)
        self.assertEqual(len(live), 9)
        self.assertEqual([live[0][0], live[4][0], live[-1][0]], [0, 1, -1])
        self.assertEqual(live[-1][1:], [52, 40])
        path = str(self.dir / "moving-draft.blend")
        saved = self.ba("session.save", "--path", path)
        self.assertEqual(saved["path"], path)
        self.assertGreater(saved["bytes"], 0)
        self.assertFalse(saved.get("problems"))
        self.ba("session.open", "--path", path)
        self.assertEqual(self.probe(sample), live)

    def test_shared_palette_survives_a_worker_reload(self):
        plan = {"version": 1, "camera": CAMERA, "objects": [BOX],
                "materials": [{"id": "later", "type": "unlit", "color": "#741643"}]}
        self.build(plan)
        before = self.ba("session.info", "--digest")["digest"]
        path = str(self.dir / "palette.blend")
        self.ba("session.save", "--path", path)
        self.ba("session.open", "--path", path)
        self.assertEqual(self.ba("session.info", "--digest")["digest"], before)
        self.assertTrue(self.probe("return bpy.data.materials.get('later').use_fake_user;"))

    def test_only_shot_inputs_can_supply_words_and_artwork(self):
        # Render a tiny local fixture through the same bridge.
        self.build({"version": 1, "camera": CAMERA, "objects": [BOX],
                    "environment": {"color": "#eebe53"}})
        image = str(self.dir / "art.png")
        self.ba("render.frame", "--frame", "1", "--path", image, "--attach", "none", "--device", "CPU")
        scene = {"version": 1, "camera": CAMERA, "objects": [
            {"id": "title", "type": "letters", "height": 0.5, "depth": 0.1},
            {"id": "print", "type": "screen", "width": 4, "position": [0, 1, 1]}]}
        self.assertIn("picture", self.build(scene, error=True, headline="Dawn"))
        self.build(scene, headline="Dawn", image_path=image)
        self.assertEqual(self.probe("return s.objects.get('title').data.body;"), "Dawn")
        self.assertTrue(self.probe("return bpy.data.images.get('art.png') !== null;"))

    def test_rejects_unsupported_or_excessive_requests_before_building(self):
        cases = [
            ({"version": 2}, "version"),
            ({"objects": [BOX, BOX]}, "duplicate"),
            ({"objects": [{**BOX, "size": [1, 0, 4]}]}, "size"),
            ({"objects": [{**BOX, "parent": "body"}]}, "cycle"),
            ({"objects": [{**BOX, "ground": True}]}, "landscape"),
            ({"objects": [{**BOX, "material": "mist"}]}, "missing material"),
            ({"objects": [{"type": "screen", "id": "art", "path": "/untrusted.png"}]}, "path"),
            ({"objects": [{"type": "letters", "id": "text"}]}, "headline"),
            ({"objects": [{"type": "mesh", "id": "triangle", "vertices": [[0,0,0], [1,0,0], [1,1,0]], "faces": [[0,1,9]]}]}, "indices"),
            ({"objects": [{"type": "mesh", "id": "flat", "vertices": [[0,0,0], [1,0,0], [2,0,0]], "faces": [[0,1,2]]}]}, "area"),
            ({"objects": [{"type": "spark", "id": "glint", "points": [[0,0,0], [0,0,0]]}]}, "repeated"),
            ({"objects": [{"type": "lathe", "id": "ring", "profile": [[1,0], [1,0]]}]}, "profile"),
            ({"objects": [{"type": "stone", "id": "mass", "step": 0.02, "size": [9000, 9000, 9000]}]}, "budget"),
            ({"objects": [{"type": "stone", "id": "mass", "step": 0.1, "size": [20, 20, 20]}] +
                         [{"type": "instance", "id": f"repeat{i}", "source": "mass"} for i in range(8)]}, "budget"),
            ({"objects": [{"type": "curve", "id": "wire", "radius": 1, "points": [[0,0,0], [1,1,1]], "closed": True}]}, "loop"),
            ({"objects": [{"type": "birds", "id": "flock", "cue": [2, 1]}]}, "cue"),
            ({"objects": [{"type": "moon", "id": "night", "wakes": [0, 1]}]}, "broken"),
            ({"objects": [{"id": "group", "type": "group"}, {"id": "copy", "type": "instance", "parent": "group", "source": "group"}]}, "nested"),
            ({"camera": {**CAMERA, "keys": [{"t": 1, "roll": 0}, {"t": 0, "roll": 1}]}}, "increasing"),
            ({"camera": {**CAMERA, "keys": [{"t": 1, "sensor": 40}]}}, "sensor"),
            ({"materials": [{"id": "ink", "type": "unlit", "coat": 1}]}, "coat"),
            ({"environment": {"__proto__": {"bad": True}}}, "__proto__"),
            ({"environment": {"sky": {"sun": "always"}}}, "sun"),
            ({"environment": {"sea": {"material": "ink", "foam": 0.4}}}, "foam"),
            ({"environment": {"land": {"kind": "dunes", "material": "ink"}}}, "material"),
            ({"lights": [{"id": "laser", "type": "laser", "power": 2, "position": [0,0,1]}]}, "type"),
            ({"lights": [{"id": "spot", "type": "spot", "power": 5, "position": [0,0,0]}]}, "target"),
            ({"lights": [{"id": "bulb", "type": "point", "power": 2, "position": [0,0,1],
                          "keys": [{"t": 1, "target": [1,0,0]}]}]}, "target"),
            ({"finish": {"custom_script": "x"}}, "custom_script"),
            ({"finish": {"threshold": 1.5, "bloom": 0}}, "threshold"),
        ]
        for changes, reason in cases:
            with self.subTest(reason=reason):
                error = self.build({"version": 1, "objects": [BOX], "camera": CAMERA, **changes}, error=True)
                self.assertIn(reason, error)


if __name__ == "__main__":
    unittest.main()
