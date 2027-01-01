"""Run python3 tests/test_bloodsynth.py with bin/crimson or CRIMSON_BIN.

Exercise local effects through the CLI and MCP without providers, helpers or playback.
"""
import json
import os
from pathlib import Path
import tempfile
import wave

from stand_in import EXE
from test_story_length import environment, manifest
from test_studio import ROOT, run

CLI = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson" + EXE))).resolve()

# Preset IDs are saved in project files and in recipes outside Crimson.
ORIGINAL = """can-land wood rubber glass button-down button-up relay bolt-stop
              coin-feed coin-tumble ding can-tab carbonation can-roll motor hum""".split()
ADDITIONS = {
    "Cuts": "whoosh whip-pan tape-stop glitch",
    "Builds": "riser reverse-hit bass-drop boom",
    "UI": "pop toggle select dismiss",
    "Alerts": "notify confirm error power-up",
    "Foley": "footstep page-turn shutter zipper",
    "Nature": "rain wind campfire surf",
    "Drums": "kick snare clap tom",
    "Cymbals": "closed-hat open-hat ride crash",
}


def samples(path, ms):
    with wave.open(str(path), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (2, 3, 48000)
        assert wav.getnframes() == ms * 48, (path, wav.getnframes(), ms)
        pcm = wav.readframes(wav.getnframes())
        assert len(pcm) == ms * 48 * 6 and any(pcm), path
        return pcm


def exercise(home):
    env = dict(environment(home), CRIMSON_NO_UPDATE_CHECK="1", CRIMSON_ROOT=str(home), PATH=str(home))
    workspace = Path(env["CRIMSON_HOME"])
    project = manifest(env)

    def cli(*args, success=True):
        return run(env, CLI, *args, "--workspace", workspace, success=success)

    def clips(video="reel"):
        return json.loads(cli("show", video, "--json"))["project"]["audio_clips"]

    def rpc(method, **params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        reply = json.loads(run(env, CLI, "mcp", data=json.dumps(request).encode() + b"\n"))
        assert "result" in reply, reply
        return reply["result"]

    def call(action, *, error=False, **args):
        result = rpc("tools/call", name="crimson_bloodsynth", arguments=dict(action=action, **args))
        text = result["content"][0]["text"]
        assert result["isError"] == error, (action, text[:500])
        if not error:
            return json.loads(text)

    # Audition without a project. A preview and a saved take must sound identical.
    presets = json.loads(cli("audio", "presets", "--json"))
    durations = {item["id"]: item["duration_ms"] for item in presets}
    assert len(durations) == len(presets) and set(ORIGINAL) <= durations.keys()
    groups = {item["id"]: item["group"] for item in presets}
    for group, names in ADDITIONS.items():
        assert all(groups[name] == group for name in names.split()), group
    assert all(item["name"] and item["group"] and item["duration_ms"] > 0 for item in presets)
    assert "crimson_bloodsynth" in {tool["name"] for tool in rpc("tools/list")["tools"]}
    assert call("list") == presets
    engines = {item["id"]: item["engine"] for item in presets}
    assert len(engines) == 225 and list(engines.values()).count("Blood Sound") == 177
    for old, new in (("whoosh", "air_whoosh"), ("shutter", "camera_shutter"), ("zipper", "cloth_zipper")):
        assert engines[old] == "Bloodsynth" and engines[new] == "Blood Sound"
    for key in ("air_whoosh", "single_drip", "key_mxbrown", "punch_quick"):
        out = home / f"{key}.wav"
        cli("audio", "preview", "--preset", key, "--force", "43", "--pitch", "65", "--seed", "3", "--out", out)
        take = call("preview", preset=key, force=43, pitch=65, seed=3)
        assert take["engine"] == "Blood Sound"
        assert samples(take["path"], take["duration_ms"]) == samples(out, durations[key])
    # Audition one sound from each new group on both surfaces, including
    # one of the 8-second stereo backgrounds and the shortest transients.
    for group, names in ADDITIONS.items():
        key = names.split()[-1]
        path = home / f"{key}.wav"
        cli("audio", "preview", "--preset", key, "--seed", "7", "--out", path)
        pcm = samples(path, durations[key])
        take = call("preview", preset=key, seed=7)
        assert samples(take["path"], durations[key]) == pcm, group
        other = call("preview", preset=key, seed=8)
        assert samples(other["path"], durations[key]) != pcm, group
    options = dict(preset="wood", pitch=63, force=84, seed=123)
    flags = ("--preset", "wood", "--pitch", "63", "--force", "84", "--seed", "123")
    out = home / "Wood hit.wav"
    cli("audio", "preview", *flags, "--out", out)
    wood = samples(out, durations["wood"])
    preview = call("preview", **options)
    cache = Path(preview["path"])
    assert workspace in cache.resolve().parents
    assert samples(cache, preview["duration_ms"]) == wood
    cli("audio", "preview", "--preset", "glass", "--out", out, success=False)
    assert samples(out, durations["wood"]) == wood
    outside = home / "unrequested.wav"
    call("preview", preset="wood", path=str(outside), error=True)
    assert not outside.exists() and not project.exists()

    cli("init", "Foley", "--id", "reel", "--empty", "--fps", "24")
    for shot in ("shot-01", "shot-02"):
        cli("shot", "add", "reel", "--id", shot, "--name", shot, "--kind", "title_card", "--duration-ms", "2000")
    cli("audio", "effect", "reel", *flags, "--name", "Knock", "--volume", "72", "--anchor", "shot-02@625")
    hit, = clips()
    assert (hit["track"], hit["name"], hit["volume"], hit["start_ms"]) == ("effect", "Knock", 72, 2625)
    assert hit["bloodsynth"] == options and samples(hit["path"], hit["duration_ms"]) == wood
    call("add", project_id="reel", preset="rubber", start_ms=250, name="Bounce", volume=46)
    cli("edit", "trim", "reel", "shot-01", "--duration-ms", "1250")
    hit, bounce = clips()
    assert hit["start_ms"] == 1875 and bounce["start_ms"] == 250
    assert bounce["bloodsynth"] == dict(preset="rubber", pitch=50, force=50, seed=0)
    rubber = samples(bounce["path"], bounce["duration_ms"])

    before = project.read_bytes()
    for invalid in (("--pitch", "101"), ("--seed", "2147483648"), ("--at", "0", "--anchor", "shot-01"),
                    ("--preset", "glass"), ("--prompt", "door"), ("--pitch",), ("--anchor", "missing@23"),
                    ("--at", "3600001"), ("--anchor", "shot-02@3600001")):
        cli("audio", "effect", "reel", "--preset", "wood", *invalid, success=False)
    cli("audio", "rerun", "reel", hit["id"], "--feedback", "louder", success=False)
    call("add", project_id="reel", preset="unknown", error=True)
    call("add", project_id=" ", preset="wood", error=True)
    call("add", preset="wood", error=True)
    call("add", project_id="reel", preset="wood", start_ms=0, anchor="shot-02", error=True)
    call("update", project_id="reel", clip_id=bounce["id"], start_ms=45, error=True)
    mixed = rpc("tools/call", name="crimson_add_sound",
                arguments=dict(project_id="reel", prompt="Door", force=75, start_ms=0))
    assert mixed["isError"]
    call("update", project_id="reel", clip_id=hit["id"], force=-1, error=True)
    assert project.read_bytes() == before

    call("update", project_id="reel", clip_id=bounce["id"], preset="glass", pitch=75)
    _, changed = clips()
    assert (changed["id"], changed["name"], changed["volume"], changed["start_ms"]) == (bounce["id"], "Bounce", 46, 250)
    assert changed["bloodsynth"] == dict(preset="glass", pitch=75, force=50, seed=0)
    assert samples(changed["path"], changed["duration_ms"]) != rubber
    call("update", project_id="reel", clip_id=bounce["id"], preset="page-turn", seed=11)
    _, page = clips()
    assert page["bloodsynth"] == dict(preset="page-turn", pitch=75, force=50, seed=11)
    paper = samples(page["path"], durations["page-turn"])
    assert json.loads(cli("verify", "reel", "--media"))["ok"]

    # Close and move the document, leaving no access to the original takes.
    document = home / "Copy.crimson"
    cli("copy", "reel", "--document", document)
    moved = document.rename(home / "Moved project.crimson")
    project.parent.rename(home / "Original")
    copied, copied_page = clips(moved)
    assert moved in Path(copied["path"]).resolve().parents
    assert samples(copied["path"], copied["duration_ms"]) == wood
    # The saved recipe alone can recover a missing WAV inside the new copy.
    Path(copied["path"]).unlink()
    cli("audio", "rerun", moved, hit["id"])
    rerun, _ = clips(moved)
    assert (rerun["id"], rerun["start_ms"], rerun["bloodsynth"]) == (hit["id"], 1875, options)
    assert moved in Path(rerun["path"]).resolve().parents
    assert samples(rerun["path"], rerun["duration_ms"]) == wood
    assert moved in Path(copied_page["path"]).resolve().parents
    Path(copied_page["path"]).unlink()
    cli("audio", "rerun", moved, page["id"])
    _, restored = clips(moved)
    assert (restored["bloodsynth"], restored["start_ms"], restored["volume"]) == (page["bloodsynth"], 250, 46)
    assert samples(restored["path"], restored["duration_ms"]) == paper
    cli("audio", "rerun", moved, hit["id"], "--pitch", "20")
    pitched, _ = clips(moved)
    assert pitched["bloodsynth"] == dict(options, pitch=20)
    assert samples(pitched["path"], pitched["duration_ms"]) != wood
    call("update", project_id=str(moved), clip_id=bounce["id"], preset="single_drip")
    new = clips(moved)[1]
    assert new["bloodsynth"] == dict(page["bloodsynth"], preset="single_drip")
    assert all(new[key] == page[key] for key in ("name", "volume", "start_ms", "id"))
    assert new["render_key"].startswith("blood-sound-0.2.0-v1-")
    drip = samples(new["path"], durations["single_drip"])
    Path(new["path"]).unlink()
    cli("audio", "rerun", moved, new["id"])
    assert samples(clips(moved)[1]["path"], durations["single_drip"]) == drip
    cli("audio", "rerun", moved, new["id"], "--preset", "page-turn")
    assert samples(clips(moved)[1]["path"], durations["page-turn"]) == paper
    print("Blood Sound and Bloodsynth passed. Offline CLI and MCP previews, edits, timing and portable takes.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson Foley ") as temp:
        exercise(Path(temp).resolve())
