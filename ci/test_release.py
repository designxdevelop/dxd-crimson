"""Test release routing and the Linux handoff offline. No Docker daemon, SSH or GitHub required."""
import hashlib
import io
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import orbstack
import release

ROOT = Path(__file__).resolve().parents[1]
KEY = "test updater public key"
SHA = "a" * 40


@patch("release.platform.machine", return_value="arm64")
@patch("release.platform.system", return_value="Darwin")
@patch("release.shutil.which", return_value="/bin/tool")
class Routing(unittest.TestCase):
    def test_missing_or_nonlocal_context(self, *_):
        for exc in (FileNotFoundError(), subprocess.TimeoutExpired("docker", 12)):
            with patch("orbstack.sp.check_output", side_effect=exc):
                self.assertEqual(release.routes(False), ["mac"])
        with patch("orbstack.sp.check_output", return_value="tcp://elsewhere") as probe:
            self.assertEqual(release.routes(False), ["mac"])
            probe.assert_called_once()
        with patch("orbstack.sp.check_output", side_effect=["unix:///tmp/socket", "Other engine"]):
            self.assertEqual(release.routes(False), ["mac"])

    def test_online_and_forced_cloud(self, *_):
        with patch("orbstack.sp.check_output", side_effect=["unix:///tmp/socket", "OrbStack"]) as probe:
            self.assertEqual(release.routes(True), [])
            probe.assert_not_called()
            self.assertEqual(release.routes(False), ["mac", "linux", "arm64"])
            for call in probe.call_args_list:
                self.assertEqual(call.args[0][:3], ["docker", "--context", "orbstack"])
        with patch("release.shutil.which", return_value=None), patch("orbstack.available", return_value=True):
            self.assertEqual(release.routes(False), ["linux", "arm64"])

    def test_plan_has_no_side_effects_and_hosted_bypasses_personal_machines(self, *_):
        with patch("release.fetch_main") as fetch, patch("release.gh") as gh, \
                patch("release.configured_pc") as pc, patch("orbstack.available", return_value=True) as local, \
                patch("release.run_local") as run, patch("sys.stdout", io.StringIO()) as output:
            with patch("sys.argv", ["release.py", "--plan", "--hosted"]):
                release.main()
            local.assert_not_called()
            self.assertEqual(output.getvalue().count("Blacksmith"), 7)
            with patch("sys.argv", ["release.py", "--plan", "--prepare-linux", "/unused/crimson-test"]):
                release.main()
            self.assertIn("linux/amd64", output.getvalue())
            self.assertIn("linux/arm64", output.getvalue())
            pc.assert_not_called()
            with patch("sys.argv", ["release.py", "--plan"]):
                release.main()
            for suite in ("player", "recorder-linux", "recorder-wayland"):
                self.assertIn(suite + " local in OrbStack after Linux x64", output.getvalue())
            for operation in (fetch, gh, run):
                operation.assert_not_called()

    def test_mid_build_disconnect_and_failure(self, *_):
        root = Path("/unused")
        with patch("release.sp.run", side_effect=subprocess.CalledProcessError(75, "mac")):
            self.assertIsNone(release.run_local("mac", root))
        for machine in ("mac", "linux", "arm64"):
            command = "release.sp.run" if machine == "mac" else "orbstack.build"
            with patch(command, side_effect=subprocess.CalledProcessError(1, "test")):
                with self.assertRaises(subprocess.CalledProcessError):
                    release.run_local(machine, root)
            with patch(command, side_effect=subprocess.TimeoutExpired("job", 60)):
                self.assertIsNone(release.run_local(machine, root))
            with patch(command):
                self.assertEqual(release.run_local(machine, root), machine)
        with patch("orbstack.build", side_effect=orbstack.Unavailable("offline")):
            self.assertIsNone(release.run_local("linux", root))


