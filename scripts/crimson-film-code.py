#!/usr/bin/env python3
"""CLI-only bridge for a local, explicitly trusted Bloodshot source file."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction

ROOT = Path(__file__).resolve().parent.parent
BRIDGE = ROOT / "bridges/bloodshot"
STARTER = ROOT / "examples/custom-film/scene.blood"


def new_path(path, suffix):
    path = path.expanduser().absolute()
    if path.suffix.lower() != suffix or not path.parent.is_dir():
        raise ValueError(f"Choose a {suffix} file in an existing folder.")
    if path.exists() or path.is_symlink():
        raise ValueError(f"{path} already exists. Choose a new filename.")
    return path


def publish(origin, target):
    # Hard-link inside the destination filesystem. A concurrent writer wins
    # without us truncating their file, even if it appeared during rendering.
    with tempfile.TemporaryDirectory(prefix=".crimson-film-", dir=target.parent) as temp:
        staged = Path(temp) / target.name
        shutil.copyfile(origin, staged)
        os.link(staged, target)


def git_program(host):
    if host != "Windows":
        return Path("/usr/bin/git")
    for key, relative in (("ProgramFiles", "Git/cmd/git.exe"), ("LOCALAPPDATA", "Programs/Git/cmd/git.exe")):
        binary = Path(os.environ.get(key, "")) / relative
        if binary.is_absolute() and binary.is_file():
            return binary
    raise ValueError("Install Git for Windows to check the Bloodshot revision, or use the verified release archive.")


def prepared_source(host):
    supported = {"Darwin": ("arm64",), "Linux": ("x86_64", "aarch64"), "Windows": ("amd64", "x86_64")}
    if platform.machine().lower() not in supported.get(host, ()):
        raise ValueError("Use Apple silicon, Linux x86-64 or ARM64, or Windows x64 to build a custom film.")
    pin = json.loads((BRIDGE / "release.json").read_text(encoding="utf-8"))
    source = Path(os.environ.get("CRIMSON_BLOODSHOT_SOURCE") or
                  Path.home() / ".local/share/bloodshot" / pin["version"])
    compiler = Path(".toolchain") / pin["compiler"] / "bin/blood"
    store = compiler.parent / "std-store"
    required = ["workspace.blood", "scripts/BLOOD_SHA", "src/examples/flagship", "pkg/ui", "tools"]
    if host == "Windows":
        compiler = Path("target/win/bin/blood.exe")
        store = Path("target/win/std-store")
        required.extend(["target/win/env.ps1", "target/win/include", "target/win/lib"])
    elif host == "Linux":
        required.extend(["scripts/lib/wgpu.sh", "scripts/fonts-linux.conf"])
    required.extend([compiler, store / "sysroot.k2"])
    if not source.is_absolute() or not all((source / f).exists() for f in required):
        raise ValueError(f"Prepare Bloodshot {pin['version']} at {source} or set CRIMSON_BLOODSHOT_SOURCE "
                         "to its absolute folder. See docs/film-code.md in the Crimson repository.")
    revision = (source / "scripts/BLOOD_SHA").read_text(encoding="utf-8").strip()
    workspace = (source / "workspace.blood").read_text(encoding="utf-8")
    version = re.search(r'^\s*toolchain:\s*"([\d.]+)"', workspace, re.M)
    if (not version or not re.fullmatch("[a-f0-9]{40}", revision)
            or f"blood-{version[1]}-{revision[:9]}" != pin["compiler"]):
        raise ValueError(f"The prepared source needs {pin['compiler']}.")
    if (source / ".git").exists():
        commit = subprocess.check_output([git_program(host), "rev-parse", "HEAD"], cwd=source, text=True,
                                         env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")}).strip()
        if commit != pin["revision"]:
            raise ValueError(f"Use Bloodshot revision {pin['revision']}.")
    return source, compiler, store, pin


def video_probe(source):
    windows = platform.system() == "Windows"
    roots = [ROOT / "bridges/ffmpeg"]
    if windows:
        roots.append(source / "target/win/bin")
    else:
        roots.extend([Path("/usr/bin"), Path("/opt/homebrew/bin"), Path("/usr/local/bin")])
    for folder in roots:
        path = folder / ("ffprobe.exe" if windows else "ffprobe")
        if path.is_file() and path.with_name("ffmpeg" + path.suffix).is_file():
            return path
    raise ValueError("Install FFmpeg or restore Crimson’s bundled FFmpeg and ffprobe to verify the movie.")


def windows_sdk(script):
    # Read only the literal path lists emitted by windows-setup.ps1. Do not run
    # PowerShell, cmd.exe or a script in the user's current working directory.
    env = {k: v.replace("''", "'") for k, v in
           re.findall(r"^\$env:(CC|INCLUDE|LIB)[ \t]*=[ \t]*'((?:[^'\r\n]|'')*)'[ \t]*$", script, re.M)}
    if not all(key in env and all(PureWindowsPath(p).is_absolute() for p in env[key].split(";"))
               for key in ("CC", "INCLUDE", "LIB")) or PureWindowsPath(env["CC"]).name.lower() != "clang.exe":
        raise ValueError("Re-run Bloodshot's scripts/windows-setup.ps1 to prepare the Windows SDK paths.")
    return env


def stage_windows_dxc(source, folder):
    # Bloodshot searches beside the executable before System32 and PATH.
    # Put both parts of DXC there together, without exposing the bridge's
    # other DLLs to a film built against a developer's own SDK.
    for root in (BRIDGE, source / "target/win/bin"):
        pair = (root / "dxcompiler.dll", root / "dxil.dll")
        # A source checkout may have only a prepared Vulkan toolchain.
        packaged = root == BRIDGE and (root / "crimson_studio.exe").is_file()
        if not packaged and not any(os.path.lexists(path) for path in pair):
            continue
        if any(path.is_symlink() or not path.is_file() or path.stat().st_size == 0
               or path.resolve() != root.resolve() / path.name for path in pair):
            raise ValueError(f"Restore a matching dxcompiler.dll and dxil.dll pair in {root}.")
        for path in pair:
            with path.open("rb") as src, (folder / path.name).open("xb") as dest:
                shutil.copyfileobj(src, dest)
        return


def prepare_portable_pose(folder, pin):
    # Bloodshot 0.1.2 validates multi-mesh deformations in Blood. Its
    # portable sampled-mesh ABI accepts only a small, single final mesh.
    # Use the ordinary scene ABI for the same fully posed geometry.
    unit = folder / "src/host/ffi/history3d.blood"
    if unit.resolve() != folder.resolve() / "src/host/ffi/history3d.blood":
        raise ValueError("Prepare a regular copy of history3d.blood before compiling.")
    original = unit.read_text(encoding="utf-8")
    if hashlib.sha256(original.encode("utf-8")).hexdigest() != pin["history3d_sha256"]:
        raise ValueError("The Film host differs from the pinned version. Check the prepared Bloodshot source.")
    helper = (ROOT / "scripts/portable-bloodshot-pose.blood").read_text(encoding="utf-8")
    header = "    let ok = if current.patch.state is .Ready {\n"
    start = original.index(header) + len(header)
    end = original.index("    } else {\n        // Ask the scene", start)
    unit.write_text(original[:start] + "        crimson_portable_pose(scene.geometry, current)\n"
                    + original[end:] + "\n" + helper, encoding="utf-8")


def prepare_canvas(folder, host):
    """Negotiate the full Film frame on the disposable wgpu host."""
    shared = "src/linux/canvas_wgpu_shared.h"
    include = '#include "crimson_canvas.h"\n'
    start = '  if (!prepare(device, w, h)) {'
    guard = ('  if (!crimson_canvas_fits(device, w, h, frame.error, sizeof frame.error)) return;\n' + start)
    edits = {shared: [
        ("BS_CANVAS_WGPU_MAX_DIM = 4096u", "BS_CANVAS_WGPU_MAX_DIM = 8192u"),
        ("#define BS_CANVAS_SHUTTER_MAX_BYTES (128ull << 20)",
         include + "#define BS_CANVAS_SHUTTER_MAX_BYTES CRIMSON_CANVAS_BYTES"),
        ("from WebGPU's default maxStorageBufferBindingSize", "for a Crimson project"),
    ]}
    if host == "Windows":
        edits["src/win/canvas.c"] = [(start, guard)]
        descriptor = "  WGPUDeviceDescriptor descriptor = WGPU_DEVICE_DESCRIPTOR_INIT;"
        edits["src/win/gpu.h"] = [
            ('#include "png_write.h"', '#include "png_write.h"\n#include "../linux/crimson_canvas.h"'),
            (descriptor, descriptor + """
  WGPULimits available = WGPU_LIMITS_INIT, want = WGPU_LIMITS_INIT;
  if (wgpuAdapterGetLimits(c->adapter, &available) == WGPUStatus_Success) {
    crimson_request_canvas(&available, &want);
    descriptor.requiredLimits = &want;
  }"""),
        ]
    elif host == "Linux":
        edits["src/linux/canvas.c"] = [(start, guard)]
        request = "    WGPULimits want = WGPU_LIMITS_INIT;"
        edits["pkg/ui/linux/wgpu_linux.c"] = [
            ('#include <webgpu/wgpu.h>', '#include <webgpu/wgpu.h>\n#include "../../../src/linux/crimson_canvas.h"'),
            (request, request + "\n    crimson_request_canvas(&lim, &want);"),
        ]
    else:
        raise ValueError(f"Unsupported wgpu host {host}.")
    pending = {}
    for name, changes in edits.items():
        unit = folder / name
        if unit.resolve() != folder.resolve() / name:
            raise ValueError(f"Prepare a regular copy of {name} before compiling.")
        text = unit.read_text(encoding="utf-8")
        for old, new in changes:
            if text.count(old) != 1:
                raise ValueError(f"Unexpected {name}. Check the pinned Bloodshot release.")
            text = text.replace(old, new)
        pending[unit] = text
    with (folder / "src/linux/crimson_canvas.h").open("xb") as target:
        target.write((ROOT / "scripts/portable-bloodshot-canvas.h").read_bytes())
    for unit, text in pending.items():
        unit.write_text(text, encoding="utf-8")


def prepare_linux(folder):
    """Adapt a disposable, fully prepared tree for both packaged and custom films."""
    # glibc 2.34 and 2.35 lack arc4random, used for temporary output names.
    native = folder / "src/linux"
    shim = "linux-bloodshot-compat.h"
    shutil.copyfile(ROOT / "scripts" / shim, native / shim)
    for name in ("linear_writer.c", "exr.c"):
        unit = native / name
        text = unit.read_text(encoding="utf-8")
        marker = "#define _GNU_SOURCE\n"
        if text.count(marker) != 1 or shim in text:
            raise ValueError(f"Unexpected {name}. Check the pinned Bloodshot release.")
        unit.write_text(text.replace(marker, marker + f'#include "{shim}"\n'), encoding="utf-8")

    # Some Mesa drivers accept the native half-float operations but return
    # black pixels. Keep the same buffer layout in the UI and host shaders.
    half = (ROOT / "scripts/linux-bloodshot-half.wgsl").read_text(encoding="utf-8")
    for relative in ("pkg/ui/linux/shaders.wgsl.inc", "src/linux/geometry.wgsl.inc",
                     "src/linux/shutter.wgsl.inc", "src/linux/stamp/mips.wgsl.inc"):
        unit = folder / relative
        if unit.resolve() != folder.resolve() / relative:
            raise ValueError(f"Prepare a regular copy of {relative} before compiling.")
        text = unit.read_text(encoding="utf-8")
        if "unpack2x16float(" not in text:
            raise ValueError(f"Unexpected {relative}. Check the pinned Bloodshot release.")
        text = text.replace("unpack2x16float(", "crimsonExpand(").replace("pack2x16float(", "crimsonNarrow(")
        unit.write_text(text + "\n" + half, encoding="utf-8")


BLENDER_OIDN = Path("/Applications/Blender.app/Contents/Resources/lib/libOpenImageDenoise.dylib")


def has_metal_oidn(lib_path):
    if not lib_path or not lib_path.is_file():
        return False
    parent = lib_path.parent
    return any(p.is_file() for p in parent.glob("libOpenImageDenoise_device_metal*.dylib"))


def metal_oidn_lib():
    candidates = []
    explicit = os.environ.get("BLOODSHOT_OIDN_LIB", "").strip()
    if explicit:
        candidates.append(Path(explicit))
    candidates.append(BRIDGE / "oidn/lib/libOpenImageDenoise.dylib")
    home = os.environ.get("HOME", "").strip()
    if home:
        candidates.append(Path(home) / ".local/opt/oidn/lib/libOpenImageDenoise.dylib")
    candidates.append(BLENDER_OIDN)
    for path in candidates:
        if has_metal_oidn(path):
            return path
    return None


def build_environment(host, source, folder, store, probe):
    keep = ("HOME", "USER", "TMPDIR", "LANG", "DEVELOPER_DIR", "BLOODSHOT_GPU_INFO",
            "BLOODSHOT_TRACE", "BLOODSHOT_WGPU_BACKEND", "BLOODSHOT_DENOISE",
            "BLOODSHOT_DENOISE_QUALITY", "BLOODSHOT_DENOISE_AUX", "BLOODSHOT_DENOISE_F32",
            "BLOODSHOT_OIDN_LIB", "BLOODSHOT_TEMPORAL_MERGE")
    if host == "Windows":
        keep += ("SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "ProgramData")
    if host == "Linux":
        keep += ("XDG_RUNTIME_DIR", "XDG_CACHE_HOME", "XDG_DATA_HOME", "WGPU_ALLOW_UNDERLYING_NONCOMPLIANT_ADAPTER")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    if host == "Darwin" and "BLOODSHOT_DENOISE" not in os.environ:
        oidn = metal_oidn_lib()
        if oidn is not None:
            env["BLOODSHOT_DENOISE"] = "oidn"
            env.setdefault("BLOODSHOT_OIDN_LIB", str(oidn))
            env.setdefault("BLOODSHOT_DENOISE_QUALITY", "high")
    # The staged compiler must not switch to a different global toolchain.
    env.update(BLOOD_TOOLCHAIN="local", BLOOD_CACHE_DIR=str(folder.parent / "cache"),
               BLOOD_STD_STORE=str(folder / store), BLOODSHOT_ROOT=str(folder))
    paths = [probe.parent]
    if host == "Windows":
        tools = source / "target/win"
        env.update(windows_sdk((tools / "env.ps1").read_text(encoding="utf-8-sig")))
        env.update(BLOOD_CC=env["CC"], CPATH=str(tools / "include"), LIBRARY_PATH=str(tools / "lib"),
                   WGPU_HOME=str(tools), BLOODSHOT_NATIVE_ROOT=str(folder))
        system = Path(env["SystemRoot"])
        paths.extend([tools / "bin", Path(env["CC"]).parent, system / "System32", system])
        if os.environ.get("VULKAN_SDK"):
            paths.append(Path(os.environ["VULKAN_SDK"]) / "Bin")
    else:
        paths.extend(map(Path, ("/usr/bin", "/bin", "/usr/sbin", "/sbin", "/usr/local/bin")))
    if host == "Linux":
        env["FONTCONFIG_FILE"] = str(source / "scripts/fonts-linux.conf")
        for key in ("BLOOD_CC", "WGPU_HOME", "WGPU_NATIVE_DIR"):
            if os.environ.get(key):
                if not Path(os.environ[key]).is_absolute():
                    raise ValueError(f"Set {key} to an absolute path.")
                env[key] = os.environ[key]
    env["PATH"] = os.pathsep.join(str(p) for p in paths if p.is_absolute() and os.pathsep not in str(p))
    return env


def copy_path(path):
    # The compiler store and its cache contain paths longer than MAX_PATH.
    # Use extended paths for Python's recursive copy and cleanup only. The
    # compiler and renderer still expect ordinary Windows paths.
    if os.name != "nt":
        return path
    name = os.path.abspath(path)
    if name.startswith("\\\\?\\"):
        return Path(name)
    if name.startswith("\\\\"):
        name = "UNC\\" + name[2:]
    return Path("\\\\?\\" + name)


def build_and_render(crimson, args, folder):
    host = platform.system()
    source, compiler, store, pin = prepared_source(host)
    probe = video_probe(source)
    if args.project:
        crimson_cli(crimson, args, probe, "show", args.project, "--json")
    # The prepared engine and native film are trusted. Discard compiler
    # state and the executable after this run. Never install dependencies.
    for part in ("src", "pkg", "tools", store):
        shutil.copytree(copy_path(source / part), copy_path(folder / part))
    (folder / compiler.parent).mkdir(exist_ok=True, parents=True)
    shutil.copy2(source / compiler, folder / compiler)
    shutil.copyfile(source / "workspace.blood", folder / "workspace.blood")
    grip = folder / "src/examples/studies/bloodgrip"
    if grip.exists():
        shutil.rmtree(grip)
    shutil.copytree(BRIDGE / "bloodgrip", grip)
    if host in ("Linux", "Windows"):
        prepare_portable_pose(folder, pin)
        prepare_canvas(folder, host)
    if host == "Linux":
        prepare_linux(folder)
    if host == "Darwin" and pin["metal_header_sha256"]:
        header = folder / "src/mac/pathtrace_strips.h"
        if hashlib.sha256(header.read_bytes()).hexdigest() != pin["metal_header_sha256"]:
            raise ValueError("The Metal host differs from the pinned version. Check the prepared Bloodshot source.")
        with (BRIDGE / "metal-budget.patch").open("rb") as patch:
            subprocess.run(["/usr/bin/patch", "-f", "-F", "0", "-p1"], cwd=folder, stdin=patch, check=True)

    authored = folder / "src/examples/flagship/crimson_custom.blood"
    shutil.copyfile(args.source, authored)
    match = re.search(r"^namespace\s+(bloodshot(?:\.[A-Za-z_][A-Za-z_0-9]*)+)\s*;?\s*$",
                      authored.read_text(encoding="utf-8"), re.M)
    if not match:
        raise ValueError("Give the source a namespace such as bloodshot.orrery and a public main function.")
    program = folder / "film"
    movie = folder / "render.mp4"
    env = build_environment(host, source, folder, store, probe)
    version = subprocess.check_output([folder / compiler, "--version"], cwd=folder, env=env, text=True)
    if version.split()[:2] != ["blood", pin["compiler"].split("-")[1]]:
        raise ValueError(f"The prepared source needs {pin['compiler']}.")
    build = [folder / compiler, "build", match[1] + ".main", "-o", program]
    if host == "Linux":
        # Blood clears CPATH. Reuse the pinned launcher’s compiler adapter to
        # pass the wgpu headers and library to clang, writing only under $PWD.
        # Paths and the validated entry point stay separate argv elements.
        build = ["/bin/bash", "--noprofile", "--norc", "-euc",
                 'ROOT="$PWD"; source "$1"; shift; exec "$@"', "crimson-film-code",
                 source / "scripts/lib/wgpu.sh", *build]
    subprocess.run(build, cwd=folder, env=env, check=True)
    if host == "Windows" and program.with_suffix(".exe").is_file():
        program = program.with_suffix(".exe")
    if not program.is_file() or program.is_symlink():
        raise ValueError("The compiler did not produce a film executable.")
    if host == "Windows":
        stage_windows_dxc(source, program.parent)
    command = [program, "--render", movie, "--size", args.size, "--fps", str(args.fps)]
    for pair in args.set:
        command.extend(["--set", pair])
    subprocess.run(command, cwd=folder, env=env, check=True)
    if not movie.is_file() or movie.is_symlink():
        raise ValueError("The film did not render an MP4.")
    result = subprocess.run([probe, "-v", "error", "-count_frames", "-select_streams", "v:0",
                             "-show_entries", "stream=width,height,nb_read_frames,avg_frame_rate",
                             "-of", "json", movie], capture_output=True, text=True, check=True)
    streams = json.loads(result.stdout)["streams"]
    if result.stderr or not streams:
        raise ValueError(f"The film did not produce readable video. {result.stderr.strip()}")
    stream = streams[0]
    if (f"{stream['width']}x{stream['height']}" != args.size or int(stream.get("nb_read_frames", 0)) < 1
            or Fraction(stream["avg_frame_rate"]) != args.fps):
        raise ValueError("The film did not render the requested dimensions or frame rate.")
    publish(movie, args.out)
    return probe


def crimson_cli(crimson, args, probe, *argv):
    command = [crimson, *argv]
    if args.workspace:
        command.extend(["--workspace", args.workspace])
    # Resolve the app's own tools even when started inside a project folder.
    env = dict(os.environ, CRIMSON_ROOT=str(ROOT), FFMPEG_BIN=str(probe.with_name("ffmpeg" + probe.suffix)))
    return subprocess.check_output(command, env=env, text=True, encoding="utf-8")


def import_movie(crimson, args, probe):
    before = {row["path"] for row in json.loads(crimson_cli(crimson, args, probe, "media", args.project, "--json"))}
    rows = json.loads(crimson_cli(crimson, args, probe, "media", args.project, args.out, "--json"))
    added = [row for row in rows if row["path"] not in before and row["kind"] == "video"]
    if len(added) != 1 or added[0]["missing"] or added[0]["ms"] < 1:
        raise ValueError("Check the project’s media library. Could not identify one new video to add to the timeline.")
    item = added[0]
    print(crimson_cli(crimson, args, probe, "shot", "add", args.project, "--kind", "media", "--video", item["path"],
                      "--duration-ms", str(item["ms"]), "--name", args.name or args.out.stem).strip())


def main(argv):
    # The executable is supplied by the dispatching native CLI, never parsed
    # from the public arguments. Repeated or abbreviated overrides are errors.
    if len(argv) < 2 or argv[0] != "--crimson" or not Path(argv[1]).is_absolute():
        raise ValueError("Run this command through crimson film-code.")
    crimson = Path(argv[1])
    parser = argparse.ArgumentParser(prog="crimson film-code", allow_abbrev=False, description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--starter", type=Path, help="Copy an editable Bloodshot example to a new .blood file.")
    action.add_argument("--source", type=Path, help="A local single-file Bloodshot film with a public main.")
    parser.add_argument("--trust-source", action="store_true",
                        help="Run native code with your account’s permissions. Review the source first.")
    parser.add_argument("--out", type=Path, help="New output MP4. Existing files are never replaced.")
    parser.add_argument("--size", help="Even dimensions from 64 to 8192, default 1920x1080.")
    parser.add_argument("--fps", type=int, help="Whole frames per second from 1 to 120, default 24.")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--project", help="Copy the movie into this project and append it to the timeline.")
    parser.add_argument("--name", help="Name of the appended timeline clip.")
    parser.add_argument("--workspace", help="Use a particular Crimson workspace.")
    args = parser.parse_args(argv[2:])
    if args.starter:
        if any((args.trust_source, args.out, args.set, args.project, args.name, args.size is not None, args.fps is not None)):
            parser.error("Use --starter FILE.blood by itself.")
        target = new_path(args.starter, ".blood")
        publish(STARTER, target)
        print(f"Saved {target}. Review and edit the source before running it.")
        return
    if not args.trust_source:
        parser.error("Review the source first. --trust-source executes native code with your account’s permissions.")
    if not args.out:
        parser.error("Supply --out FILE.mp4.")
    args.out = new_path(args.out, ".mp4")
    args.source = args.source.expanduser().absolute()
    if args.source.suffix.lower() != ".blood" or args.source.is_symlink() or not args.source.is_file():
        parser.error("Choose a regular local .blood source file.")
    if args.name and not args.project:
        parser.error("--name requires --project.")
    if any(value is not None and (not value.strip() or value.startswith("--"))
           for value in (args.project, args.name, args.workspace)):
        parser.error("Supply nonempty values for --project, --name and --workspace.")
    args.size = "1920x1080" if args.size is None else args.size
    args.fps = 24 if args.fps is None else args.fps
    if not re.fullmatch(r"[1-9][0-9]{1,3}x[1-9][0-9]{1,3}", args.size) or not all(
            64 <= n <= 8192 and n % 2 == 0 for n in map(int, args.size.split("x"))):
        parser.error("--size needs even dimensions from 64 to 8192.")
    if not 1 <= args.fps <= 120:
        parser.error("--fps must be from 1 to 120.")
    if any(not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*=.+", pair) for pair in args.set):
        parser.error("Use --set NAME=VALUE for each control.")
    base = Path(tempfile.gettempdir()).resolve()
    with tempfile.TemporaryDirectory(prefix="crimson-film-", dir=copy_path(base)) as tmp:
        probe = build_and_render(crimson, args, base / Path(tmp).name / "film")
    print(f"Rendered {args.out}", flush=True)
    if args.project:
        import_movie(crimson, args, probe)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except subprocess.CalledProcessError as error:
        detail = (error.stderr or "").strip()
        sys.exit(f"crimson film-code: {Path(error.cmd[0]).name} exited with status {error.returncode}. {detail}".strip())
    except (OSError, ValueError, KeyError, ZeroDivisionError) as error:
        sys.exit(f"crimson film-code: {error}")
