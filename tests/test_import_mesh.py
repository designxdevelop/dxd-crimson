"""Run python3 tests/test_import_mesh.py. Offline only, with optional Node + built Crimson checks."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_story_length import cli, environment
from test_studio import BINARY, ROOT
from test_surface_assets import JPEG

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "bridges/blender"))
import import_mesh  # noqa: E402
from scene_spec import validate_scene  # noqa: E402

NODE = shutil.which("node")
# Concave pointer with a separate two-piece brass mount. Names and a material
# are shared across the two groups, never the face lists.
SIGN = """mtllib ../../unselected.mtl
o Wayfinder
g Pointer
usemtl Cobalt
v 0 0 0
v 4 0 0
v 4 -1 0
v 7 1 0
v 4 3 0
v 4 2 0
v 0 2 0
s off
f 1 2 3 4 5 6 7
g Mount
usemtl Brass
v 2 0 -1
v 2 0 1
s 2
f 1 2 -2
f 1 -1 2
"""
MTL = """newmtl Cobalt
Kd 0 0.5 1
Ns 18
map_Kd ../../never-open.png
newmtl Brass
Kd 1 0.7 0.2
Pm 0.9
Pr 0.33
Ni 1.49
d 0.95
"""
SEAM = """v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
vt -0.25 1.25
vn 0 0 1
f 1/1/1 2/2/1 3/3/1
f -4/-1/-1 -2/-3/-1 -1/-2/-1
"""


class ImportProp(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Crimson mesh ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.obj = self.home / "Wayfinder.obj"
        self.mtl = self.home / "selected.mtl"
        self.mtl.write_text(MTL, encoding="utf-8")

    def convert(self, *flags, obj=SIGN, error=None, output=None):
        self.obj.write_text(obj, encoding="utf-8")
        args = [str(self.obj), *map(str, flags)]
        if output:
            args.extend(("-o", str(output)))
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            if error:
                with self.assertRaises(SystemExit) as stop:
                    import_mesh.main(args)
                self.assertEqual(stop.exception.code, 2)
                self.assertIn(error, stderr.getvalue())
                self.assertEqual(stdout.getvalue(), "")
                return
            import_mesh.main(args)
        text = output.read_text() if output else stdout.getvalue()
        self.assertNotIn(str(self.home), text)
        self.assertNotIn("..", text)
        return json.loads(text), stderr.getvalue()

    def test_sparse_groups_materials_winding_and_stable_ids(self):
        data, warnings = self.convert("--mtl", self.mtl, "--id", "arrow", "--mtl-color", "srgb")
        self.assertEqual(set(data), {"objects", "materials"})
        root, pointer, mount = data["objects"]
        self.assertEqual(root, {"id": "arrow", "type": "group"})
        self.assertIn("Pointer", pointer["id"])
        self.assertIn("Mount", mount["id"])
        self.assertEqual(pointer["parent"], root["id"])
        self.assertFalse(pointer["smooth"])
        self.assertTrue(mount["smooth"])
        self.assertEqual(len(pointer["faces"]), 5)
        self.assertEqual(len(mount["vertices"]), 4)
        cobalt, brass = data["materials"]
        self.assertEqual(pointer["material"], cobalt["id"])
        self.assertEqual(cobalt["color"], "#0080ff")
        self.assertAlmostEqual(cobalt["roughness"], math.sqrt(.1), places=5)
        self.assertEqual(brass["metallic"], .9)
        self.assertEqual(brass["roughness"], .33)
        self.assertEqual(brass["ior"], 1.49)
        self.assertEqual(brass["alpha"], .95)
        self.assertIn("Texture maps", warnings)
        # An unconditional triangle fan would fill the undercut of this arrow.
        def areas(mesh):
            for indices in mesh["faces"]:
                a, b, c = [(mesh["vertices"][i][0], mesh["vertices"][i][2]) for i in indices]
                yield import_mesh.turn(a, b, c) / 2

        self.assertTrue(all(area > 0 for area in areas(pointer)))
        self.assertEqual(sum(areas(pointer)), 14)
        flipped, _ = self.convert("--id", "arrow", "--flip", "--mtl", self.mtl)
        self.assertEqual(sum(areas(flipped["objects"][1])), -14)
        self.assertEqual(flipped["materials"][0]["color"], "#00bcff")
        self.assertEqual([o["id"] for o in data["objects"]], [o["id"] for o in flipped["objects"]])

    def test_unit_axes_pivots_and_unused_points(self):
        obj = "v 0 0 0\nv 2 0 0\nv 0 1 3\nv 8000 8000 8000\nf 1 2 3\n"
        for up, expected in [("x", [-3, 1, 0]), ("y", [0, -3, 1]), ("z", [0, 1, 3])]:
            data, warnings = self.convert("--up", up, "--origin", "source", obj=obj)
            self.assertEqual(data["objects"][1]["vertices"][2], expected)
            self.assertIn("unreferenced", warnings)
        scaled, _ = self.convert("--unit", "cm", "--scale", "2", obj=obj)
        self.assertEqual(scaled["objects"][1]["vertices"], [[-.02, .03, 0], [.02, .03, 0], [-.02, -.03, .02]])
        centered, _ = self.convert("--origin", "center", obj=obj)
        self.assertEqual(centered["objects"][1]["vertices"][0], [-1, 1.5, -.5])

    def test_only_supplied_files_are_read_and_outputs_are_exclusive(self):
        opened = []
        original = Path.open

        def log(path, *args, **kw):
            if args and "r" in args[0]:
                opened.append(path)
            return original(path, *args, **kw)

        with patch.object(Path, "open", log):
            data, warnings = self.convert("--mtl", self.mtl, obj=SIGN + "call ../../never\ncsh never\n")
        self.assertEqual(opened, [self.mtl, self.obj])
        self.assertIn("non-mesh", warnings)
        self.assertNotIn("unselected", str(data))
        path = self.home / "deliver.json"
        path.write_text("keep")
        self.convert("-o", path, error="exist")
        self.assertEqual(path.read_text(), "keep")
        self.convert("--id", "../bad", error="use an ID")
        self.convert("--mtl", self.obj, error="regular local .mtl")
        self.convert("-o", self.home / ".." / "forbidden.json", error="new local .json")
        self.convert("--mtl", self.home / ".." / self.home.name / self.mtl.name, error="regular local .mtl")

    def test_uv_is_explicit_and_seams_are_split(self):
        portable, warnings = self.convert("--standalone", obj=SEAM)
        self.assertIn("--uv", warnings)
        self.assertNotIn("uv", portable["objects"][1])
        self.assertEqual(len(portable["objects"][1]["vertices"]), 4)
        textured, _ = self.convert("--standalone", "--uv", obj=SEAM)
        legacy, _ = self.convert("--standalone", "--blender-uv", obj=SEAM)
        self.assertEqual(textured, legacy)
        mesh = textured["objects"][1]
        self.assertEqual(len(mesh["uv"]), 5)
        self.assertEqual(mesh["vertices"][0], mesh["vertices"][3])
        self.assertEqual(mesh["uv"][0], [0, 0])
        self.assertEqual(mesh["uv"][3], [-.25, 1.25])
        self.assertEqual(mesh["faces"], [[0, 1, 2], [3, 2, 4]])
        flipped, _ = self.convert("--uv", "--flip", obj=SEAM)
        def corners(m):
            return [[(m["vertices"][i], m["uv"][i]) for i in face] for face in m["faces"]]
        self.assertEqual(corners(flipped["objects"][1]), [face[::-1] for face in corners(mesh)])
        validate_scene(textured)
        textured["materials"][0]["layers"] = [{"pattern": "image"}]
        validate_scene(textured, has_image=True)
        self.convert("--blender-uv", error="texture index")
        self.convert("--uv", obj=SEAM.replace("2/2/1", "2//1"), error="texture index")
        self.convert("--blender-uv", obj=SEAM.replace("-0.25", "11000"), error="10,000")

    def test_invalid_or_large_data_never_publishes(self):
        base = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
        path = self.home / "absent.json"
        for tail, message in [
            ("f 1 2 2", "repeated"), ("f 1 2 0", "nonzero"), ("f -5 1 2", "nonzero"),
            ("f 1 3 2 4", "crossing"), ("v 2 0 0\nf 1 2 5", "zero-area"),
            ("f 1/4 2/2 3/3", "nonzero"), ("v inf 0 1", "finite"), ("v nan 0 0", "finite"),
            ("f " + "1 " * 65, "corners"), ("o " + "a" * 8193, "too long"),
            ("f 1 2 3\n" * 20_001, "triangles"), ("", "no polygon"),
            ("".join(f"usemtl m{i}\nf 1 2 3\n" for i in range(49)), "48-material"),
        ]:
            with self.subTest(message=message):
                self.convert(obj=base + tail, error=message, output=path)
                self.assertFalse(path.exists())
        self.convert("--scale", "nan", error="positive")
        self.convert("--standalone", "--aspect", "9:0", error="W:H")
        self.mtl.write_text("newmtl Cobalt\nKd -1 2 0")
        self.convert("--mtl", self.mtl, error="MTL line 2")

    @staticmethod
    def grid(n):
        lines = [f"v {x} {y} 0" for y in range(n) for x in range(n)]
        for y in range(n - 1):
            for x in range(n - 1):
                i = y * n + x + 1
                lines.append(f"f {i} {i+1} {i+n+1} {i+n}")
        return "\n".join(lines)

    def test_large_mesh_chunks_preserve_indices_and_shared_budget(self):
        scene, warnings = self.convert("--standalone", obj=self.grid(48))
        self.assertIn("Split large", warnings)
        self.assertEqual([len(m["faces"]) for m in scene["objects"][1:]], [4096, 322])
        validate_scene(scene)
        self.convert(obj=self.grid(96), error="scene budget")

    def test_standalone_camera_fits_both_landscape_and_portrait(self):
        for aspect in ("16:9", "9:16", "1:1"):
            scene, _ = self.convert("--mtl", self.mtl, "--standalone", "--aspect", aspect)
            validate_scene(scene)
            w, h = map(int, aspect.split(":"))
            camera = scene["camera"]
            p = camera["position"]
            f = [q - x for q, x in zip(camera["target"], p)]
            f = [x / math.hypot(*f) for x in f]
            r = [f[1] / math.hypot(*f[:2]), -f[0] / math.hypot(*f[:2]), 0]
            up = [r[1] * f[2], -r[0] * f[2], r[0] * f[1] - r[1] * f[0]]
            for part in scene["objects"][1:]:
                for point in part["vertices"]:
                    ray = [x - q for x, q in zip(point, p)]
                    depth = import_mesh.dot(ray, f)
                    self.assertGreater(depth, .01)
                    for axis, ratio in [(r, 1), (up, w / h)]:
                        self.assertLess(abs(import_mesh.dot(ray, axis)) * ratio * camera["lens"] / depth, 18 * .821)

    @unittest.skipUnless(NODE, "needs Node for the offline Baku validator")
    def test_portable_data_passes_both_native_preflights(self):
        batch = []
        for source in (SIGN, SEAM, self.grid(48)):
            scene, _ = self.convert("--standalone", "--mtl", self.mtl, obj=source)
            batch.append({"id": f"prop-{len(batch)}", "scene": scene})
        mapped, _ = self.convert("--standalone", "--uv", obj=SEAM)
        batch.append({"id": "authored-uv", "scene": mapped})
        path = self.home / "shots.json"
        path.write_text(json.dumps(batch))
        for command in [[NODE, ROOT / "bridges/baku/validate.mjs"],
                        [sys.executable, ROOT / "bridges/blender/scene_spec.py"]]:
            process = subprocess.run([*command, path], cwd=self.home, capture_output=True, timeout=10)
            self.assertEqual(process.returncode, 0, process.stderr)

    @unittest.skipUnless(BINARY.exists(), "build bin/crimson for the shared set round trip")
    def test_uv_world_carries_layout_through_edits_with_and_without_node(self):
        scene, _ = self.convert("--standalone", "--id", "sign", "--uv", obj=SEAM)
        mesh, ink = scene["objects"][1], scene["materials"][0]
        ink.update(color="#ffffff", texture={"source": "print", "projection": "uv", "offset": [.2, 0]})
        studio = self.home / "set.json"
        studio.write_text(json.dumps({"worlds": [{"id": "store", "renderer": "baku_3d", "scene": scene}]}))
        image = self.home / "pigment.jpg"
        image.write_bytes(JPEG)
        change = self.home / "edit.json"
        for name in ["offline", "stock"]:
            with self.subTest(environment=name):
                env = environment(self.home)
                if name == "stock":
                    env["PATH"] = os.environ["PATH"]
                cli(env, "init", "Cards", "--empty", "--id", name)
                cli(env, "surface", name, "print", "--color", image)
                cli(env, "direction", name, "--file", studio)
                for shot in ["near", "far"]:
                    cli(env, "shot", "add", name, "--kind", "baku_3d", "--id", shot, "--world", "store")
                def patch_near(data, success=True):
                    change.write_text(json.dumps(data))
                    cli(env, "scene", name, "near", "--patch", change, success=success)
                    result = json.loads(cli(env, "scene", name, "far"))
                    self.assertEqual(result["objects"][1]["uv"], mesh["uv"])
                    return result["materials"][0].get("texture")
                for data in [{"objects": [{"id": mesh["id"], "uv": None}]},
                             {"objects": [{"id": mesh["id"], "uv": [[1, 2]] * len(mesh["uv"])}]},
                             {"materials": [{"id": ink["id"], "texture": {"projection": "radial"}}]}]:
                    self.assertEqual(patch_near(data, success=False), ink["texture"])
                swapped = patch_near({"materials": [{"id": ink["id"], "texture": {"source": "dark_rock"}}]})
                self.assertEqual(swapped, {**ink["texture"], "source": "dark_rock"})
                self.assertIsNone(patch_near({"materials": [{"id": ink["id"], "texture": None}]}))

    @unittest.skipUnless(BINARY.exists(), "build bin/crimson for the CLI patch round trip")
    def test_crimson_patch_and_reimport_keep_the_transform(self):
        env = environment(self.home)
        cli(env, "init", "Props", "--empty", "--id", "reel")
        base, prop = self.home / "base.json", self.home / "piece.json"
        self.convert("--standalone", "--id", "first", output=base)
        self.convert("--id", "second", "--mtl", self.mtl, output=prop)
        change = self.home / "move.json"
        change.write_text(json.dumps({"objects": [{"id": "second", "position": [4, 1, 0]}]}))
        for engine in ("baku_3d", "blender_3d"):
            cli(env, "shot", "add", "reel", "--kind", engine, "--id", engine)
            for flag, path in [("--file", base), ("--patch", prop), ("--patch", change), ("--patch", prop)]:
                result = json.loads(cli(env, "scene", "reel", engine, flag, path))
            self.assertEqual(len(result["objects"]), 6)
            self.assertEqual(result["objects"][3]["position"], [4, 1, 0])
            self.assertEqual(len(result["materials"]), 4)
            validate_scene(result)


if __name__ == "__main__":
    unittest.main()
