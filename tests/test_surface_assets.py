"""Offline surface import tests. Set CRIMSON_BIN to a build of the CLI."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib

from stand_in import EXE, isolated_home


ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))).resolve()


def gray_png(value, width=1):
    """A 16-bit height sample. Preserve all source bits even for a 1px test."""
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    header = struct.pack(">IIBBBBB", width, 1, 16, 0, 0, 0, 0)
    scan = b"\0" + struct.pack(">H", value) * width
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(scan)) + chunk(b"IEND", b"")


# An 8-bit grayscale baseline JPEG, one block with all coefficients zero.
JPEG = (bytes.fromhex("ffd8 ffdb 0043 00") + b"\1" * 64 +
        bytes.fromhex("ffc0 000b 08 0001 0001 01 01 11 00") +
        b"".join(bytes.fromhex("ffc4 0014") + bytes([table, 1]) + bytes(16) for table in [0, 16]) +
        bytes.fromhex("ffda 0008 01 01 00 00 3f 00 3f ffd9"))


def stored(raw, extension):
    return f"surface-{hashlib.sha256(raw).hexdigest()}.{extension}"


@unittest.skipUnless(BINARY.is_file(), "Build Crimson or set CRIMSON_BIN")
class SurfaceAssets(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="crimson-textures-")
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.env = dict(isolated_home(self.home), CRIMSON_ROOT=str(ROOT))
        self.project = self.home / "projects" / "coast"
        self.assets = self.project / "assets"
        self.manifest = self.project / "project.json"
        self.png = self.home / "Private height source.dat"
        self.png.write_bytes(gray_png(0x3311))
        self.jpg = self.home / "wrong extension.png"
        self.jpg.write_bytes(JPEG)
        self.cli("init", "Sea cliffs", "--empty", "--id", "coast")

    def cli(self, *args, success=True, error=None):
        result = subprocess.run([BINARY, *args], env=self.env, cwd=self.home, capture_output=True,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0 if success else 1, (args, result.stdout, result.stderr))
        if error is not None:
            self.assertIn(error, result.stderr)
        return result.stdout

    def surface(self, *args, **kwargs):
        return self.cli("surface", "coast", *args, "--workspace", self.home, **kwargs)

    def panel_scene(self, source, **settings):
        scene = {"version": 1, "camera": {"position": [0, -4, 2], "target": [0, 0, 0], "lens": 40},
                 "objects": [{"id": "slab", "type": "box", "size": [2, 1, .3], "material": "face"}],
                 "materials": [{"id": "face", "texture": {"source": source, **settings}}]}
        path = self.home / "plate.json"
        path.write_text(json.dumps(scene))
        return path

    def test_import_lists_deduplicates_and_copies_without_source_paths(self):
        self.assertEqual(json.loads(self.surface("--json")), {})
        maps = ["color", "normal", "roughness", "height", "metallic", "ao"]
        flags = [item for key in maps for item in ("--" + key, self.jpg if key == "color" else self.png)]
        catalog = {"Basalt-2": {key: True for key in maps}}
        self.assertEqual(json.loads(self.surface("Basalt-2", *flags, "--json")), catalog)
        before = self.manifest.read_bytes()
        self.assertNotIn(str(self.home).encode(), before)
        self.assertNotIn(self.png.name.encode(), before)
        asset, = json.loads(before)["surfaces"]
        png, jpg = stored(self.png.read_bytes(), "png"), stored(JPEG, "jpg")
        self.assertEqual(asset, {"id": "Basalt-2", **{key: jpg if key == "color" else png for key in maps}})
        self.assertEqual(set(self.assets.iterdir()), {self.assets / png, self.assets / jpg})
        self.assertEqual((self.assets / png).read_bytes(), self.png.read_bytes())
        self.assertEqual((self.assets / jpg).read_bytes(), JPEG)
        self.surface("Basalt-2", *flags)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.png.unlink()
        self.jpg.unlink()
        self.assertIn("Basalt-2", self.surface())
        self.assertEqual(json.loads(self.surface("--json")), catalog)
        self.cli("copy", "coast")
        duplicate, = [d for d in self.project.parent.iterdir() if d != self.project and d.is_dir()]
        self.assertEqual((duplicate / "assets" / png).read_bytes(), gray_png(0x3311))
        self.assertEqual(json.loads((duplicate / "project.json").read_bytes())["surfaces"], [asset])

    def test_one_map_immutable_id_and_no_partial_import(self):
        self.assets.rmdir()  # Older projects may have no assets yet.
        self.surface("sand", "--height", self.png)
        self.assertEqual(json.loads(self.surface("--json")), {"sand": {"height": True}})
        before = self.manifest.read_bytes()
        files = {p.name: p.read_bytes() for p in self.assets.iterdir()}
        self.png.write_bytes(gray_png(0x3312))
        self.surface("sand", "--height", self.png, success=False)
        self.surface("sand", "--color", self.jpg, success=False)
        self.surface("sand2", "--color", self.jpg, "--height", "missing.png", success=False)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual({p.name: p.read_bytes() for p in self.assets.iterdir()}, files)

    def test_document_reopens_and_recopies_with_only_its_own_maps(self):
        normal = self.png.read_bytes()
        alias = self.home / "Other name.png"
        alias.write_bytes(normal)
        self.surface("granite", "--color", self.jpg, "--normal", self.png)
        self.surface("other", "--height", alias)
        source = self.panel_scene("granite")
        scene = json.loads(source.read_bytes())
        self.cli("shot", "add", "coast", "--id", "plate", "--kind", "baku_3d", "--scene", source)
        self.cli("timelines", "coast", "copy", "Cutaway")
        self.cli("surface", "coast~2", "other-cut", "--ao", alias)
        first = self.home / "At Sea.crimson"
        self.cli("copy", "coast~2", "--document", first)
        shutil.rmtree(self.project)
        for path in (alias, self.jpg, self.png, source):
            path.unlink()
        moved = first.rename(self.home / "Moved Film.crimson")
        clone = self.home / "Final Film.crimson"
        self.cli("copy", moved, "--document", clone)
        shutil.rmtree(moved)
        expected = {"granite": {"color": True, "normal": True}, "other": {"height": True}}
        self.assertEqual(json.loads(self.cli("surface", clone, "--json")), expected)
        self.assertEqual(json.loads(self.cli("surface", f"{clone}~2", "--json")),
                         {**expected, "other-cut": {"ao": True}})
        self.assertEqual(json.loads(self.cli("scene", clone, "plate")), scene)
        self.assertEqual(json.loads(self.cli("scene", f"{clone}~2", "plate")), scene)
        copies = list((clone / "projects/coast/assets").iterdir())
        self.assertTrue(all(path.is_file() and not path.is_symlink() for path in copies))
        self.assertEqual({path.name: path.read_bytes() for path in copies},
                         {stored(normal, "png"): normal, stored(JPEG, "jpg"): JPEG})

    def test_native_preflight_rejects_missing_maps_without_a_node_installation(self):
        # A missing checker can still diagnose asset problems. Once those are
        # fixed the full checker must be present, even with Node off PATH.
        self.env["CRIMSON_ROOT"] = str(self.home)
        self.surface("chalk", "--color", self.jpg)
        self.surface("relief", "--height", self.png)
        args = ("shot", "add", "coast", "--id", "plate", "--kind", "baku_3d", "--scene")
        before = self.manifest.read_bytes()
        for source, settings, issue in (
                ("missing", {}, "imported surface named missing"),
                ("artwork", {}, "needs artwork"),
                ("chalk", {"relief": .7}, "needs a normal map"),
                ("chalk", {"height": .007}, "needs a height map"),
                ("chalk", {"displace": .03}, "needs a height map")):
            with self.subTest(source=source, settings=settings):
                self.cli(*args, self.panel_scene(source, **settings), success=False, error=issue)
                self.assertEqual(self.manifest.read_bytes(), before)
        source = self.panel_scene("relief")
        data = json.loads(source.read_bytes())
        data["materials"][0]["type"] = "unlit"
        source.write_text(json.dumps(data))
        self.cli(*args, source, success=False, error="needs a color map")
        self.cli(*args, self.panel_scene("dark_rock", relief=.7, displace=.01), success=False, error="missing_validator")
        self.assertEqual(self.manifest.read_bytes(), before)
        self.env["CRIMSON_ROOT"] = str(ROOT)
        self.cli(*args, self.panel_scene("dark_rock", relief=.7, displace=.01))
        self.cli("scene", "coast", "plate", "--file", self.panel_scene("relief", displace=.01))
        report = json.loads(self.cli("render", "coast", "--dry-run", "--budget", "0"))
        self.assertEqual([entry["id"] for entry in report["queue"]], ["plate"])
        # An older or externally edited package can lose a channel after
        # approval. Both preview and final must stop before any work starts.
        manifest = json.loads(self.manifest.read_bytes())
        asset = next(a for a in manifest["surfaces"] if a["id"] == "relief")
        asset["color"] = asset.pop("height")
        self.manifest.write_text(json.dumps(manifest))
        for mode in ((), ("--preview",)):
            self.cli("render", "coast", "--dry-run", "--budget", "0", *mode,
                     success=False, error='Baku shot "plate" · face.texture.displace needs a height map.')

    def test_reactivate_converted_scene_after_its_original_sources_are_gone(self):
        self.surface("slate", "--normal", self.png, "--color", self.jpg)
        source = self.panel_scene("slate", relief=1.15)
        scene = json.loads(source.read_bytes())
        self.cli("shot", "add", "coast", "--id", "plate", "--kind", "baku_3d", "--scene", source)
        self.cli("convert", "coast", "plate", "title")
        doc = self.home / "Dormant.crimson"
        self.cli("copy", "coast", "--document", doc)
        shutil.rmtree(self.project)
        for path in (self.jpg, self.png, source):
            path.unlink()
        self.cli("convert", doc, "plate", "local")
        self.assertEqual(json.loads(self.cli("scene", doc, "plate")), scene)
        files = doc / "projects/coast/assets"
        self.assertEqual((files / stored(gray_png(0x3311), "png")).read_bytes(), gray_png(0x3311))
        report = json.loads(self.cli("render", doc, "--dry-run", "--budget", "0"))
        self.assertEqual(report["estimated_cents"], 0)
        self.assertEqual([item["kind"] for item in report["queue"]], ["baku_3d"])

    def test_legacy_project_add_and_repair_from_renamed_sources(self):
        self.manifest.write_text(json.dumps({"id": "coast", "name": "Coast", "shots": []}))
        self.assets.rmdir()
        self.assertEqual(json.loads(self.surface("--json")), {})
        self.surface("sea", "--color", self.jpg, "--normal", self.png)
        doc = self.home / "Recovered.crimson"
        self.cli("copy", "coast", "--document", doc)
        shutil.rmtree(self.project)
        assets = doc / "projects/coast/assets"
        saved = (assets.parent / "project.json").read_bytes()
        normal = assets / stored(self.png.read_bytes(), "png")
        normal.unlink()
        original = self.png.rename(self.home / "Moved normal.png")
        changed = self.home / "Other.png"
        changed.write_bytes(gray_png(75))
        self.cli("surface", doc, "sea", "--color", self.jpg, "--normal", changed, success=False)
        self.assertFalse(normal.exists())
        self.cli("surface", doc, "sea", "--color", self.jpg, "--normal", original)
        self.assertEqual(normal.read_bytes(), original.read_bytes())
        self.assertEqual((assets.parent / "project.json").read_bytes(), saved)

    def test_incomplete_primary_reports_the_missing_channel_before_copying(self):
        self.surface("headland", "--height", self.png)
        (self.assets / stored(self.png.read_bytes(), "png")).unlink()
        self.cli("copy", "coast", success=False, error="height map for 'headland'")
        self.assertEqual(list(self.project.parent.iterdir()), [self.project])

    def test_document_refuses_damaged_map_in_another_timeline(self):
        self.surface("main", "--color", self.jpg)
        self.cli("timelines", "coast", "copy", "Cutaway")
        self.cli("surface", "coast~2", "other", "--normal", self.png)
        normal = self.assets / stored(self.png.read_bytes(), "png")
        dest = self.home / "Both.crimson"
        normal.unlink()
        self.cli("copy", "coast", "--document", dest, success=False, error="normal map for 'other'")
        self.assertFalse(dest.exists())
        normal.write_bytes(gray_png(1))
        self.cli("copy", "coast", "--document", dest, success=False)
        self.assertFalse(dest.exists())
        normal.unlink()
        if os.name != "nt":
            normal.symlink_to(self.png)
            self.cli("copy", "coast", "--document", dest, success=False)
            self.assertFalse(dest.exists())
            normal.unlink()
        self.cli("surface", "coast~2", "other", "--normal", self.png)
        self.cli("copy", "coast", "--document", dest)
        self.assertEqual((dest / "projects/coast/assets" / normal.name).read_bytes(), self.png.read_bytes())

    def test_collision_in_later_channel_rolls_back_only_new_files(self):
        self.surface("sand", "--color", self.jpg)
        before = self.manifest.read_bytes()
        target = self.assets / stored(self.png.read_bytes(), "png")
        target.write_bytes(b"already here")
        other = self.home / "normal.png"
        other.write_bytes(gray_png(128))
        self.surface("clay", "--color", self.jpg, "--normal", other, "--height", self.png, success=False)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual(target.read_bytes(), b"already here")
        self.assertEqual((self.assets / stored(JPEG, "jpg")).read_bytes(), JPEG)
        self.assertFalse((self.assets / stored(other.read_bytes(), "png")).exists())

    def test_offline_cinemify_sees_channel_names_only(self):
        self.cli("shot", "add", "coast", "--kind", "gemini_image", "--id", "wave", "--prompt", "A wave breaks.")
        self.surface("basalt_sample", "--height", self.png)
        request = json.loads(self.cli("cinemify", "coast", "--request"))
        self.assertIn('"basalt_sample":{"height":true}', request["prompt"])
        for private in (self.png.name, str(self.home), stored(self.png.read_bytes(), "png")):
            self.assertNotIn(private, json.dumps(request))

    def test_concurrent_imports_never_replace_the_same_set(self):
        sources = [self.png, self.jpg]
        commands = [[BINARY, "surface", "coast", "shelf", "--color", path] for path in sources]
        children = [subprocess.Popen(cmd, env=self.env, cwd=self.home, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE) for cmd in commands]
        for child in children:
            child.communicate(timeout=20)
        codes = [child.returncode for child in children]
        self.assertEqual(sorted(codes), [0, 1])
        winner = sources[codes.index(0)]
        asset, = json.loads(self.manifest.read_bytes())["surfaces"]
        self.assertEqual(asset["id"], "shelf")
        self.assertEqual((self.assets / asset["color"]).read_bytes(), winner.read_bytes())

    def test_invalid_input_never_registers(self):
        before = self.manifest.read_bytes()
        for name in ["../rock", "artwork", "dark_rock", "a:b", "__proto__", "constructor", "toString",
                     "isPrototypeOf", "prototype", "x" * 65, "two words", "-bad"]:
            self.surface(name, "--color", self.png, success=False)
        for args in [("rock",), ("--normal", self.png), ("rock", "--metal", self.png),
                     ("rock", "--normal", self.png, "--normal", self.jpg), ("rock", "--color"),
                     ("rock", "--color", self.assets)]:
            self.surface(*args, success=False)
        for bad in [b"", self.png.read_bytes()[:-13], b"\xff\xd8\xff", JPEG[:-5],
                    gray_png(42, width=8193), b"P6\n1 1\n255\nabc"]:
            self.png.write_bytes(bad)
            self.surface("rock", "--height", self.png, success=False)
        with self.png.open("wb") as out:
            out.truncate(64 * 1024 * 1024 + 1)
        self.surface("rock", "--height", self.png, success=False)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual(list(self.assets.iterdir()), [])

    def test_project_metadata_cannot_redirect_the_renderer(self):
        data = json.loads(self.manifest.read_bytes())
        valid = {"id": "basalt", "color": stored(JPEG, "jpg")}
        for sets in [[{"id": "rock"}], [valid, valid], [dict(valid, id="artwork")],
                     [dict(valid, color="../photo.jpg")], [dict(valid, color=str(self.jpg))],
                     [dict(valid, color="surface-" + "X" * 64 + ".jpg")]]:
            self.manifest.write_text(json.dumps(dict(data, surfaces=sets)))
            self.surface("--json", success=False)

    @unittest.skipIf(os.name == "nt", "Creating links on Windows can require special permission")
    def test_refuses_links_and_never_replaces_existing_content(self):
        before = self.manifest.read_bytes()
        link = self.home / "linked.jpg"
        link.symlink_to(self.jpg)
        self.surface("rock", "--color", link, success=False)
        target = self.assets / stored(JPEG, "jpg")
        target.write_bytes(b"other data")
        self.surface("rock", "--color", self.jpg, success=False)
        self.assertEqual(target.read_bytes(), b"other data")
        target.unlink()
        target.symlink_to(self.jpg)
        self.surface("rock", "--color", self.jpg, success=False)
        self.assertTrue(target.is_symlink())
        target.unlink()
        outside = self.home / "outside"
        self.assets.rename(outside)
        self.assets.symlink_to(outside, target_is_directory=True)
        self.surface("rock", "--color", self.jpg, success=False)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(self.manifest.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
