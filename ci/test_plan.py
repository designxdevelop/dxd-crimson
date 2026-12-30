"""Exercise the CI selection rules without GitHub access."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import package_inputs
import plan

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))
import test_films


class Planning(unittest.TestCase):
    def test_film_renderer_and_media_changes_build_each_desktop(self):
        for path in ("bridges/bloodshot/crimson_studio.blood", "src/film_ui.blood", "src/studio_host.blood",
                     "scripts/build-windows-bloodshot.ps1", "scripts/build-port-ffmpeg.sh", "scripts/package-linux.sh",
                     "tests/test_film_gpu.py", "tests/test_directed_bloodshot.py",
                     "tests/test_mcp_direction.py", "tests/test_bloodshot_recovery.py",
                     "ci/orbstack.py", "ci/linux.Dockerfile", "ci/local-linux.sh",
                     "ci/local_windows.py", "ci/windows_checks.py", "ci/windows_bundle.py", "ci/start-windows-worker.ps1"):
            self.assertTrue(plan.film_inputs([path]), path)
        self.assertFalse(plan.film_inputs(["src/desktop.blood", "README.md", "docs/film-code.md"]))

    def test_independent_changes(self):
        self.assertEqual(plan.affected(["src/desktop.blood", "src/update.blood"]), "app")
        self.assertEqual(plan.affected(["ci/player/play.c", "tests/test_curves.c"]), "player")

    def test_version_bumps_and_toolchain_changes(self):
        paths = ["src/edit.blood", "docs/editing.md", "macos/Info.plist", "package.blood"]
        old = b'    version: "1.0.3"\n    toolchain: "0.0.21"'
        new = old.replace(b"1.0.3", b"1.0.4")
        with patch.object(plan.subprocess, "check_output", side_effect=[old, new]):
            self.assertEqual(plan.affected(paths), "app")
        with patch.object(plan.subprocess, "check_output", side_effect=[old, new.replace(b"21", b"22")]):
            self.assertEqual(plan.affected(paths), "all")

    def test_shared_unknown_empty_and_renames(self):
        for path in ["assets/looks/world.png", "native/port/sys.c", "package.lock", "tests/test_films.py",
                     ".github/workflows/build.yml", "src/new.c", "unknown", "ci/plan.py"]:
            self.assertEqual(plan.affected([path]), "all")
        self.assertEqual(plan.affected([]), "all")
        self.assertEqual(plan.affected(["ci/player/play.c", "src/file.blood"]), "all")

    def test_missing_or_unavailable_evidence_runs_everything(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output"
            for event, ref in [("push", "refs/heads/main"), ("push", "refs/tags/test-build"),
                               ("workflow_dispatch", "refs/heads/main"), ("pull_request", "refs/pull/21/merge")]:
                env = dict(GITHUB_EVENT_NAME=event, GITHUB_REF=ref, GITHUB_OUTPUT=str(output),
                           GITHUB_REPOSITORY="owner/app", GITHUB_SHA="merge")
                output.write_text("")
                with patch.dict(os.environ, env), patch.object(plan, "api", side_effect=OSError) as api, \
                        patch.object(plan.subprocess, "check_output", side_effect=["abc", OSError()]):
                    plan.main()
                    film = "film=true\n" if event == "pull_request" else ""
                    self.assertEqual(output.read_text(), "scope=all\ntree=abc\n" + film)
                    self.assertEqual(api.called, event == "push" and ref == "refs/heads/main")

    def setUp(self):
        self.pr = dict(merged_at="today", merge_commit_sha="merge", number=21,
                       base=dict(ref="main"), head=dict(repo=dict(full_name="owner/app"), sha="head"))
        self.run = dict(id=42, head_repository=dict(full_name="owner/app"), head_sha="head",
                        event="pull_request", conclusion="success", pull_requests=[])
        self.step = dict(name="Verified PR 21 tree abc", conclusion="success")
        self.job = dict(name="linux-checks", conclusion="success", steps=[self.step])

    def verify(self):
        with patch.object(plan, "api", side_effect=[[self.pr], dict(workflow_runs=[self.run]),
                                                   dict(jobs=[self.job])]):
            return plan.verified_run("owner/app", "merge", "abc")

    def test_only_same_repository_and_exact_green_tree(self):
        self.assertEqual(self.verify(), 42)
        for obj, field, value in [
            (self.pr, "merged_at", None), (self.pr, "merge_commit_sha", "other"),
            (self.pr["head"]["repo"], "full_name", "fork/app"),
            (self.run, "conclusion", "failure"), (self.run, "event", "push"),
            (self.pr, "number", 22), (self.run, "head_sha", "other"),
            (self.job, "conclusion", "cancelled"), (self.step, "name", "Verified PR 21 tree def"),
            (self.step, "conclusion", "skipped"),
        ]:
            with self.subTest(field=field), patch.dict(obj, {field: value}):
                self.assertIsNone(self.verify())

    def test_preflight_verifies_required_inputs_before_outputs(self):
        self.assertEqual(package_inputs.missing_inputs(ROOT), [])
        package_inputs.verify_inputs(ROOT)

        with tempfile.TemporaryDirectory() as folder:
            fake_root = Path(folder) / "repo"
            for rel in package_inputs.REQUIRED_DIRS:
                (fake_root / rel).mkdir(parents=True, exist_ok=True)
            for rel in package_inputs.REQUIRED_FILES:
                target = fake_root / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("ok", encoding="utf-8")
            self.assertEqual(package_inputs.missing_inputs(fake_root), [])

            # Removing a fixture/packaging directory must fail plan before writing outputs.
            shutil.rmtree(fake_root / "skills")
            self.assertEqual(package_inputs.missing_inputs(fake_root), ["directory:skills"])
            output = Path(folder) / "output"
            output.write_text("", encoding="utf-8")
            env = dict(
                GITHUB_EVENT_NAME="pull_request",
                GITHUB_REF="refs/pull/99/merge",
                GITHUB_OUTPUT=str(output),
                GITHUB_REPOSITORY="owner/app",
                GITHUB_SHA="merge",
            )
            with patch.dict(os.environ, env):
                with self.assertRaises(FileNotFoundError) as ctx:
                    plan.main(root=fake_root)
            self.assertIn("directory:skills", str(ctx.exception))
            self.assertEqual(output.read_text(encoding="utf-8"), "")

            # Restoring the directory and removing a required file also fails closed.
            (fake_root / "skills").mkdir()
            (fake_root / "opencode.json").unlink()
            with self.assertRaises(FileNotFoundError) as ctx:
                package_inputs.verify_inputs(fake_root)
            self.assertIn("file:opencode.json", str(ctx.exception))

    def test_fixture_images_generated_once_and_copied_with_isolation(self):
        if shutil.which("ffmpeg") is None:
            self.skipTest("ffmpeg is not installed")
        with tempfile.TemporaryDirectory(prefix="crimson-fixture-img-") as folder:
            base = Path(folder)
            calls = []
            real_ffmpeg = test_films.ffmpeg

            def counting_ffmpeg(*args):
                calls.append(args)
                return real_ffmpeg(*args)

            with patch.object(test_films, "ffmpeg", side_effect=counting_ffmpeg):
                shared = test_films.prepare_fixture_images(base / "fixture-images")
                self.assertEqual(len(calls), 2)
                benches = [
                    test_films.Bench(base, base / f"test {idx}", fixture_images=shared)
                    for idx in range(4)
                ]
                self.assertEqual(len(calls), 2)

            # Compare against direct generation for byte equality, separate inodes, and mutation isolation.
            direct = base / "direct"
            direct.mkdir()
            for name in test_films.FIXTURE_IMAGE_NAMES:
                real_ffmpeg("-f", "lavfi", "-i", "testsrc=s=1376x768", "-frames:v", "1", direct / name)
                expected = (direct / name).read_bytes()
                inodes = set()
                for bench in benches:
                    copy_path = bench.work / name
                    self.assertFalse(copy_path.is_symlink())
                    self.assertEqual(copy_path.read_bytes(), expected)
                    inodes.add(copy_path.stat().st_ino)
                self.assertEqual(len(inodes), len(benches))

            # Mutating one Bench copy must not affect the template or other Bench workspaces.
            (benches[0].work / "picture.png").write_bytes(b"mutated")
            self.assertNotEqual((benches[1].work / "picture.png").read_bytes(), b"mutated")
            self.assertEqual(
                (benches[1].work / "picture.png").read_bytes(),
                shared["picture.png"].read_bytes(),
            )


if __name__ == "__main__":
    unittest.main()
