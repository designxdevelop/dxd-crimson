"""Offline tests for the standalone synthesizer. The Blood tests cover project and provider policy."""
import array
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave


ROOT = Path(__file__).resolve().parents[1]


def request(**changes):
    base = dict(ms=3123, music=True, effect=True, bpm=84, prompt="Dark clockwork",
                intent="Walnut and bronze", cuts=[
                    dict(at=0, action="A brass key presses in", motion="press", mark=0.50, material="metal")
                ])
    return {**base, **changes}


def samples(path):
    with wave.open(str(path), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (2, 2, 48000)
        return array.array("h", wav.readframes(wav.getnframes()))


def level(data, start, edge=False):
    """20 ms RMS on the left channel. First differences isolate the short hat attacks."""
    at = 2 * round(start * 48000)
    window = data[at:at + 2 * 960:2]
    if edge:
        window = [a - b for a, b in zip(window, window[1:])]
    return math.sqrt(sum(x * x for x in window) / len(window))


@unittest.skipUnless(shutil.which("swiftc"), "Swift compiler required")
class LocalScore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.score = Path(tmp.name) / "score"
        sources = sorted((ROOT / "bridges/local-sound").glob("*.swift"))
        subprocess.run(["swiftc", "-O", "-whole-module-optimization", "-parse-as-library",
                        "-module-cache-path", Path(tmp.name) / "cache", *sources, "-o", cls.score], check=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def render(self, stem="take", invalid=False, **changes):
        result = subprocess.run([self.score, "--render", self.folder / stem],
                                input=json.dumps(request(**changes)), env={}, capture_output=True,
                                timeout=15, text=True)
        if invalid:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("Dark clockwork", result.stderr)
            return
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = [self.folder / f"{stem}-{track}.wav" for track in ("music", "effect")]
        self.assertEqual(json.loads(result.stdout), {"music": paths[0].exists(), "effect": paths[1].exists()})
        return [samples(p) if p.exists() else None for p in paths]

    def test_timing_headroom_and_independence(self):
        music, effect = self.render()
        for data in (music, effect):
            self.assertEqual(len(data), 3123 * 48 * 2)
            self.assertEqual(data[:2].tolist() + data[-2:].tolist(), [0, 0, 0, 0])
            self.assertGreater(max(data), 500)
        self.assertLess(max(abs(x + y) for x, y in zip(music, effect)), 27000)
        self.assertEqual(self.render("repeat"), [music, effect])
        self.assertEqual(self.render("underscore", effect=False), [music, None])
        self.assertEqual(self.render("natural", music=False), [None, effect])
        self.assertNotEqual(self.render("faster", bpm=145)[0], music)
        release = round(0.64 * 3123 * 48) * 2
        self.assertGreater(max(effect[release:release + 480]), 500)

    def test_contacts_follow_the_actor_and_its_material(self):
        cuts = [dict(at=0, action="A still closeup of a switch", motion="", mark=0),
                dict(at=1000, action="Contact", motion="press", mark=0.35, material="glass")]
        _, glass = self.render(ms=4000, music=False, cuts=cuts)
        at = (1000 + 3000 * 35 // 100) * 96
        self.assertFalse(any(glass[:at]))
        self.assertGreater(max(glass[at:at + 96 * 5]), 500)
        cuts[1]["material"] = "stone"
        _, stone = self.render("stone", ms=4000, music=False, cuts=cuts)
        self.assertNotEqual(stone, glass)
        self.assertEqual(self.render("empty", music=False, cuts=cuts[:1]), [None, None])

    def test_cue_gates_reflections_and_does_not_leak(self):
        music, effect = self.render(prompt="A soft score.\n0:00.3 Silence\n0:02 Resume\n0:02.5 Click")
        self.assertTrue(any(music[:96 * 250]))
        for data in (music, effect):
            self.assertFalse(any(data[96 * 300:96 * 2000]))
            self.assertTrue(any(data[96 * 2000:]))
        self.assertGreater(max(effect[96 * 2500:96 * 2505]), 500)
        self.assertEqual(self.render("silent", prompt="0:00 Silence"), [None, None])

    def test_requested_groove_follows_the_music_tempo_despite_slow_camera_and_dark_scene(self):
        for i, (request, bpm, tempo) in enumerate([
                ("Foley and a warm house beat.", 0, 120),
                ("Restrained, light upbeat stutter-house. No repetitive pounding.", 0, 122),
                ("Upbeat EDM.", 127.5, 127.5),
                ("Stutter house.", 100, 100)]):
            prompt = "An amber vase turns slowly. A soft studio light crosses it. No screen text. " + request
            args = dict(prompt=prompt, intent="Dark tones, minimal movement, slow camera.", bpm=bpm, ms=4500)
            music, effects = self.render(f"mix{i}", **args)
            self.assertEqual(self.render(f"solo{i}", effect=False, **args), [music, None])
            self.assertEqual(self.render(f"fx{i}", music=False, **args), [None, effects])
            beat = 60 / tempo
            for j in range(5):
                # A short kick on the beat and brighter hats in between.
                self.assertGreater(level(music, j * beat + 0.004), 2000)
                offbeat = (j + 0.5) * beat
                hat = level(music, offbeat + 0.007, edge=True)
                self.assertGreater(hat, max(300, 3 * level(music, offbeat - 0.037, edge=True)))
            self.assertLess(max(abs(x + y) for x, y in zip(music, effects)), 27000)

    def test_stutter_chops_chords_even_without_drums_and_bass(self):
        def chords(style):
            return self.render(style, prompt=f"Soft {style} music. No drums or bass.", bpm=120, effect=False)[0]

        regular = chords("house")
        chopped = chords("stutter-house")
        self.assertLess(level(chopped, 0.118), level(chopped, 0.170) * 0.25)
        self.assertGreater(level(regular, 0.118), level(regular, 0.170) * 0.5)

    def test_house_is_not_a_building_and_negative_directions_survive(self):
        for i, prompt in enumerate(["A shot of a house. Ambient.", "Ambient. No upbeat EDM.",
                                    "Ambient. Avoid a house beat.", "House beat without a kick.",
                                    "Stutter-house. No drums.", "Beatless EDM."]):
            music, _ = self.render(f"quiet{i}", prompt=prompt, bpm=120, effect=False)
            self.assertLess(level(music, 0.004), 500)
        music, effects = self.render("drop", prompt="House music.\n0:01 Break\n0:02 Drop\n0:03 Silence",
                                     ms=4200, bpm=120)
        self.assertLess(level(music, 1.257, edge=True), level(music, 2.257, edge=True) * 0.25)
        for data in (music, effects):
            self.assertFalse(any(data[96 * 3000:]))

    def test_clock_duration_and_opening_cue_keep_the_music_request(self):
        for i, prompt in enumerate(["0:04 film. A warm house beat.", "16:9. Stutter house.",
                                    "0:00 Music: stutter house.\n0:02 Drop."]):
            music, _ = self.render(f"clock{i}", prompt=prompt, ms=4000, bpm=120, effect=False)
            self.assertGreater(level(music, 0.004), 2000)
            self.assertGreater(level(music, 0.257, edge=True), 300)

    def test_timed_controls_mute_only_the_requested_parts(self):
        # No drums means no off-beat hats, even when the same line names
        # the music. Keep the chord, and bring the drums back at the drop.
        music, fx = self.render(prompt="Warm house track. Studio.\n0:00 Music without drums\n"
                                       "0:02 Drop, no bass\n0:03 Mute music\n0:04 Resume",
                                ms=5600, bpm=120)
        self.assertGreater(level(music, 0.08), 500)
        self.assertLess(level(music, 0.257, edge=True), level(music, 2.257, edge=True) * 0.25)
        self.assertFalse(any(music[96 * 3000:96 * 4000]))
        self.assertTrue(any(fx[96 * 3000:96 * 4000]))
        self.assertGreater(level(music, 4.004), 2000)

    def test_longer_groove_opens_up_and_respects_an_explicit_build(self):
        args = dict(ms=22000, bpm=120, effect=False)
        music, _ = self.render(prompt="Warm house beat.", **args)
        build, _ = self.render("build", prompt="Warm house beat.\n0:15 Build\n0:18 Drop", **args)
        # Bar nine leaves the chord alone by default. The surrounding bars
        # keep their pulse, and a requested build takes priority.
        self.assertGreater(level(music, 16.08), 400)
        for data, t in [(music, 14.257), (music, 18.257), (build, 16.257)]:
            self.assertGreater(level(data, t, edge=True), 3 * level(music, 16.257, edge=True))

    def test_moving_an_edit_moves_the_return_and_keeps_the_opening(self):
        def score(cut):
            action = dict(action="A reveal", motion="turn", mark=1)
            return self.render(f"edit{cut}", ms=48000, prompt="Stutter house", bpm=120, effect=False,
                               cuts=[dict(at=0, **action), dict(at=cut, **action)])[0]
        early, late = score(22000), score(26000)
        self.assertEqual(early[:96 * 18000], late[:96 * 18000])
        for full, rest, t in [(late, early, 20.257), (early, late, 24.257)]:
            self.assertGreater(level(full, t, edge=True), 3 * level(rest, t, edge=True))
        for track, entry in [(early, 22), (late, 26)]:
            self.assertGreater(level(track, entry + 0.004), 2000)

    def test_limits_and_collisions_leave_existing_files_untouched(self):
        for bad in [dict(ms=600001), dict(cuts=[]), dict(bpm=300), dict(ms=-1),
                    dict(cuts=[dict(at=0, motion="turn", action="spin", mark=2)])]:
            self.render(invalid=True, **bad)
        self.assertFalse(list(self.folder.iterdir()))
        old = self.folder / "take-effect.wav"
        old.write_bytes(b"old")
        self.render(invalid=True)
        self.assertEqual(old.read_bytes(), b"old")
        self.assertFalse((self.folder / "take-music.wav").exists())
        (self.folder / "link-music.wav").symlink_to(old)
        self.render("link", invalid=True)
        self.assertEqual(old.read_bytes(), b"old")


if __name__ == "__main__":
    unittest.main()
