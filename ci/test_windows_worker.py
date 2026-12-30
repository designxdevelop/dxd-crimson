"""Offline tests for the local worker and the handoff to the Windows signing job."""
from pathlib import Path
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import local_windows
import release
import windows_bundle as bundle
import windows_checks

SHA = "a" * 40
KEY = "the public key"
ROOT = Path(__file__).resolve().parents[1]


class Handoff(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / bundle.ARCHIVE
        self.version = next(l.split('"')[1] for l in (ROOT / "package.blood").read_text().splitlines()
                            if l.startswith("    version:"))
        with zipfile.ZipFile(self.path, "w") as archive:
            for name in bundle.PROGRAMS:
                archive.writestr("Crimson/" + name, b"MZ" + KEY.encode())
            archive.writestr("Crimson/share/VERSION", self.version + "\r\n")
            for name in ("crimson-film-code.py", "portable-bloodshot-canvas.h", "portable-bloodshot-pose.blood"):
                archive.write(ROOT / "scripts" / name, "Crimson/share/scripts/" + name)

    def test_commit_key_and_byte_binding(self):
        with self.assertRaisesRegex(ValueError, "checks"):
            bundle.verify(self.path, SHA, KEY, ROOT)
        bundle.mark(self.path, SHA)
        digest = bundle.verify(self.path, SHA, KEY, ROOT)
        self.assertEqual(bundle.verify(self.path, SHA, KEY, ROOT, digest), digest)
        for sha, key, want in (("b" * 40, KEY, digest), (SHA, "a different key", digest), (SHA, KEY, "0" * 64)):
            with self.assertRaises(ValueError):
                bundle.verify(self.path, sha, key, ROOT, want)

    def test_reject_unexpected_entries(self):
        bundle.mark(self.path, SHA)
        with zipfile.ZipFile(self.path, "a") as archive:
            archive.writestr("Crimson/another/../file", b"")
        with self.assertRaisesRegex(ValueError, "entry"):
            bundle.verify(self.path, SHA, KEY, ROOT)

    def test_only_the_verified_copy_is_staged_as_a_draft(self):
        bundle.mark(self.path, SHA)
        expected = bundle.digest(self.path)
        base = self.path.parent / "staging"
        base.mkdir()
        incoming = base / "from-worker.zip"
        shutil.copyfile(self.path, incoming)
        # Keep the fixture below a real export so version and script comparisons are real.
        root = base / "src"
        root.mkdir()
        shutil.copyfile(ROOT / "package.blood", root / "package.blood")
        (root / "scripts").mkdir()
        for f in ("crimson-film-code.py", "portable-bloodshot-canvas.h", "portable-bloodshot-pose.blood"):
            shutil.copyfile(ROOT / "scripts" / f, root / "scripts" / f)
        with patch("release.gh") as gh:
            self.assertEqual(release.stage_windows(incoming, expected, SHA, KEY, root),
                             ["-f", "windows_bundle=" + expected])
            self.assertIn("--draft", gh.call_args.args)
            self.assertIn("stage-windows-" + SHA + "-" + expected[:12], gh.call_args.args)
            self.assertNotIn(str(incoming), gh.call_args.args)
            self.assertEqual(bundle.digest(base / bundle.ARCHIVE), expected)
            gh.reset_mock()
            self.assertEqual(release.stage_windows(incoming, "0" * 64, SHA, KEY, root), [])
            gh.assert_not_called()
            gh.side_effect = subprocess.CalledProcessError(1, "transfer")
            self.assertEqual(release.stage_windows(incoming, expected, SHA, KEY, root), [])
            incoming.unlink()
            self.assertEqual(release.stage_windows(incoming, expected, SHA, KEY, root), [])
            self.assertEqual(gh.call_count, 1)

    def test_only_current_dependencies_can_be_restored(self):
        base = self.path.parent
        cached, app = base / "inputs", base / "app"
        names = list(local_windows.RECIPES + local_windows.MEDIA) + [s + "/testfile" for s in local_windows.TREES]
        for name in names:
            for root in [cached, app]:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
            (cached / name).write_text(name)
            if name in local_windows.RECIPES:
                (app / name).write_text(name)
        files = {name: bundle.digest(cached / name) for name in names}
        cache_copy = base / "fresh"
        local_windows.record_inputs(cached, cache_copy)
        self.assertEqual(json.loads((cache_copy / "inputs.json").read_bytes()), files)
        with self.assertRaises(FileExistsError):
            local_windows.record_inputs(cached, cache_copy)
        cached = cache_copy
        shutil.rmtree(app / "native/port/windows")
        shutil.rmtree(app / "dist/film-sdk")
        recipe = app / local_windows.RECIPES[0]
        recipe.write_text("new recipe")
        with self.assertRaisesRegex(ValueError, "Rebuild"):
            local_windows.restore(cached, app)
        recipe.write_text(local_windows.RECIPES[0])
        temp = cached / local_windows.MEDIA[0]
        temp.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            local_windows.restore(cached, app)
        temp.write_text(local_windows.MEDIA[0])
        local_windows.restore(cached, app)
        self.assertEqual(files, {name: bundle.digest(app / name) for name in names})

    def test_terminal_requires_explicit_evidence_or_offline(self):
        receipt = "d" * 64
        with patch("release.sys.stdin", io.StringIO(receipt.upper() + "\n")), patch("release.time.sleep"):
            package, reported = release.returned_windows(SHA)
        self.assertEqual(reported, receipt)
        self.assertEqual(package.name, "Crimson-Windows-" + SHA[:12] + "-" + receipt[:12] + ".zip")
        with patch("release.sys.stdin", io.StringIO("offline\n")):
            self.assertEqual(release.returned_windows(SHA), (None, None))
        for answer in ["failed", "missing", "", receipt[:12]]:
            with patch("release.sys.stdin", io.StringIO(answer)), self.assertRaises(RuntimeError):
                release.returned_windows(SHA)

    def test_taildrop_discovery_failure_keeps_the_hosted_build(self):
        with patch("release.sys.stdin.isatty", return_value=True), patch("release.sp.check_output") as status, \
                patch("release.sp.run") as transfer:
            for data in (b"", b"not json", b"[]", b"{}", b'{"Self": null}', b'{"Self":{"DNSName":3}}',
                         b'{"Self":{"DNSName":"bad name"}}'):
                status.return_value = data
                self.assertFalse(release.request_windows(ROOT, SHA, KEY, "worker"))
            status.return_value = b'{"Self":{"DNSName":"release-mac.example."}}'
            self.assertEqual(release.taildrop_name(), "release-mac")
            status.assert_called_with(["tailscale", "status", "--json"], timeout=15)
            status.side_effect = subprocess.TimeoutExpired("tailscale", 15)
            self.assertFalse(release.request_windows(ROOT, SHA, KEY, "worker"))
            transfer.assert_not_called()

    def test_no_remote_request_without_a_trusted_console(self):
        with patch("release.prepare_windows") as prepare, patch("release.sys.stdin") as console:
            console.isatty.return_value = False
            self.assertFalse(release.request_windows(ROOT, SHA, KEY, "worker"))
            prepare.assert_not_called()
            console.isatty.return_value = True
            prepare.side_effect = subprocess.TimeoutExpired("tailscale", 300)
            self.assertFalse(release.request_windows(ROOT, SHA, KEY, "worker"))
            prepare.side_effect = None
            self.assertTrue(release.request_windows(ROOT, SHA, KEY, "worker"))

    def test_empty_prepare_does_not_dispatch(self):
        with patch("sys.argv", ["release.py", "--prepare-windows", ""]), patch("release.fetch_main") as fetch:
            with self.assertRaises(SystemExit), patch("sys.stderr", io.StringIO()):
                release.main()
            fetch.assert_not_called()

    def test_prepare_only_sends_the_export_and_prints_its_return_address(self):
        def make_archive(args, **kwargs):
            if args[:2] == ["git", "archive"]:
                with zipfile.ZipFile(args[-2], "x") as export:
                    export.comment = args[-1].encode()
                    export.writestr("ci/local_windows.py", "test worker")
            else:
                self.assertEqual(args[:3], ["tailscale", "file", "cp"])
                self.assertEqual(args[-1], "worker:")
                archive = args[-2]
                digest = bundle.digest(archive)
                self.assertEqual(archive.name, f"Crimson-Windows-source-{SHA[:12]}-{digest[:12]}.zip")
                with zipfile.ZipFile(archive) as export:
                    self.assertEqual(json.loads(export.read("ci/windows-input.json")), {"sha": SHA, "public_key": KEY})

        with patch("sys.argv", ["release.py", "--prepare-windows", "worker"]), \
                patch("release.fetch_main", return_value=SHA), patch("release.gh", return_value=KEY) as gh, \
                patch("release.taildrop_name", return_value="build-mac"), \
                patch("release.sp.run", side_effect=make_archive) as runner, patch("sys.stdout", io.StringIO()) as out:
            release.main()
            self.assertEqual(runner.call_count, 2)
            gh.assert_called_once_with("variable", "get", "CRIMSON_PUBLIC_KEY")
            self.assertIn("-ReturnTo build-mac", out.getvalue())
            self.assertIn(runner.call_args.args[0][-2].name, out.getvalue())

    def test_failure_stops_dispatch_and_offline_uses_the_hosted_build(self):
        with patch("sys.argv", ["release.py"]), patch("release.fetch_main", return_value=SHA), \
                patch("release.platform.system", return_value="Darwin"), patch("release.routes", return_value=[]), \
                patch("release.configured_pc", return_value="worker"), patch("release.sp.run"), \
                patch("release.request_windows", return_value=True), patch("release.gh", return_value=KEY) as gh, \
                patch("release.output", return_value=SHA), patch("release.sys.stdin", io.StringIO("failed\noffline\n")):
            with self.assertRaisesRegex(RuntimeError, "Stopping before dispatch"):
                release.main()
            gh.assert_called_once_with("variable", "get", "CRIMSON_PUBLIC_KEY")
            release.main()
            self.assertEqual(gh.call_args.args,
                             ("workflow", "run", "build.yml", "--ref", "main", "-f", "release_candidate=true"))

    def test_early_failure_still_runs_headless_suites(self):
        with patch("windows_checks.run") as runner, patch("sys.stderr", io.StringIO()):
            runner.side_effect = [subprocess.CalledProcessError(1, "Blood")] + [None] * 50
            with self.assertRaises(RuntimeError):
                windows_checks.check_source()
            for name in ("providers", "transcribe", "zen_video", "films"):
                self.assertIn("tests/test_" + name + ".py", [call.args[-1] for call in runner.call_args_list])

    def test_requested_gpu_backend_must_match_the_renderer(self):
        with patch.object(sys, "path", [str(ROOT / "tests"), *sys.path]):
            from test_film_gpu import hardware_adapter
        for label, backend in (("Vulkan GeForce (driver), type=1", "vulkan"),
                               ("D3D12 GeForce (driver), type=1, compiler=dxc", "d3d12")):
            for trace in ("compute: " + label + "\ntrace: wgpu 1", "Film · wgpu (" + label + ")"):
                hardware_adapter(trace, backend)
                with self.assertRaises(AssertionError):
                    hardware_adapter(trace, "d3d12" if backend == "vulkan" else "vulkan")
        for bad in ("compute: D3D12 GeForce (driver), type=1, compiler=fxc",
                    "compute: wgpu unknown, type=2", "D3D12 type=1, compiler=dxc"):
            with self.assertRaises(AssertionError):
                hardware_adapter(bad, "d3d12")

    def test_long_cache_cleanup_with_a_normal_build_home(self):
        for path, expected in ((r"C:\Temp", r"\\?\C:\Temp"), (r"\\server\tmp", r"\\?\UNC\server\tmp")):
            self.assertEqual(local_windows.cleanup_root(path), expected)
            self.assertEqual(local_windows.cleanup_root(expected), expected)
        with local_windows.worker_home() as home:
            self.assertFalse(str(home).startswith("\\\\?\\"))
            root = Path(local_windows.cleanup_root(str(home))) if os.name == "nt" else home
            deep = root / ("a" * 110) / ("b" * 110) / ("c" * 110) / "file"
            deep.parent.mkdir(parents=True)
            deep.write_bytes(b"cached")
            self.assertTrue(home.samefile(root))
        self.assertFalse(root.exists())

    def test_transfer_does_not_depend_on_the_build_path(self):
        program = self.path.parent / "Tailscale/tailscale.exe"
        program.parent.mkdir()
        program.touch()
        with patch.dict(os.environ, {"PATH": "", "ProgramFiles": str(self.path.parent), "CRIMSON_TAILSCALE_BIN": ""}):
            self.assertEqual(local_windows.transfer_program(), program)
            os.environ["CRIMSON_TAILSCALE_BIN"] = "tailscale.exe"
            with self.assertRaises(FileNotFoundError):
                local_windows.transfer_program()
            custom = program.rename(self.path.parent / "tailscale.exe")
            os.environ["CRIMSON_TAILSCALE_BIN"] = str(custom)
            self.assertEqual(local_windows.transfer_program(), custom)

    def test_failed_transfer_survives_launcher_cleanup(self):
        with tempfile.TemporaryDirectory() as name:
            cache = Path(name) / "win-x64-v1"
            cache.mkdir()
            program = Path("tailscale.exe")
            filename = "Crimson-Windows-0123456789ab-0123456789ab.zip"
            with tempfile.TemporaryDirectory(dir=name) as launch:
                zip_path = Path(launch) / "package.zip"
                zip_path.write_bytes(b"verified worker output")
                digest = bundle.digest(zip_path)
                with patch("local_windows.subprocess.run", side_effect=subprocess.CalledProcessError(1, "transfer")), \
                        patch("sys.stdout", io.StringIO()) as log:
                    with self.assertRaises(subprocess.CalledProcessError):
                        local_windows.send_verified(program, zip_path, filename, digest, cache, "mac", {})
                    self.assertIn(digest, log.getvalue())
                    self.assertIn("Delivery unconfirmed", log.getvalue())
            saved, = list((cache.parent / "returns").glob("*/" + filename))
            self.assertEqual(bundle.digest(saved), digest)

            # A separate successful attempt may not remove the retained transfer.
            with patch("local_windows.subprocess.run") as send, patch("sys.stdout", io.StringIO()):
                local_windows.send_verified(program, saved, filename, digest, cache, "mac", {})
                args = send.call_args.args[0]
                self.assertEqual(args[-1], "mac:")
                self.assertEqual(args[-2].name, filename)
                self.assertNotEqual(saved, args[-2])
                self.assertFalse(args[-2].exists())
                self.assertEqual(bundle.digest(saved), digest)
                with self.assertRaisesRegex(ValueError, "copy changed"):
                    local_windows.send_verified(program, saved, filename, "0" * 64, cache, "mac", {})
                send.assert_called_once()
            self.assertEqual(list((cache.parent / "returns").glob("*/" + filename)), [saved])

    def test_required_gpu_runs(self):
        with patch.object(windows_checks, "run") as runner:
            windows_checks.check_gpu(self.path)
        self.assertEqual([(call.kwargs["env"]["BLOODSHOT_WGPU_BACKEND"], call.args[-1])
                          for call in runner.call_args_list],
                         [(b, m) for b in ["vulkan", "d3d12"] for m in ["--hardware", "--dci"]])
        self.assertTrue(all(call.kwargs["env"]["CRIMSON_BIN"] == str(self.path.resolve())
                            for call in runner.call_args_list))

    def test_failure_stops_the_build(self):
        with patch.object(windows_checks, "run", side_effect=subprocess.CalledProcessError(1, "GPU")):
            with self.assertRaises(subprocess.CalledProcessError):
                windows_checks.check_gpu(self.path)

    def test_interactive_suites_are_never_in_the_personal_desktop_job(self):
        self.assertNotIn("window", windows_checks.SUITES)
        self.assertNotIn("update", windows_checks.SUITES)
        for suite in windows_checks.SUITES:
            self.assertTrue((ROOT / "tests" / ("test_" + suite + ".py")).is_file(), suite)


if __name__ == "__main__":
    unittest.main()
