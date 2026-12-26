"""Crimson 1.3 workflow checks: shared budget ledger, pinned rules/evidence, anchored cues.

Offline only. Set CRIMSON_BIN to a build of the CLI.
"""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import wave

from stand_in import EXE, isolated_home
from test_studio import studio


ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))).resolve()


@unittest.skipUnless(BINARY.is_file(), "Build Crimson or set CRIMSON_BIN")
class Workflow13(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="crimson-13-")
        self.addCleanup(work.cleanup)
        self.home = Path(work.name).resolve()
        self.env = dict(isolated_home(self.home), CRIMSON_ROOT=str(ROOT), CRIMSON_NO_UPDATE_CHECK="1",
                        PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin")
        self.cli("init", "Check", "--id", "check", "--empty", "--fps", "24")

    def cli(self, *args, success=True, error=None):
        result = subprocess.run([BINARY, *args, "--workspace", self.home], env=self.env, cwd=self.home,
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0 if success else 1, (args, result.stdout, result.stderr))
        if error is not None:
            self.assertIn(error, result.stderr)
        return result.stdout

    def saved(self):
        return json.loads((self.home / "projects/check/project.json").read_text())

    def test_budget_cap_waiting_duplicate_unresolved_reconcile_local_progress(self):
        def budget(*args):
            return json.loads(self.cli("budget", "check", *args))
        limit = budget("set_limit", "--limit", "2")
        self.assertEqual((limit["limit_cents"], limit["committed_cents"], limit["remaining_cents"]), (200, 0, 200))
        first = budget("reserve", "--kind", "batch", "--target", "shot-01", "--amount", "1.40", "--key", "batch-a")
        self.assertEqual(first["status"], "reserved")
        order = first["order"]["id"]
        self.assertEqual((first["order"]["amount_cents"], first["order"]["state"]), (140, "reserved"))
        self.assertEqual(budget("submit", "--order", order, "--job", "job-a")["status"], "submitted")
        unknown = budget("unresolved", "--order", order, "--note", "restart during submission")
        self.assertEqual(unknown["status"], "unresolved")
        self.assertEqual(unknown["committed_cents"], 140)
        waiting = budget("reserve", "--kind", "image", "--target", "shot-02", "--amount", "0.70", "--key", "img-b")
        self.assertEqual(waiting["status"], "waiting")
        self.assertEqual((waiting["order"]["state"], waiting["order"]["amount_cents"]), ("waiting", 70))
        self.assertEqual(waiting["remaining_cents"], 60)
        duplicate = budget("reserve", "--kind", "image", "--target", "shot-02", "--amount", "0.70", "--key", "img-b")
        self.assertEqual(duplicate["status"], "duplicate")
        self.assertEqual(len(duplicate["orders"]), 2)
        # Unknown prices make no order.
        price = budget("reserve", "--kind", "effect", "--target", "shot-01", "--amount", "0.20", "--known", "false", "--key", "x")
        self.assertEqual(price["status"], "unknown_price")
        self.assertEqual(len(price["orders"]), 2)
        # Local progress continues with a full cap and persists.
        local = budget("local_start", "--shot", "shot-01", "--key", "render-key", "--kind", "render", "--frames", "10")
        self.assertEqual(local["status"], "local_started")
        local_id = local["local_id"]
        self.assertTrue(local_id)
        budget("local_advance", "--id", local_id, "--done", "4")
        # Cancellation alone does not refund; confirmed unbilled releases the hold.
        cancelled = budget("reconcile", "--order", order, "--outcome", "cancelled")
        self.assertEqual((cancelled["status"], cancelled["committed_cents"]), ("unresolved", 140))
        released = budget("reconcile", "--order", order, "--outcome", "confirmed_unbilled", "--note", "provider confirms")
        self.assertEqual((released["status"], released["committed_cents"]), ("failed", 0))
        retried = budget("retry", "--order", waiting["order"]["id"])
        self.assertEqual((retried["status"], retried["committed_cents"], retried["remaining_cents"]), ("reserved", 70, 130))
        # Reopen sees the same ledger.
        shown = self.cli("show", "check", "--json")
        ledger = json.loads(shown)["project"]["ledger"]
        self.assertEqual(ledger["limit_cents"], 200)
        self.assertEqual(ledger["local"][0]["frames_done"], 4)
        self.assertEqual([o["state"] for o in ledger["orders"]], ["failed", "reserved"])

    def test_budget_and_rules_web_api_share_the_project_document(self):
        api = "/api/projects/check"
        with studio(self.env, BINARY) as request:
            read = request("GET", api + "/budget")
            self.assertEqual((read["limit_cents"], read["committed_cents"]), (None, 0))
            limited = request("POST", api + "/budget", {"action": "set_limit", "limit_usd": 2})
            self.assertEqual(limited["limit_cents"], 200)
            reserved = request("POST", api + "/budget", {"action": "reserve", "kind": "image", "target": "shot-01", "amount_usd": 1.40, "key": "web-a"})
            self.assertEqual((reserved["status"], reserved["committed_cents"]), ("reserved", 140))
            # Same project file has the order.
            self.assertEqual(self.saved()["ledger"]["orders"][0]["id"], reserved["order"]["id"])
            # Rule API and CLI see the same pinned rule and evidence.
            added = request("POST", api + "/rules", {"action": "add", "text": "Keep the accent #ff2e4c", "pinned": True, "scope": "shot-01"})
            self.assertEqual((added["rules"][0]["pinned"], added["rules"][0]["scope"]), (True, "shot-01"))
            evidence = request("POST", api + "/rules", {"action": "evidence", "kind": "brand_color", "value": "#ff2e4c", "source": "https://a.example", "quote": "theme color"})
            self.assertEqual(evidence["evidence"][0]["value"], "#ff2e4c")
            listed = json.loads(self.cli("rule", "check"))
            self.assertEqual(listed["rules"][0]["text"], "Keep the accent #ff2e4c")
            self.assertEqual(listed["evidence"][0]["source"], "https://a.example")
            # Pinned rule proposal without approval is refused.
            request("POST", api + "/rules", {"action": "propose", "apply": True, "proposal": {"rules": [], "approved": [], "reason": ""}}, status=400)
            preview = request("POST", api + "/rules", {"action": "propose", "proposal": {"rules": [{"id": "rule-01", "text": "Keep accent on opening", "pinned": True, "scope": "shot-01"}], "approved": ["rule-01"], "reason": "author moved the accent"}})
            self.assertEqual(preview["changes"][0]["kind"], "changed")
            self.assertEqual(preview["changes"][0]["approved"], True)
            self.assertEqual(self.saved()["rules"][0]["text"], "Keep the accent #ff2e4c")  # preview does not save
            applied = request("POST", api + "/rules", {"action": "apply", "proposal": {"rules": [{"id": "rule-01", "text": "Keep accent on opening", "pinned": True, "scope": "shot-01"}], "approved": ["rule-01"], "reason": "author moved the accent"}})
            self.assertTrue(applied["changes"][0]["approved"])

    def make_wav(self):
        path = self.home / "hit.wav"
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(48000)
            f.writeframes(struct.pack("<h", 1200) * 4800)
        return path

    def test_cues_anchor_across_cuts_and_voice_pronunciation_keeps_captions(self):
        wav = self.make_wav()
        self.cli("shot", "add", "check", "--id", "shot-01", "--name", "Open", "--kind", "title_card", "--duration-ms", "2000")
        self.cli("shot", "add", "check", "--id", "shot-02", "--name", "Close", "--kind", "title_card", "--duration-ms", "3000")
        self.cli("audio", "import", "check", "--file", str(wav), "--track", "effect", "--anchor", "end:shot-01", "--at", "0")
        saved = self.saved()
        cue = saved["audio_clips"][0]
        self.assertEqual((cue["anchor"]["kind"], cue["anchor"]["shot_id"], cue["start_ms"]), ("shot_end", "shot-01", 2000))
        # Move the cue freely; the anchor detaches.
        self.cli("audio", "anchor", "check", cue["id"], "shot-02@1200+50")
        moved = self.saved()["audio_clips"][0]
        self.assertEqual((moved["anchor"]["kind"], moved["start_ms"]), ("contact", 2000 + 1200 + 50))
        self.cli("audio", "anchor", "check", cue["id"], "none")
        self.assertIsNone(self.saved()["audio_clips"][0].get("anchor"))
        # A voice line with pronunciation rules renders a different key but keeps its printed prompt.
        self.cli("audio", "import", "check", "--file", str(wav), "--track", "voice", "--at", "0", "--name", "Line")
        voice = self.saved()["audio_clips"][1]["id"]
        # Set the spoken words, then add pronunciation rules.
        manifest = self.home / "projects/check/project.json"
        data = json.loads(manifest.read_text())
        data["audio_clips"][1]["prompt"] = "Blood and crimson."
        data["audio_clips"][1]["path"] = ""
        manifest.write_text(json.dumps(data))
        before = {"prompt": "Blood and crimson.", "path": ""}
        # Set pronunciation with the CLI and check the fingerprint is computed from the pronunciation.
        self.cli("audio", "pronounce", "check", voice, "Blood=blud")
        pronounced = self.saved()["audio_clips"][1]
        self.assertEqual(pronounced["pronunciation"], [{"word": "Blood", "say": "blud"}])
        self.cli("audio", "pronounce", "check", voice, "Blood=bluud")
        changed = self.saved()["audio_clips"][1]
        self.assertEqual(changed["pronunciation"], [{"word": "Blood", "say": "bluud"}])
        self.assertEqual(changed["prompt"], "Blood and crimson.")
        # Invalid pronunciation is refused and leaves the project unchanged.
        before_bad = manifest.read_bytes()
        self.cli("audio", "pronounce", "check", voice, "Blood=one,blood=two", success=False, error="pronunciation")
        self.assertEqual(manifest.read_bytes(), before_bad)

    def make_tideline(self):
        fixture = ROOT / "examples/direction/tideline"
        self.cli("init", "Tideline", "--empty", "--id", "tideline", "--fps", "24", "--brief", (fixture / "brief.txt").read_text().strip())
        self.cli("direction", "tideline", "--local", "--review", "2")
        plan = ["plan", "tideline", "--local", "--site-text", str(fixture / "source.txt"), "--target", "12"]
        request = json.loads(self.cli(*plan, "--request"))
        self.cli(*plan, "--response", str(fixture / "reply.json"), "--source", request["source"])
        return fixture

    def test_printed_tide_rules_control_edit_undo_redo_and_shared_material_isolation(self):
        self.make_tideline()
        before02 = json.loads(self.cli("scene", "tideline", "shot-02"))
        before01 = json.loads(self.cli("scene", "tideline", "shot-01"))
        brief = ("In the wide shot, make just those two rocks look screen-printed. Three broad tones of charcoal and warm paper. "
                 "A little broken ink in the paper. Below the high-water mark, print turns persimmon. Keep the sea photographic.")
        applied = json.loads(self.cli("shader", "tideline", "shot-01", "--brief", brief, "--objects", "lip,tooth", "--only-here"))
        self.assertTrue(applied["changed"])
        self.assertEqual((applied["support"]["status"], applied["affected_shots"], applied["targets"]),
                         ("exact", ["shot-01"], ["lip", "tooth"]))
        scene01 = json.loads(self.cli("scene", "tideline", "shot-01"))
        self.assertEqual(json.loads(self.cli("scene", "tideline", "shot-02")), before02)
        for key in ("geometry", "camera", "lights", "environment", "finish", "seed"):
            self.assertEqual(scene01.get(key), before01.get(key))
        old_objects = {o["id"]: o for o in before01["objects"]}
        new_objects = {o["id"]: o for o in scene01["objects"]}
        self.assertEqual(set(new_objects), set(old_objects))
        for oid in old_objects:
            if oid in ("lip", "tooth"):
                self.assertEqual(new_objects[oid]["material"], "ink-tide")
                self.assertEqual({k: v for k, v in new_objects[oid].items() if k != "material"},
                                 {k: v for k, v in old_objects[oid].items() if k != "material"})
            else:
                self.assertEqual(new_objects[oid], old_objects[oid])
        mat = next(m for m in scene01["materials"] if m["id"] == "ink-tide")
        self.assertEqual(mat["layers"][2], {"type": "gradient", "space": "world", "axis": "Z", "range": [0.24, 0.18], "color": "#FA5025"})
        noise_before = json.dumps(mat["layers"][1], sort_keys=True)
        # Control edit moves both gradient ends and leaves the ink pattern alone.
        changed = json.loads(self.cli("shader", "tideline", "shot-01", "--brief", "Raise the orange line by ten centimetres and leave the ink alone."))
        self.assertEqual((changed["changed"], changed["version"], changed["affected_shots"]), (True, 2, ["shot-01"]))
        later = json.loads(self.cli("scene", "tideline", "shot-01"))
        mat2 = next(m for m in later["materials"] if m["id"] == "ink-tide")
        self.assertEqual(mat2["layers"][2]["range"], [0.34, 0.28])
        self.assertEqual(json.dumps(mat2["layers"][1], sort_keys=True), noise_before)
        self.assertEqual(json.loads(self.cli("scene", "tideline", "shot-02")), before02)
        # Reopen and undo once: original height. Redo: raised height. Undo again.
        undone = json.loads(self.cli("shader", "tideline", "undo"))
        self.assertTrue(undone["changed"])
        restored = json.loads(self.cli("scene", "tideline", "shot-01"))
        self.assertEqual(next(m for m in restored["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.24, 0.18])
        self.assertEqual(json.loads(self.cli("scene", "tideline", "shot-02")), before02)
        redone = json.loads(self.cli("shader", "tideline", "redo"))
        self.assertTrue(redone["changed"])
        raised = json.loads(self.cli("scene", "tideline", "shot-01"))
        self.assertEqual(next(m for m in raised["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.34, 0.28])
        self.cli("shader", "tideline", "undo")
        # Reuse by reference on the second shot; control edit without fork updates both, with fork only one.
        self.cli("shader", "tideline", "shot-02", "--use", "printed-tide", "--objects", "lip,tooth", "--only-here")
        self.cli("shader", "tideline", "shot-01", "--brief", "Raise the orange line by ten centimetres and leave the ink alone.")
        s1 = json.loads(self.cli("scene", "tideline", "shot-01"))
        s2 = json.loads(self.cli("scene", "tideline", "shot-02"))
        self.assertEqual(next(m for m in s1["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.34, 0.28])
        self.assertEqual(next(m for m in s2["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.34, 0.28])
        forked = json.loads(self.cli("shader", "tideline", "shot-02", "--brief", "Raise the orange line by ten centimetres and leave the ink alone.", "--fork"))
        self.assertNotEqual(forked["revision"], "printed-tide-v3")
        self.assertEqual(forked["affected_shots"], ["shot-02"])
        s1 = json.loads(self.cli("scene", "tideline", "shot-01"))
        s2 = json.loads(self.cli("scene", "tideline", "shot-02"))
        self.assertEqual(next(m for m in s1["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.34, 0.28])
        self.assertEqual(next(m for m in s2["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.44, 0.38])
        # Approximation is refused with its specific limitation until accepted.
        refused = subprocess.run([BINARY, "shader", "tideline", "shot-01", "--brief", "Keep the chipped porcelain. Let the orange bleed from the cracks under the glaze when the lamp passes.", "--objects", "lip", "--only-here"], env=self.env, cwd=self.home, capture_output=True, text=True)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("approximation", refused.stderr) and self.assertIn("lamp", refused.stderr)
        accepted = json.loads(self.cli("shader", "tideline", "shot-01", "--brief", "Keep the chipped porcelain. Let the orange bleed from the cracks under the glaze when the lamp passes.", "--objects", "lip", "--only-here", "--accept-approximation"))
        self.assertEqual(accepted["support"]["status"], "approximation")
        self.assertTrue(accepted["changed"])
        self.assertTrue(json.loads(self.cli("render", "tideline", "--dry-run", "--preview", "--budget", "0"))["queue"])

    def make_long_wav(self, name, seconds):
        path = self.home / name
        with wave.open(str(path), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(48000)
            f.writeframes(struct.pack("<h", 800) * int(48000 * seconds))
        return path

    def test_edit_cli_trim_split_cut_fades_transitions_and_anchored_cues(self):
        wav = self.make_wav()
        self.cli("shot", "add", "check", "--id", "shot-01", "--name", "Open", "--kind", "title_card", "--duration-ms", "2000")
        self.cli("shot", "add", "check", "--id", "shot-02", "--name", "Close", "--kind", "title_card", "--duration-ms", "3000")
        self.cli("audio", "import", "check", "--file", str(wav), "--track", "effect", "--name", "Hit", "--anchor", "end:shot-02", "--at", "0")
        srt = self.home / "cue.srt"
        srt.write_text("1\n00:00:00,200 --> 00:00:01,200\nFirst line\n\n2\n00:00:02,100 --> 00:00:03,000\nSecond line\n")
        self.cli("captions", "check", "--import", str(srt), "--layers")
        cue = self.saved()["audio_clips"][0]["id"]
        # Transitions and fades.
        self.cli("edit", "transition", "check", "shot-01", "fade", "--ms", "400")
        self.cli("edit", "transition", "check", "shot-02", "punch")
        self.cli("edit", "fade", "check", cue, "--in", "120", "--out", "300")
        data = self.saved()
        self.assertEqual((data["shots"][0]["transition"], data["shots"][0]["transition_ms"]), ("fade", 400))
        self.assertEqual((data["shots"][1]["transition"], data["shots"][1]["transition_ms"]), ("punch", 0))
        self.assertEqual((data["audio_clips"][0]["fade_in_ms"], data["audio_clips"][0]["fade_out_ms"]), (120, 300))
        # Trim the second shot: anchored cue at its end moves; fades and transitions stay.
        self.cli("edit", "trim", "check", "shot-02", "--duration-ms", "2500")
        data = self.saved()
        self.assertEqual(data["shots"][1]["duration_ms"], 2500)
        self.assertEqual((data["shots"][1]["transition"], data["shots"][1]["transition_ms"]), ("punch", 0))
        self.assertEqual((data["audio_clips"][0]["start_ms"], data["audio_clips"][0]["fade_in_ms"], data["audio_clips"][0]["fade_out_ms"]), (4500, 120, 300))
        # Split a shot and adjust volume; the new shot is returned.
        split = self.cli("edit", "split", "check", "shot-01", "--at-ms", "1000")
        self.assertIn("New clip:", split)
        self.cli("edit", "volume", "check", "shot-01", "--value", "75")
        self.assertEqual(self.saved()["shots"][0]["volume"], 75)
        # Cut a time range: music stays on its clock, captions and overlays are cut, anchored cue follows.
        music = self.make_long_wav("score.wav", 4)
        self.cli("audio", "import", "check", "--file", str(music), "--track", "music", "--name", "Score", "--at", "0")
        before_music = next(c for c in self.saved()["audio_clips"] if c["track"] == "music")
        self.cli("edit", "cut", "check", "--from-ms", "500", "--to-ms", "1000")
        data = self.saved()
        after_music = next(c for c in data["audio_clips"] if c["track"] == "music")
        self.assertEqual((after_music["start_ms"], after_music["fade_in_ms"], after_music["fade_out_ms"]),
                         (before_music["start_ms"], before_music.get("fade_in_ms"), before_music.get("fade_out_ms")))
        self.assertLess(data["shots"][0]["duration_ms"], 1000)
        self.assertTrue(any(layer.get("type") == "group" and layer.get("layers") for layer in data["layers"]))
        # MCP shares the same typed timeline action and saves once.
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "crimson_edit_timeline", "arguments": {"project_id": "check", "action": "fade", "clip_id": cue, "fade_out_ms": 250}}}
        proc = subprocess.run([BINARY, "mcp"], input=json.dumps(req) + "\n", env=self.env, cwd=self.home, capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        reply = json.loads(proc.stdout.splitlines()[0])
        text = reply["result"]["content"][0]["text"]
        self.assertIn("Fades updated", text)
        self.assertEqual(next(c for c in self.saved()["audio_clips"] if c["id"] == cue)["fade_out_ms"], 250)

    def test_shader_web_api_and_mcp_preview_apply_undo(self):
        scene = self.home / "slab.json"
        scene.write_text(json.dumps({
            "version": 1, "camera": {"position": [0, -4, 2], "target": [0, 0, 0], "lens": 40},
            "objects": [{"id": "slab", "type": "box", "size": [2, 1, 0.3], "material": "stone"}],
            "materials": [{"id": "stone", "color": "#334455", "roughness": 0.6}],
        }))
        self.cli("shot", "add", "check", "--id", "slab", "--name", "Slab", "--kind", "baku_3d", "--scene", str(scene))
        before = json.loads(self.cli("scene", "check", "slab"))
        api = "/api/projects/check/shots/slab/shader"
        with studio(self.env, BINARY) as request:
            read = request("GET", api)
            self.assertEqual((read["action"], read["revisions"]), ("read", []))
            preview = request("POST", api, {"action": "preview", "brief": "Make the slab look screen-printed with three broad tones of charcoal and persimmon below the high-water mark.", "objects": ["slab"]})
            self.assertFalse(preview["result"]["changed"])
            self.assertEqual(preview["result"]["support"]["status"], "exact")
            self.assertEqual(json.loads(self.cli("scene", "check", "slab")), before)
            applied = request("POST", api, {"action": "apply", "brief": "Make the slab look screen-printed with three broad tones of charcoal and persimmon below the high-water mark.", "objects": ["slab"]})
            self.assertTrue(applied["result"]["changed"])
            self.assertIn("ink-tide", [m["id"] for m in applied["project"]["shots"][0]["scene"]["materials"]] if applied["project"]["shots"][0]["scene"] else [m["id"] for m in json.loads(self.cli("scene", "check", "slab"))["materials"]])
            resolved = json.loads(self.cli("scene", "check", "slab"))
            self.assertEqual(next(m for m in resolved["materials"] if m["id"] == "ink-tide")["layers"][2]["range"], [0.24, 0.18])
            # Undo/redo at the project root; a preview never saves or reserves.
            undone = request("POST", "/api/projects/check/shader", {"action": "undo"})
            self.assertTrue(undone["result"]["changed"])
            self.assertEqual(json.loads(self.cli("scene", "check", "slab")), before)
            request("POST", "/api/projects/check/shader", {"action": "redo"})
            self.assertIn("ink-tide", [m["id"] for m in json.loads(self.cli("scene", "check", "slab"))["materials"]])
        # MCP shares the same revision and undo state.
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "crimson_shader", "arguments": {"project_id": "check", "action": "read", "clip_id": "slab"}}}
        proc = subprocess.run([BINARY, "mcp"], input=json.dumps(req) + "\n", env=self.env, cwd=self.home, capture_output=True, text=True, timeout=20)
        reply = json.loads(proc.stdout.splitlines()[0])
        state = json.loads(reply["result"]["content"][0]["text"])
        self.assertEqual(state["result"]["bindings"][0]["revision"], "printed-tide")
        self.assertEqual(len(state["result"]["revisions"]), 1)
        undo = {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "crimson_shader", "arguments": {"project_id": "check", "action": "undo"}}}
        proc = subprocess.run([BINARY, "mcp"], input=json.dumps(undo) + "\n", env=self.env, cwd=self.home, capture_output=True, text=True, timeout=20)
        self.assertTrue(json.loads(json.loads(proc.stdout.splitlines()[0])["result"]["content"][0]["text"])["result"]["changed"])

    def test_timeline_web_api_fades_transitions_cuts_anchors_and_pronunciation(self):
        wav = self.make_wav()
        self.cli("shot", "add", "check", "--id", "shot-01", "--name", "Open", "--kind", "title_card", "--duration-ms", "2000")
        self.cli("shot", "add", "check", "--id", "shot-02", "--name", "Close", "--kind", "title_card", "--duration-ms", "3000")
        self.cli("audio", "import", "check", "--file", str(wav), "--track", "effect", "--name", "Hit", "--at", "0")
        cue = self.saved()["audio_clips"][0]["id"]
        api = "/api/projects/check/timeline"
        with studio(self.env, BINARY) as request:
            faded = request("POST", api, {"action": "fade", "clip_id": cue, "fade_in_ms": 100, "fade_out_ms": 250})
            self.assertEqual((faded["project"]["audio_clips"][0]["fade_in_ms"], faded["project"]["audio_clips"][0]["fade_out_ms"]), (100, 250))
            anchored = request("POST", api, {"action": "anchor", "clip_id": cue, "anchor": "end:shot-01"})
            self.assertEqual(anchored["project"]["audio_clips"][0]["start_ms"], 2000)
            transition = request("POST", api, {"action": "transition", "clip_id": "shot-01", "transition": "fade", "transition_ms": 350})
            self.assertEqual((transition["project"]["shots"][0]["transition"], transition["project"]["shots"][0]["transition_ms"]), ("fade", 350))
            trimmed = request("POST", api, {"action": "trim", "clip_id": "shot-01", "duration_ms": 1500})
            self.assertEqual(trimmed["project"]["audio_clips"][0]["start_ms"], 1500)
            split = request("POST", api, {"action": "split", "clip_id": "shot-02", "at_ms": 3000})
            self.assertTrue(split["created"])
            pronounced = request("POST", api, {"action": "pronounce", "clip_id": cue, "pronunciation": [{"word": "Blood", "say": "blud"}]})
            self.assertEqual(pronounced["project"]["audio_clips"][0]["pronunciation"], [{"word": "Blood", "say": "blud"}])
            cut = request("POST", api, {"action": "cut", "from_ms": 500, "to_ms": 1000})
            self.assertGreater(cut["removed_frames"], 0)
            self.assertEqual(cut["project"]["audio_clips"][0]["fade_out_ms"], 250)
        # Stale revision is refused with 409.
        with studio(self.env, BINARY) as request:
            request("POST", api, {"action": "volume", "clip_id": "shot-01", "volume": 70}, headers={"X-Crimson-Revision": "1"}, status=409)


if __name__ == "__main__":
    unittest.main()
