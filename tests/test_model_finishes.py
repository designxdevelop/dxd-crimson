"""A local material on one imported panel, through Crimson to a CPU movie."""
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
    from .stand_in import isolated_home
    from .test_studio import studio
    from .test_baku_models import PROP, STAGE, baku, board_glb
else:
    from stand_in import isolated_home
    from test_studio import studio
    from test_baku_models import PROP, STAGE, baku, board_glb


INK = "Private print run"
COAT = {"slot": 1, "material": "lacquer"}
FRAME_BYTES = 320 * 180 * 3


def two_slot_board(path):
    """Keep the fixture's geometry and embedded artwork. Both slots have the same label."""
    board_glb(path)
    raw = path.read_bytes()
    end = 20 + struct.unpack_from("<I", raw, 12)[0]
    plan = json.loads(raw[20:end])
    plan["materials"] = [dict(plan["materials"][0], name=INK)] * 2
    plan["meshes"][1]["primitives"][0]["material"] = 1
    header = json.dumps(plan).encode()
    header += b" " * (-len(header) % 4)
    payload = struct.pack("<I4s", len(header), b"JSON") + header + raw[end:]
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 12 + len(payload)) + payload)


@unittest.skipUnless(baku.BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
class ModelFinishes(unittest.TestCase):
    def setUp(self):
        # Baku's local socket path includes HOME and must fit in 100 bytes.
        work = tempfile.TemporaryDirectory(prefix="crimson-finish-", dir="/tmp" if os.name == "posix" else None)
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.env = dict(isolated_home(self.home), PATH=os.environ["PATH"], CRIMSON_ROOT=str(baku.ROOT),
                        CRIMSON_NO_UPDATE_CHECK="1", BAKU_BIN=baku.BA, BAKU_GPU="0")
        self.project = self.home / "projects" / "print"
        self.manifest = self.project / "project.json"
        self.source = self.home / "panel.glb"
        two_slot_board(self.source)
        self.raw = self.source.read_bytes()
        self.cli("init", "Print", "--id", "print", "--empty", "--size", "320x180", "--fps", "24")
        self.cli("direction", "print", "--local", "--quality", "draft")
        self.catalog = json.loads(self.cli("prop", "print", "board", "--file", self.source, "--json"))

    def cli(self, *args, error=None):
        run = subprocess.run([baku.BIN, *args], env=self.env, cwd=self.home,
                             capture_output=True, text=True, timeout=180 if args[0] == "render" else 30)
        self.assertEqual(run.returncode, int(error is not None), (args, run.stdout[-1000:], run.stderr[-1000:]))
        if error:
            self.assertIn(error, (run.stdout + run.stderr).lower())
        return run.stdout

    def add_shot(self, error=None, **finish):
        left = {**PROP, "ease": "linear", "position": [-1, 0, .1], "keys": [{"t": 1, "position": [-1, 0, .4]}]}
        right = {**PROP, "id": "copy", "ease": "linear", "position": [1, 0, .4],
                 "keys": [{"t": 1, "position": [1, 0, .1]}], **finish}
        scene = {**STAGE, "objects": [left, right],
                 "materials": [{"id": "lacquer", "type": "unlit", "color": "#00ff22"}]}
        path = self.home / "scene.json"
        path.write_text(json.dumps(scene))
        self.cli("shot", "add", "print", "--id", "pair", "--name", "Panels", "--kind", "baku_3d",
                 "--duration-ms", "500", "--scene", path, error=error)
        return scene

    def test_slot_numbers_are_public_but_imported_labels_stay_local(self):
        self.assertEqual(self.catalog["board"]["slots"], [0, 1])
        self.assertEqual(self.catalog["board"]["slotNames"], [INK, INK])
        prompt = json.loads(self.cli("plan", "print", "--local", "--brief", "Display the panels",
                                     "--target", "8", "--request"))["prompt"]
        self.assertIn('"slots":[0,1]', prompt)
        self.assertNotIn(INK, prompt)

    def test_material_editor_protects_other_panels_and_uses_the_local_catalog(self):
        self.add_shot()
        endpoint = "/api/projects/print/shots/pair/materials"
        with studio(self.env, baku.BIN) as request:
            before = request("GET", endpoint)
            slots = [row for row in before["entries"] if row.get("model") == "copy"]
            self.assertEqual([row["slot"] for row in slots], [0, 1])
            self.assertEqual([row["imported"] for row in slots], [INK, INK])
            old = self.manifest.read_bytes()
            slots[1].update(slot=4, texture="scan:shore")
            request("POST", endpoint, before, status=400)
            self.assertEqual(self.manifest.read_bytes(), old)
            slots[1]["slot"] = 1
            request("POST", endpoint, before)
            request("POST", endpoint, before, status=409)
            saved = request("GET", endpoint)
            edited, = (row for row in saved["entries"] if row.get("texture") == "scan:shore")
            self.assertEqual(edited["part_name"], INK)
            self.assertEqual(edited["usage"], "copy · slot 1")
            self.assertEqual([row.get("slot") for row in saved["entries"] if row.get("model") == "copy"], [0])
            self.assertNotIn(INK, self.cli("cinemify", "print", "--request"))

    def test_invalid_finish_does_not_change_the_project(self):
        before = self.manifest.read_bytes()
        # Exercise the native fallback as well as the optional Node validator.
        for root in (self.home, baku.ROOT):
            with self.subTest(root=root):
                self.env["CRIMSON_ROOT"] = str(root)
                self.add_shot(error="slot", finishes=[{**COAT, "slot": 2}])
                self.add_shot(error="slot", finishes=[COAT, COAT])
                self.add_shot(error="material", finishes=[COAT], material="lacquer")
                self.add_shot(error="material", finishes=[{**COAT, "material": "missing"}])
                self.assertEqual(self.manifest.read_bytes(), before)

    def check_panels(self, rgb, left_bottom, right_bottom):
        # Orthographic camera at 80 px/m. The 40px upper panel is upside down,
        # so the two ink colours are reversed there on the unmodified copy.
        def pixel(x, y):
            index = 3 * (320 * y + x)
            return rgb[index:index + 3]

        def colour(x, y, channel):
            values = pixel(x, y)
            self.assertGreater(values[channel] - max(values[:channel] + values[channel + 1:]), 70,
                               (x, y, tuple(values)))

        red, green, blue = 0, 1, 2
        for x, bottom in [(80, left_bottom), (240, right_bottom)]:
            colour(x - 30, bottom - 40, red)
            colour(x + 30, bottom - 40, blue)
            # Check the moving edge against the white background.
            colour(x - 30, bottom - 4, red)
            self.assertGreater(min(pixel(x - 30, bottom + 4)), 210)
        colour(50, left_bottom - 100, blue)
        colour(110, left_bottom - 100, red)
        colour(210, right_bottom - 100, green)
        colour(270, right_bottom - 100, green)

    @unittest.skipUnless(os.access(baku.BA, os.X_OK) and shutil.which("ffmpeg") and shutil.which("ffprobe"),
                         "needs Baku, ffmpeg and ffprobe")
    def test_only_one_panel_gets_lacquer_in_motion_and_after_reopening(self):
        scene = self.add_shot(finishes=[COAT])
        self.assertEqual(self.source.read_bytes(), self.raw)
        self.source.unlink()
        render = ("render", "print", "--shot", "pair", "--budget", "0")
        plan = json.loads(self.cli(*render, "--dry-run"))
        self.assertEqual(plan["estimated_cents"], 0)
        self.assertEqual(plan["queue"][0]["frames"], 4)
        self.cli(*render)
        project = json.loads(self.manifest.read_text())
        shot, = project["shots"]
        self.assertIn("Baku devices · CPU.", shot["render_notes"])
        asset = self.project / "assets" / project["props"][0]["file"]
        self.assertEqual(asset.read_bytes(), self.raw)
        self.assertEqual(json.loads(self.cli("scene", "print", "pair")), scene)

        def pixels(path, count):
            raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo",
                                           "-pix_fmt", "rgb24", "-"], timeout=20)
            self.assertEqual(len(raw), FRAME_BYTES * count)
            return raw

        movie = pixels(shot["video_path"], 4)
        # A 0.3 m rise and fall over three intervals moves each edge 8 px/frame.
        for i in range(4):
            with self.subTest(frame=i + 1):
                self.check_panels(movie[i * FRAME_BYTES:(i + 1) * FRAME_BYTES], 162 - 8 * i, 138 + 8 * i)

        # A fresh worker must recover the packed print and the local finish
        # without access to either GLB or the original worker's image cache.
        asset.unlink()
        self.assertEqual(list(self.project.rglob("*.glb")), [])
        session = "crimson-finish-" + uuid.uuid4().hex[:12]

        def ba(*args):
            run = subprocess.run([baku.BA, "--session", session, *args], env=self.env,
                                 capture_output=True, text=True, timeout=90)
            self.assertEqual(run.returncode, 0, run.stdout[-1000:] + run.stderr[-1000:])
            return json.loads(run.stdout)

        self.addCleanup(ba, "--no-start", "session.shutdown")
        ba("session.open", "--path", shot["blend_path"])
        still = self.home / "reopened.png"
        info = ba("render.frame", "--frame", "4", "--device", "CPU", "--path", still, "--attach", "none")
        self.assertEqual(info["device"], "CPU")
        self.check_panels(pixels(still, 1), 138, 162)


if __name__ == "__main__":
    unittest.main()
