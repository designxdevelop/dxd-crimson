#!/usr/bin/env python3
"""Render what Motion describes. Compare visible pixels, including the masks and the shutter, on all three systems."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()
W, H = 320, 180


def main():
    with tempfile.TemporaryDirectory(prefix="crimson motion ") as folder:
        home = Path(folder).resolve()
        env = {**os.environ, "CRIMSON_HOME": str(home / "work"), "HOME": str(home), "USERPROFILE": str(home),
               "XDG_DATA_HOME": folder, "XDG_CONFIG_HOME": folder, "LOCALAPPDATA": folder}

        def run(*args):
            result = subprocess.run(args, cwd=home, env=env, capture_output=True, timeout=120)
            assert result.returncode == 0, (args, result.stderr[-2000:])
            return result.stdout

        run(BINARY, "init", "moves", "Moves")
        file = home / "work/projects/moves/project.json"
        video = file.parent / "assets/black.mp4"
        run("ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:r=20:d=3.2", "-c:v", "libx264", video)
        project = json.loads(file.read_text())
        project["format"].update(width=W, height=H, fps=20, aspect="16:9")
        project["shots"] = [{"id": "clip", "kind": "media", "name": "Black", "duration_ms": 3200,
                             "video_path": video.as_posix(), "status": "ready"}]
        layers = project["layers"] = []

        def layer(name, start, duration=200, **settings):
            layers.append({"id": name, "type": "shape", "color": "#ffffff", "width": 100, "height": 100,
                           "start_ms": start, "duration_ms": duration, **settings})

        for i, mode in enumerate(("alpha", "alphaInverted", "luma", "lumaInverted")):
            layer(f"cut{i}", i * 200, width=50, x=25, color="#808080", hidden=i % 2 == 0)
            layer(f"paint{i}", i * 200, matte={"layer": f"cut{i}", "mode": mode})
        layer("parent", 0, type="null", x=25, hidden=True, anchorX=0)
        layer("child", 800, width=20, parent="parent")
        layer("bar", 1000, width=4, motionBlur=True, shutter=360, keyframes=[
            {"property": "x", "time": 0, "value": 15}, {"property": "x", "time": 200, "value": 85}])
        for i, by in enumerate(("character", "word", "line")):
            layer(by, 1200 + i * 600, 600, type="text", text="HI\nHI" if by == "line" else "HI HI", fontSize=20,
                  animator={"by": by, "in": {"opacity": 0, "scale": 70, "rotation": -15, "y": 50, "blur": 12,
                                             "duration": 150, "stagger": 100}})
        layer("cue", 3000, type="caption", text="HI", fontSize=20, hug=1, background="#ffffff")
        file.write_text(json.dumps(project))
        run(BINARY, "assemble", "moves")
        movie = json.loads(file.read_text())["exports"]["master_mp4"]
        data = run("ffmpeg", "-v", "error", "-i", movie, "-f", "rawvideo", "-pix_fmt", "gray", "-")
        frames = [data[i:i + W * H] for i in range(0, len(data), W * H)]
        assert len(frames) == 64, len(frames)
        # Caption boxes that hug the words once stalled the exporter at the first cue.
        row = frames[62][90 * W:91 * W]
        assert row[160] > 230 and row[30] < 20 and row[290] < 20, row[::20]

        def pair(index):
            row = frames[index][90 * W:91 * W]
            return row[80], row[240]

        left, right = pair(2)
        assert left > 230 and right < 20, pair(2)
        left, right = pair(6)
        assert left < 20 and right > 230, pair(6)
        for i in (10, 14):
            left, right = pair(i)
            assert 147 < left < 216 and (right < 20 if i == 10 else right > 230), (i, pair(i))
        assert pair(18)[0] > 230 and pair(18)[1] < 20, pair(18)
        row = frames[22][90 * W:91 * W]
        assert 43 <= sum(value > 30 for value in row) <= 78 and 70 < max(row) < 190, list(row[120:200:4])
        for i in (24, 36, 48):
            start, part, end = (sum(frames[i + t]) for t in (0, 3, 11))
            assert start < 10000 and 10000 < part < .95 * end, (i, start, part, end)
        print("Motion export passed: four matte modes, hidden parent, shutter and text by character, word and line.")


if __name__ == "__main__":
    main()
