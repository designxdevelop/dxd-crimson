"""Offline release guard tests. Run python3 tests/test_bloodshot_upgrade.py.

To verify an existing real Metal comparison too, pass --report /path/to/report.json.
The suite never runs a compiler, downloads sources or starts a GPU job.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "bridges/bloodshot/release.json"
BUILD = ROOT / "scripts/build-bloodshot.sh"
sys.path.insert(0, str(ROOT / "scripts"))
from compare_bloodshot import compatibility, differences, digest, FRAMES, GLASS  # noqa: E402


def run(*command, **env):
    return subprocess.run(command, env=dict(os.environ, **env), capture_output=True, text=True, timeout=10)


class ReleaseContract(unittest.TestCase):
    def test_release_pins(self):
        fields = json.loads(PIN.read_text())
        self.assertRegex(fields["revision"], "^[a-f0-9]{40}$")
        self.assertRegex(fields["version"], r"^\d+\.\d+\.\d+")
        self.assertRegex(fields["compiler"], r"^blood-\d+\.\d+\.\d+-[a-f0-9]{9}$")
        self.assertRegex(fields["archive_sha256"], "^[a-f0-9]{64}$")
        self.assertRegex(fields["history3d_sha256"], "^[a-f0-9]{64}$")
        self.assertTrue((ROOT / "scripts/portable-bloodshot-pose.blood").is_file())
        if fields["metal_header_sha256"] != "":
            self.assertRegex(fields["metal_header_sha256"], "^[a-f0-9]{64}$")
            self.assertTrue((PIN.parent / "metal-budget.patch").is_file())

    def test_portable_archive_guard_and_existing_stage(self):
        with tempfile.TemporaryDirectory(prefix="Film stage ") as tmp:
            directory = Path(tmp) / "renderer"
            archive = Path(tmp) / "wrong.tar.gz"
            archive.write_bytes(b"not the pinned tarball")
            args = (sys.executable, "-I", ROOT / "scripts/prepare-bloodshot.py", directory, "--archive", archive)
            bad = run(*args)
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("does not match", bad.stderr)
            self.assertEqual(list(Path(tmp).iterdir()), [archive])
            directory.mkdir()
            marker = directory / "user.txt"
            marker.write_bytes(b"keep")
            taken = run(*args)
            self.assertNotEqual(taken.returncode, 0)
            self.assertIn("already exists", taken.stderr)
            self.assertEqual(marker.read_bytes(), b"keep")

    def test_compatibility_rejects_removed_choices_fields_and_narrower_ranges(self):
        previous = {"shape": {"type": "choice", "choices": ["perfume", "vessel"]},
                    "samples": {"type": "integer", "min": 1, "max": 64, "default": 8}}
        current = {**{k.split("=")[0]: {} for k in GLASS}, **previous}
        change = compatibility(previous, {**current, "samples": {**previous["samples"], "default": 16}})
        self.assertEqual(change["changed_defaults"], ["samples"])
        for item in ({"shape": {"type": "choice", "choices": ["vessel"]}},
                     {"samples": {"type": "integer", "max": 32}},
                     {"samples": {"type": "integer", "min": 2}}, {"samples": {"type": "string"}}):
            with self.assertRaises(ValueError):
                compatibility(previous, {**current, **item})
        current.pop("directed")
        with self.assertRaisesRegex(ValueError, "directed"):
            compatibility(previous, current)

    def test_metrics_use_decoded_channels(self):
        stats, delta = differences(b"\x00\x0a\xff", b"\x02\x0b\xf9")
        self.assertEqual(stats, {"rgb_identical": False, "max_abs_8bit": 6, "mean_abs_8bit": 3})
        self.assertEqual(delta, bytes((2, 1, 6)))

    @unittest.skipUnless(shutil.which("bash"), "needs Bash")
    def test_release_never_accepts_candidate_options(self):
        for flags in (["--candidate"], ["--no-metal-patch"], ["--fetch", "--no-metal-patch"],
                      ["--ensure", "--baseline", "other"], ["--candidate", "anything", "--fetch"]):
            trial = run("bash", BUILD, *flags)
            self.assertEqual(trial.returncode, 2, (flags, trial.stderr))


@unittest.skipUnless(platform.system() == "Darwin" and platform.machine() == "arm64", "Apple silicon build")
class GuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Bloodshot pin test ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.script = self.home / "scripts" / BUILD.name
        self.script.parent.mkdir()
        shutil.copy2(BUILD, self.script)
        self.bridge = self.home / "bridges/bloodshot"
        self.bridge.mkdir(parents=True)
        self.pin = json.loads(PIN.read_text())
        self.pin["metal_header_sha256"] = "a" * 64
        self.pin_file = self.bridge / "release.json"
        self.pin_file.write_text(json.dumps(self.pin))
        self.source = self.home / ".local/share/bloodshot" / self.pin["version"]
        tc = self.pin["compiler"]
        self.host = self.source / "src/mac/pathtrace_strips.h"
        for folder in ("scripts", "src/mac", "src/examples/flagship", "pkg/ui", "tools", f".toolchain/{tc}/bin/std-store"):
            (self.source / folder).mkdir(parents=True)
        for item in ("scripts/bloodshot", "LICENSE", "THIRD-PARTY-NOTICES.md", f".toolchain/{tc}/bin/std-store/sysroot.k2"):
            (self.source / item).touch()
        self.host.write_text("upstream host has changed")
        (self.source / "workspace.blood").write_text('toolchain: "' + tc.split("-")[1] + '"\n')
        (self.source / "scripts/BLOOD_SHA").write_text(tc.split("-")[2])
        self.compiler = self.source / ".toolchain" / tc / "bin/blood"
        self.compiler.touch(mode=0o755)
        self.baseline = self.bridge / "crimson_studio"
        self.baseline.write_text("do not replace")
        self.baseline.chmod(0o755)

    def invoke(self, *args):
        return run(self.script, *args, HOME=str(self.home), CRIMSON_BLOODSHOT_SOURCE="")

    def test_candidate_and_approved_build_both_guard_scheduler(self):
        candidate = ("--candidate", self.source, "--baseline", self.baseline)
        for args in ((), candidate):
            trial = self.invoke(*args)
            self.assertNotEqual(trial.returncode, 0)
            self.assertIn("Incompatible Metal host", trial.stderr)
            self.assertEqual(self.baseline.read_text(), "do not replace")
            self.assertEqual(self.host.read_text(), "upstream host has changed")
        self.compiler.unlink()
        self.assertIn("compiler or standard library", self.invoke(*candidate).stderr)

    def test_missing_guard_is_not_consent_to_omit_patch(self):
        del self.pin["metal_header_sha256"]
        self.pin_file.write_text(json.dumps(self.pin))
        trial = self.invoke()
        self.assertNotEqual(trial.returncode, 0)
        self.assertIn("metal_header_sha256", trial.stderr)

    def test_package_rechecks_a_changed_pin(self):
        for item in ["NOTICE.txt", "metal-budget.patch", "crimson_studio.blood"]:
            (self.bridge / item).write_text("present")
        os.utime(self.baseline, (2_000_000_000, 2_000_000_000))
        self.assertEqual(self.invoke("--ensure").returncode, 0)
        os.utime(self.pin_file, (2_000_000_001, 2_000_000_001))
        self.assertIn("Incompatible Metal host", self.invoke("--ensure").stderr)


def check_report(path):
    report = json.loads(path.read_text())
    assert digest((path.parent / "crimson_studio").read_bytes()) == report["candidate_sha256"]
    assert digest(Path(report["baseline"]).read_bytes()) == report["baseline_sha256"]
    assert report["frames"] == FRAMES
    for case in ("stock", "glass"):
        study = report["studies"][case]
        assert (path.parent / f"{case}.png").is_file()
        for who in (["baseline", "candidate"] if "baseline" in study else ["candidate"]):
            assert len(study[who]["read_ms"]) == len(FRAMES) and study[who]["wall_ms"] > 0
            assert len(set(study[who]["rgb_sha256"])) > 1
            for f in FRAMES:
                assert (path.parent / f"{who}-{case}" / f"f{f}.png").is_file()
        if "baseline" in study:
            for i, d in enumerate(study["comparison"]):
                expected = study["baseline"]["rgb_sha256"][i] == study["candidate"]["rgb_sha256"][i]
                assert d["rgb_identical"] == expected
    print("Verified comparison artifacts in", path.parent)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--report", action="append", type=Path, default=[])
    args, rest = parser.parse_known_args()
    for report in args.report:
        check_report(report)
    unittest.main(argv=[sys.argv[0], *rest])
