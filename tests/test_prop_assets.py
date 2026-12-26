"""Run the real import and editor job contracts, using only local project data."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from stand_in import EXE, isolated_home
from test_baku_models import FACTS, PROP, STAGE, board_glb

ROOT = Path(__file__).resolve().parents[1]
CLI = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))).resolve()
CATALOG = dict(FACTS, slots=[0])
# A same-length label distinct from the built-in "ink" finish in the writer guide.
PRIVATE_SLOT = "Q7z"
LOCAL = dict(CATALOG, slotNames=[PRIVATE_SLOT])


class PropAssets(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.env = dict(isolated_home(self.home), CRIMSON_ROOT=str(ROOT))
        self.folder = self.home / "projects" / "ad"
        self.manifest = self.folder / "project.json"
        self.file = self.home / "Private label.glb"
        board_glb(self.file)
        self.raw = self.file.read_bytes().replace(b'"name":"ink"', b'"name":"' + PRIVATE_SLOT.encode() + b'"')
        self.file.write_bytes(self.raw)
        self.stored = self.folder / "assets" / f"prop-{hashlib.sha256(self.raw).hexdigest()}.glb"
        self.cli("init", "Ad", "--id", "ad", "--empty", "--fps", "24", "--size", "640x360")

    def cli(self, *args, error=None, data=None):
        result = subprocess.run([CLI, *args], input=data, env=self.env, cwd=self.home,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, int(error is not None), (args, result.stdout[-500:], result.stderr[-500:]))
        if error is not None:
            self.assertIn(error.lower(), (result.stdout + result.stderr).lower())
        return result.stdout

    def register(self):
        self.assertEqual(json.loads(self.cli("prop", "ad", "board", "--file", self.file, "--json")), {"board": LOCAL})

    def test_real_copy_and_private_catalog(self):
        self.assertEqual(json.loads(self.cli("prop", "ad", "--json")), {})
        self.register()
        before = self.manifest.read_bytes()
        self.register()
        self.assertEqual(before, self.manifest.read_bytes())
        self.assertEqual(self.raw, self.stored.read_bytes())
        self.assertNotIn(self.file.name, before.decode())
        self.file.unlink()
        self.assertEqual(json.loads(self.cli("prop", "ad", "--json")), {"board": LOCAL})
        req = json.loads(self.cli("plan", "ad", "--local", "--target", "8", "--brief",
                                  "A film about a sign", "--request"))
        self.assertIn(json.dumps({"board": CATALOG}, separators=(",", ":")), req["prompt"])
        for private in (self.file.name, str(self.home), self.stored.name, PRIVATE_SLOT, "slotNames"):
            self.assertNotIn(private, req["prompt"])

    def test_previous_project_can_keep_or_refresh_its_slot_inventory(self):
        self.register()
        project = json.loads(self.manifest.read_bytes())
        project["props"][0].pop("slots")
        self.manifest.write_text(json.dumps(project))
        self.assertEqual(json.loads(self.cli("prop", "ad", "--json")), {"board": FACTS})
        self.cli("copy", "ad", "--document", self.home / "Legacy.crimson")
        self.register()
        self.assertEqual(json.loads(self.cli("prop", "ad", "--json")), {"board": LOCAL})
        self.assertEqual(self.raw, self.stored.read_bytes())

    def test_copy_verifies_slots_even_for_a_second_id_of_the_same_model(self):
        self.register()
        project = json.loads(self.manifest.read_bytes())
        for wrong in (dict(slot=1, name=PRIVATE_SLOT), dict(slot=0, name="other")):
            alias = dict(project["props"][0], id="alias", slots=[wrong])
            changed = dict(project, props=[*project["props"], alias])
            self.manifest.write_text(json.dumps(changed))
            self.cli("copy", "ad", "--document", self.home / "Tampered.crimson", error="alias")
        self.assertEqual(self.stored.read_bytes(), self.raw)

    def test_media_add_uses_the_named_asset_and_round_trips_a_document(self):
        self.register()
        shot = json.loads(self.cli("prop", "ad", "board", "--add", "--json"))
        self.assertEqual(shot["kind"], "baku_3d")
        self.assertEqual(shot["render_override"], "local")
        self.assertFalse(shot.get("video_path"))
        self.assertEqual(shot["scene"]["objects"][0]["asset"], "board")
        stats = json.loads(self.cli("render", "ad", "--dry-run", "--budget", "0"))
        self.assertEqual(stats["estimated_cents"], 0)
        self.assertEqual(stats["queue"][0]["frames"], 72)
        folder = self.home / "Copy.crimson"
        self.cli("copy", "ad", "--document", folder)
        shutil.rmtree(self.folder)
        self.file.unlink()
        moved = self.home / "Moved project.crimson"
        folder.rename(moved)
        self.assertEqual(json.loads(self.cli("prop", moved, "--json")), {"board": LOCAL})
        self.assertEqual(json.loads(self.cli("scene", moved, shot["id"])), shot["scene"])
        copy = self.home / "Another.crimson"
        self.cli("copy", moved, "--document", copy)
        self.assertEqual((copy / "projects" / "ad" / "assets" / self.stored.name).read_bytes(), self.raw)

    def test_project_worker_proposes_verified_bytes_and_never_writes_the_manifest(self):
        before = self.manifest.read_bytes()
        def worker(files, **opts):
            spec = dict(kind="props", root=str(self.home), project=json.loads(before),
                        files=list(map(str, files)), repo_root=str(ROOT))
            out = self.cli("job", data=json.dumps(spec), **opts)
            return [json.loads(line[1:]) for line in out.splitlines() if line.startswith("@{")][-1]
        damaged = self.home / "Other.glb"
        damaged.write_bytes(self.raw[:-2])
        worker([self.file, damaged], error="other")
        self.assertFalse(self.stored.exists())
        event = worker([self.file, self.file])
        self.assertTrue(event["done"])
        self.assertEqual(event["props"], [dict(id="private-label", file=self.stored.name, facts=FACTS,
                                               slots=[dict(slot=0, name=PRIVATE_SLOT)])])
        self.assertEqual(before, self.manifest.read_bytes())
        self.assertEqual(self.stored.read_bytes(), self.raw)

    def test_imported_lighting_follows_the_edit_and_never_leaves_the_machine(self):
        studio = ROOT / "bridges" / "baku" / "surfaces" / "studio_window.hdr"
        coast = studio.with_name("coastal_dusk.hdr")
        self.assertEqual(json.loads(self.cli("panorama", "ad", "--json")), [])
        args = ("panorama", "ad", "shop", "--file", studio, "--json")
        self.assertEqual(json.loads(self.cli(*args)), ["shop"])
        before = self.manifest.read_bytes()
        self.cli(*args)
        self.cli("panorama", "ad", "shop", "--file", coast, error="different")
        self.assertEqual(before, self.manifest.read_bytes())
        file = json.loads(before)["panoramas"][0]["file"]
        self.assertEqual(studio.read_bytes(), (self.folder / "assets" / file).read_bytes())
        prompt = json.loads(self.cli("plan", "ad", "--local", "--brief", "Use the shop lighting",
                                     "--target", "8", "--request"))["prompt"]
        self.assertIn('["shop"]', prompt)
        for private in (str(studio), file, str(self.home), "#?RADIANCE"):
            self.assertNotIn(private, prompt)
        self.register()
        self.cli("prop", "ad", "board", "--add")
        delta = self.home / "change.json"
        for source in ("unknown", "shop"):
            delta.write_text(json.dumps({"environment": {"panorama": {"source": source}}}))
            self.cli("scene", "ad", "shot-01", "--patch", delta,
                     error="unknown" if source == "unknown" else None)
        moved = self.home / "Lighting.crimson"
        self.cli("copy", "ad", "--document", moved)
        self.assertEqual(json.loads(self.cli("panorama", moved, "--json")), ["shop"])
        self.assertEqual((moved / "projects" / "ad" / "assets" / file).read_bytes(), studio.read_bytes())
        self.assertEqual(json.loads(self.cli("scene", moved, "shot-01"))["environment"]["panorama"]["source"], "shop")

    def test_import_worker_handles_props_and_lighting_in_one_selection(self):
        private = self.home / "Studio loft.hdr"
        private.write_bytes((ROOT / "bridges" / "baku" / "surfaces" / "studio_window.hdr").read_bytes())
        before = self.manifest.read_bytes()
        spec = dict(kind="props", root=str(self.home), project=json.loads(before),
                    files=list(map(str, (self.file, private))), repo_root=str(ROOT))
        out = self.cli("job", data=json.dumps(spec))
        event = [json.loads(line[1:]) for line in out.splitlines() if line.startswith("@{")][-1]
        self.assertEqual(event["panoramas"][0]["id"], "studio-loft")
        self.assertEqual(event["props"][0]["id"], "private-label")
        self.assertTrue(event["done"])
        self.assertEqual(before, self.manifest.read_bytes())

    def test_immutable_versions_and_copy_integrity(self):
        self.register()
        before = self.manifest.read_bytes()
        # Same-sized new asset, other interpretation of its materials.
        self.assertIn(b"Camera", self.raw)
        self.file.write_bytes(self.raw.replace(b"Camera", b"Marker"))
        self.cli("prop", "ad", "board", "--file", self.file, error="different model")
        self.assertEqual(before, self.manifest.read_bytes())
        self.assertEqual(self.raw, self.stored.read_bytes())
        self.stored.write_bytes(self.file.read_bytes())
        self.cli("copy", "ad", "--document", self.home / "Broken.crimson", error="board")
        self.assertEqual(before, self.manifest.read_bytes())

    def test_unknown_ref_preflight_even_without_node(self):
        path = self.home / "set.json"
        path.write_text(json.dumps(dict(STAGE, objects=[PROP])))
        before = self.manifest.read_bytes()
        args = ("shot", "add", "ad", "--id", "view", "--kind", "baku_3d", "--scene", path)
        for root in (self.home, ROOT):
            self.env["CRIMSON_ROOT"] = str(root)
            self.cli(*args, error="board")
            self.assertEqual(before, self.manifest.read_bytes())
        self.register()
        self.cli(*args)
        self.assertEqual(json.loads(self.cli("scene", "ad", "view"))["objects"], [PROP])

    def test_slot_preflight_without_node(self):
        self.register()
        self.env["CRIMSON_ROOT"] = str(self.home)
        path = self.home / "set.json"
        args = ("shot", "add", "ad", "--id", "view", "--kind", "baku_3d", "--scene", path)
        edit = dict(slot=0, material="paint")
        before = self.manifest.read_bytes()
        for fields, error in [
            (dict(finishes=[dict(edit, slot=1)]), "slot"),
            (dict(finishes=[edit, edit]), "slot"),
            (dict(finishes=[dict(edit, other=True)]), "finishes"),
            (dict(finishes=[dict(edit, material="missing")]), "material"),
            (dict(material="paint", finishes=[edit]), "material"),
            (dict(finishes=[dict(edit, material="cloud")]), "volume"),
            (dict(material="cloud"), "volume"),
            (dict(finishes=[edit]), None),
        ]:
            model = dict(PROP, **fields)
            path.write_text(json.dumps(dict(STAGE, objects=[model], materials=[
                dict(id="paint", color="#31cc98"), dict(id="cloud", type="volume", density=.02)])))
            if error is None:
                # Valid references do not excuse a missing scene checker.
                self.cli(*args, error="missing_validator")
                self.assertEqual(before, self.manifest.read_bytes())
                self.env["CRIMSON_ROOT"] = str(ROOT)
            self.cli(*args, error=error)
            if error:
                self.assertEqual(before, self.manifest.read_bytes())
        self.assertEqual(json.loads(self.cli("scene", "ad", "view"))["objects"], [model])

    @unittest.skipIf(os.name == "nt", "POSIX file links")
    def test_symlinks_cannot_supply_or_replace_model_data(self):
        ref = self.home / "link.glb"
        ref.symlink_to(self.file)
        self.cli("prop", "ad", "new", "--file", ref, error="cannot read")
        self.assertFalse(self.stored.exists())
        self.register()
        self.stored.unlink()
        self.stored.symlink_to(self.file)
        self.cli("copy", "ad", "--document", self.home / "Linked.crimson", error="board")
        self.assertEqual(self.file.read_bytes(), self.raw)


if __name__ == "__main__":
    unittest.main()
