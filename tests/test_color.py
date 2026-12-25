#!/usr/bin/env python3
"""End-to-end synthetic video tests for Crimson with FFmpeg + libx265. Only a Mac has what makes photos like a phone's.

Run after scripts/build.sh with python3 tests/test_color.py. Set CRIMSON_BIN to verify
a packaged command-line binary. A temporary project keeps real footage out of this test.
"""
import array
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave

ROOT = Path(__file__).resolve().parents[1]
BINARY = os.environ.get("CRIMSON_BIN", ROOT / "bin" / "crimson")
WIDTH, HEIGHT = 384, 128
LEVELS = [64, 300, 509, 723, 855, 940]
TRANSFER = {"sdr": "bt709", "pq": "smpte2084", "hlg": "arib-std-b67"}


def command(*args, data=None, env=None):
    run = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, timeout=180)
    if run.returncode:
        raise RuntimeError(f"{args!r} failed\n{run.stdout.decode(errors='replace')}\n{run.stderr.decode(errors='replace')}")
    return run.stdout


OPTIONS = command("ffmpeg", "-hide_banner", "-h", "long")  # not all of them are in FFmpeg 4.4 and 5.1
SYNC = "-fps_mode" if b"-fps_mode" in OPTIONS else "-vsync"


def fixture(path, color, temporal=False):
    """Six uniform 10-bit patches spanning black to peak white. Embed real HDR10 SEI on PQ."""
    primaries, matrix = ("bt709", "bt709") if color == "sdr" else ("bt2020", "bt2020nc")
    transfer = TRANSFER[color]
    settings = f"log-level=error:lossless=1:colorprim={primaries}:transfer={transfer}:colormatrix={matrix}"
    if color == "pq":
        settings += ":master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(100000000,1):max-cll=10000,1000"
    data = array.array("H")
    for level in LEVELS:
        row = [level] * WIDTH if temporal else [y for y in LEVELS for _ in range(WIDTH // len(LEVELS))]
        data.extend(row * HEIGHT + [512] * (WIDTH * HEIGHT // 2))
    command("ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p10le",
            "-s", f"{WIDTH}x{HEIGHT}", "-r", "30", "-i", "-",
            "-vf", f"setparams=range=tv:color_primaries={primaries}:color_trc={transfer}:colorspace={matrix}",
            "-c:v", "libx265", "-x265-params", settings, "-tag:v", "hvc1", path, data=data.tobytes())


def probe(path):
    return json.loads(command("ffprobe", "-v", "error", "-select_streams", "v:0",
                              "-read_intervals", "%+#1", "-show_streams", "-show_frames", "-of", "json", path))


def pixels(path, fmt, frames=1):
    return array.array("H", command("ffmpeg", "-v", "error", "-i", path, "-frames:v", str(frames),
                                    SYNC, "passthrough", "-pix_fmt", fmt, "-f", "rawvideo", "-"))


def levels(path):
    data = pixels(path, "yuv444p10le")
    return list(data[WIDTH * 64 + 32:WIDTH * 65:64])


def near(actual, expected, tolerance=4):
    assert len(actual) == len(expected) and all(abs(a - b) <= tolerance for a, b in zip(actual, expected)), (actual, expected)


def check_motion(path, expected):
    data = pixels(path, "yuv444p10le", len(expected) + 1)
    actual = data[WIDTH * 64 + 32::WIDTH * HEIGHT * 3]
    near(actual, expected)
    timing = json.loads(command("ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "frame=best_effort_timestamp_time:stream=duration,avg_frame_rate",
                                "-of", "json", path))
    assert timing["streams"][0]["avg_frame_rate"] == "30/1", timing
    assert abs(float(timing["streams"][0]["duration"]) - len(expected) / 30) < .0001, timing
    near([float(frame["best_effort_timestamp_time"]) for frame in timing["frames"]], [i / 30 for i in range(len(expected))], .0001)


def verify(home):
    # Whoever runs this keeps their API keys to themselves.
    no_keys = dict.fromkeys(["GEMINI_API_KEY", "OPENAI_API_KEY", "OPENCODE_API_KEY", "ANTHROPIC_API_KEY"], "no key")
    env = dict(os.environ, CRIMSON_HOME=str(home), CRIMSON_ROOT=str(ROOT), **no_keys)
    command(BINARY, "init", "Bars", "--id", "bars", "--size", f"{WIDTH}x{HEIGHT}", "--fps", "30", env=env)
    project = home / "projects" / "bars" / "project.json"
    state = json.loads(project.read_text())
    assets = project.parent / "assets"

    def export(source, codec, color, *extra, motion=None, layers=None, timing=None):
        state["shots"] = [{"kind": "media", "name": "Bars", "id": "bars", "duration_ms": 200,
                           "video_path": str(source), "motion": motion or {}, **(timing or {})}]
        state["layers"] = layers or []
        project.write_text(json.dumps(state))
        command(BINARY, "assemble", "bars", "--codec", codec, "--color-space", color, *extra, env=env)
        return Path(json.loads(project.read_text())["exports"]["master_mp4"])

    for color in TRANSFER:
        source = assets / f"{color}.mp4"
        fixture(source, color)
        output = export(source, "hevc", color)
        info = probe(output)
        video = info["streams"][0]
        assert video["profile"] == "Main 10" and video["pix_fmt"] == "yuv420p10le", video
        assert video["color_transfer"] == TRANSFER[color], video
        assert video["color_primaries"] == ("bt709" if color == "sdr" else "bt2020"), video
        assert video["color_space"] == ("bt709" if color == "sdr" else "bt2020nc"), video
        near(levels(output), LEVELS)
        if color == "pq":
            meta = info["frames"][0]["side_data_list"]
            assert any(entry.get("max_content") == 10000 for entry in meta), meta
            assert any("max_luminance" in entry for entry in meta), meta
        print(color, "HEVC round trip verified")
        if color != "sdr":
            for target in (["sdr", "hlg"] if color == "pq" else ["sdr"]):
                values = levels(export(source, "hevc", target))
                assert all(b - a > 8 for a, b in zip(values, values[1:])), (color, target, values)
                print(color, "to", target, "retains distinct highlights", values)

    # A fade comes up from black in linear light, and between two equal pictures nothing may show, not even at
    # the brightest PQ. Three frames each.
    for color in TRANSFER:
        clip = {"kind": "media", "name": "Bars", "duration_ms": 200, "video_path": str(assets / f"{color}.mp4"),
                "transition": "fade", "transition_ms": 100}
        state["shots"] = [{**clip, "id": "a"}, {**clip, "id": "b"}]
        state["layers"] = []
        project.write_text(json.dumps(state))
        command(BINARY, "assemble", "bars", "--codec", "hevc", "--color-space", color, env=env)
        data = pixels(Path(json.loads(project.read_text())["exports"]["master_mp4"]), "yuv444p10le", 12)
        rows = [list(data[WIDTH * (HEIGHT * 3 * i + 64) + 32:WIDTH * (HEIGHT * 3 * i + 65):64]) for i in range(12)]
        rising = [row[-1] for row in rows[:4]]
        assert rising[0] > 64 and all(b - a > 8 for a, b in zip(rising, rising[1:])), (color, rising)
        for row in rows[3:]:
            near(row, LEVELS)
        print(color, "fade verified", rising)

    for codec, color in [("prores4444", "pq"), ("prores422hq", "hlg")]:
        encoded = export(assets / f"{color}.mp4", codec, color)
        near(levels(encoded), LEVELS)
        stream = probe(encoded)["streams"][0]
        assert stream["color_transfer"] == TRANSFER[color] and stream["color_primaries"] == "bt2020", stream
        # Re-importing into another project must also preserve the extended range.
        source = assets / f"{codec}.mov"
        shutil.copyfile(encoded, source)
        near(levels(export(source, "hevc", color)), LEVELS)
        print(codec, color, "decode and encode verified")

    # Deliver UHD on an exact fractional clock, with true 10-bit footage and a graphic.
    source = assets / "pq.mp4"
    overlay = [{"type": "shape", "id": "title", "width": 50, "height": 50, "color": "#ffffff", "opacity": 50}]
    master = export(source, "hevc", "pq", "--size", "3840x2160", "--rate", "29.97", layers=overlay)
    inspection = probe(master)
    video = inspection["streams"][0]
    assert (video["width"], video["height"], video["r_frame_rate"]) == (3840, 2160, "30000/1001"), video
    assert video["pix_fmt"] == "yuv420p10le" and video["color_transfer"] == "smpte2084", video
    for obj in (video, inspection["frames"][0]):
        assert not any("max_content" in data for data in obj.get("side_data_list", [])), obj
    print("UHD PQ at 30000/1001 fps verified")

    for codec in ("prores4444", "png"):
        output = export(source, codec, "sdr", "--graphics-only", layers=overlay)
        if codec == "png":
            assert len(list(output.parent.glob("*.png"))) == 6
            assert output.name == "frame-0000001.png"
        rgba = pixels(output, "rgba64le")
        mid = (WIDTH * 64 + WIDTH // 2) * 4
        near(rgba[mid:mid + 4], [65535, 65535, 65535, 32768], 1024)
        near(rgba[:4], [0, 0, 0, 0], 1024)
        if codec == "prores4444":
            alpha = assets / "alpha.mov"
            shutil.copyfile(output, alpha)
            again = pixels(export(alpha, codec, "sdr", "--alpha"), "rgba64le")
            near(again[mid:mid + 4], [65535, 65535, 65535, 32768], 1024)
            near(again[:4], [0, 0, 0, 0], 1024)
        print(codec, "straight-alpha edges verified")

    # Constant luma and alternating chroma by row. Any intermediate 4:2:0 conversion
    # would collapse these two levels together, even if the output claimed to be 4:2:2.
    chroma = [320, 704] * (HEIGHT // 2)
    plane = [509] * (WIDTH * HEIGHT) + [v for v in chroma for _ in range(WIDTH // 2)] + [512] * (WIDTH * HEIGHT // 2)
    prores = assets / "chroma.mov"
    command("ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv422p10le", "-s", f"{WIDTH}x{HEIGHT}",
            "-r", "30", "-i", "-", "-vf", "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v", "prores_ks", "-profile:v", "3", prores, data=array.array("H", plane * 6).tobytes())
    sample = pixels(export(prores, "prores422hq", "sdr"), "yuv422p10le")
    start = WIDTH * HEIGHT + WIDTH // 4
    near(sample[start:start + WIDTH * HEIGHT // 2:WIDTH // 2], chroma, 10)
    print("ProRes 422 HQ retains full vertical chroma resolution")

    temporal = assets / "temporal.mp4"
    fixture(temporal, "sdr", temporal=True)
    for motion, expected in [({"reverse": True}, LEVELS[::-1]), ({"speed": 0}, [LEVELS[0]] * 6),
                             ({"speed": 200}, [64, 509, 855, 940, 940, 940])]:
        rendered = export(temporal, "hevc", "sdr", motion=motion)
        check_motion(rendered, expected)
    # Five frames at 30fps are stored as 166 ms. Reverse must still begin on the
    # fifth frame. Starting a split tail two frames in must preserve that reverse clock.
    for timing, expected in [
        ({"duration_ms": 33}, LEVELS[:1]),
        ({"duration_ms": 166}, LEVELS[:5][::-1]),
        ({"duration_ms": 100, "trim_in_ms": 67, "motion_offset_ms": 67, "motion_span_ms": 166}, LEVELS[:3][::-1])
    ]:
        rendered = export(temporal, "hevc", "sdr", motion={"reverse": True}, timing=timing)
        check_motion(rendered, expected)
    # A short encode may use B-frames without supplying enough timestamp history
    # for a copy mux. Check the actual exported packets after muxing the soundtrack.
    check_motion(export(temporal, "h264", "sdr", timing={"duration_ms": 133}), LEVELS[:4])
    print("Reverse, split, hold and double-speed source timing verified")

    # Static screen recordings can go seconds between samples. A trim between two
    # samples must show the picture already on screen, not a future movement. And a
    # film with five pictures a second shows each of them for six of ours.
    lossless = ["-c:v", "libx265", "-x265-params", "log-level=error:lossless=1:colorprim=bt709:transfer=bt709:colormatrix=bt709",
                "-tag:v", "hvc1"]
    sparse, slow = assets / "sparse.mp4", assets / "slow.mp4"
    command("ffmpeg", "-v", "error", "-i", temporal, "-vf", "setpts='if(gte(N,3),PTS+2.9/TB,PTS)'", SYNC, "vfr", *lossless, sparse)
    command("ffmpeg", "-v", "error", "-i", temporal, "-vf", "setpts=6*PTS", "-r", "5", *lossless, slow)
    check_motion(export(sparse, "hevc", "sdr", timing={"trim_in_ms": 1500}), [LEVELS[2]] * 6)
    check_motion(export(slow, "hevc", "sdr", timing={"duration_ms": 1200}), [level for level in LEVELS for _ in range(6)])
    print("Variable-rate recording trim and slow film verified")

    # Fit uses the original display size and orientation, including non-square pixels.
    wide = assets / "sdr.mp4"
    narrow = assets / "anamorphic.mp4"
    command("ffmpeg", "-v", "error", "-i", wide, "-c", "copy", "-aspect", "3:2", narrow)
    frame = pixels(export(narrow, "hevc", "sdr", motion={"fit": "fit"}), "yuv444p10le")
    near([frame[WIDTH * 64 + x] for x in (275, 327)], [940, 64])
    rotated = assets / "rotated.mp4"
    turn = ["-display_rotation", "90", "-i", wide] if b"-display_rotation" in OPTIONS else ["-i", wide, "-metadata:s:v", "rotate=90"]
    command("ffmpeg", "-v", "error", *turn, "-c", "copy", rotated)
    frame = pixels(export(rotated, "hevc", "sdr", motion={"fit": "fit"}), "yuv444p10le")
    near([frame[WIDTH * y + 192] for y in (10, 118)], [940, 64])
    print("Anamorphic and portrait fit verified")

    # Whatever the times of a film's pictures are, ours show the one that the film shows at that moment. With FFmpeg 6.1, 8.1
    # and 9.1 a picture that stood still hung the export and uneven ones came at the wrong time, and with every version a
    # third of a film with whole milliseconds, as in .mkv and .webm, came late. Their numbers are written in twelve stripes.
    # Not quite without loss, which the Mac cannot always decode.
    numbered = b"".join(bytes(255 * (i >> 11 - x // 32 & 1) for x in range(WIDTH)) * HEIGHT for i in range(90))

    def numbers(path):
        data = command("ffmpeg", "-v", "error", "-i", path, SYNC, "passthrough", "-s", f"{WIDTH}x{HEIGHT}", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        rows = [data[at:at + WIDTH:32] for at in range(WIDTH * 64 + 16, len(data), WIDTH * HEIGHT)]
        return [sum((gray > 128) << 11 - i for i, gray in enumerate(row[:12])) for row in rows]

    films = {"even.mp4": "PTS", "rounded.mp4": "PTS", "gap.mp4": "PTS+870*gte(N,40)", "gaps.mov": "PTS+300*floor(N/20)", "uneven.mp4": "N*21+mod(N*N*7,18)"}
    if sys.platform != "darwin":  # which does not open these
        films["late.mkv"] = "PTS+360000"
    for name, clock in films.items():
        source = assets / name
        command("ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{WIDTH}x{HEIGHT}", "-r", "30", "-i", "-",
                "-vf", f"settb=1/300,setpts='{clock}',format=yuv420p", SYNC, "passthrough", "-enc_time_base", "1:300",
                "-c:v", "libx264", "-qp", "1", *(["-video_track_timescale", "1000"] if name == "rounded.mp4" else []), source, data=numbered)
        listed = json.loads(command("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                    "frame=best_effort_timestamp_time", "-of", "json", source))["frames"]
        times = [float(frame["best_effort_timestamp_time"]) for frame in listed]
        times = [time - times[0] for time in times]
        for trim in (0, 1500):
            shown = numbers(export(source, "h264", "sdr", timing={"trim_in_ms": trim, "duration_ms": int(times[-1] * 1000) + 40 - trim}))
            due = [max(i for i, time in enumerate(times) if time <= trim / 1000 + at / 30 + .001) for at in range(len(shown))]
            assert shown == due and len(due) >= times[-1] * 30 - trim * .03, (name, trim, list(zip(due, shown)))
    print("Pictures of", ", ".join(films), "come at their time")

    # Film can begin with the picture that a clip begins with now.
    export(assets / "even.mp4", "h264", "sdr", timing={"trim_in_ms": 1500})
    ask = {"name": "crimson_edit_clip", "arguments": {"project_id": "bars", "clip_id": "bars", "set": {"kind": "gemini_veo"}, "keep": "start"}}
    said = command(BINARY, "mcp", env=env, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": ask}).encode() + b"\n")
    first = json.loads(project.read_text())["shots"][0]["image_path"]
    assert first and numbers(first) == [45], (first, said)

    # A sound that comes at a whisper is copied into the video and made as loud as the rest.
    whisper = home / "whisper.wav"
    command("ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=440:duration=2", "-af", "volume=-30dB", whisper)
    command(BINARY, "audio", "import", "bars", "--file", whisper, env=env)
    sound = json.loads(project.read_text())["audio_clips"][-1]
    with wave.open(sound["path"]) as file:
        peak = max(array.array("h", file.readframes(file.getnframes())))
    assert sound["track"] == "effect" and Path(sound["path"]).parent.samefile(assets) and 5000 < peak < 8000, (sound, peak)
    print("A picture out of a clip and a quiet sound verified")

    if sys.platform == "linux":
        # Times that never come stop the export. It waited for them for good.
        quiet = home / "quiet"
        quiet.mkdir()
        (quiet / "ffprobe").symlink_to(shutil.which("ffprobe"))
        (quiet / "ffmpeg").write_text(f'#!/bin/sh\nexec {shutil.which("ffmpeg")} "$@" 3>&2 2>/dev/null\n')
        (quiet / "ffmpeg").chmod(0o755)
        try:
            command(BINARY, "assemble", "bars", env={**env, "FFMPEG_BIN": str(quiet / "ffmpeg")})
        except RuntimeError as error:
            assert "does not say when its pictures are shown" in str(error), error
        else:
            raise AssertionError("An FFmpeg without times made a video")
        print("An FFmpeg that does not say its times stops the export")

    # SDR keeps its numbers: a photo, a shape, a title card or footage of any label comes out of a video and a
    # PNG as it went in, with motion or without. The brand's black, 9, used to come out of a video as 22 when
    # it was a photo with motion or a shape, and out of a PNG as 1 when it was footage.
    grays = [9, 32, 64, 128, 200, 245]
    expected = [64 + 876 * gray / 255 for gray in grays]  # within 2 of 255
    photo, jpeg, heic, red = [assets / name for name in ("photo.png", "wide.jpg", "phone.heic", "red.jpg")]
    command("ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-i", "-",
            "-vf", "setparams=color_trc=iec61966-2-1:color_primaries=bt709", photo,
            data=bytes(gray for gray in grays for _ in range(WIDTH // 2)) * HEIGHT)
    # As a phone saves them: in Display P3, and a HEIC of this size in tiles, of which ffmpeg shows one.
    wide = "/System/Library/ColorSync/Profiles/Display P3.icc"
    if phone := shutil.which("sips"):
        command("sips", "-m", wide, "-s", "format", "jpeg", "-s", "formatOptions", "best", photo, "--out", jpeg)
        command("sips", "-m", wide, "-z", str(HEIGHT * 4), str(WIDTH * 4), "-s", "format", "heic", photo, "--out", heic)
        command("ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=0xd95940:s={WIDTH}x{HEIGHT}", "-frames:v", "1", assets / "red.png")
        command("sips", "-e", wide, "-s", "format", "jpeg", "-s", "formatOptions", "best", assets / "red.png", "--out", red)
    sources = {path.name: {"image_path": str(path)} for path in ((photo, jpeg, heic) if phone else (photo,))}
    for name, primaries, transfer, matrix in [("Rec.709", "bt709", "bt709", "bt709"), ("sRGB", "bt709", "iec61966-2-1", "bt709"),
                                              ("P3", "smpte432", "bt709", "bt709"), ("601", "smpte170m", "smpte170m", "smpte170m")]:
        clip = assets / f"{name}.mp4"
        command("ffmpeg", "-v", "error", "-loop", "1", "-i", photo, "-t", "0.2", "-r", "30", "-vf",
                f"scale=out_color_matrix={matrix}:out_range=tv,format=yuv420p,"
                f"setparams=color_primaries={primaries}:color_trc={transfer}:colorspace={matrix}", "-c:v", "libx264", "-qp", "1", clip)
        sources[f"{name} footage"] = {"video_path": str(clip)}
    # One after the other in one video: each without and with motion, and shapes that hide the last one.
    clips = [{**shot, "name": name, "motion": motion} for name, shot in sources.items() for motion in ({}, {"scale": 100})]
    clips += [{"image_path": str(red), "name": "red", "motion": motion} for motion in ({}, {"scale": 100}) if phone]
    clips.append({**sources["Rec.709 footage"], "name": "shapes"})
    state["shots"] = [{"kind": "media", "id": f"s{i}", "duration_ms": 200, **clip} for i, clip in enumerate(clips)]
    state["layers"] = [{"type": "shape", "id": f"g{gray}", "x": (i + .5) * 100 / 6, "y": 50, "width": 100 / 6, "height": 100,
                        "color": f"#{gray:02x}{gray:02x}{gray:02x}", "start_ms": 200 * (len(clips) - 1), "duration_ms": 200}
                       for i, gray in enumerate(grays)]
    project.write_text(json.dumps(state))
    command(BINARY, "render", "bars", env=env)
    for color, codec in [("sdr", "h264"), ("sdr", "png"), ("hlg", "hevc")]:
        command(BINARY, "assemble", "bars", "--codec", codec, "--color-space", color, env=env)
        output = Path(json.loads(project.read_text())["exports"]["master_mp4"])
        data = pixels(output.with_name("frame-%07d.png") if codec == "png" else output, "yuv444p10le", 6 * len(clips))
        where = [WIDTH * (HEIGHT * 3 * (6 * i + 3) + 64) + 32 for i in range(len(clips))]
        found = [data[at:at + WIDTH:64] for at in where]
        for clip, values in zip(clips, found):
            if clip["name"] != "red":
                near(values, expected if color == "sdr" else found[0], 8)
        # This red of Display P3 is 235, 77, 52 in sRGB. Without motion it came out as pale as its numbers say.
        # ffmpeg turns the RGB of a PNG into the YUV of Rec.601.
        if phone:
            reds = [data[at:at + WIDTH * HEIGHT * 3:WIDTH * HEIGHT] for at in where[-3:-1]]
            near(reds[0], {"h264": [438, 404, 794], "png": [481, 374, 797]}.get(codec, reds[1]), 8)
            near(reds[1], reds[0], 8)
        print("SDR of", len(clips), "kinds keeps its numbers in", color, codec)

    def finish(shot, *args):
        """Makes the only clip of the video, exports it, and says where both are."""
        state["shots"] = [{"kind": "media", "id": "still", "name": "Still", "duration_ms": 200, **shot}]
        state["layers"] = []
        project.write_text(json.dumps(state))
        command(BINARY, "render", "bars", env=env)
        command(BINARY, "assemble", "bars", *args, env=env)
        done = json.loads(project.read_text())
        return Path(done["exports"]["master_mp4"]), Path(done["shots"][0]["video_path"])

    # The clip of a PNG must not say sRGB either, or the player would show it darker than the export. A
    # square takes the middle of the picture, from its third gray on.
    state["brand"]["bg_color"] = "#090909"
    for shot, first in [({"kind": "title_card", "headline": "Black"}, expected[0]), (sources["photo.png"], expected[2])]:
        master, clip = finish(shot, "--aspect", "1:1")
        assert probe(clip)["streams"][0]["color_transfer"] == "bt709", (shot, clip)
        near([pixels(master, "yuv444p10le")[8]], [first], 8)
    print("Title cards and photos verified, also in another shape")

    # A picture that has gone, or is broken, stops the clip and keeps the last one. A title card came out
    # blank, and a photo that was cut off took three minutes to fail.
    logo = assets / "logo"
    for kind, picture, broken in [("title_card", photo, b"no picture"), ("title_card", photo, None), ("media", photo, b"no picture"),
                                  ("media", photo, photo.read_bytes()[:200]), ("media", jpeg if phone else photo, b"no picture"), ("media", photo, None)]:
        print("Checking", kind, picture.name, "after", "removal" if broken is None else f"replacement with {len(broken)} bytes", flush=True)
        path = logo.with_suffix(picture.suffix)
        shutil.copyfile(picture, path)
        clip = finish({"kind": kind, "image_path": str(path)})[1]
        path.unlink() if broken is None else path.write_bytes(broken)
        try:
            command(BINARY, "render", "bars", "--shot", "still", env=env)
        except RuntimeError:
            pass
        after = json.loads(project.read_text())["shots"][0]
        assert after["status"] == "error" and str(path) in after["last_error"], after
        assert Path(after["video_path"]) == clip and clip.exists(), after
    print("Missing and broken pictures stop a clip")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="crimson-color-") as tmp:
        verify(Path(tmp))
