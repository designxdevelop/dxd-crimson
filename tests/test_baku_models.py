"""Project GLB props in Baku. Real CPU Cycles frames in an isolated session."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import uuid

if __package__:
    from . import test_directed_baku as baku
else:
    import test_directed_baku as baku


FACTS = {"meshes": 2, "triangles": 4, "pixels": 96 * 96}
PROP = {"id": "sign", "type": "model", "asset": "board"}
STAGE = {"version": 1, "camera": {**baku.CAMERA, "ortho": 4, "subject": "sign"},
         "environment": {"color": "#ffffff"}, "finish": {"view": "Standard"}}


def board_glb(path, *, transmission=False):
    """Two textured panels, upper panel rotated 180 degrees on a shared support.

    glTF coordinates are Y up. After import the set-space bounds are
    [3, 2, 1]..[4, 2, 2.5]. All resources are embedded in the binary file.
    """
    block = bytearray()
    views = []

    def add(data):
        views.append({"buffer": 0, "byteOffset": len(block), "byteLength": len(data)})
        block.extend(data)
        block.extend(b"\0" * (-len(block) % 4))
        return len(views) - 1

    pos = add(struct.pack("<12f", 0, 0, 0, 2, 0, 0, 2, 2, 0, 0, 2, 0))
    uv = add(struct.pack("<8f", 0, 1, 1, 1, 1, 0, 0, 0))
    tri = add(struct.pack("<6H", 0, 1, 2, 0, 2, 3))
    with tempfile.TemporaryDirectory() as temp:
        def pigment(x, y):
            if 15 < (x - 48) ** 2 + (y - 48) ** 2 < 350 or abs(y - 32) < 2:
                return (255, 239, 181)
            return (228, 57, 26) if x < 48 else (15, 82, 208)

        image = baku.texture_png(Path(temp) / "proof.png", pigment)
        color = add(Path(image).read_bytes())
    primitive = {"attributes": {"POSITION": 0, "TEXCOORD_0": 1}, "indices": 2, "material": 0}
    plan = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [
            {"name": "sign", "translation": [3, 1, -2], "scale": [0.5, 0.5, 0.5], "children": [1, 2]},
            {"mesh": 0, "name": "Camera"},
            {"mesh": 1, "name": "copy", "translation": [2, 3, 0],
             "scale": [1, 0.5, 1], "rotation": [0, 0, 1, 0]},
        ],
        "meshes": [{"primitives": [primitive]}, {"primitives": [primitive]}],
        "accessors": [
            {"bufferView": pos, "componentType": 5126, "count": 4, "type": "VEC3",
             "min": [0, 0, 0], "max": [2, 2, 0]},
            {"bufferView": uv, "componentType": 5126, "count": 4, "type": "VEC2"},
            {"bufferView": tri, "componentType": 5123, "count": 6, "type": "SCALAR"},
        ],
        "materials": [{"name": "ink", "pbrMetallicRoughness": {
            "baseColorTexture": {"index": 0}, "metallicFactor": 0, "roughnessFactor": 1}}],
        "textures": [{"source": 0}], "images": [{"bufferView": color, "mimeType": "image/png"}],
        "bufferViews": views, "buffers": [{"byteLength": len(block)}],
    }
    if transmission:
        plan["extensionsUsed"] = ["KHR_materials_transmission"]
        plan["materials"][0]["extensions"] = {"KHR_materials_transmission": {"transmissionFactor": 1}}
        plan["materials"][0]["pbrMetallicRoughness"]["roughnessFactor"] = 0
    header = json.dumps(plan, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    payload = struct.pack("<I4s", len(header), b"JSON") + header + struct.pack("<I4s", len(block), b"BIN\0") + block
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(payload)) + payload)
    return {**FACTS, "path": str(path)}


@unittest.skipUnless(baku.CHECKERS, "needs macOS or Node for offline preflight")
class ModelContract(unittest.TestCase):
    preflight = baku.OfflineBaku.preflight

    def test_catalog_only(self):
        def check(obj, models, error=None):
            request = {"id": "a", "scene": {**STAGE, "objects": [obj]}, "models": models}
            self.preflight([request], error)

        check(PROP, {"board": FACTS})
        check(PROP, {}, "imported model named board")
        check({**PROP, "asset": "constructor"}, {}, "imported model named constructor")
        check({**PROP, "asset": "../board.glb"}, {}, "Paths and URLs")
        check({**PROP, "path": "/tmp/board.glb"}, {}, ".path")
        check({**PROP, "span": 0}, {"board": FACTS}, ".span")
        check({**PROP, "origin": "near"}, {"board": FACTS}, ".origin")
        check({**PROP, "material": "override"}, {"board": FACTS}, ".material")
        for key, bad in (("meshes", 0), ("triangles", 300001), ("pixels", 64000001)):
            check(PROP, {"board": {**FACTS, key: bad}}, "model board")

    def test_slot_replacements_are_explicit_and_scoped(self):
        def check(settings, error=None, **props):
            shape = {**PROP, **settings}
            material = {"id": "coat", **props}
            self.preflight([{"id": "a", "scene": {**STAGE, "objects": [shape], "materials": [material]},
                             "models": {"board": {**FACTS, "slots": [3, 9]}}}], error)

        coat = {"slot": 3, "material": "coat"}
        check({"material": "coat"})
        check({"finishes": [coat]})
        check({"finishes": []})
        check({"finishes": [coat, coat]}, "repeats")
        check({"material": "coat", "finishes": [coat]}, "either")
        check({"finishes": [{**coat, "slot": 2}]}, "needs slot 2")
        check({"finishes": [{**coat, "slot": 3.1}]}, "integer")
        check({"finishes": [{**coat, "name": "filename"}]}, ".name")
        check({"finishes": [{**coat, "material": "missing"}]}, "missing")
        check({"finishes": [coat]}, "surface or unlit", type="volume", density=.01)
        check({"finishes": [coat]}, "triplanar", texture={"source": "scan:shore", "projection": "uv"})

    def test_shared_and_expanded_costs(self):
        def check(objects, models, error=None):
            self.preflight([{"id": "a", "scene": {**STAGE, "objects": objects}, "models": models}], error)

        heavy = {**FACTS, "triangles": 300000, "pixels": 64000000}
        cards = [{"id": "group", "type": "group"}, {**PROP, "parent": "group"},
                 {"id": "other", "type": "model", "asset": "board", "parent": "group"}]
        clone = {"id": "stack", "type": "instance", "source": "group", "repeat": {"count": 2, "offset": [2, 0, 0]}}
        check([*cards, clone], {"board": heavy})  # 6 evaluations, 1 import
        check([*cards, clone, {"id": "over", "type": "instance", "source": "sign"}],
              {"board": heavy}, "geometry or motion budget")
        check([PROP, {**PROP, "id": "right", "asset": "paper"}, {**PROP, "id": "back", "asset": "cloth"}],
              {"board": heavy, "paper": heavy, "cloth": FACTS}, "128 million")
        # Mesh nodes count through both a direct repeat and a repeated group.
        many = {"board": {"meshes": 127, "triangles": 127, "pixels": 0}}
        check([{**PROP, "repeat": {"count": 3, "offset": [1, 0, 0]}}], many)
        check([{**PROP, "repeat": {"count": 4, "offset": [1, 0, 0]}}], many, "geometry or motion budget")
        check([*cards[:2], clone], many, "geometry or motion budget")

    def test_whole_move_fit_is_explicit(self):
        def check(extra, error=None):
            scene = {**STAGE, "objects": [PROP], "camera": {**baku.CAMERA, "fit": 0.73, **extra}}
            self.preflight([{"id": "a", "scene": scene, "models": {"board": FACTS}}], error)

        check({"subject": "sign"})
        check({}, "needs a subject")
        check({"subject": "sign", "fit": 0.96}, ".fit")
        check({"subject": "sign", "fit": 0.19}, ".fit")
        check({"subject": "sign", "protect": True}, "Omit protect")


@unittest.skipUnless(os.access(baku.BA, os.X_OK), "needs local Baku")
class ModelFrames(unittest.TestCase):
    build = baku.DirectedBaku.build
    probe = baku.DirectedBaku.probe

    def setUp(self):
        self.session = "crimson-model-" + uuid.uuid4().hex[:12]
        folder = tempfile.TemporaryDirectory(prefix="crimson-model-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name).resolve()
        self.addCleanup(self.ba, "session.shutdown")
        for name in ("stage.js", "scene_spec.js", "surfaces.js", "finish.js"):
            shutil.copyfile(baku.BRIDGE / name, self.dir / name)
        self.file = self.dir / "board.glb"
        self.files = {"board": board_glb(self.file)}

    def ba(self, *args, error=False):
        run = subprocess.run([baku.BA, "--session", self.session, *args], env={**os.environ, "BAKU_GPU": "0"},
                             text=True, capture_output=True, timeout=180)
        self.assertEqual(run.returncode != 0, error, run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(run.stderr if error else run.stdout)

    def pixels(self, name, frame):
        path = str(self.dir / (name + ".png"))
        result = self.ba("render.frame", "--frame", str(frame), "--device", "CPU", "--path", path, "--attach", "none")
        self.assertEqual(result["device"], "CPU")
        raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", path, "-pix_fmt", "rgb24",
                                       "-f", "rawvideo", "-"], timeout=20)
        self.assertEqual(len(raw), 256 * 144 * 3)
        return lambda x, y: raw[3 * (256 * y + x):3 * (256 * y + x + 1)]

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for pixel comparisons")
    def test_animated_copy_reopens_with_packed_pbr_and_matches_next_shot(self):
        start = [1, 0, 0.25]
        end = [1, 0, 0.5625]
        hero = {**PROP, "position": [-1, 0, 0.25]}
        move = {"id": "copy", "type": "instance", "source": "sign", "position": start,
                "keys": [{"t": 1, "position": end}]}
        result = self.build({**STAGE, "objects": [hero, move]}, models=self.files)
        self.assertEqual(result["objects"], 7)  # Camera and two models with two panels each
        self.assertIn("in frame", result["review"])

        def check_assets():
            stats = self.probe("""
                const parts=s.objects.filter(o=>o.type==='MESH');
                return [s.camera.name, s.objects.get('sign').children.length, s.objects.get('copy').children.length,
                  bpy.data.meshes.length, bpy.data.materials.length, bpy.data.images.filter(i=>i.packed_file).length,
                  parts.every(o=>o.data.users===2 && o.data.uv_layers.length===1)];
            """)
            self.assertEqual(stats, ["Camera", 2, 2, 2, 1, 1, True])
        check_assets()
        saved = str(self.dir / "cut.blend")
        self.ba("session.save", "--path", saved)
        self.ba("session.shutdown")  # reopen with a cold image cache
        self.file.unlink()
        self.ba("session.open", "--path", saved)
        check_assets()

        def publication(pixel, shift=0):
            # The upper panel was scaled and rotated in the GLB. Red and blue
            # print reverse horizontally there. Keep the same direction in motion.
            def ink(x, y):
                r, g, b = pixel(x, y)
                self.assertGreater(abs(r - b), 100, (x, y, r, g, b))
                return r > b
            for x, dy in [(40, 0), (168, shift)]:
                self.assertEqual([ink(x, 30 - dy), ink(x+48, 30 - dy), ink(x, 65 - dy), ink(x+48, 65 - dy)],
                                 [False, True, True, False])

        opening = self.pixels("opening", 1)
        publication(opening)
        closing = self.pixels("closing", 9)
        publication(closing, 20)  # 0.3125 m at 64 pixels/m
        self.assertLess(opening(168, 113)[2], 100)
        self.assertGreater(closing(168, 113)[2], 220)
        self.assertLess(closing(40, 113)[2], 100)

        # Next resolved shot starts with the held pose. A new camera moves
        # left by 0.125 m, shifting the same artwork to the right by 8 px.
        self.files["board"] = board_glb(self.file)
        camera = {**STAGE["camera"], "position": [-0.125, -6, 1], "target": [-0.125, 0, 1]}
        held = {"id": "copy", "type": "instance", "source": "sign", "position": end}
        self.build({**STAGE, "objects": [hero, held], "camera": camera}, models=self.files, elapsed_ms=375)
        cut = self.pixels("next", 1)
        publication(lambda x, y: cut(x+8, y), 20)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for pixel comparisons")
    def test_object_material_bindings_survive_a_reopen_without_editing_the_shared_mesh(self):
        left = {**PROP, "position": [-1, 0, .25]}
        right = {**PROP, "id": "other", "position": [1, 0, .25]}
        paint = {"id": "paint", "type": "unlit", "color": "#18f258"}
        def coat(obj):
            return {**STAGE, "objects": [obj, right], "materials": [paint]}
        self.build(coat({**left, "material": "paint"}), models=self.files)
        def check(name):
            frame = self.pixels(name, 1)
            self.assertGreater(frame(40, 30)[1], 221)
            self.assertGreater(frame(40, 65)[1], 221)
            self.assertLess(frame(168, 30)[1], 140)
            self.assertLess(frame(168, 65)[1], 140)
        check("whole")
        source = self.file.read_bytes()
        # Retag the one material as the import bridge would, keeping
        # the GLB offsets intact. No metadata from the original is a path.
        self.file.write_bytes(source.replace(b'"ink"', b'"s-0"'))
        files = {"board": {**self.files["board"], "slots": [0], "slotPrefix": "s-"}}
        one = coat({**left, "finishes": [{"slot": 0, "material": "paint"}]})
        self.build(one, models=files)
        saved = str(self.dir / "edit.blend")
        self.ba("session.save", "--path", saved)
        self.ba("session.shutdown")
        self.file.unlink()
        self.ba("session.open", "--path", saved)
        check("restored")
        self.assertEqual(self.probe("""
            const part=s.objects.get("sign").children[0];
            return [part.data.users,part.material_slots[0].link,part.active_material.name,part.data.materials[0].name];
        """), [2,"OBJECT","paint","s-0"])
        self.file.write_bytes(source)
        self.assertIn("could not bind", self.build(one, models=files, error=True))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for pixel comparisons")
    def test_an_unassigned_mesh_does_not_pick_up_another_placements_color(self):
        raw = self.file.read_bytes()
        self.file.write_bytes(raw.replace(b',"material":0', b' ' * len(b',"material":0')))
        original = {**PROP, "position": [1, 0, .25]}
        left = {**PROP, "id": "other", "position": [-1, 0, .25], "material": "paint"}
        scene = {**STAGE, "objects": [left, original], "materials": [
                 {"id": "paint", "type": "unlit", "color": "#18f258"}]}
        self.build(scene, models=self.files)
        image = self.pixels("neutral", 1)
        self.assertGreater(image(40, 30)[1], 221)
        r, g, b = image(168, 30)
        self.assertLess(max(r,g,b) - min(r,g,b), 4)

    def test_repeat_group_matches_exact_span_pivot_and_materials(self):
        group = {"id": "fixture", "type": "group", "position": [-1, 0, 1]}
        center = {**PROP, "parent": "fixture", "span": 3, "origin": "center"}
        panels = [{**center, "repeat": {"count": 2, "offset": [2, 0, 0]}}, group,
                  {"id": "far", "type": "instance", "source": "fixture", "position": [4, 0, 1]},
                  {**PROP, "id": "original", "origin": "source"}]
        # A shot material shares a name with an imported material. The set's
        # own unused color still belongs to the shot, never a GLB object.
        self.build({**STAGE, "materials": [{"id": "ink", "type": "unlit", "color": "#ff4612"}],
                    "objects": panels}, models=self.files, review=0)
        props, meshes, copies, colors, roots, positions = self.probe("""
            const parts=s.objects.filter(o=>o.type==='MESH');
            return [parts.length, bpy.data.meshes.length, parts[0].data.users, bpy.data.materials.length,
              parts.every(o=>o.active_material.name!=='ink'), parts.map(o=>o.matrix_world.translation.toArray())];
        """)
        self.assertEqual([props, meshes, copies, colors, roots], [10, 2, 5, 2, True])
        # Bottom corner and rotated top corner of each placed pair.
        self.assertCountEqual(positions, [[3, 2, 1], [4, 2, 2.5]] +
                             [[x + u, 0, 1 + v] for x in (-1, 1, 4, 6) for u, v in ((-1, -1.5), (1, 1.5))])

    def test_preflight_counts_alone_do_not_load_or_substitute_any_model(self):
        scene = {**STAGE, "objects": [PROP]}
        self.assertIn("verified project file", self.build(scene, models={"board": FACTS}, error=True))
        wrong = {**self.files["board"], "triangles": 6}
        self.assertIn("geometry changed", self.build(scene, models={"board": wrong}, error=True))

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg for pixel comparisons")
    def test_glb_glass_requests_preview_refraction_budget(self):
        # Place an emissive orange strip behind the artwork. Its light should
        # pass through the glass panel and be hidden by the opaque version.
        hero = {**PROP, "position": [0, 0, 0.25]}
        strip = {"id": "strip", "type": "box", "size": [0.32, 0.28, 2.3], "position": [0, 0.8, 1], "material": "sun"}
        scene = {**STAGE, "objects": [hero, strip], "environment": {"color": "#696660"},
                 "materials": [{"id": "sun", "type": "unlit", "color": "#ff4000"}]}

        def load(shot, models):
            self.build(shot, models=models, quality="preview", samples=40, review=0)
            return self.probe("const c=s.cycles; return [c.max_bounces,c.transmission_bounces,c.volume_bounces];")

        self.assertEqual(load(scene, self.files)[:2], [6, 6])
        opaque = self.pixels("opaque", 1)
        # The prop IDs differ but both files call their material "ink".
        # Import the original first and make sure it doesn't mask the glass.
        models = {**self.files, "pane": board_glb(self.dir / "glass.glb", transmission=True)}
        spare = {**PROP, "id": "spare", "position": [12, 0, 0]}
        panels = {**scene, "objects": [spare, {**hero, "asset": "pane"}, strip]}
        self.assertEqual(load(panels, models), [12, 10, 2])
        glass = self.pixels("glass", 1)
        self.assertGreater(glass(128, 42)[0], opaque(128, 42)[0] + 90)
        self.assertLess(glass(128, 42)[2], 40)

    def test_one_fit_across_a_moving_subject_and_keyed_lens(self):
        # The closest point and side excursion are on frame 3. Checking only
        # first, middle and last would miss both causes of cropping.
        sign = {**PROP, "keys": [{"t": 0.25, "position": [1.2, -0.5, 0.7]}, {"t": 1, "position": [0, 0, 0]}]}
        hero = {**baku.CAMERA, "subject": "sign", "lens": 48, "sensor": 34,
                "keys": [{"t": 0.25, "lens": 78, "position": [0.4, -5, 1]}, {"t": 1, "lens": 42}]}
        for width, height, camera in ((256, 144, hero), (144, 256, hero), (144, 256, STAGE["camera"])):
            with self.subTest(width=width, ortho="ortho" in camera):
                result = self.build({**STAGE, "camera": {**camera, "fit": 0.73}, "objects": [sign]},
                                    width=width, height=height, models=self.files, review=0)
                self.assertIn("73% over 9", result["review"])
                bounds, gates = self.probe("""
                    const p=await ba.camera.project({objects:['sign'],include_children:true,exact:true,frame_start:1,frame_end:9});
                    const d=s.camera.data;
                    return [p.objects[0].bounds,[1,3,9].map(f=>{
                      s.frame_set(f); return [d.lens,d.sensor_width,d.ortho_scale,d.shift_x,d.shift_y];
                    })];
                """)
                left, bottom, right, top = bounds
                self.assertAlmostEqual(max(right - left, top - bottom), 0.73, places=3)
                self.assertAlmostEqual(left + right, 1, places=3)
                self.assertAlmostEqual(bottom + top, 1, places=3)
                if "lens" in camera:
                    self.assertEqual([values[0] for values in gates], [48, 78, 42])
                self.assertEqual(gates[0][1:], gates[1][1:])
                self.assertEqual(gates[0][1:], gates[2][1:])

        self.build({**STAGE, "camera": hero, "objects": [sign]}, models=self.files)
        self.assertEqual(self.probe("""
            const d=s.camera.data;
            return [1,3,9].map(f=>{ s.frame_set(f); return [d.lens,d.sensor_width,d.shift_x,d.shift_y]; });
        """), [[48, 34, 0, 0], [78, 34, 0, 0], [42, 34, 0, 0]])

    def test_fit_checks_long_take_keys_and_reports_limits(self):
        camera = {**baku.CAMERA, "subject": "sign", "fit": 0.73}
        # Frame 2 is between regular samples in a long take.
        keys = [{"t": 0.005, "position": [0, -7, 0]}, {"t": 0.01, "position": [0, 0, 0]}]
        scene = {**STAGE, "camera": camera, "objects": [{**PROP, "keys": keys}]}
        self.assertIn("clipping plane", self.build(scene, models=self.files, frames=201, review=0, error=True))
        still = {**scene, "objects": [{**PROP, "span": 0.01}]}
        result = self.build(still, models=self.files, frames=1, review=0)
        self.assertIn("1 sampled frame", result["review"])
        self.assertIn("limits", result["review"])


if __name__ == "__main__":
    unittest.main()
