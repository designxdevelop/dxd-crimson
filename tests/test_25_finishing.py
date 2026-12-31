#!/usr/bin/env python3
"""End-to-end Crimson 2.5 finishing suite (tracking, masking/remove-bg, color/LUT/match,
graphics templates + save-selection, multi-bus audio mixer + stems, and cohesive full-production relocation).
Run with --render to verify real compositor pixels and decoded WAV stems."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import wave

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


def stereo_rms(wav_path):
    with wave.open(str(wav_path), "rb") as w:
        assert w.getnchannels() == 2
        sw = w.getsampwidth()
        frames = w.getnframes()
        data = w.readframes(frames)
    if sw == 2:
        samples = struct.unpack(f"<{frames * 2}h", data)
    elif sw == 3:
        samples = [int.from_bytes(data[i:i + 3], "little", signed=True) for i in range(0, len(data), 3)]
    else:
        raise AssertionError(f"Unsupported sample width {sw}")
    left = sum(s * s for s in samples[0::2])
    right = sum(s * s for s in samples[1::2])
    return frames, (left / max(1, frames)) ** 0.5, (right / max(1, frames)) ** 0.5


def write_red_boost_lut(path):
    lines = ["TITLE \"RedBoost\"", "LUT_3D_SIZE 2"]
    for b in (0, 1):
        for g in (0, 1):
            for r in (0, 1):
                lines.append(f"{min(1.0, r * 0.9 + 0.35):.3f} {g * 0.5:.3f} {b * 0.4:.3f}")
    path.write_text("\n".join(lines) + "\n")


def rpc(env, name, arguments):
    req = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=arguments))
    out = json.loads(run(env, CLI, "mcp", data=json.dumps(req).encode() + b"\n"))
    assert "result" in out and not out["result"].get("isError"), out
    return json.loads(out["result"]["content"][0]["text"])


def run_suite(do_render):
    with tempfile.TemporaryDirectory(prefix="crimson-25-") as tmp:
        home = Path(tmp).resolve()
        env = make_env(home)
        ff = env["FFMPEG_BIN"]
        run(env, CLI, "init", "Finish25", "--empty", "--id", "f25", "--fps", "20")
        pfile = Path(env["CRIMSON_HOME"]) / "projects/f25/project.json"
        assets = pfile.parent / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        W, H = 160, 90

        # Moving bright square on dark background for object tracking.
        run(env, ff, "-v", "error",
            "-f", "lavfi", "-i", f"color=0x181818:s={W}x{H}:r=20:d=1.5",
            "-f", "lavfi", "-i", "color=white:s=22x22:r=20:d=1.5",
            "-filter_complex", "[0:v][1:v]overlay=x='20+t*60':y=32:shortest=1",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "move.mp4")
        # Green screen with red center square for chroma key.
        run(env, ff, "-v", "error", "-f", "lavfi", "-i",
            f"color=0x00ff00:s={W}x{H}:r=20:d=1.5,drawbox=x=58:y=24:w=44:h=42:color=0xff0000:t=fill",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "chroma.mp4")
        # Warm and cool shots for LUT + shot matching.
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", f"color=0xd07030:s={W}x{H}:r=20:d=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "warm.mp4")
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", f"color=0x3060c8:s={W}x{H}:r=20:d=1.5",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", assets / "cool.mp4")
        # Synthetic voice & music tones for mixer/pan/sidechain/stems.
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1.5",
            "-ac", "2", assets / "voice.wav")
        run(env, ff, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=2.0",
            "-ac", "2", assets / "music.wav")

        # 2.3.0 JSON compatibility check: default unset optional fields stay omitted.
        raw_json = json.loads(pfile.read_text())
        for key in ("sections", "mixer"):
            assert key not in raw_json, f"2.3.0 omit_empty field unexpectedly present: {key}"

        raw_json["format"].update(width=W, height=H, fps=20, aspect="16:9")
        raw_json["shots"] = [
            dict(id="mv", name="Move", kind="media", video_path="assets/move.mp4", duration_ms=1500, source_ms=1500, status="ready"),
            dict(id="ch", name="Chroma", kind="media", video_path="assets/chroma.mp4", duration_ms=1500, source_ms=1500, status="ready"),
            dict(id="wm", name="Warm", kind="media", video_path="assets/warm.mp4", duration_ms=1500, source_ms=1500, status="ready"),
            dict(id="cl", name="Cool", kind="media", video_path="assets/cool.mp4", duration_ms=1500, source_ms=1500, status="ready"),
        ]
        raw_json["audio_clips"] = [
            dict(id="vc", name="Voice", track="voice", path="assets/voice.wav", start_ms=0, duration_ms=1500, volume=100, pan=-100),
            dict(id="mu", name="Music", track="music", path="assets/music.wav", start_ms=0, duration_ms=2000, volume=90, pan=100),
        ]
        pfile.write_text(json.dumps(raw_json))

        # 1. Object tracking + attached callout (CLI + MCP).
        tr = json.loads(run(env, CLI, "track", "f25", "mv", "--x", "0.19", "--y", "0.48", "--w", "0.14", "--h", "0.24"))
        tid = tr["layer_id"]
        co = rpc(env, "crimson_track", dict(project_id="f25", action="callout", track_id=tid, text="TRACKED"))
        assert co["layer_id"]

        # 2. Masking, chroma key, remove-bg, behind-subject.
        mk = json.loads(run(env, CLI, "mask", "f25", "ch", "set", "--type", "chroma", "--color", "#00ff00", "--tolerance", "0.35"))
        assert mk["applied"]
        bh = json.loads(run(env, CLI, "mask", "f25", "mv", "behind-subject", "--headline", "BEHIND"))
        assert bh["layer_id"]

        # 3. Color grading, starter & imported .cube LUTs, automatic shot matching.
        luts = json.loads(run(env, CLI, "color", "list-luts"))
        assert len(luts) >= 6
        lut_file = home / "redboost.cube"
        write_red_boost_lut(lut_file)
        lut_res = json.loads(run(env, CLI, "color", "f25", "cl", "lut", "import", str(lut_file), "--intensity", "1.0"))
        assert lut_res["lut_path"].endswith(".cube")
        run(env, CLI, "color", "f25", "cl", "lut", "clear")
        mt = rpc(env, "crimson_color", dict(project_id="f25", shot_id="cl", action="match", ref_shot_id="wm"))
        assert mt["undo_key"]

        # 4. Graphics templates (18 total including 9 new 2.5 templates) + save-selection round-trip.
        tmpls = json.loads(run(env, CLI, "graphics", "templates"))
        ids = {t["id"] for t in tmpls}
        assert len(tmpls) >= 18 and {"kinetic-slam", "tracked-callout", "behind-subject-hero", "social-pop"} <= ids
        run(env, CLI, "graphics", "apply", "f25", "kinetic-slam")
        layers = json.loads(pfile.read_text())["layers"]
        saved_tpl = json.loads(run(env, CLI, "graphics", "save-selection", "f25", "MyTitle", "--layers", layers[-1]["id"], "--category", "Custom"))
        assert saved_tpl["name"] == "MyTitle"

        # 5. Audio mixer + sidechain + loudness + stem exports.
        run(env, CLI, "mixer", "f25", "bus", "voice", "--eq", "0,2,1", "--comp", "on", "--hpf", "80")
        run(env, CLI, "mixer", "f25", "sidechain", "--enabled", "on", "--threshold", "-24", "--ratio", "4")
        run(env, CLI, "mixer", "f25", "loudness", "--target", "-14")
        shown_mix = rpc(env, "crimson_mixer", dict(project_id="f25", action="show"))
        assert shown_mix["sidechain"]["enabled"] is True and shown_mix["loudness_lufs"] == -14.0

        if do_render:
            # Verify chroma key removes green background while retaining red center.
            p = json.loads(pfile.read_text())
            only_ch = dict(p, shots=[p["shots"][1]], layers=[], audio_clips=[])
            pfile.write_text(json.dumps(only_ch))
            run(env, CLI, "assemble", "f25")
            fr = rgb_frames(ff, json.loads(pfile.read_text())["exports"]["master_mp4"], W, H)
            bg = mean_rgb(fr[10], W, H, 4, 4, 30, 30)
            fg = mean_rgb(fr[10], W, H, 66, 32, 92, 56)
            assert bg[1] < 40 and fg[0] > 160, (bg, fg)

            # Verify imported .cube LUT strongly boosts red channel on cool shot.
            p = json.loads(pfile.read_text())
            p["shots"] = [dict(id="cl", name="Cool", kind="media", video_path="assets/cool.mp4", duration_ms=1500, source_ms=1500, status="ready")]
            pfile.write_text(json.dumps(p))
            run(env, CLI, "assemble", "f25")
            before_lut = mean_rgb(rgb_frames(ff, json.loads(pfile.read_text())["exports"]["master_mp4"], W, H)[10], W, H)
            run(env, CLI, "color", "f25", "cl", "lut", "import", str(lut_file), "--intensity", "1.0")
            run(env, CLI, "assemble", "f25")
            after_lut = mean_rgb(rgb_frames(ff, json.loads(pfile.read_text())["exports"]["master_mp4"], W, H)[10], W, H)
            assert after_lut[0] > before_lut[0] + 40, (before_lut, after_lut)

            # Verify synchronized stem exports & stereo pan separation.
            pfile.write_text(json.dumps(raw_json | dict(
                shots=[raw_json["shots"][0]],
                audio_clips=raw_json["audio_clips"],
                mixer=shown_mix,
            )))
            stems_dir = home / "stems"
            stems = json.loads(run(env, CLI, "mixer", "f25", "stems", "--out", str(stems_dir), "--format", "wav"))
            assert len(stems["stems"]) >= 2
            counts = set()
            by_bus = {}
            for s in stems["stems"]:
                n, l_rms, r_rms = stereo_rms(s["path"])
                counts.add(n)
                by_bus[s["bus"]] = (l_rms, r_rms)
            assert len(counts) == 1, f"Stems have mismatched sample counts: {counts}"
            assert by_bus["voice"][0] > by_bus["voice"][1] * 4.0, by_bus["voice"]
            assert by_bus["music"][1] > by_bus["music"][0] * 4.0, by_bus["music"]

            # 6. Cohesive full-production relocation test: move bundle with LUT + mask + track + behind-subject + mixer.
            doc = home / "FullProd.crimson"
            env_doc = dict(env, CRIMSON_HOME=doc.as_posix())
            run(env_doc, CLI, "init", "FullProd", "--empty", "--id", "fp", "--fps", "20")
            dp = Path(env_doc["CRIMSON_HOME"]) / "projects/fp/project.json"
            dassets = dp.parent / "assets"
            dassets.mkdir(parents=True, exist_ok=True)
            for name in ("move.mp4", "chroma.mp4", "voice.wav", "music.wav"):
                shutil.copy2(assets / name, dassets / name)
            d = json.loads(dp.read_text())
            d["format"].update(width=W, height=H, fps=20, aspect="16:9")
            d["shots"] = [
                dict(id="s1", name="Move", kind="media", video_path="assets/move.mp4", duration_ms=1500, source_ms=1500, status="ready"),
                dict(id="s2", name="Chroma", kind="media", video_path="assets/chroma.mp4", duration_ms=1500, source_ms=1500, status="ready"),
            ]
            d["audio_clips"] = [
                dict(id="vc", name="Voice", track="voice", path="assets/voice.wav", start_ms=0, duration_ms=1500, volume=100),
                dict(id="mu", name="Music", track="music", path="assets/music.wav", start_ms=0, duration_ms=2000, volume=80),
            ]
            dp.write_text(json.dumps(d))
            run(env_doc, CLI, "speed", "fp", "s1", "--preset", "ramp_in")
            run(env_doc, CLI, "transitions", "apply", "fp", "s2", "wipe-left", "--duration-ms", "400")
            run(env_doc, CLI, "effects", "apply", "fp", "s1", "film-punch")
            run(env_doc, CLI, "color", "fp", "s1", "lut", "import", str(lut_file))
            run(env_doc, CLI, "mask", "fp", "s2", "remove-bg")
            run(env_doc, CLI, "mask", "fp", "s1", "behind-subject", "--headline", "HERO")
            tr2 = json.loads(run(env_doc, CLI, "track", "fp", "s1", "--x", "0.19", "--y", "0.48", "--w", "0.14", "--h", "0.24"))
            run(env_doc, CLI, "track", "fp", "callout", tr2["layer_id"], "PIN")
            run(env_doc, CLI, "graphics", "apply", "fp", "chapter-card")
            run(env_doc, CLI, "mixer", "fp", "sidechain", "--enabled", "on")
            moved = home / "MovedProd.crimson"
            shutil.move(str(doc), str(moved))
            env_moved = dict(env, CRIMSON_HOME=moved.as_posix())
            run(env_moved, CLI, "assemble", "fp")
            mp = Path(env_moved["CRIMSON_HOME"]) / "projects/fp/project.json"
            master = json.loads(mp.read_text())["exports"]["master_mp4"]
            master_path = Path(master) if Path(master).is_absolute() else (mp.parent / master)
            assert master_path.is_file() and master_path.stat().st_size > 1000, (master, master_path)

        print("Crimson 2.5 finishing suite passed." + (" (including rendered pixel, stem & relocation checks)" if do_render else ""))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--render", action="store_true")
    run_suite(parser.parse_args().render)
