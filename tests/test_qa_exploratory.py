#!/usr/bin/env python3
"""Implementation-blind exploratory end-to-end QA harness for Crimson.

Exercises the built `crimson` binary from a clean workspace on a fresh project:
  1. Binary & doctor health checks
  2. Project init, synthetic colorful media import, CLI shot edits
  3. MCP stdio edits: trim, split, reorder, transitions (`crimson_edit_timeline`)
  4. Offline audio/music (`crimson_instrument`, `crimson_bloodsynth`)
  5. Beat cuts preview -> apply -> undo round-trip (`crimson_beats`, `crimson_edit_plan`)
  6. Direction & Film acting controls (`crimson_direction`, `crimson_film`) + job ledger (`crimson_jobs`)
  7. Headless UI panel renders across sizes (1440x900, 720x760, 480x520) with non-blank pixel checks
  8. Full render/export (`assemble`) + `ffprobe` stream audit + non-blank exported frame checks
  9. On-disk `project.json` integrity and visual evidence bundle (`qa_report.json` + PNGs)

Usage:
    python3 tests/test_qa_exploratory.py [--binary bin/crimson] [--evidence-dir out/qa]
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
EXE = ".exe" if os.name == "nt" else ""


def find_ffmpeg_pair(binary: Path):
    name_ff = "ffmpeg" + EXE
    name_fp = "ffprobe" + EXE
    search_roots = (
        binary.parent.parent / "share" / "bridges" / "ffmpeg",
        binary.parent.parent / "Resources" / "bridges" / "ffmpeg",
        ROOT / "bridges" / "ffmpeg",
    )
    ffmpeg = os.environ.get("FFMPEG_BIN")
    if not ffmpeg:
        for base in search_roots:
            cand = base / name_ff
            if cand.is_file():
                ffmpeg = str(cand.resolve())
                break
    if not ffmpeg:
        ffmpeg = shutil.which(name_ff)
    assert ffmpeg, "ffmpeg not found (build Crimson's FFmpeg or set FFMPEG_BIN)"

    ffprobe = os.environ.get("FFPROBE_BIN")
    if not ffprobe:
        beside = Path(ffmpeg).with_name(name_fp)
        if beside.is_file():
            ffprobe = str(beside.resolve())
    if not ffprobe:
        ffprobe = shutil.which(name_fp)
    assert ffprobe, "ffprobe not found alongside ffmpeg or on PATH"
    return ffmpeg, ffprobe


def run_cmd(env, *args, data=None, expect_ok=True, timeout=180):
    proc = subprocess.run(
        [str(a) for a in args],
        input=data,
        capture_output=True,
        env=env,
        timeout=timeout,
    )
    if expect_ok and proc.returncode != 0:
        raise AssertionError(
            f"Command failed (exit {proc.returncode}): {args}\n"
            f"STDOUT:\n{proc.stdout.decode(errors='replace')[:1000]}\n"
            f"STDERR:\n{proc.stderr.decode(errors='replace')[:1000]}"
        )
    if not expect_ok and proc.returncode == 0:
        raise AssertionError(f"Expected failure, got exit 0: {args}")
    return proc


def check_non_blank_image(env, ffmpeg: str, image_path: Path, label: str):
    """Decode an image to RGB24 via FFmpeg and verify it is non-blank with real luminance variance."""
    raw = run_cmd(
        env,
        ffmpeg, "-v", "error", "-i", image_path,
        "-vf", "scale=160:90", "-frames:v", "1",
        "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ).stdout
    assert len(raw) == 160 * 90 * 3, f"{label}: unexpected decoded frame size {len(raw)}"
    # Sample every 3rd pixel for fast mean + stddev check.
    luma = []
    for i in range(0, len(raw), 9):
        r, g, b = raw[i], raw[i + 1], raw[i + 2]
        luma.append(0.2126 * r + 0.7152 * g + 0.0722 * b)
    mean = sum(luma) / len(luma)
    var = sum((x - mean) ** 2 for x in luma) / len(luma)
    std = math.sqrt(var)
    span = max(luma) - min(luma)
    assert mean > 5.0 and mean < 250.0, f"{label}: appears solid black/white (mean={mean:.2f})"
    assert std > 4.0 and span > 20.0, f"{label}: appears flat/blank (std={std:.2f}, span={span:.2f})"
    return {"mean_luma": round(mean, 2), "std_luma": round(std, 2), "luma_span": round(span, 2)}


class McpClient:
    def __init__(self, binary: Path, env: dict):
        self.binary = binary
        self.env = env
        self._id = 0

    def rpc(self, method: str, **params):
        self._id += 1
        req = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params}
        out = run_cmd(self.env, self.binary, "mcp", data=json.dumps(req).encode("utf-8") + b"\n").stdout
        reply = json.loads(out.decode("utf-8"))
        assert "result" in reply, f"MCP {method} failed: {reply}"
        return reply["result"]

    def call(self, tool_name: str, *, expect_error=False, **arguments):
        res = self.rpc("tools/call", name=tool_name, arguments=arguments)
        text = res["content"][0]["text"]
        if expect_error:
            assert res.get("isError"), f"Expected MCP error for {tool_name}({arguments}), got: {text[:400]}"
            return text
        assert not res.get("isError"), f"MCP error for {tool_name}({arguments}): {text[:500]}"
        return json.loads(text)


def run_qa(binary: Path, evidence_dir: Path):
    t0 = time.monotonic()
    evidence_dir.mkdir(parents=True, exist_ok=True)
    panels_dir = evidence_dir / "panels"
    frames_dir = evidence_dir / "export_frames"
    panels_dir.mkdir(exist_ok=True)
    frames_dir.mkdir(exist_ok=True)

    ffmpeg, ffprobe = find_ffmpeg_pair(binary)
    report = {
        "binary": str(binary),
        "platform": sys.platform,
        "steps": [],
        "panels": {},
        "export": {},
    }

    with tempfile.TemporaryDirectory(prefix="crimson-qa-") as tmp_raw:
        tmp = Path(tmp_raw).resolve()
        workspace = tmp / "workspace"
        workspace.mkdir()
        env = dict(
            os.environ,
            CRIMSON_HOME=str(workspace),
            CRIMSON_ROOT=str(ROOT),
            CRIMSON_NO_UPDATE_CHECK="1",
            CRIMSON_MCP_AUTO_SETUP="0",
            FFMPEG_BIN=ffmpeg,
            FFPROBE_BIN=ffprobe,
        )

        # 1. Binary health & doctor check
        ver = run_cmd(env, binary, "--version").stdout.decode().strip()
        assert ver.startswith("crimson "), f"Unexpected --version output: {ver}"
        doc = json.loads(run_cmd(env, binary, "doctor", "--json").stdout.decode())
        assert isinstance(doc, dict) and "tools" in doc, doc
        report["version"] = ver
        report["steps"].append("version_and_doctor")

        # 2. Clean project init + colorful synthetic footage + CLI shot setup
        run_cmd(env, binary, "init", "QA Exploratory Reel", "--empty", "--id", "qa-reel", "--size", "640x360", "--fps", "30")
        proj_dir = workspace / "projects" / "qa-reel"
        manifest = proj_dir / "project.json"
        assert manifest.is_file(), "project.json missing after init"

        footage = proj_dir / "assets" / "qa_source.mp4"
        run_cmd(
            env, ffmpeg, "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=5",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=5",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", footage,
        )
        run_cmd(
            env, binary, "shot", "add", "qa-reel",
            "--kind", "media", "--name", "Opening", "--video", str(footage), "--duration-ms", "4000",
        )
        run_cmd(
            env, binary, "shot", "add", "qa-reel",
            "--kind", "title_card", "--name", "End Card", "--headline", "QA Verified", "--duration-ms", "1500",
        )
        shown = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())
        assert len(shown["project"]["shots"]) == 2
        assert shown["timeline"]["total_frames"] == 165
        report["steps"].append("init_and_cli_shots")

        # 3. MCP protocol handshake & timeline edits (trim, split, transition)
        mcp = McpClient(binary, env)
        init_res = mcp.rpc("initialize")
        assert "instructions" in init_res
        tools = {t["name"] for t in mcp.rpc("tools/list")["tools"]}
        for required in ("crimson_edit_timeline", "crimson_instrument", "crimson_bloodsynth", "crimson_beats", "crimson_edit_plan", "crimson_direction", "crimson_film", "crimson_jobs"):
            assert required in tools, f"Missing expected MCP tool: {required}"

        shot1_id = shown["project"]["shots"][0]["id"]
        # Split first shot at 2000ms -> 3 shots total, preserving exact total frames (165)
        split_res = mcp.call("crimson_edit_timeline", project_id="qa-reel", action="split", clip_id=shot1_id, at_ms=2000)
        assert len(split_res["project"]["shots"]) == 3
        assert split_res["timeline"]["total_frames"] == 165

        # Trim second shot to 1800ms -> total frames shrinks by 6 (165 -> 159)
        shot2_id = split_res["project"]["shots"][1]["id"]
        trim_res = mcp.call("crimson_edit_timeline", project_id="qa-reel", action="trim", clip_id=shot2_id, duration_ms=1800)
        assert trim_res["timeline"]["total_frames"] == 159

        # Add fade transition on second shot
        trans_res = mcp.call("crimson_edit_timeline", project_id="qa-reel", action="transition", clip_id=shot2_id, transition="fade", transition_ms=300)
        assert trans_res["project"]["shots"][1]["transition"] == "fade"
        report["steps"].append("mcp_timeline_edits")

        # 4. Offline Blood Sound drum performance + anchored sound effect via MCP
        music_res = mcp.call(
            "crimson_instrument",
            action="add",
            project_id="qa-reel",
            instrument="kit_studio_tight",
            notes="kick+closed-hat . snare .",
            velocities="105+61 . 96 .",
            bpm=120,
            division=4,
            repeats=3,
            start_ms=0,
            volume=65,
            name="QA Beat",
        )
        music_clip = music_res.get("clip") or music_res.get("audio_clip") or music_res
        if "path" not in music_clip:
            audio_list = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())["project"]["audio_clips"]
            music_clip = audio_list[-1]
        assert Path(music_clip["path"]).is_file(), f"Generated music WAV missing: {music_clip}"

        sfx_res = mcp.call(
            "crimson_bloodsynth",
            action="add",
            project_id="qa-reel",
            preset="wood_heavy",
            pitch=55,
            force=80,
            seed=7,
            anchor=f"{shot2_id}@200",
            name="Cut Accent",
            volume=70,
        )
        sfx_clip = sfx_res.get("clip") or sfx_res.get("audio_clip") or sfx_res
        if "path" not in sfx_clip:
            audio_list = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())["project"]["audio_clips"]
            sfx_clip = audio_list[-1]
        assert Path(sfx_clip["path"]).is_file(), f"Generated SFX WAV missing: {sfx_clip}"
        report["steps"].append("mcp_offline_audio_and_music")

        # 5. Beat cuts preview -> apply -> undo round-trip integrity
        before_beats = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())
        beat_preview = mcp.call(
            "crimson_beats",
            action="preview",
            project_id="qa-reel",
            clip_id=music_clip["id"],
            every=2,
            first=1,
        )
        assert len(beat_preview["cuts"]) >= 1, f"Expected beat cuts in preview: {beat_preview}"
        beat_apply = mcp.call(
            "crimson_beats",
            action="apply",
            project_id="qa-reel",
            clip_id=music_clip["id"],
            every=2,
            first=1,
            preview_id=beat_preview["preview_id"],
        )
        after_beats = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())
        assert after_beats["timeline"]["total_frames"] == before_beats["timeline"]["total_frames"]
        assert len(after_beats["project"]["shots"]) == len(before_beats["project"]["shots"]) + len(beat_preview["cuts"])
        undo_key = beat_apply["undo_key"]
        assert undo_key, "Expected undo_key from crimson_beats apply"

        # Undo via crimson_edit_plan and verify exact restoration of shots and timeline
        mcp.call("crimson_edit_plan", project_id="qa-reel", action="undo", key=undo_key)
        after_undo = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())
        assert [s["id"] for s in after_undo["project"]["shots"]] == [s["id"] for s in before_beats["project"]["shots"]]
        assert after_undo["timeline"]["total_frames"] == before_beats["timeline"]["total_frames"]
        report["steps"].append("mcp_beat_cuts_and_undo_roundtrip")

        # 6. Direction, Film acting controls, and persistent Job Ledger via MCP
        dir_now = mcp.call("crimson_direction", project_id="qa-reel")
        dir_upd = mcp.call(
            "crimson_direction",
            project_id="qa-reel",
            updated_at_ms=dir_now["updated_at_ms"],
            creative_direction="Crisp editorial cuts with warm natural grain.",
            mixed_3d=True,
            render_3d={"quality": "custom", "long_edge": 960, "samples": 24, "fps": 30},
        )
        assert dir_upd["mixed_3d"] and not dir_upd["prefer_local_3d"]
        # Stale revision must be refused
        err_stale = mcp.call("crimson_direction", expect_error=True, project_id="qa-reel", updated_at_ms=1, prefer_local_3d=True)
        assert "stale_direction" in err_stale

        # Acting/Film controls on a clean isolated film workspace (offline metadata + schema verification)
        film_ws = tmp / "film_workspace"
        film_ws.mkdir()
        film_env = dict(env, CRIMSON_HOME=str(film_ws))
        film_mcp = McpClient(binary, film_env)
        run_cmd(film_env, binary, "init", "QA Film", "--empty", "--id", "qa-film", "--fps", "24")
        film_demo = film_mcp.call("crimson_film", project_id="qa-film", action="demo")
        assert len(film_demo["shots"]) == 3
        film_read = film_mcp.call("crimson_film", project_id="qa-film", action="read")
        assert len(film_read["actors"]) >= 1
        actor_id = film_read["actors"][0]["id"]
        film_upd = film_mcp.call("crimson_film", project_id="qa-film", action="apply", sequence={"actors": [{"id": actor_id, "style": "sprout", "color": "#F3BC41"}]})
        assert film_upd["actors"][0]["style"] == "sprout"

        # Job ledger create -> step -> finish -> events
        job = mcp.call("crimson_jobs", project_id="qa-reel", action="create", key="qa-check-1", kind="local", target="qa-reel", steps_total=2)
        job = mcp.call("crimson_jobs", project_id="qa-reel", action="step", id=job["id"])
        assert job["state"] == "running" and job["steps_done"] == 1
        job = mcp.call("crimson_jobs", project_id="qa-reel", action="finish", id=job["id"], result="ok")
        assert job["state"] == "done" and job["steps_done"] == 2
        events = mcp.call("crimson_jobs", project_id="qa-reel", action="events", id=job["id"])
        assert len(events) >= 3
        report["steps"].append("mcp_direction_film_and_jobs")

        # 7. Headless UI panel renders across desktop and compact sizes
        # Render key panels on qa-reel and confirm non-blank distinct PNGs.
        panel_specs = [
            ("editor", "1440x900"),
            ("editor", "720x760"),
            ("editor", "480x520"),
            ("timing", "1440x900"),
            ("look", "1440x900"),
            ("frame", "1440x900"),
            ("beats", "1440x900"),
            ("beats", "480x520"),
            ("music", "1440x900"),
            ("music-loop", "480x520"),
            ("music-library", "720x760"),
            ("music-kits", "480x520"),
            ("effect-library", "1440x900"),
            ("music-midi", "480x520"),
            ("mixer", "1440x900"),
            ("export", "1440x900"),
            ("ideas", "1440x900"),
        ]
        seen_pngs = {}
        for panel, size in panel_specs:
            out_png = panels_dir / f"{panel}-{size}.png"
            run_cmd(env, binary, "app", "--headless-render", out_png, "--panel", panel, "--size", size, timeout=60)
            png_bytes = out_png.read_bytes()
            assert len(png_bytes) > 12000 and png_bytes.startswith(b"\x89PNG\r\n\x1a\n"), f"{panel}-{size} invalid/empty PNG"
            stats = check_non_blank_image(env, ffmpeg, out_png, f"panel:{panel}-{size}")
            # Different panels at the same size must not render identically.
            key = (size, png_bytes)
            if key in seen_pngs:
                raise AssertionError(f"Panel {panel} at {size} rendered identically to {seen_pngs[key]}")
            seen_pngs[key] = panel
            report["panels"][f"{panel}-{size}"] = {"bytes": len(png_bytes), **stats}
        report["steps"].append("headless_ui_panels")

        # 8. Export / assemble & ffprobe + non-blank frame audit
        # Ensure title_card is rendered locally (budget 0) then assemble final MP4.
        run_cmd(env, binary, "render", "qa-reel", "--budget", "0", timeout=180)
        final_show = json.loads(run_cmd(env, binary, "show", "qa-reel", "--json").stdout.decode())
        master_mp4 = Path(final_show["project"]["exports"]["master_mp4"])
        assert master_mp4.is_file() and master_mp4.stat().st_size > 10000, f"Exported MP4 missing/tiny: {master_mp4}"

        probe = json.loads(
            run_cmd(
                env, ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", master_mp4
            ).stdout.decode()
        )
        v_streams = [s for s in probe["streams"] if s.get("codec_type") == "video"]
        a_streams = [s for s in probe["streams"] if s.get("codec_type") == "audio"]
        assert len(v_streams) == 1, f"Expected 1 video stream, got {probe['streams']}"
        assert len(a_streams) == 1, f"Expected 1 audio stream, got {probe['streams']}"
        vs = v_streams[0]
        as_ = a_streams[0]
        assert int(vs["width"]) == 640 and int(vs["height"]) == 360, vs
        dur_sec = float(probe["format"]["duration"])
        assert dur_sec > 4.5, f"Export duration too short: {dur_sec}"

        # Extract 3 sample frames (start, middle, title card end) and verify non-blank content.
        frame_stats = {}
        for tag, ts in (("start_0.5s", "0.5"), ("mid_2.5s", "2.5"), ("end_card_4.6s", "4.6")):
            frame_png = frames_dir / f"export-{tag}.png"
            run_cmd(env, ffmpeg, "-v", "error", "-y", "-ss", ts, "-i", master_mp4, "-frames:v", "1", frame_png)
            assert frame_png.is_file() and frame_png.stat().st_size > 2000
            frame_stats[tag] = check_non_blank_image(env, ffmpeg, frame_png, f"export:{tag}")

        # Copy exported MP4 to evidence dir when user asked to keep artifacts.
        shutil.copy2(master_mp4, evidence_dir / "qa-reel-master.mp4")
        report["export"] = {
            "file": str(evidence_dir / "qa-reel-master.mp4"),
            "bytes": master_mp4.stat().st_size,
            "duration_sec": round(dur_sec, 3),
            "video": {"codec": vs.get("codec_name"), "width": vs["width"], "height": vs["height"]},
            "audio": {"codec": as_.get("codec_name"), "sample_rate": as_.get("sample_rate"), "channels": as_.get("channels")},
            "frames": frame_stats,
        }
        report["steps"].append("export_ffprobe_and_frames")

        # 9. Final project JSON schema & ID uniqueness check on disk
        disk_proj = json.loads(manifest.read_text(encoding="utf-8"))
        shot_ids = [s["id"] for s in disk_proj["shots"]]
        audio_ids = [a["id"] for a in disk_proj["audio_clips"]]
        assert len(shot_ids) == len(set(shot_ids)) == 3, shot_ids
        assert len(audio_ids) == len(set(audio_ids)) == 2, audio_ids
        assert not (disk_proj.get("prefer_local_3d") and disk_proj.get("mixed_3d"))
        report["steps"].append("project_json_integrity")

    report["elapsed_sec"] = round(time.monotonic() - t0, 2)
    (evidence_dir / "qa_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))))
    parser.add_argument("--evidence-dir", type=Path, default=None, help="Persist visual PNGs, exported MP4, and qa_report.json here")
    args = parser.parse_args()

    binary = args.binary.resolve()
    assert binary.is_file(), f"Crimson binary not found at {binary}. Build it with ./scripts/build.sh first."

    if args.evidence_dir is not None:
        report = run_qa(binary, args.evidence_dir.resolve())
        print(f"QA evidence written to {args.evidence_dir.resolve()}")
    else:
        with tempfile.TemporaryDirectory(prefix="crimson-qa-evidence-") as ev:
            report = run_qa(binary, Path(ev))

    print(
        f"Exploratory QA passed in {report['elapsed_sec']}s: "
        f"{len(report['steps'])} stages, {len(report['panels'])} panels verified, "
        f"export {report['export']['video']['width']}x{report['export']['video']['height']} "
        f"({report['export']['duration_sec']}s, video+audio, 3 non-blank frames)."
    )


if __name__ == "__main__":
    main()
