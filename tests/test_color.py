#!/usr/bin/env python3
"""End-to-end synthetic video tests for Crimson on a Mac with Metal and FFmpeg + libx265.

Run after scripts/build.sh with python3 tests/test_color.py. Set CRIMSON_BIN to verify
a packaged command-line binary. A temporary project keeps real footage out of this test.
"""
import array
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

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
                                    "-fps_mode", "passthrough", "-pix_fmt", fmt, "-f", "rawvideo", "-"))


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
                                "-show_entries", "frame=pts_time:stream=duration,avg_frame_rate",
                                "-of", "json", path))
    assert timing["streams"][0]["avg_frame_rate"] == "30/1", timing
    assert abs(float(timing["streams"][0]["duration"]) - len(expected) / 30) < .0001, timing
    near([float(frame["pts_time"]) for frame in timing["frames"]], [i / 30 for i in range(len(expected))], .0001)


def verify(home):
    env = dict(os.environ, CRIMSON_HOME=str(home), CRIMSON_ROOT=str(ROOT))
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
    # samples must show the picture already on screen, not a future movement.
    sparse = assets / "sparse.mp4"
    command("ffmpeg", "-v", "error", "-i", temporal, "-vf", "setpts='if(gte(N,3),PTS+2.9/TB,PTS)'",
            "-fps_mode", "vfr", "-c:v", "libx265", "-x265-params",
            "log-level=error:lossless=1:colorprim=bt709:transfer=bt709:colormatrix=bt709",
            "-tag:v", "hvc1", sparse)
    rendered = export(sparse, "hevc", "sdr", timing={"trim_in_ms": 1500})
    check_motion(rendered, [LEVELS[2]] * 6)
    print("Variable-rate recording trim verified")

    # Fit uses the original display size and orientation, including non-square pixels.
    wide = assets / "sdr.mp4"
    narrow = assets / "anamorphic.mp4"
    command("ffmpeg", "-v", "error", "-i", wide, "-c", "copy", "-aspect", "3:2", narrow)
    frame = pixels(export(narrow, "hevc", "sdr", motion={"fit": "fit"}), "yuv444p10le")
    near([frame[WIDTH * 64 + x] for x in (275, 327)], [940, 64])
    rotated = assets / "rotated.mp4"
    command("ffmpeg", "-v", "error", "-display_rotation", "90", "-i", wide, "-c", "copy", rotated)
    frame = pixels(export(rotated, "hevc", "sdr", motion={"fit": "fit"}), "yuv444p10le")
    near([frame[WIDTH * y + 192] for y in (10, 118)], [940, 64])
    print("Anamorphic and portrait fit verified")

    # A PNG says it is sRGB. Clips made from one are Rec.709, so the brand's black must come out as it
    # went in: 24 of 255, here in 10 bits, also in another shape. That goes for title cards made before
    # 0.3.1, which still say sRGB, and not for somebody's own sRGB footage, which is converted.
    dark = f"color=0x090909:s={WIDTH}x{HEIGHT}:d=0.2:r=30,setparams=color_trc=iec61966-2-1:color_primaries=bt709"
    picture = assets / "dark.png"
    command("ffmpeg", "-v", "error", "-f", "lavfi", "-i", dark, "-frames:v", "1", "-pix_fmt", "rgb24", picture)
    state["brand"]["bg_color"] = "#090909"
    state["layers"] = []
    for shot in ({"kind": "title_card", "headline": "Black"}, {"kind": "media", "image_path": str(picture)}):
        state["shots"] = [{"id": "still", "name": "Still", "duration_ms": 200, **shot}]
        project.write_text(json.dumps(state))
        command(BINARY, "render", "bars", env=env)
        done = json.loads(project.read_text())
        label = probe(done["shots"][0]["video_path"])["streams"][0]["color_transfer"]
        assert label == ("bt709" if shot["kind"] == "title_card" else "iec61966-2-1"), (shot, label)
        near([pixels(done["exports"]["master_mp4"], "yuv444p10le")[WIDTH * 8 + 8]], [96])
        command(BINARY, "assemble", "bars", "--aspect", "1:1", env=env)
        near([pixels(json.loads(project.read_text())["exports"]["master_mp4"], "yuv444p10le")[8]], [96])
    old, footage = project.parent / "renders" / "bars-r1700000000000.mp4", assets / "bars-r1700000000000.mp4"
    command("ffmpeg", "-v", "error", "-f", "lavfi", "-i", dark, "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
            "-colorspace", "bt709", old)
    shutil.copyfile(old, footage)
    assert probe(old)["streams"][0]["color_transfer"] == "iec61966-2-1"
    near([pixels(export(clip, "hevc", "sdr"), "yuv444p10le")[WIDTH * 8 + 8] for clip in (old, footage)], [96, 140])
    print("Blacks of stills, older clips and sRGB footage verified")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="crimson-color-") as tmp:
        verify(Path(tmp))
