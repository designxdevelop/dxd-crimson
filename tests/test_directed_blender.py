"""Directed Cycles contract and real renders. Run python3 tests/test_directed_blender.py."""
import copy
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "bridges" / "blender"
EXAMPLES = ROOT / "examples" / "direction" / "blender"
sys.path.insert(0, str(BRIDGE))
sys.dont_write_bytecode = True
import scene_cache  # noqa: E402
from scene_motion import Trajectory  # noqa: E402
from scene_spec import validate_scene  # noqa: E402

BLENDER = shutil.which("blender") or "/opt/homebrew/bin/blender"
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
CAMERA = {"position": [0, -6, 1], "target": [0, 0, 1]}
MARK = {"id": "mark", "type": "box", "position": [0, 0, 1]}
BASE = {"version": 1, "objects": [MARK], "camera": CAMERA}


class DirectedData(unittest.TestCase):
    def test_examples_are_supported_data(self):
        for path in ("atrium.json", "crossing.json", "sky-tide.json", "studio.json", "kinetic.json",
                     "kinetic-furnace.json"):
            with self.subTest(path=path):
                scene = json.loads((EXAMPLES / path).read_text())
                original = copy.deepcopy(scene)
                validate_scene(scene)
                self.assertEqual(scene, original)
                if path == "kinetic.json":
                    validate_scene({**scene, **json.loads((EXAMPLES / "kinetic-close.json").read_bytes())})

    def test_physics_rejects_ambiguous_transforms_and_unbounded_work(self):
        body = {**MARK, "physics": {}}
        for patch, message in [
            ({"parent": "pivot"}, "unparented"),
            ({"keys": [{"t": 1, "rotation": [0, 0, 30]}]}, "without keys"),
            ({"ease": "linear"}, "without keys"),
            ({"physics": {"integrator": "script"}}, "integrator"),
            ({"physics": {"velocity": [1, 1, True]}}, "velocity"),
            ({"physics": {"wind": [1, 0, 0]}}, "positive drag"),
            ({"physics": {"drag": 3, "ground": 0, "wind": [0, 0, 4]}}, "downward"),
            ({"physics": {"duration": 10000}}, "duration"),
            ({"physics": {"start": float("nan")}}, "start"),
            ({"physics": {"mass": 0}}, "mass"),
            ({"physics": {"scatter": [1, 1, 1]}}, "repeat"),
            ({"physics": {"friction": 0.8}}, "ground"),
            ({"physics": {"ground": 0, "spin": [1, 0, 0]}}, "radius"),
            ({"physics": {"ground": 0}, "type": "group"}, "radius"),
            ({"physics": {"ground": 0.8}, "type": "sphere"}, "starts below"),
            ({"physics": {"ground": 0, "restitution": 1}}, "restitution"),
            ({"repeat": {"count": 257, "offset": [1, 0, 0]}}, "bodies"),
            ({"repeat": {"count": 32, "offset": [1, 0, 0]}, "physics": {"duration": 60}}, "motion samples"),
            ({"type": "torus", "segments": 128, "repeat": {"count": 100, "offset": [1, 0, 0]},
              "physics": {"ground": 0}}, "contact geometry"),
        ]:
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, message):
                validate_scene({**BASE, "objects": [{**body, **patch}, {"id": "pivot", "type": "group"}]})

    def test_repeat_copies_clamp_to_floor_while_the_base_stays_strict(self):
        p = {"ground": 0, "restitution": 0, "slide": 0}
        with self.assertRaisesRegex(ValueError, "starts below"):
            Trajectory(p, (0, 0, 0.1), (0, 0, 0), random.Random(1), index=0, floor=0.2)
        for index in (1, 5, 11):
            moved = Trajectory(p, (0, 0, -0.3), (0, 0, 0), random.Random(1), index=index, floor=0.2)
            self.assertEqual(moved.arcs[0].position, (0, 0, 0.2))
            self.assertAlmostEqual(moved.at(1)[0][2], 0.2)
        scene = {**BASE, "objects": [{**MARK, "size": [0.4, 0.4, 0.4], "position": [0, 0, 0.2],
                  "repeat": {"count": 12, "offset": [0.2, 0.2, -0.5]},
                  "physics": {"ground": 0, "restitution": 0}}]}
        original = copy.deepcopy(scene)
        validate_scene(scene)
        self.assertEqual(scene, original)

    def test_ballistic_arcs_resolve_contact_without_tunnelling(self):
        p = {"start": 0.25, "velocity": [2, 0, 0], "gravity": 8, "restitution": 0.5, "friction": 0.25,
             "slide": 0.2, "spin": [0, 90, 0]}
        ball = Trajectory(p, (0, 0, 1.2), (0, 0, 0), random.Random(7), floor=0.2)
        self.assertEqual(ball.at(-3)[0], (0, 0, 1.2))
        self.assertAlmostEqual(ball.times[1], 0.5)
        self.assertAlmostEqual(ball.at(0.75)[0][0], 1)
        self.assertAlmostEqual(ball.at(0.75)[0][2], 0.2)
        self.assertAlmostEqual(ball.at(1)[0][2], 0.45)
        self.assertAlmostEqual(ball.at(1)[0][0], 1.375)
        self.assertAlmostEqual(ball.at(1)[1][1], math.pi/2 * 0.6875)
        self.assertTrue(all(ball.at(i / 1000)[0][2] >= 0.2 for i in range(4000)))
        self.assertTrue(0 < ball.rest < 2)
        self.assertEqual(ball.at(3), ball.at(30000))
        self.assertEqual(len(ball.samples(30000, 864000, 240)), 1)
        # The final settle key holds through a long cut without a static tail.
        final = ball.samples(0, 1440, 24)[-1]
        self.assertAlmostEqual(final[0], 1 + (ball.start + ball.rest + ball.slide) * 24)
        self.assertEqual(final[1:], ball.at(30000))
        parked = Trajectory({"slide": 0}, (0, 0, 1), (0, 0, 0), random.Random(1), floor=1)
        self.assertEqual(parked.samples(0, 60, 24), [(1, (0, 0, 1), (0, 0, 0))])
        # Hit between two frame centres. The subframe itself must be keyed.
        fast = Trajectory({"velocity": [0, 0, -100]}, (0, 0, 0.5), (0, 0, 0), random.Random(1), floor=0)
        self.assertTrue(any(1 < frame < 2 and pos[2] < 1e-8 for frame, pos, _ in fast.samples(0, 2, 8)))
        # Starting an identical throw six days into the set must preserve
        # subframe contact keys, down to their positions and timing.
        late = Trajectory({**p, "start": 518400.25}, (0, 0, 1.2), (0, 0, 0), random.Random(7), floor=0.2)
        self.assertEqual(ball.samples(0, 96, 24), late.samples(518400, 96, 24))

    def test_drag_mass_stagger_and_world_time_are_independent_of_frame_order(self):
        p = {"wind": [2, 0, 0], "drag": 2, "mass": 1, "velocity": [0, 0, 0], "gravity": 10}

        def path(spec, index=0):
            return Trajectory(spec, (0, 0, 10), (0, 0, 0), random.Random(91), index)

        x, _, z = path(p).at(1)[0]
        self.assertAlmostEqual(x, 1 + math.exp(-2))
        self.assertAlmostEqual(z, 10 - 2.5 * (1 + math.exp(-2)))
        heavy = path({**p, "mass": 5}).at(1)[0]
        self.assertGreater(heavy[0], 0)
        self.assertLess(heavy[0], x)
        self.assertLess(heavy[2], z)
        leaf = {**p, "start": 0.1, "stagger": 0.3, "duration": 3.502, "scatter": [0.8, 0.4, 0.3],
                "sway": [0.2, 0.3], "flutter": [35, 18, 12], "frequency": 1.3}
        event = path(leaf, 3)
        self.assertEqual(event.at(0.99)[0], (0, 0, 10))
        for time in (4.6, 2, 0, 1.3, 2):
            self.assertEqual(event.at(time), path(leaf, 3).at(time))
        # Sampling a later shot first or at a different frame rate lands
        # on the same trajectory, with independently scattered copies.
        cut = dict((round(f, 5), pose) for f, *pose in event.samples(1.5, 24, 8))
        whole = dict((round(f, 5), pose) for f, *pose in event.samples(0, 120, 24))
        for i in range(24):
            self.assertEqual(cut[1+i], whole[37+i*3])
        self.assertNotEqual(path(leaf, 2).at(1.1), event.at(1.1))
        self.assertTrue(event.samples(4.63, 1, 8))

    def test_unknown_instructions_fail_before_blender(self):
        for patch, message in [
            ({"version": 2}, "version"),
            ({"script": "not allowed"}, "script"),
            ({"environment": {"sky": {"file": "/tmp/no"}}}, "file"),
            ({"camera": {**CAMERA, "focus": 1}}, "aperture"),
            ({"camera": {**CAMERA, "target": CAMERA["position"]}}, "position"),
            ({"camera": {**CAMERA, "keys": [{"t": 1, "position": CAMERA["target"]}]}}, "position"),
            ({"camera": {**CAMERA, "lens": 50, "ortho": 3}}, "orthographic"),
            ({"camera": {**CAMERA, "keys": [{"t": 0.6, "lens": 44}, {"t": 0.5, "lens": 50}]}}, "increase"),
            ({"finish": {"custom_code": "unexpected"}}, "custom_code"),
            ({"finish": {"exposure": float("inf")}}, "exposure"),
            ({"materials": [{"id": "ink", "shader": "unlit", "roughness": 0.4}]}, "roughness"),
            ({"materials": [{"id": "map", "layers": [{"pattern": "image"}]}]}, "attach"),
            ({"materials": [{"id": "map", "layers": [{"pattern": "noise", "colors": ["#f0ff00"]}]}]}, "colors"),
            ({"materials": [{"id": "map", "shader": "OSL"}]}, "shader"),
            ({"lights": [{"id": "key", "type": "spot", "position": [0, 0, 3], "power": -1}]}, "power"),
            ({"review": {"frame_subject": True}}, "subject"),
            ({"objects": [MARK, MARK]}, "duplicate"),
            ({"objects": [{**MARK, "parent": "mark"}]}, "cycle"),
            ({"objects": [{"id": "level0", "type": "group"}] + [
                {"id": f"level{i}", "type": "box", "parent": f"level{i - 1}", "scale": [999, 999, 999]}
                for i in range(1, 10)]}, "combined parent scale"),
            ({"objects": [{**MARK, "parent": "missing"}]}, "unknown parent"),
            ({"objects": [{**MARK, "material": "missing"}]}, "unknown material"),
            ({"objects": [{**MARK, "size": [2, 2, 0]}]}, "size"),
            ({"objects": [{**MARK, "size": [2, 2, True]}]}, "size"),
            ({"objects": [{**MARK, "type": "instance", "source": "mark"}]}, "mesh"),
            ({"objects": [{**MARK, "type": "strip", "profile": [[3, 4, 2], [1, 5, 1]]}]}, "increasing"),
            ({"objects": [{**MARK, "type": "patch", "rows": [[[1, 2, 3], [1, 5, 1]], [[4, 0, 2]]]}]}, "rows"),
            ({"objects": [{**MARK, "type": "tube", "points": [[0, 0, 0], [0, 1, 0]], "radii": [0.5]}]}, "radii"),
            ({"objects": [{**MARK, "type": "lathe", "profile": [[1, 0], [2, 1]], "profile_steps": 100}]}, "steps"),
            ({"objects": [{**MARK, "type": "lathe", "profile": [[0, 0], [0, 1]]}]}, "radius"),
            ({"objects": [{**MARK, "type": "lathe", "profile": [[1, 0], [0, 1], [1, 2]]}]}, "radius"),
            ({"objects": [{**MARK, "type": "lathe", "profile": [[1, 0], [1, 0], [1, 1]]}]}, "control point"),
            ({"objects": [{**MARK, "repeat": {"count": 2, "along": [[1, 0, 0], [1, 2, 0]]}}]}, "along"),
            ({"objects": [{**MARK, "type": "mesh", "vertices": [[0, 0, 0]] * 3, "faces": [[0, 1, 3]]}]}, "faces"),
            ({"objects": [{**MARK, "keys": [{"t": 1, "id": "new"}]}]}, "id"),
            ({"objects": [{**MARK, "repeat": {"count": 99999}}]}, "count"),
            ({"objects": [{**MARK, "type": "sphere", "segments": 128,
                           "repeat": {"count": 4096, "offset": [1, 0, 0]}}]}, "budget"),
        ]:
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, message):
                validate_scene({**BASE, **patch})

    def test_curve_instances_and_repeats_obey_geometry_budgets(self):
        row = {"count": 9, "offset": [0.83, 0, 0]}
        cable = {"id": "hawser", "type": "tube", "points": [[0, 0, 0], [0.4, 0, -0.08], [0.83, 0, 0]],
                 "radius": 0.0075, "repeat": row}
        label = {"id": "sign", "type": "text", "body": "Platform", "repeat": row}
        for source in (cable, label):
            copy = {"id": "other", "type": "instance", "source": source["id"], "repeat": row}
            validate_scene({**BASE, "objects": [copy, source]})
            with self.assertRaisesRegex(ValueError, "moving group"):
                validate_scene({**BASE, "objects": [source, {**copy, "physics": {"ground": 0}}]})
            with self.assertRaisesRegex(ValueError, "unsupported field"):
                validate_scene({**BASE, "objects": [{**source, "repeat": {**row, "script": "x"}}]})
            with self.assertRaisesRegex(ValueError, "UVs"):
                validate_scene({**BASE, "objects": [source, {**copy, "material": "photo"}],
                                "materials": [{"id": "photo", "layers": [{"pattern": "image"}]}]}, True)
        heavy = {"count": 2100, "offset": [1, 0, 0]}
        long_tube = {**cable, "points": [[i, 0, 0] for i in range(40)]}
        for source in (long_tube, label):
            with self.assertRaisesRegex(ValueError, "geometry budget"):
                validate_scene({**BASE, "objects": [source, {"id": "links", "type": "instance",
                                "source": source["id"], "repeat": heavy}]})
        with self.assertRaisesRegex(ValueError, "repeat"):
            validate_scene({**BASE, "objects": [{"type": "group", "id": "car", "repeat": row}]})

    def test_bounded_arrays_and_asset_roles(self):
        data = {**BASE, "objects": [{**MARK, "material": "map"}],
                "materials": [{"id": "map", "layers": [{"pattern": "normal"}]}]}
        with self.assertRaisesRegex(ValueError, "UVs"):
            validate_scene(data, True)
        data["objects"][0]["type"] = "panel"
        validate_scene(data, True)
        data["materials"][0]["layers"] = [{"pattern": "noise", "bump": 0.01}] * 9
        with self.assertRaisesRegex(ValueError, "layers"):
            validate_scene(data, True)
        mesh = {"id": "sheet", "type": "mesh", "vertices": [[0, 0, 0], [1, 0, 0], [0, 0, 1]],
                "faces": [[0, 1, 2]], "material": "map"}
        data["objects"] = [mesh]
        data["materials"][0]["layers"] = [{"pattern": "image"}]
        with self.assertRaisesRegex(ValueError, "UVs"):
            validate_scene(data, True)
        for coords in ([[0, 0]], [[0, 0], [1, 0], [0, 10001]], [[0, 0], [1, 0], [1, 1, 1]]):
            mesh["uv"] = coords
            with self.assertRaisesRegex(ValueError, "uv"):
                validate_scene(data, True)
        mesh["uv"] = [[0, 0], [1, 0], [0, 1]]
        validate_scene(data, True)
        data["materials"][0]["layers"][0]["path"] = "external.png"
        with self.assertRaisesRegex(ValueError, "unsupported field 'path'"):
            validate_scene(data, True)

    def test_batch_preflight_reports_the_bad_shot_without_blender(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "shots.json"

            def check():
                return subprocess.run([sys.executable, "-I", "-S", str(BRIDGE / "scene_spec.py"), str(file)],
                                      text=True, capture_output=True, timeout=10)

            art = {**BASE, "objects": [{**MARK, "type": "panel", "material": "photo"}],
                   "materials": [{"id": "photo", "layers": [{"pattern": "image"}]}]}
            batch = [{"id": "intro", "scene": BASE}, {"id": "closer", "scene": art, "has_image": True}]
            file.write_text(json.dumps(batch))
            run = check()
            self.assertEqual((run.returncode, run.stdout, run.stderr), (0, "", ""))
            del batch[1]["has_image"]
            file.write_text(json.dumps(batch))
            run = check()
            self.assertEqual(run.returncode, 1)
            self.assertIn("closer", run.stderr)
            self.assertIn("materials[photo].layers[0]", run.stderr)
            self.assertIn("attach an image", run.stderr)
            self.assertNotIn("Traceback", run.stderr)
            file.write_text("not JSON")
            run = check()
            self.assertEqual(run.returncode, 1)
            self.assertNotIn("Traceback", run.stderr)

    @unittest.skipUnless(scene_cache.fcntl, "needs POSIX directory locks")
    def test_checkpoints_are_scoped_and_skip_active_runs(self):
        cfg = {"cache_id": "shot-1", "quality": "preview"}
        runtime = {"raster": [224, 126, 8, 3]}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            asset = folder / "art.png"
            out = folder / "take.mp4"
            asset.write_bytes(b"red")
            old = scene_cache.identity(cfg, runtime, [asset])
            asset.write_bytes(b"ink")
            self.assertNotEqual(old, scene_cache.identity(cfg, runtime, [asset]))
            with scene_cache.checkpoint(out, cfg, runtime, [], tmp) as a:
                with scene_cache.checkpoint(out, cfg, runtime, [], tmp) as b:
                    self.assertNotEqual(a.folder, b.folder)
                    self.assertTrue((a.folder / "frames").exists())
                self.assertFalse(b.folder.exists())
            self.assertFalse(a.folder.exists())
            with mock.patch.object(scene_cache, "KEEP_BYTES", 512):
                with scene_cache.checkpoint(out, cfg, runtime, [], tmp) as huge:
                    self.assertIsNone(huge.journal)


@unittest.skipUnless(os.access(BLENDER, os.X_OK) and FFMPEG and FFPROBE, "needs Blender 5.1+, FFmpeg and ffprobe")
class CyclesBridge(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="crimson-directed-")
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name).resolve()

    def render(self, scene, *, error=False, suffix="png", save=False, ffmpeg=FFMPEG, **cfg):
        config = self.temp / "directed.json"
        config.write_text(json.dumps({"width": 224, "height": 126, "fps": 24, "frames": 3, "samples": 3,
                                      "scene": scene, "quality": "draft", **cfg}))
        out = self.temp / f"take.{suffix}"
        cmd = [BLENDER, "-b", "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
               "--python", str(BRIDGE / "render_scene.py"), "--", "--config", str(config), "--out", str(out)]
        if save:
            cmd += ["--save-blend", str(self.temp / "take.blend")]
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                             env={**os.environ, "CRIMSON_BLENDER_DEVICE": "CPU", "FFMPEG_BIN": ffmpeg})
        reports = [line[13:] for line in run.stdout.splitlines() if line.startswith("CRIMSON_JSON:")]
        self.assertEqual((run.returncode, len(reports)), (int(error), 1), run.stdout[-2000:] + run.stderr[-1000:])
        report = json.loads(reports[0])
        self.assertEqual(report["ok"], not error, report)
        if not error:
            self.assertEqual((report["device"], report["engine"]), ("CPU", "CYCLES"))
            self.assertGreater(out.stat().st_size, 0)
        return report

    def inspect_saved(self, path, checks):
        run = subprocess.run([BLENDER, "-b", "--disable-autoexec", path, "--python-exit-code", "1",
                              "--python-expr", checks], text=True, capture_output=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stdout[-1500:] + run.stderr[-1200:])

    def test_motion_and_linked_meshes_survive_editable_save(self):
        spec = {
            "version": 1, "seed": 7,
            "objects": [{"id": "rig", "type": "group", "position": [-1, 0, 1],
                         "keys": [{"t": 1, "position": [1, 0, 1]}]},
                        {"id": "mark", "type": "sphere", "parent": "rig", "material": "ink"},
                        {"id": "copy", "type": "instance", "source": "mark", "position": [0, 0, -3]}],
            "materials": [{"id": "ink", "shader": "unlit", "color": "#ff1200",
                           "keys": [{"t": 1, "color": "#0ad4ff", "strength": 1.25}]}],
            "lights": [{"id": "sun", "type": "sun", "position": [1, -3, 4], "keys": [{"t": 1, "power": 8}]}],
            "camera": {**CAMERA, "lens": 50, "aperture": 4, "focus": 6,
                       "keys": [{"t": 1, "lens": 55, "aperture": 8, "focus": 6.5}]},
            "finish": {"tone": "standard"},
        }
        report = self.render(spec, save=True, suffix="mp4")
        self.assertEqual((report["width"], report["height"], report["frames"]), (224, 126, 3))
        clip = self.temp / "take.mp4"
        rgb = subprocess.check_output([FFMPEG, "-v", "error", "-i", str(clip), "-f", "rawvideo",
                                       "-pix_fmt", "rgb24", "-"])
        size = 224 * 126 * 3
        self.assertEqual(len(rgb), size * 3)
        red = [i % 224 for i, x in enumerate(rgb[:size:3]) if x > 180]
        blue = [i % 224 for i, x in enumerate(rgb[size*2+2::3]) if x > 180]
        self.assertGreater(len(red), 400)
        self.assertGreater(len(blue), 400)
        self.assertLess(max(red), 112)
        self.assertGreater(min(blue), 112)
        # Inspect Blender data on the saved shot, including properties the pixels cannot prove.
        inspect = """
import bpy, json
s = bpy.context.scene
s.frame_set(s.frame_end)
assert s.objects["mark"].data == s.objects["copy"].data
assert s.objects["mark"].parent == s.objects["rig"]
assert s.objects["rig"].location.x == 1
assert s.objects["sun"].data.energy == 8
assert s.camera.data.lens == 55 and s.camera.data.dof.focus_distance == 6.5
assert s.camera.data.dof.aperture_fstop == 8
assert json.loads(s["crimson_scene"])["seed"] == 7
"""
        self.inspect_saved(report["blend"], inspect)

    def test_editable_physics_survives_out_of_order_cuts_and_rate_change(self):
        spec = {
            "version": 1, "seed": 55, "camera": {**CAMERA, "ortho": 4.7},
            "objects": [
                {"id": "carrier", "type": "group", "position": [-1.5, 0, 1.12],
                 "physics": {"gravity": 8, "velocity": [0.8, 0, 0], "ground": 0, "radius": 0.12,
                             "restitution": 0.5, "spin": [0, 90, 0]}},
                {"id": "bead", "parent": "carrier", "type": "sphere", "size": [0.24]*3, "material": "red"},
                {"id": "near", "type": "sphere", "position": [1.6, 0, 1.12120036], "size": [0.24]*3,
                 "physics": {"gravity": 8, "ground": 0, "restitution": 0.75}},
                {"id": "fold", "type": "mesh", "material": "blue", "position": [-2, 0, 0.1],
                 "vertices": [[-0.22, 0, -0.1], [0, -0.12, 0], [0.22, 0, -0.1]], "faces": [[0, 1, 2]]},
                {"id": "rain", "type": "instance", "position": [0, 0, 1.8], "source": "fold",
                 "repeat": {"count": 3, "offset": [0.55, 0, 0], "spin": [10, 15, 60], "variation": 0.4},
                 "physics": {"stagger": 0.075, "scatter": [0.3, 0.4, 0.5], "wind": [0.55, 0, 0],
                             "drag": 0.3, "mass": 0.14, "ground": 0, "flutter": [55, 55, 20],
                             "sway": [0.12, 0.04], "spin": [0, 0, -80], "restitution": 0}},
            ],
            "materials": [{"id": "red", "shader": "unlit", "color": "#ff0000"},
                          {"id": "blue", "shader": "unlit", "color": "#0000ff"}],
            "finish": {"tone": "standard", "denoise": False},
        }

        def inspect(frames, fps, elapsed, every):
            report = self.render(spec, save=True, frames=frames, fps=fps, elapsed_ms=elapsed, frame=every[0])
            result = self.temp / "poses.json"
            self.inspect_saved(report["blend"], f"""
import bpy, json
s = bpy.context.scene
root = s.objects["carrier"]
leaves = sorted([o for o in s.objects if o.name.startswith("rain")], key=lambda o:o.name)
assert len(leaves) == 3 and all(o.data == s.objects["fold"].data for o in leaves)
assert s.objects["bead"].parent == root
bodies = [root] + leaves
assert len(set(o.animation_data.action for o in bodies)) == len(bodies)
assert all(not o.animation_data.drivers for o in bodies)
# A second impact 0.3 ms after a grid sample must retain both distinct keys.
touch = 1 + (0.5003 - {elapsed / 1000!r}) * s.render.fps
s.frame_set(int(touch))
assert s.objects["near"].location.z > 0.121
s.frame_set(int(touch), subframe=touch % 1)
assert abs(s.objects["near"].location.z - 0.12) < 0.00001
values = []
for frame in {every!r}:
    s.frame_set(frame)
    values.append([v for o in bodies for row in o.matrix_world for v in row])
    assert root.location.z >= 0.11999
    for o in leaves:
        height = min((o.matrix_world @ vertex.co).z for vertex in o.data.vertices)
        assert height >= -0.00001, (o.name, frame, height)
        if frame == s.frame_end:
            assert abs(height) < 0.00001, (o.name, frame, height)
with open({str(result)!r}, "w") as f:
    json.dump(values, f)
""")
            return json.loads(result.read_bytes())

        # The later camera can be rendered first at a lower preview rate.
        close = inspect(9, 8, 500, [1, 9, 4, 2, 9, 1])
        self.assertEqual(close[0], close[-1])
        self.assertNotEqual(close[0], close[2])
        self.assertAlmostEqual(close[0][11], 0.12, places=5)
        spec["objects"].insert(0, {"id": "unrelated", "type": "group"})
        wide = inspect(37, 24, 0, [13, 37, 22, 16, 37, 13])
        for a, b in zip(close, wide):
            self.assertLess(max(abs(x-y) for x, y in zip(a, b)), 0.00001)

    def test_review_bounded_and_intentional(self):
        frame = {**BASE, "objects": [{**MARK, "position": [1.99, 0, 1], "material": "clay"}],
                 "materials": [{"id": "clay", "shader": "unlit", "color": "#ff4500"}],
                 "review": {"subject": "mark"}}
        check = self.render(frame, review=2, frames=1)["review"]
        self.assertEqual(len(check), 1)
        self.assertEqual(check[0]["changes"], {})
        self.assertGreater(check[0]["frames"][0]["black_fraction"], 0.5)
        self.assertIn("crushed shadows", " ".join(check[0]["frames"][0]["notes"]))
        self.assertGreater(check[0]["frames"][0]["bounds"][2], 1)
        frame["review"]["frame_subject"] = True
        corrected = self.render(frame, review=2, frames=1)["review"]
        self.assertEqual(len(corrected), 2)
        self.assertIn("shift", corrected[0]["changes"])
        self.assertLess(corrected[1]["frames"][0]["bounds"][2], 1)
        self.assertGreater(corrected[1]["frames"][0]["subject_hits"], 0)
        self.assertEqual(corrected[1]["changes"], {})
        self.assertNotIn("reverted", corrected[1])
        # A sensor shift cannot fix occlusion. Keep the original framing if
        # the camera still cannot see the subject on the verification pass.
        frame["objects"].append({"id": "wall", "type": "panel", "position": [0, -1, 1], "size": [8, 1, 4]})
        hidden = self.render(frame, review=2, frames=1, save=True)
        self.assertEqual(hidden["review"][1]["reverted"], ["shift"])
        self.inspect_saved(hidden["blend"], "import bpy\nassert bpy.context.scene.camera.data.shift_x == 0")

    def test_exposure_changes_only_after_explicit_opt_in(self):
        scene = {**BASE, "environment": {"color": "#191919"}, "finish": {"tone": "standard"},
                 "review": {"exposure": True}}
        inspect = self.render(scene, review=1, frames=1)["review"]
        self.assertEqual(len(inspect), 1)
        self.assertEqual(inspect[0]["changes"], {})
        self.assertAlmostEqual(inspect[0]["frames"][0]["p50"], 25 / 255, delta=2 / 255)
        corrected = self.render(scene, review=2, frames=1)["review"]
        self.assertEqual(corrected[0]["changes"], {"exposure": 1.0})
        self.assertNotIn("reverted", corrected[1])
        self.assertGreater(corrected[1]["frames"][0]["p95"], inspect[0]["frames"][0]["p95"])

    def test_grading_keeps_dark_detail_and_curves_do_not_trigger_false_crops(self):
        scene = {**BASE, "environment": {"color": "#242b31"},
                 "finish": {"tone": "standard", "contrast": 0.15, "ink": 0.2}}
        report = self.render(scene, frames=1, review=1)
        sample = report["review"][0]["frames"][0]
        self.assertGreater(sample["p50"], 0.05)
        self.assertLess(sample["black_fraction"], 0.15)
        balloon = json.loads((EXAMPLES / "crossing.json").read_text())
        checks = self.render(balloon, frames=3, samples=1, review=2)["review"]
        self.assertEqual(len(checks), 1)
        for sample in checks[0]["frames"]:
            self.assertLess(sample["bounds"][3], 1)
            self.assertGreater(sample["subject_hits"], 0)
            self.assertFalse(sample["notes"], sample)

    def test_continuous_material_motion_survives_a_cut(self):
        spec = {**BASE, "objects": [{**MARK, "material": "wash"}],
                "materials": [{"id": "wash", "shader": "unlit", "ease": "step",
                               "layers": [{"pattern": "noise", "flow": [2, 0, 0], "offset": [-1, 0, 0],
                                           "colors": ["#001122", "#1100dd"]}]}]}
        report = self.render(spec, elapsed_ms=1500, fps=12, frames=13, save=True)
        self.inspect_saved(report["blend"], """
import bpy
s = bpy.context.scene
assert s["crimson_elapsed_ms"] == 1500
location = next(n for n in bpy.data.materials["wash"].node_tree.nodes if n.type == "MAPPING").inputs["Location"]
for frame, expected in [(1, 2), (4, 2.5), (13, 4)]:
    s.frame_set(frame)
    assert abs(location.default_value.x - expected) < 0.001
""")

    def test_patch_taper_curved_array_and_final_depth(self):
        scene = {
            **BASE,
            "objects": [
                {"id": "fabric", "type": "patch", "material": "linen", "segments": 4,
                 "rows": [[[-0.3, 0, 1], [0.3, 0, 1]], [[-0.3, 0.2, 1.4], [0.3, 0, 1.5]]],
                 "repeat": {"count": 3, "along": [[0, 0, 0], [0.5, 0, 0.2], [1, 0, 0]]}},
                {"id": "stem", "type": "tube", "points": [[0, 0, 0], [0, 0, 1]], "radii": [1, 0.35]},
                {"id": "petal", "type": "mesh", "vertices": [[0, 0, 0], [0.2, 0.1, 0], [0.2, -0.1, 0]],
                 "faces": [[0, 1, 2]], "repeat": {"count": 4, "turn": [0, 0, 90]}},
                {"id": "spindle", "type": "lathe", "segments": 12, "profile_steps": 2,
                 "profile": [[0, 0], [0.1, 0.1], [0, 0.2]]},
                {"id": "urn", "type": "lathe", "segments": 12, "profile_steps": 4,
                 "profile": [[0.12, 0], [0.21, 0.16], [0.08, 0.33]]}],
            "materials": [{"id": "linen", "translucency": 0.4,
                           "layers": [{"pattern": "noise", "space": "uv", "range": [0.3, 0.7],
                                       "metallic": [0.2, 1], "roughness": [0.7, 0.15]}]}],
            "environment": {"color": "#f4dcc0"},
        }
        result = self.render(scene, quality="final", frames=1, save=True)
        self.assertEqual((self.temp / "take.png").read_bytes()[24], 16)
        self.inspect_saved(result["blend"], """
import bpy
s = bpy.context.scene
patch = s.objects["fabric"].data
assert len(patch.vertices) == 25 and len(patch.uv_layers) == 1
positions = sorted(tuple(round(x, 4) for x in obj.matrix_world.translation) for obj in s.objects if obj.data == patch)
assert positions == [(0,0,0), (0.5,0,0.2), (1,0,0)]
assert len(s.objects["urn"].data.vertices) == 108
petals = [o for o in s.objects if o.data == s.objects["petal"].data]
positions = [o.matrix_world @ o.data.vertices[1].co for o in petals]
assert len(petals) == 4 and len({(round(p.x, 2), round(p.y, 2)) for p in positions}) == 4
spindle = s.objects["spindle"].data
assert len(spindle.vertices) == 38 and all(f.area > 0 for f in spindle.polygons)
assert sum(len(f.vertices) == 3 for f in spindle.polygons) == 24
assert len(spindle.vertices) - len(spindle.edges) + len(spindle.polygons) == 2
assert abs(s.objects["stem"].data.splines[0].bezier_points[1].radius - 0.35) < 0.001
""")

    @unittest.skipUnless(scene_cache.fcntl and shutil.which("false"), "needs POSIX directory locks")
    def test_interrupted_export_recovers_only_complete_matching_frames(self):
        cfg = {"cache_id": "project--shot-7", "suffix": "mp4"}
        cache = self.temp / ".crimson-cycles"
        # Real first render with deliberately failed encoding.
        failed = self.render(BASE, **cfg, ffmpeg=shutil.which("false"), error=True)
        self.assertIn("ffmpeg", failed["error"])
        self.assertFalse((self.temp / "take.mp4").exists())
        frame = next(cache.glob("*/f000002.png"))
        frame.write_bytes(frame.read_bytes()[:80])
        report = self.render(BASE, **cfg)
        self.assertEqual(report["resumed_frames"], 1)
        self.assertFalse(cache.exists())
        # A full but obsolete job may not affect the next version of the shot.
        self.render(BASE, **cfg, ffmpeg=shutil.which("false"), error=True)
        report = self.render({**BASE, "seed": 32}, **cfg)
        self.assertEqual(report["resumed_frames"], 0)
        self.assertFalse(cache.exists())

    def test_layers_lights_finishing_and_artwork(self):
        artwork = self.temp / "texture.png"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x48", "-frames:v", "1",
                        str(artwork)], check=True)
        spec = {
            **BASE,
            "objects": [{**MARK, "type": "sphere", "material": "map", "displace": {"height": 0.04}},
                        {"id": "back", "type": "panel", "position": [0, 2, 1], "size": [5, 1, 3], "material": "art"},
                        {"id": "ridge", "type": "terrain", "material": "toon", "size": [7, 7, 0.12], "segments": 18},
                        {"id": "title", "type": "text", "body": "Ink", "height": 0.3, "position": [-1, 0, 1]},
                        {"id": "arc", "type": "tube", "material": "wash", "points": [[-1, 1, 0], [0, 0, 2], [1, 1, 0]]}],
            "materials": [{"id": "map", "alpha": 0.92, "transmission": 0.8, "coat": 0.7,
                           "layers": [{"pattern": "normal"}, {"pattern": "rings", "bump": 0.05},
                                      {"pattern": "ambient", "roughness": [0.15, 0.4]}]},
                          {"id": "art", "shader": "unlit", "layers": [{"pattern": "image"}]},
                          {"id": "toon", "shader": "toon", "color": "#98d5a2"},
                          {"id": "wash", "shader": "diffuse", "color": "#722dde"}],
            "environment": {"sky": {"elevation": 17, "rotation": 56}, "fog": {"density": 0.001}},
            "camera": {**CAMERA, "shake": 0.02, "roll": 1.2, "aperture": 4},
            "lights": [{"id": "key", "type": "spot", "position": [2, -3, 1], "target": [0, 0, 1]},
                       {"id": "lamp", "type": "point", "position": [1, -1, 2]},
                       {"id": "silk", "type": "area", "position": [-2, -2, 3], "size": [1, 3]}],
            "finish": {"shutter": 90, "grain": 0.1, "ink": 0.02, "paint": 2, "distortion": 0.009,
                       "bloom": 0.1, "palette": ["#332251", "#d73816", "#71b2d3", "#eeeeac"]},
        }
        self.render(spec, image_path=str(artwork), samples=4, quality="custom")
        pixels = subprocess.check_output([FFMPEG, "-v", "error", "-i", str(self.temp / "take.png"), "-f",
                                          "rawvideo", "-pix_fmt", "gray", "-"])
        self.assertGreater(max(pixels) - min(pixels), 60)

    def test_directed_mesh_uvs_follow_the_attachment_and_pack_both_roles(self):
        artwork = self.temp / "red-and-blue.png"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i",
                        "color=red:s=64x48,drawbox=x=32:y=0:w=32:h=48:color=blue:t=fill",
                        "-frames:v", "1", str(artwork)], check=True)
        spec = {
            **BASE,
            "camera": {**CAMERA, "ortho": 2.2},
            "objects": [
                {"id": "sheet", "type": "mesh", "material": "ink",
                 "vertices": [[-1, 0, 0.5], [1, 0, 0.5], [1, 0, 1.5], [-1, 0, 1.5]],
                 "faces": [[0, 1, 2], [0, 2, 3]], "uv": [[1, 0], [0, 0], [0, 1], [1, 1]]},
                {"id": "relief", "type": "instance", "source": "sheet", "position": [4, 0, 0], "material": "bump"}],
            "materials": [
                {"id": "ink", "shader": "unlit", "layers": [{"pattern": "image", "wrap": "repeat"}]},
                {"id": "bump", "layers": [{"pattern": "normal", "wrap": "mirror", "strength": 0.6}]}],
            "finish": {"tone": "standard", "denoise": False},
        }
        result = self.render(spec, frames=1, save=True, image_path=str(artwork))
        pixels = subprocess.check_output([FFMPEG, "-v", "error", "-i", str(self.temp / "take.png"), "-f",
                                          "rawvideo", "-pix_fmt", "rgb24", "-"])
        # Reversed UVs put the right (blue) half of the attached image on the left triangle.
        left, right = (3 * (224 * 63 + x) for x in (56, 168))
        self.assertGreater(pixels[left+2], 220)
        self.assertGreater(pixels[right], 220)
        artwork.unlink()
        self.inspect_saved(result["blend"], """
import bpy
for name, wrap in [("ink", "REPEAT"), ("bump", "MIRROR")]:
    tex = next(n for n in bpy.data.materials[name].node_tree.nodes if n.type == "TEX_IMAGE")
    assert tex.extension == wrap
    assert tex.image.packed_file and tex.image.size[0] == 64
    assert (tex.image.colorspace_settings.name == "Non-Color") == (name == "bump")
""")

    def test_cli_recovery_attaches_only_a_complete_matching_take(self):
        binary = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" /
                      ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()
        if not binary.is_file():
            self.skipTest("Build Crimson or set CRIMSON_BIN")
        env = {**os.environ, "CRIMSON_HOME": str(self.temp), "CRIMSON_ROOT": str(ROOT),
               "CRIMSON_BLENDER_DEVICE": "CPU", "CRIMSON_NO_UPDATE_CHECK": "1"}

        def cli(*args, reject=None):
            result = subprocess.run([binary, *args], env=env, capture_output=True, text=True, timeout=120)
            if reject:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(reject, result.stderr + result.stdout)
            else:
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            return result.stdout

        scene = self.temp / "input.json"
        scene.write_text(json.dumps(BASE))
        cli("init", "A short film", "--empty", "--id", "study", "--size", "640x360", "--fps", "24")
        cli("direction", "study", "--local", "--quality", "custom", "--samples", "1",
            "--long-edge", "128", "--fps", "2", "--review", "0")
        cli("shot", "add", "study", "--id", "hall", "--name", "Hall", "--kind", "blender_3d",
            "--scene", scene, "--duration-ms", "1000")
        project = self.temp / "projects/study/project.json"
        before = project.read_bytes()
        cli("render", "study", "--shot", "hall", "--budget", "0")
        shot = json.loads(project.read_bytes())["shots"][0]
        movie = Path(shot["video_path"])
        config = movie.with_suffix(".json")
        settings = json.loads(config.read_bytes())
        self.assertEqual(settings["frames"], 2)
        self.assertTrue(movie.with_suffix(".blend").is_file())
        # The child finished but its parent never saved the new media.
        project.write_bytes(before)
        recover = ("scene", "study", "hall", "--recover")
        cli(*recover, "../" + movie.name, reject="by file name")
        cli(*recover, movie.name, "--continue", reject="separately")
        config.write_text(json.dumps({**settings, "samples": 2}))
        cli(*recover, movie.name, reject="different scene")
        config.write_text(json.dumps(settings))
        complete = movie.read_bytes()
        movie.write_bytes(complete[:len(complete) // 2])
        cli(*recover, movie.name, reject="incomplete")
        self.assertEqual(project.read_bytes(), before)
        movie.write_bytes(complete)
        saved = json.loads(cli(*recover, movie.name))
        self.assertIn("recovered 2 verified frames", saved["render_notes"])
        self.assertEqual(saved["video_path"], str(movie))
        self.assertEqual(json.loads(cli("render", "study", "--dry-run"))["queue"], [])
        first = project.read_bytes()
        self.assertEqual(json.loads(cli(*recover, movie.name)), saved)
        self.assertEqual(project.read_bytes(), first)

    def test_invalid_request_does_not_replace_media(self):
        take = self.temp / "take.png"
        take.write_bytes(b"previous take")
        error = self.render({**BASE, "objects": [{**MARK, "script": "/private/new"}]}, error=True)
        self.assertIn("unsupported field 'script'", error["error"])
        self.assertEqual(take.read_bytes(), b"previous take")


if __name__ == "__main__":
    unittest.main()
