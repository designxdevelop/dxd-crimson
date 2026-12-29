#!/usr/bin/env python3
"""CLI-only bridge for a local, explicitly trusted Bloodshot source file."""
import argparse
import hashlib
import json
import os
from pathlib import Path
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


def prepared_source():
    if (platform.system(), platform.machine()) != ("Darwin", "arm64"):
        raise ValueError("Compiling Bloodshot films requires an Apple silicon Mac.")
    pin = json.loads((BRIDGE / "release.json").read_text())
    source = Path(os.environ.get("CRIMSON_BLOODSHOT_SOURCE") or
                  Path.home() / ".local/share/bloodshot" / pin["version"])
    compiler = Path(".toolchain") / pin["compiler"] / "bin/blood"
    if not source.is_absolute() or not all((source / f).exists() for f in (
        "workspace.blood", "scripts/BLOOD_SHA", "src/examples/flagship", "pkg/ui", "tools",
        compiler, compiler.parent / "std-store/sysroot.k2",
    )):
        raise ValueError(f"Prepare Bloodshot {pin['version']} at {source} or set CRIMSON_BLOODSHOT_SOURCE "
                         "to its absolute folder. See docs/film-code.md in the Crimson repository.")
    revision = (source / "scripts/BLOOD_SHA").read_text().strip()
    version = re.search(r'^\s*toolchain:\s*"([\d.]+)"', (source / "workspace.blood").read_text(), re.M)
    if not version or f"blood-{version[1]}-{revision[:9]}" != pin["compiler"]:
        raise ValueError(f"The prepared source needs {pin['compiler']}.")
    if (source / ".git").exists():
        commit = subprocess.check_output(["/usr/bin/git", "-C", source, "rev-parse", "HEAD"], text=True).strip()
        if commit != pin["revision"]:
            raise ValueError(f"Use Bloodshot revision {pin['revision']}.")
    return source, compiler, pin["metal_header_sha256"]


def video_probe():
    for path in (ROOT / "bridges/ffmpeg/ffprobe", Path("/opt/homebrew/bin/ffprobe"), Path("/usr/local/bin/ffprobe")):
        if path.is_file() and path.with_name("ffmpeg").is_file():
            return path
    raise ValueError("Install FFmpeg or restore Crimson’s bundled FFmpeg and ffprobe to verify the movie.")


def build_and_render(args, folder, probe):
    source, compiler, header_hash = prepared_source()
    # No project search, shell evaluation, dependency installation or changes
    # to the original engine checkout. The resulting native code is trusted,
    # not sandboxed. Discard compiler state and the executable after this run.
    for part in ("src", "pkg", "tools", compiler.parent.parent):
        shutil.copytree(source / part, folder / part)
    shutil.copyfile(source / "workspace.blood", folder / "workspace.blood")
    grip = folder / "src/examples/studies/bloodgrip"
    if grip.exists():
        shutil.rmtree(grip)
    shutil.copytree(BRIDGE / "bloodgrip", grip)
    if header_hash:
        header = folder / "src/mac/pathtrace_strips.h"
        if hashlib.sha256(header.read_bytes()).hexdigest() != header_hash:
            raise ValueError("The Metal host differs from the pinned version. Check the prepared Bloodshot source.")
        with (BRIDGE / "metal-budget.patch").open("rb") as patch:
            subprocess.run(["/usr/bin/patch", "-f", "-F", "0", "-p1"], cwd=folder, stdin=patch, check=True)

    authored = folder / "src/examples/flagship/crimson_custom.blood"
    shutil.copyfile(args.source, authored)
    match = re.search(r"^namespace\s+(bloodshot(?:\.[A-Za-z_][A-Za-z_0-9]*)+)\s*;?\s*$",
                      authored.read_text(), re.M)
    if not match:
        raise ValueError("Give the source a namespace such as bloodshot.orrery and a public main function.")
    program = folder / "film"
    movie = folder / "render.mp4"
    env = {k: os.environ[k] for k in ("HOME", "USER", "TMPDIR", "LANG", "DEVELOPER_DIR") if k in os.environ}
    env.update(PATH="/usr/bin:/bin:/usr/sbin:/sbin", BLOOD_CACHE_DIR=str(folder.parent / "cache"),
               BLOOD_STD_STORE=str(folder / compiler.parent / "std-store"))
    subprocess.run([folder / compiler, "build", match[1] + ".main", "-o", program],
                   cwd=folder, env=env, check=True)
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


def crimson_cli(crimson, args, probe, *argv):
    command = [crimson, *argv]
    if args.workspace:
        command.extend(["--workspace", args.workspace])
    # Resolve the app's own tools even when started inside a project folder.
    env = dict(os.environ, CRIMSON_ROOT=str(ROOT), FFMPEG_BIN=str(probe.with_name("ffmpeg")))
    return subprocess.check_output(command, env=env, text=True)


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
    probe = video_probe()
    if args.project:
        crimson_cli(crimson, args, probe, "show", args.project, "--json")
    with tempfile.TemporaryDirectory(prefix="crimson-film-") as tmp:
        build_and_render(args, Path(tmp).resolve() / "film", probe)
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
