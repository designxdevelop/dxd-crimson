"""Test recorder evidence, local isolation and fallback without Docker or GitHub."""
import io
import os
from pathlib import Path
import subprocess as sp
import tarfile
import tempfile
import textwrap
import unittest
from unittest.mock import patch

import media
import orbstack

IMAGE = "sha256:" + "a" * 64
SHA = "b" * 40


def add(tar, name, data=b"evidence"):
    entry = tarfile.TarInfo(name)
    entry.size = len(data)
    tar.addfile(entry, io.BytesIO(data))


class Media(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "src"
        (self.root / "ci").mkdir(parents=True)
        (self.root / "ci/media.Dockerfile").write_text("FROM toolchain\n")
        with tarfile.open(self.base / "source.tar", "w", pax_headers={"comment": SHA}) as tar:
            add(tar, "ci/media-check.sh", b"exit 0")
        self.package = self.base / Path(orbstack.package("linux")).name
        self.package.write_bytes(b"tested x64 package")

    def execute(self, cmd, **kwargs):
        self.assertEqual(cmd[:3], list(orbstack.DOCKER))
        if "buildx" in cmd:
            self.assertEqual(cmd[-1], "-")
            self.assertEqual(kwargs["stdin"].read(), b"FROM toolchain\n")
            cmd[cmd.index("--iidfile") + 1].write_text(IMAGE)
            return
        suite = cmd[cmd.index("--") + 1]
        for flag in ("--network=none", "--user=1000:1000", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                     "--pull=never", "--cpus=6", "--pids-limit=1024", "--memory=7g", "--rm", IMAGE):
            self.assertIn(flag, cmd)
        self.assertFalse(set(cmd).intersection({"--mount", "-v", "--volume", "--privileged", "-e", "--env"}))
        with tarfile.open(fileobj=kwargs["stdin"]) as archive:
            names = ["ci/media-check.sh"]
            if suite == "recorder-linux":
                names.append(self.package.name)
                self.assertEqual(archive.extractfile(self.package.name).read(), self.package.read_bytes())
            self.assertEqual(archive.getnames(), names)
        if media.FILES[suite]:
            with tarfile.open(fileobj=kwargs["stdout"], mode="w") as tar:
                for name in media.FILES[suite]:
                    add(tar, name, b"" if name.endswith(".log") else b"movie")

    def test_isolation_and_evidence(self):
        with patch("media.sp.run", side_effect=self.execute):
            for suite, names in media.FILES.items():
                out = media.run(self.root, suite, self.package if suite == "recorder-linux" else None)
                self.assertCountEqual([p.name for p in out.iterdir()], names)

    def test_unavailable_is_not_a_failed_test(self):
        suite = "recorder-linux"
        with patch("media.sp.run", side_effect=sp.CalledProcessError(1, "buildx")), \
                self.assertRaises(orbstack.Unavailable):
            media.run(self.root, suite, self.package)
        with patch("media.sp.run", side_effect=sp.CalledProcessError(125, "docker")), \
                self.assertRaises(orbstack.Unavailable):
            media.run(self.root, suite, self.package, IMAGE)
        for code in (1, 75, 125):
            def failed(cmd, **kwargs):
                cmd[cmd.index("--cidfile") + 1].write_text("d" * 64)
                raise sp.CalledProcessError(code, "test")
            with self.subTest(code=code), patch("media.sp.run", side_effect=failed), \
                    self.assertRaises(sp.CalledProcessError):
                media.run(self.root, suite, self.package, IMAGE)
        self.assertFalse((self.base / "media").exists())

    def test_timeout_cleans_up_only_our_container(self):
        cid = "d" * 64
        def timed_out(cmd, **kwargs):
            if "--cidfile" in cmd:
                cmd[cmd.index("--cidfile") + 1].write_text(cid)
                raise sp.TimeoutExpired(cmd, 600)
        with patch("media.sp.run", side_effect=timed_out) as runner, self.assertRaises(sp.TimeoutExpired):
            media.run(self.root, "recorder-linux", self.package, IMAGE)
        self.assertEqual(runner.call_args.args[0], [*orbstack.DOCKER, "rm", "-f", cid])

    def test_failed_checks_stop_before_handoff_and_preflight_misses_are_independent(self):
        with patch("media.run") as run, self.assertRaisesRegex(ValueError, "commit"):
            media.check(self.root, "c" * 40, self.package)
        run.assert_not_called()
        for failure in (sp.CalledProcessError(75, "test"), sp.TimeoutExpired("test", 600)):
            with patch("media.build_image", return_value=IMAGE), patch("media.run", side_effect=failure), \
                    self.assertRaises(type(failure)):
                media.check(self.root, SHA, self.package)
        with patch("media.build_image", side_effect=[orbstack.Unavailable("Ubuntu offline"), IMAGE]) as build, \
                patch("media.sp.run", side_effect=self.execute):
            path = media.check(self.root, SHA, self.package)
            self.assertEqual(build.call_count, 2)
        with tarfile.open(path) as archive:
            self.assertEqual(archive.extractfile("recorder-wayland/commit").read().strip(), SHA.encode())
            self.assertTrue(all(n.startswith("recorder-wayland/") for n in archive.getnames()))
        with patch("media.build_image", side_effect=orbstack.Unavailable("offline")):
            self.assertIsNone(media.check(self.root, SHA, self.package))

    def workflow_step(self, marker, **env):
        # Run the actual transfer and restore snippets against tiny local archives.
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/build.yml").read_text()
        step = workflow.split(marker, 1)[1].split("        run: |\n", 1)[1].split("\n      - ", 1)[0]
        return sp.run(["bash", "-ec", textwrap.dedent(step)], cwd=self.base, env={"PATH": os.environ["PATH"], **env},
                      capture_output=True, text=True)

    def test_import_checks_sha_package_and_evidence_before_reusing_results(self):
        with patch("media.sp.run", side_effect=self.execute):
            evidence = media.check(self.root, SHA, self.package)
        with tarfile.open(self.base / "linux.tar", "w") as tar:
            tar.add(evidence, arcname="media.tar")
        evidence.unlink()
        output = self.base / "outputs"
        for commit in ("d" * 40, SHA):
            output.write_text("")
            result = self.workflow_step("- id: media\n", GITHUB_SHA=commit, GITHUB_OUTPUT=str(output))
            self.assertEqual(result.returncode, 0, result.stderr)
            fields = dict(line.split("=", 1) for line in output.read_text().splitlines())
            for suite in media.FILES:
                self.assertEqual(fields.get(suite) == "true", commit == SHA)
        for suite in ("recorder-linux", "recorder-wayland"):
            result = self.workflow_step("- &import-recordings", GITHUB_JOB=suite, DIGEST=fields["digest"])
            self.assertEqual(result.returncode, 0, result.stderr)
            (self.base / "out").rename(self.base / suite)
            self.assertCountEqual([p.name for p in (self.base / suite).iterdir()], media.FILES[suite])
        self.package.write_bytes(b"rebuilt")
        for digest in (fields["digest"], "0" * 64):
            result = self.workflow_step("- &import-recordings", GITHUB_JOB="recorder-linux", DIGEST=digest)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((self.base / "out").exists())
        with tarfile.open(evidence, "w") as tar:
            add(tar, "recorder-wayland/wayland.mp4")
        result = self.workflow_step("- &import-recordings", GITHUB_JOB="recorder-wayland",
                                    DIGEST=orbstack.sha256(evidence))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.base / "out").exists())

    def test_only_complete_regular_files(self):
        for i, bad in enumerate(("missing", "empty", "duplicate", "symlink", "escape")):
            archive = self.base / "output.tar"
            with tarfile.open(archive, "w") as tar:
                if bad == "symlink":
                    entry = tarfile.TarInfo("movie.mp4")
                    entry.type = tarfile.SYMTYPE
                    entry.linkname = "../wrong"
                    tar.addfile(entry)
                elif bad != "missing":
                    add(tar, "movie.mp4", b"" if bad == "empty" else b"film")
                if bad in ("escape", "duplicate"):
                    add(tar, "../wrong" if bad == "escape" else "movie.mp4")
            out = self.base / str(i)
            out.mkdir()
            with self.subTest(case=bad), self.assertRaises(ValueError):
                media.collect(archive, out, ("movie.mp4",))
        self.assertFalse((self.base / "wrong").exists())


if __name__ == "__main__":
    unittest.main()
