#!/usr/bin/env python3
"""Films over the video, on macOS after building: python3 tests/test_over.py

A red film with no sound, and over its left half a green one with a tone, from 1 s to 2 s and beginning 1 s into
its file, where it turns from blue to green. The picture and the sound of the export have to show exactly that.
"""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BINARY = Path(os.environ.get("CRIMSON_BIN", Path(__file__).resolve().parents[1] / "bin" / "crimson")).resolve()


def ffmpeg(*args):
    return subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, capture_output=True).stdout


def color(movie, at, x):
    r, g, b = ffmpeg("-ss", at, "-i", movie, "-frames:v", 1, "-vf", f"crop=8:8:{x}:90,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-")
    return "red" if r > 180 and g < 70 and b < 70 else "green" if g > 90 and r < 70 and b < 70 else "blue" if b > 180 and r < 70 and g < 70 else (r, g, b)


def loudness(movie, a, b):
    raw = memoryview(ffmpeg("-ss", a, "-t", b - a, "-i", movie, "-ac", 1, "-ar", 48000, "-f", "f32le", "-")).cast("f")
    return math.sqrt(sum(v * v for v in raw) / max(1, len(raw)))


def main():
    with tempfile.TemporaryDirectory(prefix="crimson-over-") as folder:
        home = Path(folder).resolve()
        env = {"HOME": str(home), "CRIMSON_HOME": str(home / "w"), "PATH": os.environ["PATH"], "TMPDIR": os.environ.get("TMPDIR", "/tmp")}
        go = lambda *args, ok=True: (lambda r: r.stdout if (r.returncode == 0) == ok else exit(f"{args}: {r.returncode} {r.stdout} {r.stderr}"))(
            subprocess.run([BINARY, *map(str, args)], env=env, cwd=home, capture_output=True, text=True, timeout=120))
        go("init", "over", "Over")
        file = home / "w/projects/over/project.json"
        assets, renders = file.parent / "assets", file.parent / "renders"
        x264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
        ffmpeg("-f", "lavfi", "-i", "color=red:s=320x180:r=30:d=3", *x264, assets / "red.mp4")
        ffmpeg("-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=1", "-f", "lavfi", "-i", "color=0x00ff00:s=320x180:r=30:d=2", "-f", "lavfi", "-i", "sine=440:d=3",
               "-filter_complex", "[0:v][1:v]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a", *x264, "-c:a", "aac", renders / "tone.mp4")
        project = json.loads(file.read_text())
        project["format"].update(width=320, height=180, fps=30, aspect="16:9")
        project["shots"] = [{"id": "shot-01", "name": "Red", "kind": "media", "prompt": "", "video_path": str(assets / "red.mp4"), "duration_ms": 3000, "status": "ready"}]
        over = {"id": "layer-01", "type": "video", "path": str(renders / "tone.mp4"), "fit": "fill", "start_ms": 1000, "duration_ms": 1000, "trim_in_ms": 1000, "source_ms": 3000,
                "x": 25, "y": 50, "width": 50, "height": 100}

        def export(*layers):
            file.write_text(json.dumps({**project, "layers": layers}))
            go("assemble", "over")
            return json.loads(file.read_text())["exports"]["master_mp4"]

        def check(movie, where=""):
            seen = [color(movie, at, x) for at in (.5, 1.02, 1.95, 2.1) for x in (60, 240)]
            assert seen == ["red", "red", "green", "red", "green", "red", "red", "red"], (where, seen)

        movie = export(over)
        check(movie)
        quiet, tone, after = loudness(movie, .1, .9), loudness(movie, 1.1, 1.9), loudness(movie, 2.1, 2.9)
        assert quiet < .001 and after < .001 and tone > .05, (quiet, tone, after)
        half = loudness(export({**over, "volume": 50}), 1.1, 1.9)
        assert abs(half / tone - .5) < .05, (half, tone)

        # In a group its time counts from the start of the group.
        check(export({"id": "layer-02", "type": "group", "start_ms": 500, "duration_ms": 1500, "layers": [{**over, "start_ms": 500}]}), "group")

        # A film without sound, and one that comes later in the list, lies on top.
        shutil.copy(assets / "red.mp4", assets / "cover.mp4")
        seen = export(over, {**over, "id": "layer-03", "path": str(assets / "cover.mp4")})
        assert color(seen, 1.5, 60) == "red", "the later layer is on top"
        project["muted"] = ["over"]
        assert loudness(export(over), 1.1, 1.9) < .001, "a muted track is silent"

        # Nothing that is not the project's own.
        shutil.copy(renders / "tone.mp4", home / "elsewhere.mp4")
        before = {**project, "layers": [{**over, "path": str(home / "elsewhere.mp4")}]}
        file.write_text(json.dumps(before))
        go("assemble", "over", ok=False)
    print("Films over the video passed: place, time, trim, groups, order, sound, volume, mute.")


if __name__ == "__main__":
    main()
