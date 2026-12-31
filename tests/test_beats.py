"""Offline beat cuts. Use --render to compare exports and CRIMSON_BIN to test a package."""
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
import wave

from stand_in import EXE
from test_bloodsynth import CLI
from test_story_length import environment, manifest
from test_studio import ROOT, run


def fixture(home, camera_audio=False):
    env = dict(environment(home), CRIMSON_NO_UPDATE_CHECK="1",
               CRIMSON_HOME=(home / "Beat reel.crimson").as_posix())
    name = "ffmpeg" + EXE
    bundled = (path / "bridges/ffmpeg" / name for path in
               (CLI.parent.parent / "share", CLI.parent.parent / "Resources", ROOT))
    ffmpeg = os.environ.get("FFMPEG_BIN") or next((p for p in bundled if p.is_file()), shutil.which(name))
    assert ffmpeg, "Build Crimson's FFmpeg or set FFMPEG_BIN"
    env["FFMPEG_BIN"] = str(Path(ffmpeg).resolve())
    run(env, CLI, "init", "Beat reel", "--empty", "--id", "reel", "--fps", "24")
    path = manifest(env)
    assets = path.parent / "assets"
    rate = 60 if camera_audio else 24
    tone = ("-f", "lavfi", "-i", "sine=frequency=337:sample_rate=48000:duration=11", "-c:a", "aac") if camera_audio else ()
    run(env, env["FFMPEG_BIN"], "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s=160x90:r={rate}:d=11",
        *tone, "-c:v", "libx264", "-preset", "ultrafast", assets / "film.mp4")

    # Click every 500 ms starting 100 ms into the file. The trim removes a
    # pulse from each end. Rounding the two time origins separately loses a frame.
    clicks = bytearray(9000 * 32)
    for ms in range(100, 9000, 500):
        clicks[ms * 32:(ms + 20) * 32] = (b"\x00\x48" * 8 + b"\x00\xb8" * 8) * 20
    for file, pcm in (("Quiet.wav", bytes(len(clicks))), ("Pulse train.wav", clicks)):
        with wave.open(str(assets / file), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(pcm)

    # Start from ordinary media clips with no beat-specific project data.
    data = json.loads(path.read_bytes())
    data["shots"] = [
        dict(id=key, name=key, kind="media", video_path="assets/film.mp4", duration_ms=duration,
             trim_in_ms=trim, source_ms=11000, status="ready")
        for key, duration, trim in (("left", 4000, 1000), ("right", 6000, 2500))
    ]
    data["audio_clips"] = [
        dict(id="pulse", name="Test clicks", track="music", path="assets/Pulse train.wav",
             source_ms=9000, trim_in_ms=250, start_ms=225, duration_ms=8000),
        dict(id="quiet", track="effect", path="assets/Quiet.wav", start_ms=1837, duration_ms=4000),
        dict(id="tail", track="effect", path="assets/Quiet.wav", start_ms=4137, duration_ms=200,
             anchor=dict(kind="shot_end", shot_id="left", offset_ms=137)),
    ]
    data["layers"] = [dict(id="title", type="text", text="Title", start_ms=826, duration_ms=4012)]
    data["markers"] = [dict(id="note", name="Review", at_ms=3241)]
    path.write_text(json.dumps(data), encoding="utf-8")
    return env, path


def source_frames(document):
    """The source frame played at each timeline frame, including fractional-second trims."""
    shots = document["project"]["shots"]
    timeline = document["timeline"]
    assert [s["id"] for s in shots] == [t["id"] for t in timeline["shots"]]
    return [(s["video_path"], s["trim_in_ms"] * timeline["fps"] // 1000 + i)
            for s, t in zip(shots, timeline["shots"]) for i in range(t["frames"])]


def exercise(home):
    env, path = fixture(home)

    def cli(*args, success=True):
        output = run(env, CLI, *args, "--workspace", env["CRIMSON_HOME"], success=success)
        if success:
            return json.loads(output)

    def rpc(method, **params):
        request = dict(jsonrpc="2.0", id=1, method=method, params=params)
        reply = json.loads(run(env, CLI, "mcp", data=json.dumps(request).encode() + b"\n"))
        assert "result" in reply, reply
        return reply["result"]

    def call(name="crimson_beats", *, error=False, **args):
        result = rpc("tools/call", name=name, arguments=args)
        text = result["content"][0]["text"]
        assert result["isError"] == error, (args, text[:500])
        if not error:
            return json.loads(text)

    def restored():
        current = cli("show", "reel", "--json")
        current["project"]["updated_at_ms"] = before["project"]["updated_at_ms"]
        assert current == before
        assert not list(snapshots.glob("*.json"))

    tools = {t["name"]: t["inputSchema"] for t in rpc("tools/list")["tools"]}
    schema = tools["crimson_beats"]
    assert schema["additionalProperties"] is False
    assert {"project_id", "clip_id"} <= set(schema["required"])
    before = cli("show", "reel", "--json")
    original = path.read_bytes()
    snapshots = path.parent / "versions/plans"
    args = dict(project_id="reel", clip_id="pulse")
    flags = ("--every", "2", "--first", "2", "--offset-frames", "-2", "--skip", "4,12")
    choices = dict(args, every=2, first=2, offset_frames=-2, skip=[4, 12])
    preview = cli("beats", "reel", "Test clicks", *flags)
    assert preview == call(action="preview", **choices)

    # A separate agent sees the editor's selection in its workspace.
    document = env["CRIMSON_HOME"]
    env["CRIMSON_HOME"] = home.as_posix()
    selection = dict(root=document, project="reel", clip="pulse", name="Beat reel", pid=os.getpid())
    (home / ".open.json").write_text(json.dumps(selection), encoding="utf-8")
    assert cli("beats", "open", "selected", *flags) == preview
    assert call(project_id="open", clip_id="selected", **preview["choices"]) == preview
    env["CRIMSON_HOME"] = document

    # The editor sends just this clip through the child pipe. Verify the
    # process returns the same measured positions, with no media to save.
    job = dict(kind="beats", target="beats:pulse",
               project=dict(id="reel", name="Beat reel", audio_clips=before["project"]["audio_clips"][:1]))
    output = run(env, CLI, "job", data=json.dumps(job).encode())
    assert output.startswith(b"@") and len(output.splitlines()) == 1, output[:400]
    event = json.loads(output[1:])
    assert event["done"] and not event.get("error") and not event.get("audio")
    scan = event["beats"]
    assert scan["clip_id"] == "pulse" and not scan["from_score"]
    assert [scan["start_ms"] + ms for ms in scan["analysis"]["beats_ms"]] == preview["beats_ms"]
    assert preview["project_id"] == before["project"]["id"]
    assert preview["clip_id"] == "pulse" and preview["fps"] == 24
    assert (preview["source"], preview["start_ms"], preview["duration_ms"]) == ("audio", 225, 8000)
    assert dict(args, **preview["choices"]) == choices
    assert not preview["applied"] and preview["preview_id"] and not preview.get("undo_key")
    assert abs(preview["bpm"] - 120) <= 0.2, preview
    assert len(preview["beats_ms"]) == 16
    assert all(abs(ms - (575 + 500 * i)) <= 10 for i, ms in enumerate(preview["beats_ms"]))
    assert preview["beat_frames"] == list(range(14, 195, 12))
    # Beat 8 is already a cut after the two-frame nudge.
    assert [(c["beat"], c["frame"], c["shot_id"]) for c in preview["cuts"]] == [
        (2, 24, "left"), (6, 72, "left"), (10, 120, "right"), (14, 168, "right"), (16, 192, "right")]
    token = preview["preview_id"]
    for invalid in (("--every", "0"), ("--every", "2", "--first", "3"), ("--skip", "1,x"),
                    ("--every", "2", "--every", "4"), ("--offset-frames", "25"), ("--skip", "2,2"),
                    ("--apply",), ("--apply", token), ("--offset", "2")):
        cli("beats", "reel", "pulse", *invalid, success=False)
    for invalid in (dict(clip_id="quiet"), dict(clip_id="left"), dict(action="apply"), dict(action="erase"),
                    dict(clip_id=""), dict(project_id=""), dict(preview_id=token), dict(offset_frames=-25),
                    dict(every="2"), dict(skip=[0]), dict(skip=[17]), dict(path="arbitrary.wav")):
        call(error=True, **dict(args, **invalid))
    assert path.read_bytes() == original
    assert not list(snapshots.glob("*.json"))

    # A source move between preview and apply must not be overwritten.
    shifted = json.loads(original)
    shifted["audio_clips"][0]["start_ms"] += 750
    changed = json.dumps(shifted).encode()
    path.write_bytes(changed)
    call(action="apply", preview_id=token, error=True, **choices)
    assert path.read_bytes() == changed
    path.write_bytes(original)

    # Changing just the on-disk source also invalidates the preview.
    sound = path.parent / "assets/Pulse train.wav"
    stamp = sound.stat().st_mtime - 60
    os.utime(sound, (stamp, stamp))
    cli("beats", "reel", "pulse", *flags, "--apply", token, success=False)
    assert path.read_bytes() == original
    token = cli("beats", "reel", "pulse", *flags)["preview_id"]
    applied = call(action="apply", preview_id=token, **choices)
    assert applied["applied"] and applied["cuts"] == preview["cuts"] and applied["undo_key"]
    saved = path.read_bytes()
    assert len(list(snapshots.glob("*.json"))) == 1
    cli("beats", "reel", "pulse", *flags, "--apply", token, success=False)
    assert path.read_bytes() == saved
    result = cli("show", "reel", "--json")
    assert result["timeline"]["total_frames"] == before["timeline"]["total_frames"] == 240
    spans = result["timeline"]["shots"]
    assert [s["start_frame"] for s in spans] == [0, 24, 72, 96, 120, 168, 192]
    project = result["project"]
    receipt, = project["applied_plans"]
    assert receipt["key"] == applied["undo_key"] and receipt["steps"] == len(preview["cuts"])
    assert len({s["id"] for s in project["shots"]}) == len(spans)
    assert source_frames(result) == source_frames(before)
    assert project["audio_clips"][:2] == before["project"]["audio_clips"][:2]
    cue = project["audio_clips"][2]
    assert cue["start_ms"] == 4137 and cue["anchor"]["shot_id"] == spans[2]["id"]
    for field in ("layers", "markers"):
        assert project[field] == before["project"][field]
    assert all(s["video_path"] == "assets/film.mp4" for s in json.loads(saved)["shots"])

    # Moving a package is not an edit. A subsequent marker change still is.
    original_home = Path(env["CRIMSON_HOME"])
    moved = home / "Moved reel.crimson"
    original_home.rename(moved)
    env["CRIMSON_HOME"] = moved.as_posix()
    moved_path = manifest(env)
    later = json.loads(saved)
    later["markers"][0]["at_ms"] += 1
    moved_path.write_bytes(json.dumps(later).encode())
    cli("edit", "reel", "undo", applied["undo_key"], success=False)
    assert json.loads(moved_path.read_bytes()) == later
    moved_path.write_bytes(saved)
    assert cli("edit", "reel", "undo", applied["undo_key"])["undone"]
    moved.rename(original_home)
    env["CRIMSON_HOME"] = original_home.as_posix()
    restored()

    # Exercise default detection, CLI apply and MCP undo as well.
    simple = call(project_id=preview["project_id"], clip_id=preview["clip_id"])
    assert [c["frame"] for c in simple["cuts"]] == [14, 62, 110, 158]
    skipped = [c["beat"] for c in simple["cuts"]]
    empty = call(**args, skip=skipped)
    assert not empty["cuts"] and empty["note"] and empty["beat_frames"] == simple["beat_frames"]
    call(**args, skip=skipped, action="apply", preview_id=empty["preview_id"], error=True)
    restored()
    again = cli("beats", "reel", "pulse", "--apply", simple["preview_id"])
    assert source_frames(cli("show", "reel", "--json")) == source_frames(before)

    # A later batch gets its own undo entry. The first one must wait.
    more = call(**args, every=2)
    assert [c["frame"] for c in more["cuts"]] == [38, 86, 134, 182]
    second = call(**args, every=2, action="apply", preview_id=more["preview_id"])
    both = path.read_bytes()
    assert len(list(snapshots.glob("*.json"))) == 2
    cli("edit", "reel", "undo", again["undo_key"], success=False)
    assert path.read_bytes() == both
    assert cli("edit", "reel", "undo", second["undo_key"])["undone"]
    assert call("crimson_edit_plan", action="undo", project_id="reel", key=again["undo_key"])["undone"]
    restored()

    # A single drum hit and three rests only have a pulse in the saved score.
    added = call("crimson_instrument", action="add", project_id="reel", instrument="kit",
                 notes="kick . . .", division=4, bpm=120, start_ms=341)
    score = call(project_id="reel", clip_id=added["project"]["audio_clips"][-1]["id"])
    assert score["source"] == "score" and score["beats_ms"] == [341, 841, 1341, 1841]
    print("Offline beat cuts passed. Trimmed audio, frame previews, guarded apply and undo via CLI and MCP.")


def compare_exports(home):
    """A 60 fps camera, an in point between edit frames and a 24 fps project."""
    env, path = fixture(home, camera_audio=True)
    data = json.loads(path.read_bytes())
    data["format"].update(width=320, height=180)
    data["layers"] = []
    for shot in data["shots"]:
        shot["trim_in_ms"] += 191
    path.write_text(json.dumps(data), encoding="utf-8")

    def export():
        run(env, CLI, "assemble", "reel", "--codec", "h264", "--size", "320x180")
        movie = path.parent / json.loads(path.read_bytes())["exports"]["master_mp4"]
        read = (env["FFMPEG_BIN"], "-v", "error", "-i", movie)
        picture = run(env, *read, "-map", "0:v", "-vf", "scale=48:27", "-pix_fmt", "gray", "-f", "rawvideo", "-")
        audio = run(env, *read, "-map", "0:a", "-ac", "1", "-ar", "16000", "-f", "s16le", "-")
        return picture, audio

    before, sound = export()
    # The second pass splits previously rounded in points. Both batches
    # must reference the same decoder clock as the original footage.
    for offset in ("0", "2"):
        command = (CLI, "beats", "reel", "pulse", "--every", "2", "--offset-frames", offset)
        preview = json.loads(run(env, *command))
        assert len(preview["cuts"]) == 8
        run(env, *command, "--apply", preview["preview_id"])
    after, audio = export()
    assert len(sound) >= 320000 and sound == audio, "A split changed embedded audio"
    frame = 48 * 27
    assert len(after) == len(before) == frame * 240
    # Allow small compression differences between hardware encoder runs.
    for i in range(0, len(before), frame):
        diff = sum(abs(a - b) for a, b in zip(before[i:i + frame], after[i:i + frame]))
        assert diff / frame < 1, (i // frame, diff / frame)
    print("Mixed-rate export passed after two cuts per interval. All 240 frames match and decoded audio is identical.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    options = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="Crimson Beats ") as temp:
        exercise(Path(temp).resolve())
    if options.render:
        with tempfile.TemporaryDirectory(prefix="Crimson Beat Export ") as temp:
            compare_exports(Path(temp).resolve())