class LinuxBuild(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "src"
        self.root.mkdir()
        shutil.copy(ROOT / "package.blood", self.root)
        self.version = next(l.split('"')[1] for l in (self.root / "package.blood").read_text().splitlines()
                            if l.startswith("    version:"))
        self.image = "sha256:" + "a" * 64

    def setup_build_inputs(self):
        (self.folder / "linux-input.tar").write_bytes(b"source including public updater key")
        (self.root / "ci").mkdir()
        shutil.copy(ROOT / "ci/linux.Dockerfile", self.root / "ci")
        (self.root / "scripts").mkdir()
        for name in orbstack.TOOL_INPUTS:
            shutil.copy(ROOT / "scripts" / name, self.root / "scripts")

    def test_build_context_and_cache(self):
        self.setup_build_inputs()

        def execute(cmd, **kwargs):
            self.assertEqual(cmd[:3], list(orbstack.DOCKER))
            if "buildx" in cmd:
                ctx = cmd[-1]
                self.assertEqual({p.relative_to(ctx).as_posix() for p in ctx.rglob("*") if p.is_file()},
                                 {"Dockerfile", "package.blood", *("scripts/" + f for f in orbstack.TOOL_INPUTS)})
                pin = (ctx / "package.blood").read_text()
                self.assertIn("toolchain:", pin)
                self.assertNotIn("version:", pin)
                if "--target" in cmd:
                    self.assertEqual(cmd[cmd.index("--target") + 1], "tools")
                    self.assertIn("--output=type=cacheonly", cmd)
                else:
                    cmd[cmd.index("--iidfile") + 1].write_text(self.image)
            else:
                self.assertEqual(cmd[3], "run")
                self.assertIn("--rm", cmd)
                self.assertIn("-i", cmd)
                self.assertIn(self.image, cmd)
                for bad in ("-v", "--volume", "--mount", "-t"):
                    self.assertNotIn(bad, cmd)
                self.assertEqual(kwargs["stdin"].read(), b"source including public updater key")
                kwargs["stdout"].write(b"linux output")
        with patch("orbstack.sp.run", side_effect=execute) as runner:
            for target, platform, arch in (("linux", "linux/amd64", "x86_64"), ("arm64", "linux/arm64", "arm64")):
                orbstack.build(self.root, target)
                calls = runner.call_args_list[-3:]
                self.assertTrue(all(platform in c.args[0] for c in calls))
                self.assertEqual(calls[-1].args[0][-1], arch)
                self.assertEqual((self.folder / (target + "-output.tar")).read_bytes(), b"linux output")

    def test_infrastructure_can_fall_back_but_encoder_and_suite_failures_stop(self):
        self.setup_build_inputs()
        for stage, failure, expected in (
                ("tools", subprocess.CalledProcessError(1, "tools"), orbstack.Unavailable),
                ("media", subprocess.CalledProcessError(1, "encoders"), subprocess.CalledProcessError),
                ("media", FileNotFoundError("docker"), orbstack.Unavailable),
                ("run", FileNotFoundError("docker"), orbstack.Unavailable),
                ("run", subprocess.CalledProcessError(125, "docker"), orbstack.Unavailable),
                ("run", subprocess.CalledProcessError(1, "tests"), subprocess.CalledProcessError)):
            def execute(cmd, **kwargs):
                step = "tools" if "--target" in cmd else "media" if "--iidfile" in cmd else "run"
                if stage == step:
                    raise failure
                if step == "media":
                    cmd[cmd.index("--iidfile") + 1].write_text(self.image)
            with self.subTest(stage=stage, failure=failure), patch("orbstack.sp.run", side_effect=execute), \
                    patch("orbstack.available", return_value=True), self.assertRaises(expected):
                orbstack.build(self.root, "linux")

    def test_timeout_cleans_up_only_the_launched_container(self):
        self.setup_build_inputs()
        cid = "b" * 64

        def execute(cmd, **kwargs):
            if "--iidfile" in cmd:
                cmd[cmd.index("--iidfile") + 1].write_text(self.image)
            elif "--cidfile" in cmd:
                cmd[cmd.index("--cidfile") + 1].write_text(cid)
                raise subprocess.TimeoutExpired(cmd, 3900)
            elif "rm" in cmd:
                raise FileNotFoundError("Docker stopped")
        with patch("orbstack.sp.run", side_effect=execute) as runner, self.assertRaises(subprocess.TimeoutExpired):
            orbstack.build(self.root, "linux")
        self.assertEqual(runner.call_args.args[0], [*orbstack.DOCKER, "rm", "-f", cid])

    def make_archive(self, target, arch=None, key=KEY, extra=False):
        def add(tar, name, data):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
        data = io.BytesIO()
        machine = arch if arch is not None else orbstack.TARGETS[target][2]
        elf = b"\x7fELF\x02\x01" + bytes(12) + machine.to_bytes(2, "little")
        with tarfile.open(mode="w:gz", fileobj=data) as app:
            add(app, "Crimson/share/VERSION", self.version.encode())
            add(app, "Crimson/bin/crimson", elf + key.encode())
            for item in ["bloodshot/crimson_studio", "ffmpeg/ffmpeg", "ffmpeg/ffprobe", "speech/whisper-cli"]:
                add(app, "Crimson/share/bridges/" + item, elf)
        with tarfile.open(self.folder / (target + "-output.tar"), "w") as outer:
            for name in orbstack.files(target):
                add(outer, name, data.getvalue() if name == orbstack.package(target) else b"fixture")
            if extra:
                add(outer, "../wrong", b"no")

    def test_both_or_either_target(self):
        for target in orbstack.TARGETS:
            self.make_archive(target)
        for targets in (["linux"], ["arm64"], ["mac", None, "linux", "arm64"]):
            path, digest = orbstack.bundle(self.root, targets, KEY)
            self.assertEqual(path.name, "linux.tar")
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            with tarfile.open(path) as tar:
                expected = [n for t in targets if t in orbstack.TARGETS for n in orbstack.files(t)]
                self.assertCountEqual(tar.getnames(), expected)
            shutil.rmtree(self.folder / "checked")

    def test_only_verified_x64_can_add_media_to_the_draft(self):
        self.make_archive("arm64")
        self.make_archive("linux")
        evidence = self.folder / "media.tar"
        evidence.write_bytes(b"test evidence")
        def check(package):
            self.assertEqual(package.name, "Crimson-Linux-x86_64.tar.gz")
            orbstack.verify(package, "linux", self.root, KEY)
            return evidence
        for target in ("arm64", "linux"):
            path, digest = orbstack.bundle(self.root, [target], KEY, check_media=check)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            with tarfile.open(path) as tar:
                if target == "linux":
                    self.assertEqual(tar.extractfile("media.tar").read(), evidence.read_bytes())
                else:
                    self.assertNotIn("media.tar", tar.getnames())
            shutil.rmtree(self.folder / "checked")
        self.make_archive("linux", key="wrong")
        with patch("release.media.check") as checker, self.assertRaises(ValueError):
            orbstack.bundle(self.root, ["linux"], KEY, check_media=checker)
        checker.assert_not_called()

    def test_wrong_architecture_key_or_extra_member_is_rejected(self):
        for i, kw in enumerate(({"arch": 183}, {"key": "another key"}, {"extra": True})):
            self.make_archive("linux", **kw)
            with self.assertRaises(ValueError):
                orbstack.collect(self.root, ["linux"], KEY, self.folder / str(i))
        self.assertFalse((self.folder / "wrong").exists())

    def test_interrupted_preparation_leaves_no_partial_directory(self):
        self.make_archive("arm64")
        self.make_archive("linux", key="wrong")
        dest = self.folder / "prepared"
        with self.assertRaises(ValueError):
            orbstack.prepare(self.root, orbstack.TARGETS, KEY, dest)
        self.assertFalse(dest.exists())
        self.assertFalse(list(self.folder.glob(".crimson-linux-*")))
        self.make_archive("linux")
        orbstack.prepare(self.root, orbstack.TARGETS, KEY, dest)
        self.assertEqual(len(list(dest.iterdir())), 4)

    def test_prepare_only_never_uploads_or_requests_windows(self):
        # Use real fixture tarballs and the actual export logic, stubbing only the network and build.
        def git_or_tar(cmd, **kwargs):
            if cmd[0] == "git":
                return
            if cmd[:2] == ["tar", "xf"]:
                source = cmd[-1]
                shutil.copy(self.root / "package.blood", source)
                (source / "src").mkdir()
                (source / "src/update.blood").write_text('RELEASE_KEY: str = ""')
            elif cmd[0] == "tar":
                self.assertIn(KEY, (cmd[-2] / "src/update.blood").read_text())
            else:
                self.fail(str(cmd))
        def build(target, root):
            self.make_archive(target)
            file = target + "-output.tar"
            shutil.copy(self.folder / file, root.parent / file)
            return target
        dest = self.folder / "prepared"
        with patch("sys.argv", ["release.py", "--prepare-linux", str(dest)]), \
                patch("release.routes", return_value=["linux", "arm64", "mac"]), \
                patch("release.fetch_main", return_value=SHA), patch("release.sp.run", side_effect=git_or_tar), \
                patch("release.run_local", side_effect=build), patch("release.request_windows") as pc, \
                patch("release.gh", return_value=KEY) as gh:
            release.main()
            pc.assert_not_called()
            gh.assert_called_once_with("variable", "get", "CRIMSON_PUBLIC_KEY")
        self.assertEqual(sorted(p.name for p in dest.iterdir()),
                         sorted(Path(n).name for t in orbstack.TARGETS for n in orbstack.files(t)))


if __name__ == "__main__":
    unittest.main()
