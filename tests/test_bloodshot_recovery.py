"""Run on Apple silicon after building Crimson and its trusted Bloodshot film.

The first ten frames and final two frames are rendered by the real film.
An executable wrapper interrupts section two and records every invocation.
No network, provider, existing project or installed app is used.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from test_bloodshot import check
from test_directed_bloodshot import EXAMPLES
from test_story_length import cli, environment, manifest
from test_studio import BINARY, ROOT, run


def recovery(home):
    import fcntl

    env = environment(home)
    film = ROOT / "bridges/bloodshot/crimson_studio"
    assert film.is_file(), "Build the pinned film first."
    ffmpeg = os.getenv("FFMPEG_BIN") or shutil.which("ffmpeg") or ROOT / "bridges/ffmpeg/ffmpeg"
    env["FFMPEG_BIN"] = str(ffmpeg)
    env["PATH"] = str(Path(ffmpeg).parent) + os.pathsep + env["PATH"]
    wrapper = home / "record studio"
    wrapper.write_text(f"""#!{sys.executable}
import os, sys
from pathlib import Path
home = Path(__file__).parent
film = {str(film)!r}
args = sys.argv[1:]
if args[0] == "--render":
    start = args[args.index("--from") + 1]
    with (home / "calls").open("a") as log:
        print(start, file=log)
    if (home / "block").read_text() in ("all", start):
        Path(args[1]).write_bytes(b"An unfinished MP4")
        sys.exit("Interrupted at " + start)
