"""Mac-only local preview integration. Run after building the Crimson CLI.

The writer and Baku sessions are isolated doubles. Exercise the real plan
validator, project store, whole-film assembly, HTTP and MCP without a model,
a GPU, a website or provider keys. This is a transport test, not a visual one.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from stand_in import stand_in
from test_direction import response
from test_films import ANSWER, mock_baku, note, noted
from test_story_length import cli, environment, limits, manifest, schedule
from test_studio import BASE, BINARY, ROOT, run, studio


def writer(home, flags):
    if flags == ["--status"]:
        print(json.dumps({"available": not (home / "offline").exists(), "message": "Writer unavailable."}))
        return
    assert flags == ["--plan"]
    request = json.load(sys.stdin)
    note(home / "requests", request)
    if (home / "interrupt").exists():
        # Simulate a second editor saving while the local model is writing.
        path = manifest(environment(home))
        disk = json.loads(path.read_bytes())
        disk["updated_at_ms"] += 1
        disk["brief"] = "Newer draft"
        path.write_text(json.dumps(disk))
    shots = [dict(name=name, kind="baku_3d", look="world", prompt=name) for name in ("Fold", "Release")]
    print(json.dumps(dict(ANSWER, seconds=4, music="", cast=[], shots=shots, production=response())))


def exercise(home):
    # Keep generated files and test doubles in this private test tree.
    repo = home / "package"
    director = repo / "bridges/director"
    director.mkdir(parents=True)
    for subdir in ("baku", "ffmpeg"):
        (repo / "bridges" / subdir).symlink_to(ROOT / "bridges" / subdir, target_is_directory=True)
    stand_in(home, "writer", __file__, "writer", home).rename(director / "director")
    baku = stand_in(home, "baku", __file__, "baku", home)
    probes = home / ".local/bin"
    probes.mkdir(parents=True)
    for name in ("blood", "claude"):
        (probes / name).symlink_to(baku)
    env = dict(environment(home), CRIMSON_ROOT=str(repo), BAKU_BIN=str(baku), BLENDER_BIN=str(baku), OPENCODE_BIN=str(baku),
               CRIMSON_BLOODSHOT_BIN=str(home / "missing"),
               FFMPEG_BIN=shutil.which("ffmpeg") or str(ROOT / "bridges/ffmpeg/ffmpeg"))
    cli(env, "init", "Book", "--empty", "--id", "reel", "--size", "320x180", "--fps", "24")
    path = manifest(env)
    endpoint = BASE + "/make-local-preview"
    body = dict(brief="A four second film about a letter", shot_count=2, silent=True,
                creative_direction="Blue shadows, folded paper.")
    before = path.read_bytes()
    with studio(env) as request:
        offline = home / "offline"
        offline.touch()
        assert not request("GET", "/api/health")["on_device_writer"]
        error = request("POST", endpoint, body, status=409)
        assert "Writer unavailable" in str(error) and path.read_bytes() == before
        assert not noted(home / "requests")
        offline.unlink()
        assert request("GET", "/api/health")["on_device_writer"]
        marker = home / "interrupt"
        marker.touch()
        request("POST", endpoint, body, status=409)
        marker.unlink()
        assert json.loads(path.read_bytes())["brief"] == "Newer draft"
        assert not noted(home / "baku")
        first, = noted(home / "requests")
        assert first["seconds"] == 4 and first["shots"] == 2 and first["direction"] == body["creative_direction"]
        result = request("POST", endpoint, dict(body, via="device", prefer_local_3d=True))
        project = schedule(result, limits(target=4000), 96, 2)
        assert project["prefer_local_3d"] and not project["audio_clips"]
        assert project["brief"] == body["brief"] and project["creative_direction"] == body["creative_direction"]
        assert not project["exports"]["master_mp4"] and Path(result["master_mp4"]).is_file()
        ffprobe = shutil.which("ffprobe") or ROOT / "bridges/ffmpeg/ffprobe"
        stream, = json.loads(subprocess.check_output([
            ffprobe, "-v", "error", "-select_streams", "v:0", "-count_frames",
            "-show_entries", "stream=duration,nb_read_frames", "-of", "json", result["master_mp4"],
        ], timeout=30))["streams"]
        assert int(stream["nb_read_frames"]) == 96 and abs(float(stream["duration"]) - 4) < 1 / 24, stream
        assert all(s["kind"] == "baku_3d" and Path(s["video_path"]).is_file() for s in project["shots"])
        assert any(c["do"] == "render.sequence" for c in noted(home / "baku"))
    tool = {"name": "crimson_make_local_preview", "arguments": dict(body, project_id="reel", silent=False)}
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": tool}
    result = json.loads(run(env, BINARY, "mcp", data=json.dumps(call).encode() + b"\n"))["result"]
    assert not result["isError"], result
    preview = json.loads(result["content"][0]["text"])
    assert Path(preview["master_mp4"]).is_file() and preview["shot_count"] == 2 and preview["total_ms"] == 4000
    # The absent optional sound helper must be reported, without losing the film.
    assert "No draft sound" in preview["note"]
    assert len(noted(home / "requests")) == 2
    print("Web Studio and MCP passed. Local-only authoring, edit conflicts, saved scenes and assembled previews.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["writer"]:
        writer(Path(sys.argv[2]), sys.argv[3:])
    elif sys.argv[1:2] == ["baku"]:
        if sys.argv[3:] == ["--version"]:
            print("Baku fixture")
        else:
            mock_baku(Path(sys.argv[2]), sys.argv[3:])
    elif sys.platform == "darwin":
        with tempfile.TemporaryDirectory(prefix="crimson-device-") as tmp:
            exercise(Path(tmp).resolve())
    else:
        print("The device writer requires macOS. Skipping local preview integration.")
