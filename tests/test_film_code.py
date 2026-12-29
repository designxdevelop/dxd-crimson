"""Run python3 tests/test_film_code.py. Set CRIMSON_TEST_FILM_BUILD=1 on an
Apple silicon Mac with the pinned toolchain to compile, render and import too.
The ordinary guards only exercise argument validation and the starter copy.
"""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "scripts/crimson-film-code.py"
EXAMPLE = ROOT / "examples/custom-film/scene.blood"
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin/crimson")).resolve()


class FilmCode(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Crimson film test ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.source = self.home / "New scene.blood"
        self.movie = self.home / "My planet.mp4"
        self.env = dict(os.environ, HOME=str(self.home), CRIMSON_HOME=str(self.home / "workspace"),
                        CRIMSON_ROOT=str(self.home / "untrusted"))

    def invoke(self, *flags):
        return subprocess.run([sys.executable, "-I", BRIDGE, "--crimson", BINARY, *flags],
                              capture_output=True, text=True, env=self.env, cwd=self.home, timeout=10)

    def test_starter_does_not_run_or_overwrite(self):
        result = self.invoke("--starter", self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.source.read_bytes(), EXAMPLE.read_bytes())
        self.source.write_text("My changes")
        self.assertNotEqual(self.invoke("--starter", self.source).returncode, 0)
        self.assertEqual(self.source.read_text(), "My changes")
        link = self.home / "link.blood"
        link.symlink_to(self.home / "missing.blood")
        self.assertNotEqual(self.invoke("--starter", link).returncode, 0)
        self.assertFalse(link.exists())

    def test_untrusted_and_unknown_flags_do_not_compile(self):
        self.source.write_text("namespace bloodshot.test")
        for flags in ([], ["--trust"], ["--trust-source", "--crimson", "/bin/echo"],
                      ["--trust-source", "--size", "33x9999"], ["--trust-source", "--fps", "0"],
                      ["--trust-source", "--set=--render=somewhere"],
                      ["--trust-source", "--name", "No project"]):
            trial = self.invoke("--source", self.source, "--out", self.movie, *flags)
            self.assertEqual(trial.returncode, 2, (flags, trial.stderr))
            self.assertFalse(self.movie.exists())
        trial = self.invoke("--source", self.source, "--out", self.movie)
        self.assertIn("--trust-source", trial.stderr)

    def test_existing_output_unchanged(self):
        self.movie.write_bytes(b"prior movie")
        result = self.invoke("--trust-source", "--source", EXAMPLE, "--out", self.movie)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already exists", result.stderr)
        self.assertEqual(self.movie.read_bytes(), b"prior movie")

    @unittest.skipUnless(platform.system() == "Darwin" and BINARY.is_file(), "built Mac CLI")
    def test_cli_requires_explicit_source_and_toolchain(self):
        untrusted = Path(self.env["CRIMSON_ROOT"]) / "scripts"
        untrusted.mkdir(parents=True)
        (untrusted / BRIDGE.name).write_text("raise SystemExit('used wrong helper')")
        self.env["CRIMSON_BLOODSHOT_SOURCE"] = str(self.home / "missing toolchain")

        def check(*args, ok=False):
            p = subprocess.run([BINARY, "film-code", *args], cwd=self.home, env=self.env,
                               capture_output=True, text=True, timeout=15)
            self.assertEqual(p.returncode == 0, ok, p.stderr)
            self.assertNotIn("used wrong helper", p.stderr)
            self.assertFalse(self.movie.exists())
            return p.stderr

        self.assertIn("--source", check())
        check("--starter", self.source, ok=True)
        self.assertEqual(self.source.read_bytes(), EXAMPLE.read_bytes())
        flags = ["--source", self.source, "--out", self.movie]
        self.assertIn("--trust-source", check(*flags))
        self.assertIn("selected automatically", check("--crimson", "/bin/echo", *flags))
        if platform.machine() == "arm64":
            self.assertIn("Prepare Bloodshot", check(*flags, "--trust-source"))

    @unittest.skipUnless(platform.system() == "Darwin" and platform.machine() == "arm64"
                         and os.environ.get("CRIMSON_TEST_FILM_BUILD") == "1", "opt-in Metal integration")
    def test_render_and_import(self):
        version = json.loads((ROOT / "bridges/bloodshot/release.json").read_text())["version"]
        self.env["CRIMSON_BLOODSHOT_SOURCE"] = (os.environ.get("CRIMSON_BLOODSHOT_SOURCE")
                                               or str(Path.home() / ".local/share/bloodshot" / version))

        def cli(*args, ok=True):
            p = subprocess.run([BINARY, *args, "--workspace", self.home / "project files"], cwd=self.home,
                               env=self.env, text=True, capture_output=True, timeout=360)
            self.assertEqual(p.returncode == 0, ok, (args, p.stdout[-500:], p.stderr[-1000:]))
            return p.stdout

        cli("init", "My scene", "--id", "sky", "--empty", "--size", "640x360", "--fps", "24")
        cli("film-code", "--starter", self.source)
        self.assertEqual(self.source.read_bytes(), EXAMPLE.read_bytes())
        flags = ["--source", self.source, "--out", self.movie, "--project", "sky", "--name", "My orrery",
                 "--size", "640x360", "--fps", "24", "--set", "samples=2", "--set", "duration=500ms"]
        cli("film-code", *flags, ok=False)
        self.assertFalse(self.movie.exists())
        cli("film-code", "--trust-source", *flags)
        self.assertGreater(self.movie.stat().st_size, 1000)
        shots = json.loads(cli("show", "sky", "--json"))["project"]["shots"]
        self.assertEqual(len(shots), 1)
        shot = shots[0]
        self.assertEqual((shot["name"], shot["kind"], shot["duration_ms"]), ("My orrery", "media", 500))
        self.assertFalse(shot.get("script_path"))
        media = json.loads(cli("media", "sky", "--json"))
        self.assertEqual(len(media), 1)
        self.assertEqual(Path(media[0]["path"]).read_bytes(), self.movie.read_bytes())
        self.assertNotEqual(Path(media[0]["path"]), self.movie)
        self.assertEqual(self.source.read_bytes(), EXAMPLE.read_bytes())


if __name__ == "__main__":
    unittest.main()