os.execv(film, [film, *args])
""")
    wrapper.chmod(0o700)
    env["CRIMSON_BLOODSHOT_BIN"] = str(wrapper)
    cli(env, "init", "Studio", "--id", "reel", "--size", "640x360", "--fps", "24")
    cli(env, "direction", "reel", "--local", "--review", "0")
    cli(env, "shot", "add", "reel", "--id", "amber", "--name", "Amber", "--kind", "bloodshot_3d",
        "--template", "product_turntable", "--duration-ms", "500")
    recipe = json.loads((EXAMPLES / "amber.json").read_bytes())
    recipe["samples"] = 40
    settings = home / "settings.json"
    settings.write_text(json.dumps(recipe))
    cli(env, "scene", "reel", "amber", "--file", settings)
    file = manifest(env)
    cache = home / "Library/Caches/com.designxdevelop.crimson/bloodshot-sections"

    def render(block, expected, **flags):
        (home / "calls").write_text("")
        (home / "block").write_text(block)
        start = time.monotonic()
        result = subprocess.run([BINARY, "render", "reel", "--shot", "amber", "--budget", "0",
                                 "--workspace", env["CRIMSON_HOME"]], cwd=home, env={**env, **flags},
                                capture_output=True, timeout=180)
        elapsed = time.monotonic() - start
        calls = (home / "calls").read_text().splitlines()
        output = result.stdout + result.stderr
        assert calls == expected, (calls, output[-1000:])
        if block:
            assert result.returncode != 0 and b"Interrupted at" in output, output[-1000:]
        else:
            assert result.returncode == 0, output[-1000:]
        print(f"{elapsed:.2f}s · invoked {calls} · {block or 'finished'}", flush=True)
        return output

    failed = render("f10", ["f0", "f10"])
    assert b"resume any verified sections" in failed, failed[-1000:]
    first, = cache.rglob("*.mp4")
    assert first.name == "p0.mp4" and not (first.parent / "work").exists()
    check(env, first, 640, 360, 10)
    def first_ten(path):
        return run(env, "ffmpeg", "-v", "error", "-i", path, "-frames:v", "10",
                   "-pix_fmt", "yuv420p", "-f", "rawvideo", "-")

    decoded = first_ten(first)
    seal = first.with_suffix(".mp4.sha256")
    data, digest = first.read_bytes(), seal.read_bytes()
    assert len(digest) == 64
    slot = first.parent.parent

    # A simultaneous take cannot consume, clear or replace the owner's cache.
    with slot.with_suffix(".lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        render("all", ["f0"], CRIMSON_BLOODSHOT_FRESH="1")
        assert first.read_bytes() == data and seal.read_bytes() == digest

    def restore():
        # Reuse the actual first section after each destructive rejection case.
        first.parent.mkdir(parents=True, exist_ok=True)
        first.write_bytes(data)
        seal.write_bytes(digest)

    for bad in ("missing seal", "damaged bytes", "invalid movie", "short movie", "fresh"):
        if bad == "missing seal":
            seal.unlink()
        elif bad == "damaged bytes":
            first.write_bytes(data[:-128])
        elif bad in ("invalid movie", "short movie"):
            # A matching seal alone is insufficient for unreadable or short video.
            if bad == "invalid movie":
                first.write_bytes(b"bad movie")
            else:
                shortened = home / "short.mp4"
                run(env, "ffmpeg", "-v", "error", "-i", first, "-t", "0.125", "-c", "copy", shortened)
                first.write_bytes(shortened.read_bytes())
            payload = f"{first}:{hashlib.sha256(first.read_bytes()).hexdigest()}"
            seal.write_text(hashlib.sha256(payload.encode()).hexdigest())
        render("all", ["f0"], CRIMSON_BLOODSHOT_FRESH="1" if bad == "fresh" else "0")
        assert not seal.exists() and not first.exists(), bad
        restore()

    # The film also accepts rendering overrides via the process environment.
    # Mixing those with an older section would put a seam in the shot.
    for name, value in (("BLOODSHOT_SPP", "16"), ("BLOODSHOT_ADAPTIVE_ERROR", "0.04"),
                        ("BLOODSHOT_DENOISE", "off"), ("BLOODSHOT_NO_QUARTET", "1")):
        render("all", ["f0"], **{name: value})
        restore()

    # Load a real exposure override from a relative file and interrupt again.
    # Identical inline JSON can resume it. Rewriting the same file, changing
    # the inline exposure, or losing the file must start at the first frame.
    params = home / "exposure settings.json"
    low, high = '{"exposure":-1}', '{"exposure":2}'
    params.write_text(low, encoding="utf-8")
    render("f10", ["f0", "f10"], BLOODSHOT_PARAMS=params.name)
    render("f10", ["f10"], BLOODSHOT_PARAMS=f"  {low}  ")
    params.write_text(high, encoding="utf-8")
    render("all", ["f0"], BLOODSHOT_PARAMS=params.name)
    render("all", ["f0"], BLOODSHOT_PARAMS=high)
    params.unlink()
    render("all", ["f0"], BLOODSHOT_PARAMS=params.name)
    restore()

    # Binary identity changes even at the same executable path.
    original = wrapper.read_bytes()
    wrapper.write_bytes(original + b"\n# new film revision\n")
    render("all", ["f0"])
    wrapper.write_bytes(original)
    restore()
    # Same label path shape, different foil pixels. Preserve the shot ID.
    for changes in ({"label": "Z E N I T H"}, {"lens": 61}):
        patch = home / "change.json"
        patch.write_text(json.dumps({"design": changes}))
        cli(env, "scene", "reel", "amber", "--patch", patch)
        render("all", ["f0"])
        cli(env, "scene", "reel", "amber", "--file", settings)
        restore()

    # An abrupt stop may also leave an unsealed working directory.
    stale = first.parent / "work/old-process"
    stale.mkdir(parents=True)
    (stale / "p10.mp4").write_bytes(data)
    report = render("", ["f10"])
    assert b"resumed 10 of 12 frames" in report, report[-1000:]
    amber = next(s for s in json.loads(file.read_bytes())["shots"] if s["id"] == "amber")
    clip = file.parent / amber["video_path"]
    check(env, clip, 640, 360, 12)
    assert first_ten(clip) == decoded, "the recovered section must not be re-encoded"
    stream = json.loads(run(env, "ffprobe", "-v", "error", "-show_entries",
                            "stream=avg_frame_rate,time_base,duration_ts:frame=pts", "-of", "json", clip))
    track, = stream["streams"]
    assert track["avg_frame_rate"] == "24/1" and track["time_base"] == "1/24000", track
    assert track["duration_ts"] == 12000 and [f["pts"] for f in stream["frames"]] == list(range(0, 12000, 1000))
    assert not slot.exists() and not list(clip.parent.glob("*.parts"))
    print("Bloodshot recovered verified frames, rejected stale and damaged sections, and kept exact timing.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson Metal recovery ") as tmp:
        recovery(Path(tmp).resolve())
