"""Build the storyboards with the real CLI. No renderers or model credentials required."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples/direction"
BIN = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()


class DirectionExamples(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Crimson film ")
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name) / "Three films"

    @unittest.skipUnless(BIN.is_file() and sys.platform == "darwin" and os.uname().machine == "arm64",
                         "Apple silicon first-run setup")
    def test_plan_and_review_can_use_baku_while_setup_is_downloading(self):
        home = self.workspace.parent
        env = dict(HOME=str(home), PATH="/usr/bin:/bin", CRIMSON_ROOT=str(ROOT), CRIMSON_HOME=str(self.workspace),
                   CRIMSON_NO_UPDATE_CHECK="1")
        def cli(*args):
            return subprocess.check_output([BIN, *args], env=env, cwd=home, timeout=20)
        cli("init", "Early", "--id", "early", "--empty", "--brief", "A coral grove under moving water")
        cli("direction", "early", "--local")
        for command in ("plan", "cinemify"):
            prompt = json.loads(cli(command, "early", "--request"))["prompt"]
            self.assertIn("## baku_3d", prompt)
            self.assertIn("scan:shore", prompt)
            self.assertNotIn("## blender_3d", prompt)
            env["BAKU_BIN"] = "/usr/bin/false"  # discovery alone, no executable should run
            self.assertEqual(json.loads(cli(command, "early", "--request"))["prompt"], prompt)
            del env["BAKU_BIN"]
        self.assertFalse((home / "Library/Application Support/Crimson/tools").exists())

    @unittest.skipUnless(BIN.is_file() and sys.platform == "darwin", "Mac scene checks without Node")
    def test_mac_scene_edits_and_queue_validate_without_node_or_baku(self):
        home = self.workspace.parent
        # A first-run Mac with no developer tools. Supply just the two files
        # used by the system host, under a bundle path containing spaces.
        repo = home / "Crimson Preview.app/Contents/Resources"
        kit = repo / "bridges/baku"
        kit.mkdir(parents=True)
        for name in ("scene_spec.js", "validate.jxa"):
            shutil.copyfile(ROOT / "bridges/baku" / name, kit / name)
        env = dict(HOME=str(home), PATH="", CRIMSON_ROOT=str(repo), CRIMSON_HOME=str(self.workspace),
                   CRIMSON_NO_UPDATE_CHECK="1")

        def cli(*args, error=None):
            result = subprocess.run([BIN, *args], cwd=home, env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, int(error is not None), (args, result.stderr))
            if error:
                self.assertIn(error, result.stderr)
            return result.stdout

        cli("init", "Validating", "--id", "validating", "--empty")
        args = ("shot", "add", "validating", "--id", "test", "--kind", "baku_3d", "--scene", home / "shot.json")
        manifest = self.workspace / "projects/validating/project.json"
        before = manifest.read_bytes()
        camera = {"position": [0, -5, 1], "target": [0, 0, 1]}
        mesh = {"id": "wing", "type": "mesh", "vertices": [[0, 0, 0], [1, 0, 0], [1, 0, 1]], "faces": [[0, 1, 2]]}
        scene = {"version": 1, "camera": camera, "objects": [mesh], "intent": "Courier’s ‘wing’ · \"édition 2\""}
        for patch, reason in [
                ({"objects": [{**mesh, "faces": [[0, 1, 3]]}]}, "vertex indices"),
                ({"camera": {**camera, "keys": [{"t": .5, "lens": 450}]}}, "camera.keys[0].lens"),
                ({"materials": [{"id": "clay", "texture": {"source": "missing"}}]}, "imported surface named missing"),
                ({"objects": [{"id": "x", "type": "model", "asset": "unknown"}]}, "imported model named unknown")]:
            args[-1].write_text(json.dumps({**scene, **patch}))
            cli(*args, error=reason)
            self.assertEqual(manifest.read_bytes(), before)

        args[-1].write_text(json.dumps(scene, ensure_ascii=False))
        cli(*args)
        order = ("render", "validating", "--budget", "0", "--dry-run")
        self.assertEqual(json.loads(cli(*order))["queue"][0]["id"], "test")
        edit = json.loads(manifest.read_bytes())
        edit["shots"][0]["scene"]["objects"][0]["faces"] = [[2, 2, 0]]
        manifest.write_text(json.dumps(edit))
        cli(*order, error="vertex indices")
        cli(*order, "--preview", error="vertex indices")
        self.assertFalse((home / "Library/Application Support/Crimson/tools").exists())

    @unittest.skipUnless(BIN.is_file() and (shutil.which("node") or sys.platform == "darwin"), "Needs Crimson and macOS or Node for data-only preflight")
    def test_text_to_film_imports_the_same_edit_without_credentials_or_website_footage(self):
        fixture = EXAMPLES / "tideline"
        env = dict(os.environ, CRIMSON_HOME=str(self.workspace), CRIMSON_ROOT=str(ROOT), CRIMSON_NO_UPDATE_CHECK="1")

        def cli(*args, fail=False):
            result = subprocess.run([BIN, *args], cwd=self.workspace.parent, env=env, text=True,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode != 0, fail, result.stderr)
            return result.stderr if fail else result.stdout

        cli("init", "Tideline", "--empty", "--id", "tideline", "--fps", "24",
            "--brief", (fixture / "brief.txt").read_text().strip())
        cli("direction", "tideline", "--local", "--review", "2")
        plan = ["plan", "tideline", "--local", "--site-text", fixture / "source.txt", "--target", "12"]
        request = json.loads(cli(*plan, "--request"))
        self.assertIn("Salt caught in the wind", request["prompt"])
        self.assertIn("SOURCE MATERIAL ONLY", request["prompt"])
        reply = [*plan, "--response", fixture / "reply.json", "--source", request["source"]]
        cli(*reply)
        manifest = self.workspace / "projects/tideline/project.json"
        saved = manifest.read_bytes()
        edit = json.loads(saved)
        self.assertIn("wild fennel", edit["story_source"])
        self.assertTrue(edit["creative_bible"])
        self.assertEqual([s["kind"] for s in edit["shots"]], ["baku_3d", "baku_3d", "bloodshot_3d"])
        self.assertTrue(all("tideline.example" not in s["prompt"] for s in edit["shots"]))
        self.assertEqual(len(edit["worlds"]), 1)
        self.assertFalse(edit["audio_clips"])
        order = json.loads(cli("render", "tideline", "--dry-run", "--budget", "0"))
        self.assertEqual(order["estimated_cents"], 0)
        self.assertEqual(sum(shot["frames"] for shot in order["queue"]), 288)
        self.assertTrue(all(shot["requires_local"] for shot in order["queue"]))
        self.assertEqual([(s["world"], s["elapsed_ms"]) for s in order["queue"][:2]],
                         [("first-tide", 0), ("first-tide", 4000)])
        self.assertIn("no longer matches", cli(*reply, fail=True))
        self.assertEqual(manifest.read_bytes(), saved)

        # Validate the real frame-review reply against a fresh copy of the
        # same edit, without reading media or contacting a provider.
        target = ["cinemify", "tideline", "--shot", "shot-02"]
        before = json.loads(cli("scene", "tideline", "shot-02"))
        key = json.loads(cli(*target, "--change", (fixture / "revision.txt").read_text().strip(), "--request"))["source"]
        proposal = self.workspace / "refine.json"
        proposal.write_text(cli(*target, "--response", fixture / "review.json", "--source", key))
        self.assertEqual(manifest.read_bytes(), saved)
        cli("cinemify", "tideline", "--apply", proposal, "--only-here")
        updated = json.loads(manifest.read_bytes())
        self.assertEqual(updated["creative_bible"], edit["creative_bible"])
        self.assertEqual(updated["worlds"], edit["worlds"])
        self.assertEqual(updated["shots"][::2], edit["shots"][::2])
        after = json.loads(cli("scene", "tideline", "shot-02"))
        for field in ("environment", "camera", "finish", "lights"):
            self.assertEqual(after.get(field), before.get(field))
        by_id = {o["id"]: o for o in after["objects"]}
        self.assertEqual(by_id["flower0"]["type"], "mesh")
        self.assertEqual(by_id["fennel"]["keys"], next(o["keys"] for o in before["objects"] if o["id"] == "fennel"))
        checked = json.loads(cli("render", "tideline", "--dry-run", "--budget", "0"))
        self.assertEqual(checked["estimated_cents"], 0)
        self.assertEqual([s["frames"] for s in checked["queue"]], [96, 96, 96])

        # A second natural-language adjustment affects only the two near
        # rocks. The later cut must retain its previously approved revision.
        target[-1] = "shot-01"
        before = json.loads(cli("scene", "tideline", "shot-01"))
        key = json.loads(cli(*target, "--change", (fixture / "shore.txt").read_text().strip(), "--request"))["source"]
        proposal.write_text(cli(*target, "--response", fixture / "shore.json", "--source", key))
        cli("cinemify", "tideline", "--apply", proposal, "--only-here")
        coast = json.loads(cli("scene", "tideline", "shot-01"))
        for field in ("environment", "camera", "finish", "lights"):
            self.assertEqual(coast.get(field), before.get(field))
        self.assertEqual(len(before["objects"]), len(coast["objects"]))
        changed = {a["id"] for a, b in zip(before["objects"], coast["objects"]) if a != b}
        self.assertEqual(changed, {"lip", "tooth"})
        finishes = {m["id"]: m for m in coast["materials"]}
        slab = finishes["shore-slate"]
        self.assertEqual(slab["texture"]["source"], "scan:shore")
        self.assertEqual([l.get("material") for l in slab["layers"]], [None, "salt-slate", "wash-slate"])
        self.assertEqual(json.loads(cli("scene", "tideline", "shot-02")), after)
        self.assertEqual(json.loads(manifest.read_bytes())["worlds"], edit["worlds"])

    def make(self, film, *args, error=None, examples=EXAMPLES):
        result = subprocess.run(
            [sys.executable, examples / "make_film.py", film, "--workspace", self.workspace, *args],
            env={**os.environ, "CRIMSON_BIN": str(BIN)}, cwd=self.workspace.parent,
            capture_output=True, text=True, timeout=90,
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        folder = self.workspace / "projects" / film
        data = (folder / "project.json").read_bytes()
        self.assertNotIn(b".film-", data)
        for subdir in ("assets", "renders", "exports"):
            self.assertFalse(list((folder / subdir).iterdir()))
        return json.loads(data)

    def test_preserve_existing_and_document(self):
        folder = self.workspace / "projects/afterlight"
        folder.mkdir(parents=True)
        sentinel = folder / "project.json"
        sentinel.write_bytes(b"preserve even an incomplete project")
        self.make("afterlight", "--master", error="already exists")
        self.assertEqual(sentinel.read_bytes(), b"preserve even an incomplete project")
        self.workspace = self.workspace / "Existing.crimson"
        self.make("murmuration", error="outside any .crimson document")
        self.assertFalse(self.workspace.exists())

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_bad_last_scene_does_not_publish_half_a_film(self):
        examples = self.workspace.parent / "examples/direction"
        shutil.copytree(EXAMPLES / "copper", examples / "copper")
        shutil.copy(EXAMPLES / "make_film.py", examples)
        (examples / "copper/single.json").write_bytes(b"{")
        self.make("murmuration", error="single.json", examples=examples)
        self.assertEqual(list((self.workspace / "projects").iterdir()), [])

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_drafts_share_a_workspace_and_keep_their_scenes(self):
        for film, frames, ids in (
            ("afterlight", 552, "ink tide crossing sky-tide bloom swing return studio prism amber"),
            ("murmuration", 92, "flock single"),
            ("glasswing", 138, "stir open rise"),
        ):
            board = self.make(film)
            self.assertEqual(board["format"], {"width": 1920, "height": 1080, "fps": 24, "aspect": "16:9"})
            self.assertTrue(board["prefer_local_3d"] and board["creative_direction"] and board["creative_bible"])
            self.assertEqual(board["render_3d"]["quality"], "draft")
            self.assertEqual(board["render_3d"]["review"], 0)
            self.assertEqual([s["id"] for s in board["shots"]], ids.split())
            for shot in board["shots"]:
                folder = {"murmuration": "copper", "glasswing": "glasswing"}.get(film, shot["kind"].split("_")[0])
                source = EXAMPLES / folder / (shot["id"] + ".json")
                self.assertEqual(shot["bloodshot" if folder == "bloodshot" else "scene"], json.loads(source.read_bytes()))
                self.assertFalse(shot["image_path"] or shot["video_path"] or shot["blend_path"] or shot["script_path"])
            timeline = self.cli("show", film, "--json")["timeline"]
            self.assertEqual(timeline["total_frames"], frames)
            if film == "afterlight":
                self.assertEqual(board["shots"][-1]["headline"], "VESPER")
                self.assertEqual(board["worlds"][0]["scene"], json.loads((EXAMPLES / "blender/atrium.json").read_bytes()))
            else:
                name = "copper" if film == "murmuration" else film
                source = json.loads((EXAMPLES / name / "direction.json").read_bytes())
                for key in ("worlds", "creative_bible", "creative_direction"):
                    self.assertEqual(board[key], source[key])
                self.assertTrue(all(s["prompt"] and s["direction"] for s in board["shots"]))
        self.make("murmuration", "--master", error="already exists")
        for film, first, second in (("afterlight", "swing", "return"), ("murmuration", "flock", "single")):
            change = self.cli("scene", film, first, "--delta")["objects"][0]
            resolved = self.cli("scene", film, second)["objects"]
            carried = next(o for o in resolved if o["id"] == change["id"])
            for key in ("rotation", "position"):
                if key in change["keys"][-1]:
                    self.assertEqual(carried[key], change["keys"][-1][key])

    def cli(self, *args):
        return json.loads(subprocess.check_output([BIN, *args, "--workspace", self.workspace], timeout=30))

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_autumn_inherits_the_action_and_changes_only_the_camera(self):
        project = self.make("autumn", "--master")
        self.assertEqual(project["render_3d"]["samples"], 32)
        self.assertEqual([s["world"] for s in project["shots"]], ["paper-stage", "paper-stage"])
        self.assertIsNone(project["shots"][0]["scene"])
        cut = self.cli("show", "autumn", "--json")["timeline"]
        self.assertEqual([s["frames"] for s in cut["shots"]], [36, 60])
        self.assertEqual(cut["shots"][1]["start_ms"], 1500)
        stage = json.loads((EXAMPLES / "blender/kinetic.json").read_bytes())
        close = json.loads((EXAMPLES / "blender/kinetic-close.json").read_bytes())
        self.assertEqual(self.cli("scene", "autumn", "wide"), stage)
        self.assertEqual(self.cli("scene", "autumn", "kinetic-close", "--delta"), close)
        self.assertEqual(self.cli("scene", "autumn", "kinetic-close"), {**stage, **close})
        self.assertEqual([o["id"] for o in stage["objects"] if "physics" in o], ["temari", "fan", "ginkgo-rain"])

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_glasswing_carries_the_reviewed_look_and_the_movement(self):
        board = self.make("glasswing", "--master")
        self.assertEqual(board["render_3d"]["quality"], "final")
        self.assertEqual(len(board["worlds"]), 1)
        cuts = self.cli("render", "glasswing", "--dry-run")["queue"]
        self.assertEqual([s["elapsed_ms"] for s in cuts], [0, 1500, 3750])
        self.assertEqual([s["frames"] for s in cuts], [36, 54, 48])
        last = self.cli("scene", "glasswing", "rise")
        self.assertEqual(len(last["objects"]), 162)
        self.assertIn("moon_return", {light["id"] for light in last["lights"]})
        self.assertNotIn("moon_return", {light["id"] for light in board["worlds"][0]["scene"]["lights"]})
        self.assertEqual(len(next(m["layers"] for m in last["materials"] if m["id"] == "petal_a")), 3)

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_package_editable_film_and_reopen_in_another_directory(self):
        film = self.make("murmuration")
        where = self.workspace.parent / "Copper.crimson"
        src = self.workspace / "projects" / "murmuration"
        (src / "renders" / "notes.txt").write_text("First take")
        cmd = [BIN, "copy", "murmuration", "--workspace", self.workspace, "--document"]
        subprocess.run([*cmd, where.name], cwd=where.parent, check=True, capture_output=True)
        self.assertNotEqual(subprocess.run([*cmd, where], capture_output=True).returncode, 0)
        for bad in (src / "renders" / "nested.crimson", src / "nested.crimson", where.with_suffix(".json")):
            self.assertNotEqual(subprocess.run([*cmd, bad], capture_output=True).returncode, 0)
            self.assertFalse(bad.exists())
        moved = where.rename(where.parent / "On another disk.crimson")
        self.assertEqual((moved / "projects/murmuration/renders/notes.txt").read_text(), "First take")
        packaged = json.loads((moved / "projects/murmuration/project.json").read_bytes())
        self.assertEqual(packaged["name"], "Copper")
        self.assertEqual(packaged["worlds"], film["worlds"])
        before = (moved / "projects/murmuration/project.json").read_bytes()
        queue = self.cli("render", str(moved), "--dry-run")
        self.assertEqual(queue["estimated_cents"], 0)
        self.assertEqual([row["id"] for row in queue["queue"]], ["flock", "single"])
        self.assertEqual(queue["queue"][1]["elapsed_ms"], 2000)
        # A named or relative package must not be confused with an unrelated
        # workspace project. Quoted paths with spaces are common in the lab.
        for arg in (moved.name, "./" + moved.name, "../" + moved.name + "/"):
            cwd = self.workspace if arg.startswith("../") else moved.parent
            report = subprocess.check_output([BIN, "render", arg, "--dry-run", "--workspace", self.workspace], cwd=cwd)
            self.assertEqual(json.loads(report)["queue"], queue["queue"])
        duplicate = moved.parent / "Try the closeup.crimson"
        subprocess.run([BIN, "copy", "./" + moved.name, "--workspace", self.workspace, "--document", duplicate.name],
                       cwd=moved.parent, check=True, capture_output=True)
        self.assertEqual((duplicate / "projects/murmuration/renders/notes.txt").read_text(), "First take")
        self.assertTrue(all(row["width"] == 640 and row["fps"] == 8 and row["requires_local"] for row in queue["queue"]))
        self.assertEqual((moved / "projects/murmuration/project.json").read_bytes(), before)
        self.assertEqual(self.cli("scene", str(moved), "single"), self.cli("scene", "murmuration", "single"))

    @unittest.skipUnless(BIN.is_file(), "Build Crimson or set CRIMSON_BIN")
    def test_original_render_profiles(self):
        self.assertEqual(self.make("afterlight", "--master")["render_3d"],
                         {"quality": "custom", "samples": 20, "long_edge": 1920, "fps": 24, "review": 1})
        self.assertEqual(self.make("murmuration", "--master")["render_3d"],
                         {"quality": "final", "samples": 0, "long_edge": 0, "fps": 0, "review": 2})


if __name__ == "__main__":
    unittest.main()
