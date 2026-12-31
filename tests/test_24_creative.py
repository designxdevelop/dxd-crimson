#!/usr/bin/env python3
"""End-to-end Crimson 2.4 creative editing suite (speed ramps, transitions, effect presets, smart reframe, linked loops).
Run with --render to verify real compositor pixels and FFmpeg exports."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from stand_in import EXE
from test_bloodsynth import CLI
from test_story_length import environment, manifest
from test_studio import ROOT, run


def find_ffmpeg():
    name = "ffmpeg" + EXE
    bundled = (path / "bridges/ffmpeg" / name for path in
               (CLI.parent.parent / "share", CLI.parent.parent / "Resources", ROOT))
    ffmpeg = os.environ.get("FFMPEG_BIN") or next((p for p in bundled if p.is_file()), shutil.which(name))
    assert ffmpeg, "Build Crimson's FFmpeg or set FFMPEG_BIN"
    return str(Path(ffmpeg).resolve())


def make_env(home):
    env = dict(environment(home), CRIMSON_NO_UPDATE_CHECK="1", CRIMSON_MCP_AUTO_SETUP="0",
               CRIMSON_HOME=(home / "ws").as_posix(), FFMPEG_BIN=find_ffmpeg())
    Path(env["CRIMSON_HOME"]).mkdir(parents=True, exist_ok=True)
    return env


def rgb_frames(ffmpeg, movie, w, h):
    raw = subprocess.run([ffmpeg, "-v", "error", "-i", str(movie), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True, timeout=60).stdout
    stride = w * h * 3
    return [raw[i:i + stride] for i in range(0, len(raw) - stride + 1, stride)]


def mean_rgb(frame, w, h, x0=0, y0=0, x1=None, y1=None):
    x1 = w if x1 is None else x1
    y1 = h if y1 is None else y1
    r = g = b = n = 0
    for y in range(y0, y1):
        row = y * w * 3
        for x in range(x0, x1):
            i = row + x * 3
            r += frame[i]
            g += frame[i + 1]
            b += frame[i + 2]
            n += 1
    return (r / n, g / n, b / n) if n else (0.0, 0.0, 0.0)


def rpc(env, name, arguments):
    req = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=arguments))
    out = json.loads(run(env, CLI, "mcp", data=json.dumps(req).encode() + b"\n"))
    assert "result" in out and not out["result"].get("isError"), out
    return json.loads(out["result"]["content"][0]["text"])


def run_suite(do_render):
    with tempfile.TemporaryDirectory(prefix="crimson-24-") as tmp:
        home = Path(tmp).resolve()
        env = make_env(home)
        ff = env["FFMPEG_BIN"]
        run(env, CLI, "init", "Creative24", "--empty", "--id", "c24", "--fps", "20")
        pfile = Path(env["CRIMSON_HOME"]) / "projects/c24/project.json"
        assets = pfile.parent / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        W, H = 160, 90

        # Red -> green -> blue sweep clip for speed ramp & reverse checks, plus solid red/blue clips for transitions.
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", f"color=red:s={W}x{H}:r=20:d=1",
            "-f", "lavfi", "-i", f"color=blue:s={W}x{H}:r=20:d=1",
            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0", "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "rb.mp4")
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", f"color=0xcc2222:s={W}x{H}:r=20:d=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "red.mp4")
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", f"color=0x2244cc:s={W}x{H}:r=20:d=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "blue.mp4")
        # Wide clip with bright white square moving left -> right for smart reframe.
        run(env, ff, "-v", "error",
            "-f", "lavfi", "-i", "color=black:s=320x120:r=10:d=2",
            "-f", "lavfi", "-i", "color=white:s=40x50:r=10:d=2",
            "-filter_complex", "[0:v][1:v]overlay=x='20+t*120':y=35:shortest=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "wide.mp4")

        proj = json.loads(pfile.read_text())
        proj["format"].update(width=W, height=H, fps=20, aspect="16:9")
        proj["shots"] = [
            dict(id="s1", name="Red", kind="media", video_path="assets/red.mp4", duration_ms=1500, source_ms=2000, status="ready"),
            dict(id="s2", name="Blue", kind="media", video_path="assets/blue.mp4", duration_ms=1500, source_ms=2000, status="ready"),
            dict(id="s3", name="RB", kind="media", video_path="assets/rb.mp4", duration_ms=2000, source_ms=2000, status="ready"),
            dict(id="s4", name="Wide", kind="media", video_path="assets/wide.mp4", duration_ms=2000, source_ms=2000, status="ready"),
        ]
        pfile.write_text(json.dumps(proj))

        # 1. Speed ramps (CLI + MCP + undo).
        sp = json.loads(run(env, CLI, "speed", "c24", "s3", "--preset", "ramp_in"))
        assert sp["undo_key"] and len(sp["points"]) >= 2
        sp_fit = rpc(env, "crimson_speed", dict(project_id="c24", shot_id="s3", preset="hero_slow", fit=True))
        assert sp_fit["duration_ms"] > 2000
        run(env, CLI, "edit", "c24", "undo", sp_fit["undo_key"])
        run(env, CLI, "speed", "c24", "s3", "--preset", "normal", "--reverse", "on")

        # 2. Copy-on-apply effect presets preserve speed ramp & framing.
        fx_list = json.loads(run(env, CLI, "effects", "list"))
        assert len(fx_list) >= 8
        proj = json.loads(pfile.read_text())
        proj["shots"][2]["motion"]["x"] = 42.0
        pfile.write_text(json.dumps(proj))
        ap = json.loads(run(env, CLI, "effects", "apply", "c24", "s3", "film-punch"))
        assert ap["applied"]
        saved = json.loads(run(env, CLI, "effects", "save", "c24", "s3", "MyPunch"))
        assert saved["id"]
        assert json.loads(run(env, CLI, "effects", "delete", saved["id"]))["deleted"]
        after_fx = json.loads(pfile.read_text())["shots"][2]["motion"]
        assert after_fx["reverse"] is True and after_fx["x"] == 42.0 and after_fx["contrast"] == 118

        # 3. Smart reframe (CLI + MCP + undo).
        rf = json.loads(run(env, CLI, "reframe", "c24", "s4", "--aspect", "9:16", "--smooth", "0.5"))
        kfs = rf["results"][0]["keyframes"]
        # Moving subject left->right requires panning the video layer right->left (x decreases).
        assert len(kfs) >= 2 and kfs[0]["x"] > kfs[-1]["x"], kfs
        half_w = rf["results"][0]["scale_pct"] * 0.5
        for k in kfs:
            assert k["x"] - half_w <= 0.1 and k["x"] + half_w >= 99.9 and abs(k["y"] - 50.0) < 0.1, k

        # 4. Music arrangement: linked loops + sections preserving off-grid SFX.
        run(env, CLI, "audio", "music", "c24", "--instrument", "kit", "--notes", "kick . snare .", "--bpm", "120", "--division", "4", "--repeats", "1", "--at", "0", "--name", "Drums")
        run(env, CLI, "audio", "effect", "c24", "--preset", "whoosh", "--at", "1837", "--name", "OffGridSFX")
        proj = json.loads(pfile.read_text())
        loop_id = next(c["id"] for c in proj["audio_clips"] if c["track"] == "music")
        rep = json.loads(run(env, CLI, "arrange", "c24", "loop", "repeat", loop_id, "--count", "2"))
        assert len(rep["created"]) == 2
        sec = json.loads(run(env, CLI, "arrange", "c24", "section", "add", "Intro", "--start-ms", "0", "--duration-ms", "4000"))
        assert sec["section"]["name"] == "Intro"
        mv = rpc(env, "crimson_arrange", dict(project_id="c24", kind="section", action="move", id=sec["section"]["id"], start_ms=500, move_clips=False))
        assert mv["moved"]
        proj = json.loads(pfile.read_text())
        sfx = next(c for c in proj["audio_clips"] if c["name"] == "OffGridSFX")
        assert sfx["start_ms"] == 1837, f"Off-grid SFX drifted to {sfx['start_ms']}"
        assert len([c for c in proj["audio_clips"] if c.get("loop_group")]) == 3
        run(env, CLI, "arrange", "c24", "loop", "detach", rep["created"][0])
        assert len([c for c in json.loads(pfile.read_text())["audio_clips"] if c.get("loop_group")]) == 2

        if do_render:
            # Verify reverse playback pixels on s3 (starts blue, ends red!).
            proj = json.loads(pfile.read_text())
            only_s3 = dict(proj, shots=[proj["shots"][2]], audio_clips=[])
            pfile.write_text(json.dumps(only_s3))
            run(env, CLI, "assemble", "c24")
            movie = json.loads(pfile.read_text())["exports"]["master_mp4"]
            fr = rgb_frames(ff, movie, W, H)
            assert len(fr) == 40, len(fr)
            start_rgb = mean_rgb(fr[3], W, H)
            end_rgb = mean_rgb(fr[-4], W, H)
            assert start_rgb[2] > start_rgb[0] + 80 and end_rgb[0] > end_rgb[2] + 80, (start_rgb, end_rgb)

            # Verify real compositor transitions between red (s1) and blue (s2).
            for preset, check in (
                # wipe-left sweeps from right to left (blue enters from right edge).
                ("wipe-left", lambda f: mean_rgb(f, W, H, 0, 0, 40, H)[0] > 120 and mean_rgb(f, W, H, 120, 0, W, H)[2] > 120),
                ("dip-to-white", lambda f: min(mean_rgb(f, W, H)) > 200),
                ("slide-left", lambda f: mean_rgb(f, W, H, 120, 0, W, H)[2] > 120 and mean_rgb(f, W, H, 0, 0, 12, H)[0] > 140),
                ("zoom-blur", lambda f: abs(mean_rgb(f, W, H)[0] - mean_rgb(f, W, H)[2]) < 160),
            ):
                base_pair = dict(proj, shots=[dict(proj["shots"][0], transition="cut", transition_ms=0),
                                              dict(proj["shots"][1], transition="cut", transition_ms=0)], audio_clips=[])
                pfile.write_text(json.dumps(base_pair))
                run(env, CLI, "transitions", "apply", "c24", "s2", preset, "--duration-ms", "600")
                run(env, CLI, "assemble", "c24")
                movie = json.loads(pfile.read_text())["exports"]["master_mp4"]
                fr = rgb_frames(ff, movie, W, H)
                mid = fr[36]  # 1500ms = frame 30; midpoint of 600ms (12f) = frame 36
                assert check(mid), f"{preset} failed midpoint check: L={mean_rgb(mid, W, H, 0, 0, 40, H)} C={mean_rgb(mid, W, H)} R={mean_rgb(mid, W, H, 120, 0, W, H)}"

            # Verify 9:16 smart reframe vertical export keeps moving subject visible.
            vert = dict(proj, format=dict(proj["format"], width=90, height=160, aspect="9:16"),
                        shots=[proj["shots"][3]], audio_clips=[])
            pfile.write_text(json.dumps(vert))
            run(env, CLI, "assemble", "c24")
            movie = json.loads(pfile.read_text())["exports"]["master_mp4"]
            fr = rgb_frames(ff, movie, 90, 160)
            assert max(mean_rgb(fr[2], 90, 160)) > 20 and max(mean_rgb(fr[-3], 90, 160)) > 20

        print("Crimson 2.4 creative editing suite passed." + (" (including rendered pixel checks)" if do_render else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true")
    run_suite(parser.parse_args().render)
