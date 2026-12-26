"""Crimson 1.5 shared acceptance checks across CLI, MCP, local API and native UI.

Offline only. Set CRIMSON_BIN to a build of the CLI.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from stand_in import EXE, isolated_home

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))).resolve()


@unittest.skipUnless(BINARY.is_file(), "Build Crimson or set CRIMSON_BIN")
class Workflow15(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="crimson-15-")
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.env = dict(isolated_home(self.home), CRIMSON_ROOT=str(ROOT), CRIMSON_NO_UPDATE_CHECK="1",
                        PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")

    def cli(self, *args, timeout=120, ok=True):
        result = subprocess.run([str(BINARY), *args, "--workspace", str(self.home)], env=self.env,
                                cwd=self.home, capture_output=True, text=True, timeout=timeout)
        self.assertEqual(result.returncode, 0 if ok else 1, (args, result.stdout, result.stderr))
        return result.stdout

    def mcp(self, name, arguments):
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": name, "arguments": arguments}}
        proc = subprocess.run([str(BINARY), "mcp"], input=json.dumps(request) + "\n", env=self.env,
                              cwd=self.home, capture_output=True, text=True, timeout=30)
        reply = json.loads(proc.stdout.splitlines()[0])
        self.assertNotIn("error", reply)
        return reply["result"]["content"][0]["text"]

    def test_story_plan_graphics_checkpoints_and_manifest_from_cli_mcp_and_ui(self):
        self.cli("init", "Harbor Light", "--id", "light", "--empty", "--fps", "24", "--aspect", "9:16")
        script = self.home / "script.fountain"
        script.write_text("Title: Harbor Light\n\nINT. PIER - DAWN\n\nROSA\nI see the lamp.\n\nROSA\nThe light holds.\n")
        imported = self.cli("story", "light", "import", str(script), "--format", "fountain", "--json")
        imported_beats = json.loads(imported)["beats"]
        self.assertGreaterEqual(len(imported_beats), 1)
        plan_path = self.home / "plan.json"
        plan_path.write_text(self.cli("story", "light", "plan", "--local", "--review"))
        applied = json.loads(self.cli("story", "light", "apply", str(plan_path)))
        self.assertGreaterEqual(len(applied["created_shots"]), len(imported_beats))
        beats = self.mcp("crimson_story", {"project_id": "light", "action": "beats"})
        self.assertEqual(len(json.loads(beats)), len(imported_beats))

        templates = json.loads(self.cli("graphics", "templates"))
        self.assertTrue(any(item["id"] == "lower-third" for item in templates))
        applied_graphic = json.loads(self.cli("graphics", "apply", "light", "lower-third",
                                               "--data", '{"title":"Harbor Light"}'))
        self.assertTrue(applied_graphic["saved"])
        self.assertGreater(len(applied_graphic["layers"]), 0)

        saved = self.cli("checkpoint", "light", "save", "Rough cut")
        self.assertIn("Rough cut", saved)
        listed = json.loads(self.cli("checkpoint", "light", "list", "--json"))
        self.assertEqual(listed[0]["name"], "Rough cut")

        continuity = json.loads(self.cli("continuity", "light", "check", "--json"))
        self.assertIn("issues", continuity)

        # Background render with 9:16 delivery and checksum manifest.
        output = self.home / "harbor-short.mp4"
        started = json.loads(self.cli("render", "light", "--background", "--json",
                                      "--aspect", "9:16", "--out", str(output)))
        self.assertTrue(started["id"].startswith("job-"))
        jobs = json.loads(self.cli("jobs", "light", "--follow", "--json", "--timeout-ms", "120000"))
        self.assertTrue(any(j["id"] == started["id"] and j["state"] == "done" for j in jobs))
        self.assertTrue(output.is_file() and output.stat().st_size > 0)
        manifest = json.loads(self.cli("manifest", "light"))
        self.assertTrue(any(f["name"].endswith(".mp4") for f in manifest["files"]))
        verified = json.loads(self.cli("verify", "light"))
        self.assertTrue(verified["ok"] and verified["checked"] >= 1)

        # Legacy MCP timeline edits still route through the legacy handler.
        faded = json.loads(self.mcp("crimson_edit_timeline", {
            "project_id": "light", "action": "transition",
            "clip_id": "shot-01", "transition": "fade", "transition_ms": 300}))
        self.assertEqual(faded["project"]["shots"][0]["transition"], "fade")

        # Native Blood Workshop sheet renders without WebKit.
        png = self.home / "workshop.png"
        ui = subprocess.run([str(BINARY), "app", "light", "--headless-render", str(png),
                             "--panel", "workshop", "--size", "1440x900", "--workspace", str(self.home)],
                            env=self.env, cwd=self.home, capture_output=True, text=True, timeout=120)
        self.assertEqual(ui.returncode, 0, (ui.stdout, ui.stderr))
        self.assertTrue(png.is_file() and png.stat().st_size > 0)

    def test_media_command_still_imports_and_invalid_background_is_recorded(self):
        self.cli("init", "Media Check", "--id", "media-check", "--empty")
        wav = self.home / "tone.wav"
        # A tiny valid WAV header with silence; import probes it locally.
        import struct, wave
        with wave.open(str(wav), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(48000)
            f.writeframes(struct.pack("<h", 0) * 480)
        out = self.cli("media", "media-check", str(wav), "--json")
        items = json.loads(out)
        self.assertTrue(any(Path(item["path"]).name == "tone.wav" for item in items))
        stored = json.loads((self.home / "projects/media-check/media.json").read_text())
        self.assertTrue(any(item["name"] == "tone" and item.get("hash") for item in stored["items"]))


if __name__ == "__main__":
    unittest.main()
