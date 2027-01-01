"""Run python3 tests/test_film_code.py. Set CRIMSON_TEST_FILM_BUILD=1 with
the pinned host toolchain to compile, render and import a real custom scene.
On Windows or Linux, CRIMSON_TEST_FILM_GPU=1 also requires a hardware trace.
"""
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "scripts/crimson-film-code.py"
EXAMPLE = ROOT / "examples/custom-film/scene.blood"
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()
spec = importlib.util.spec_from_file_location("film_code", BRIDGE)
film_code = importlib.util.module_from_spec(spec)
spec.loader.exec_module(film_code)
REQUIRE_GPU = os.environ.get("CRIMSON_TEST_FILM_GPU") == "1"


class FilmCode(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Crimson film test ")
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.source = self.home / "New scene.blood"
        self.movie = self.home / "My planet.mp4"
        self.env = dict(os.environ, HOME=str(self.home), CRIMSON_HOME=str(self.home / "workspace"),
                        CRIMSON_ROOT=str(self.home / "untrusted"))
        if os.name == "nt":
            self.env["CRIMSON_FILM_PYTHON"] = sys.executable

    def invoke(self, *flags):
        return subprocess.run([sys.executable, "-I", "-X", "utf8", BRIDGE, "--crimson", BINARY, *flags],
                              capture_output=True, encoding="utf-8", env=self.env, cwd=self.home, timeout=10)

    def test_starter_does_not_run_or_overwrite(self):
        result = self.invoke("--starter", self.source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.source.read_bytes(), EXAMPLE.read_bytes())
        self.source.write_text("My changes")
        self.assertNotEqual(self.invoke("--starter", self.source).returncode, 0)
        self.assertEqual(self.source.read_text(), "My changes")

    def test_portable_pose_rejects_unrecognized_host_without_writing(self):
        history = self.home / "src/host/ffi/history3d.blood"
        history.parent.mkdir(parents=True)
        history.write_bytes(b"other version")
        pin = json.loads((ROOT / "bridges/bloodshot/release.json").read_text())
        with self.assertRaisesRegex(ValueError, "pinned version"):
            film_code.prepare_portable_pose(self.home, pin)
        self.assertEqual(history.read_bytes(), b"other version")

    def test_starter_does_not_follow_a_dangling_link(self):
        link = self.home / "link.blood"
        try:
            link.symlink_to(self.home / "missing.blood")
        except OSError as error:
            if getattr(error, "winerror", None) == 1314:
                self.skipTest("This Windows user cannot create symlinks.")
            raise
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

    @unittest.skipUnless(os.name == "nt", "Windows extended filenames")
    def test_windows_copies_and_removes_deep_compiler_cache(self):
        copy_path = film_code.copy_path
        self.assertEqual(copy_path(Path(r"\\host\share\film")), Path(r"\\?\UNC\host\share\film"))
        base = copy_path(self.home)
        self.assertEqual(copy_path(base), base)
        with tempfile.TemporaryDirectory(dir=base) as tmp:
            root = self.home / Path(tmp).name
            source, cache = root / "store", root / "cache"
            entry = Path("pkg") / ("a" * 110) / ("b" * 110) / "proof"
            self.assertGreater(len(str(source / entry)), 260)
            copy_path(source / entry).parent.mkdir(parents=True)
            copy_path(source / entry).write_bytes(b"proof")
            shutil.copytree(copy_path(source), copy_path(cache))
            self.assertEqual(copy_path(cache / entry).read_bytes(), b"proof")
        self.assertFalse(root.exists())

    def test_windows_setup_paths_are_data(self):
        script = (r"$env:CC = 'C:\Program Files\LLVM\bin\clang.exe'" "\n"
                  r"$env:INCLUDE = 'D:\Tools\Win\include;C:\SDK''s\include'" "\n"
                  r"$env:LIB = 'D:\Tools\Win\lib;C:\SDK''s\lib'" "\n"
                  r"$env:PATH = 'C:\unrelated'")
        self.assertEqual(film_code.windows_sdk(script), {
            "CC": r"C:\Program Files\LLVM\bin\clang.exe",
            "INCLUDE": r"D:\Tools\Win\include;C:\SDK's\include",
            "LIB": r"D:\Tools\Win\lib;C:\SDK's\lib",
        })
        for invalid in (script.replace("clang.exe", "clang.cmd"), script.replace("D:\\", ".\\"),
                        script.replace("$env:CC", "$env:CONDITIONAL")):
            with self.assertRaisesRegex(ValueError, "windows-setup"):
                film_code.windows_sdk(invalid)

    def test_windows_film_gets_the_packaged_dxc_pair_beside_the_executable(self):
        bridge = self.home / "Crimson app/share/bridges/bloodshot"
        tools = self.home / "sdk/target/win/bin"
        stage = self.home / "film"
        for directory in (bridge, tools, stage):
            directory.mkdir(parents=True)
        (stage / "film.exe").touch()
        (bridge / "crimson_studio.exe").touch()
        (bridge / "wgpu_native.dll").write_bytes(b"studio runtime only")
        for name in ("dxcompiler.dll", "dxil.dll"):
            (bridge / name).write_bytes(b"packaged " + name.encode())
            (tools / name).write_bytes(b"other SDK")
        with patch.object(film_code, "BRIDGE", bridge), patch.dict(os.environ, {"PATH": ""}):
            film_code.stage_windows_dxc(self.home / "sdk", stage)
        self.assertEqual({p.name for p in stage.iterdir()}, {"film.exe", "dxcompiler.dll", "dxil.dll"})
        for name in ("dxcompiler.dll", "dxil.dll"):
            self.assertEqual((stage / name).read_bytes(), (bridge / name).read_bytes())

    def test_windows_dxc_never_combines_partial_pairs_or_searches_the_callers_path(self):
        bridge = self.home / "bridge"
        tools = self.home / "sdk/target/win/bin"
        stage = self.home / "film"
        other = self.home / "untrusted"
        for directory in (bridge, tools, stage, other):
            directory.mkdir(parents=True)
        for name in ("dxcompiler.dll", "dxil.dll"):
            (other / name).write_bytes(b"wrong")
        with patch.object(film_code, "BRIDGE", bridge), patch.dict(os.environ, {"PATH": str(other)}):
            film_code.stage_windows_dxc(self.home / "sdk", stage)
            self.assertFalse(list(stage.iterdir()))
            (tools / "dxil.dll").write_bytes(b"prepared")
            with self.assertRaisesRegex(ValueError, "matching dxcompiler.dll"):
                film_code.stage_windows_dxc(self.home / "sdk", stage)
            (tools / "dxcompiler.dll").write_bytes(b"prepared")
            (bridge / "dxcompiler.dll").write_bytes(b"packaged")
            with self.assertRaisesRegex(ValueError, "matching dxcompiler.dll"):
                film_code.stage_windows_dxc(self.home / "sdk", stage)
            self.assertFalse(list(stage.iterdir()))
            (bridge / "dxcompiler.dll").unlink()
            film_code.stage_windows_dxc(self.home / "sdk", stage)
            for name in ("dxcompiler.dll", "dxil.dll"):
                self.assertEqual((stage / name).read_bytes(), b"prepared")

    def test_windows_studio_requires_regular_nonempty_dxc_files(self):
        bridge = self.home / "bridge"
        stage = self.home / "film"
        bridge.mkdir()
        stage.mkdir()
        (bridge / "crimson_studio.exe").touch()
        with patch.object(film_code, "BRIDGE", bridge):
            with self.assertRaisesRegex(ValueError, "matching dxcompiler.dll"):
                film_code.stage_windows_dxc(self.home / "sdk", stage)
            (bridge / "dxcompiler.dll").write_bytes(b"compiler")
            (bridge / "dxil.dll").touch()
            with self.assertRaisesRegex(ValueError, "matching dxcompiler.dll"):
                film_code.stage_windows_dxc(self.home / "sdk", stage)
            self.assertFalse(list(stage.iterdir()))

    def test_windows_dxc_rejects_redirected_dlls(self):
        bridge = self.home / "bridge"
        stage = self.home / "film"
        bridge.mkdir()
        stage.mkdir()
        (bridge / "dxcompiler.dll").write_bytes(b"compiler")
        (self.home / "dxil.dll").write_bytes(b"untrusted")
        try:
            (bridge / "dxil.dll").symlink_to(self.home / "dxil.dll")
        except OSError as error:
            self.skipTest(str(error))
        with patch.object(film_code, "BRIDGE", bridge), self.assertRaisesRegex(ValueError, "matching dxcompiler.dll"):
            film_code.stage_windows_dxc(self.home / "sdk", stage)
        self.assertFalse(list(stage.iterdir()))

    def test_linux_preparation_patches_the_disposable_host_and_ui_shaders(self):
        native = self.home / "src/linux"
        native.mkdir(parents=True)
        for name in ("linear_writer.c", "exr.c"):
            (native / name).write_text("#define _GNU_SOURCE\n#include <stdlib.h>\n")
        shaders = [self.home / "pkg/ui/linux/shaders.wgsl.inc", native / "geometry.wgsl.inc",
                   native / "shutter.wgsl.inc", native / "stamp/mips.wgsl.inc"]
        for unit in shaders:
            unit.parent.mkdir(exist_ok=True, parents=True)
            unit.write_text("let v = pack2x16float(unpack2x16float(a));\n")
        film_code.prepare_linux(self.home)
        expected = '#define _GNU_SOURCE\n#include "linux-bloodshot-compat.h"\n#include <stdlib.h>\n'
        for name in ("linear_writer.c", "exr.c"):
            self.assertEqual((native / name).read_text(), expected)
        self.assertTrue((native / "linux-bloodshot-compat.h").is_file())
        for unit in shaders:
            text = unit.read_text(encoding="utf-8")
            self.assertIn("crimsonNarrow(crimsonExpand(a))", text)
            self.assertNotIn("pack2x16float(", text)
            self.assertEqual(text.count("fn crimsonExpand("), 1)
            self.assertEqual(text.count("fn crimsonNarrow("), 1)

    def test_non_mac_hosts_use_their_prepared_compiler_and_runtime(self):
        pin = json.loads((ROOT / "bridges/bloodshot/release.json").read_text())
        compiler_version, revision = pin["compiler"].split("-")[1:]
        for system, machine in (("Windows", "AMD64"), ("Linux", "x86_64"), ("Linux", "aarch64")):
            with self.subTest(host=system, machine=machine):
                source = self.home / ("engine " + machine)
                for path in ("src/examples/flagship", "pkg/ui", "scripts/lib", "tools"):
                    (source / path).mkdir(parents=True)
                (source / "scripts/BLOOD_SHA").write_text(revision.ljust(40, "0"))
                (source / "workspace.blood").write_text(f'toolchain: "{compiler_version}"')
                if system == "Windows":
                    base = source / "target/win"
                    for path in ("include", "lib", "bin", "std-store"):
                        (base / path).mkdir(parents=True)
                    (base / "env.ps1").write_text(r"$env:CC = 'C:\LLVM\bin\clang.exe'" "\n"
                                                 r"$env:INCLUDE = 'C:\SDK\include'" "\n"
                                                 r"$env:LIB = 'C:\SDK\lib'")
                    compiler = base / "bin/blood.exe"
                    store = base / "std-store"
                else:
                    (source / "scripts/lib/wgpu.sh").touch()
                    (source / "scripts/fonts-linux.conf").touch()
                    compiler = source / ".toolchain" / pin["compiler"] / "bin/blood"
                    store = compiler.parent / "std-store"
                    store.mkdir(parents=True)
                compiler.touch()
                (store / "sysroot.k2").touch()
                with patch.dict(os.environ, {"CRIMSON_BLOODSHOT_SOURCE": str(source),
                                             "PATH": str(self.home / "untrusted"), "SystemRoot": str(self.home),
                                             "BLOODSHOT_TRACE": "wgpu"}, clear=True), \
                        patch.object(platform, "machine", return_value=machine):
                    checkout, program, std, _ = film_code.prepared_source(system)
                    self.assertEqual(checkout / program, compiler)
                    self.assertEqual(checkout / std, store)
                    stage = self.home / "stage"
                    env = film_code.build_environment(system, checkout, stage, std, self.home / "tools/ffprobe")
                    self.assertNotIn("untrusted", env["PATH"])
                    self.assertEqual(env["BLOOD_TOOLCHAIN"], "local")
                    self.assertEqual(env["BLOOD_STD_STORE"], str(stage / std))
                    self.assertEqual(env["BLOODSHOT_TRACE"], "wgpu")
                    if system == "Windows":
                        self.assertIn(str(base / "bin"), env["PATH"])
                        self.assertEqual(env["BLOOD_CC"], r"C:\LLVM\bin\clang.exe")
                    else:
                        self.assertEqual(env["FONTCONFIG_FILE"], str(source / "scripts/fonts-linux.conf"))
                    (source / "scripts/BLOOD_SHA").write_text("0" * 40)
                    with self.assertRaisesRegex(ValueError, "prepared source needs"):
                        film_code.prepared_source(system)

    def test_darwin_environment_auto_enables_metal_oidn_and_respects_opt_out(self):
        oidn_dir = self.home / ".local/opt/oidn/lib"
        oidn_dir.mkdir(parents=True)
        oidn_lib = oidn_dir / "libOpenImageDenoise.dylib"
        oidn_lib.write_bytes(b"oidn")
        stage = self.home / "stage"
        std = Path(".toolchain/std-store")
        probe = self.home / "tools/ffprobe"
        with patch.object(film_code, "BRIDGE", self.home / "empty-bridge"), \
                patch.object(film_code, "BLENDER_OIDN", self.home / "no-blender/libOpenImageDenoise.dylib"):
            # CPU-only OIDN without Metal device dylib must not enable OIDN.
            with patch.dict(os.environ, {"HOME": str(self.home)}, clear=True):
                env = film_code.build_environment("Darwin", self.home, stage, std, probe)
                self.assertNotIn("BLOODSHOT_DENOISE", env)
            # Metal device dylib enables OIDN automatically on macOS.
            (oidn_dir / "libOpenImageDenoise_device_metal.2.5.1.dylib").write_bytes(b"metal")
            with patch.dict(os.environ, {"HOME": str(self.home)}, clear=True):
                env = film_code.build_environment("Darwin", self.home, stage, std, probe)
                self.assertEqual(env["BLOODSHOT_DENOISE"], "oidn")
                self.assertEqual(env["BLOODSHOT_OIDN_LIB"], str(oidn_lib))
                self.assertEqual(env["BLOODSHOT_DENOISE_QUALITY"], "high")
            # Explicit BLOODSHOT_DENOISE=off is preserved and never overridden.
            with patch.dict(os.environ, {"HOME": str(self.home), "BLOODSHOT_DENOISE": "off"}, clear=True):
                env = film_code.build_environment("Darwin", self.home, stage, std, probe)
                self.assertEqual(env["BLOODSHOT_DENOISE"], "off")

    @unittest.skipUnless(BINARY.is_file(), "built Crimson CLI")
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
        self.assertIn("Prepare Bloodshot", check(*flags, "--trust-source"))

    @unittest.skipUnless(REQUIRE_GPU or os.environ.get("CRIMSON_TEST_FILM_BUILD") == "1", "opt-in native integration")
    def test_render_and_import(self):
        version = json.loads((ROOT / "bridges/bloodshot/release.json").read_text())["version"]
        self.env["CRIMSON_BLOODSHOT_SOURCE"] = (os.environ.get("CRIMSON_BLOODSHOT_SOURCE")
                                               or str(Path.home() / ".local/share/bloodshot" / version))
        if platform.system() == "Linux" and not (os.environ.get("WGPU_HOME") or os.environ.get("WGPU_NATIVE_DIR")):
            self.env["WGPU_HOME"] = str(Path.home() / ".local/opt/wgpu-29")
        if REQUIRE_GPU:
            self.assertIn(platform.system(), ("Windows", "Linux"), "Use CRIMSON_TEST_FILM_BUILD=1 for Metal")
            self.env.update(BLOODSHOT_TRACE="wgpu", BLOODSHOT_GPU_INFO="1")

        def cli(*args, ok=True):
            p = subprocess.run([BINARY, *args, "--workspace", self.home / "project files"], cwd=self.home,
                               env=self.env, text=True, encoding="utf-8", capture_output=True, timeout=900)
            self.assertEqual(p.returncode == 0, ok, (args, p.stdout[-500:], p.stderr[-1000:]))
            if ok and REQUIRE_GPU and "--trust-source" in args:
                # wgpu-native 29 reports discrete and integrated GPUs as 1 and 2.
                self.assertRegex(p.stderr, r"compute: .*type=[12]\b")
                self.assertIn("trace: wgpu ", p.stderr)
                self.assertNotRegex(p.stderr.lower(), r"trace: (?:falling back to )?cpu|llvmpipe|swiftshader|warp adapter")
                print(next(line for line in p.stderr.splitlines() if "compute: " in line), file=sys.stderr)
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
