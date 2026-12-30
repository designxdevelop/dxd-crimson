"""Exercise offline notes, chords and loops with bin/crimson or CRIMSON_BIN."""
import json
from pathlib import Path
import tempfile

from test_bloodsynth import CLI, samples
from test_story_length import environment, manifest
from test_studio import run


def exercise(home):
    env = dict(environment(home), CRIMSON_NO_UPDATE_CHECK="1", CRIMSON_ROOT=str(home), PATH=str(home))
    workspace = Path(env["CRIMSON_HOME"])
    project = manifest(env)

    def cli(*args, success=True):
        return run(env, CLI, *args, "--workspace", workspace, success=success)

    def clips():
        return json.loads(cli("show", "reel", "--json"))["project"]["audio_clips"]

    def rpc(method, **params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        reply = json.loads(run(env, CLI, "mcp", data=json.dumps(request).encode() + b"\n"))
        assert "result" in reply, reply
        return reply["result"]

    def call(action, *, error=False, **args):
        result = rpc("tools/call", name="crimson_instrument", arguments=dict(action=action, **args))
        text = result["content"][0]["text"]
        assert result["isError"] == error, (action, text[:500])
        if not error:
            return json.loads(text)

    rows = json.loads(cli("audio", "instruments", "--json"))
    assert call("list") == rows
    ids = {row["id"] for row in rows}
    assert len(ids) == len(rows) and {"sub", "pad", "kit"} <= ids
    assert all(row["name"] and row["group"] for row in rows)
    assert b"sub\t" in cli("audio", "instruments")
    tools = {item["name"]: item for item in rpc("tools/list")["tools"]}
    schema = tools["crimson_instrument"]["inputSchema"]
    assert schema["properties"]["notes"]["type"] == "string"
    assert schema["additionalProperties"] is False and "path" not in schema["properties"]

    # A four-step sixteenth-note phrase at 120 BPM takes half a second.
    phrase = dict(instrument="sub", notes="C2 . G2 ~", bpm=120, division=16, repeats=2, force=65, seed=2)
    flags = ("--instrument", "sub", "--notes", "C2 . G2 ~", "--division", "16", "--bpm", "120",
             "--repeats", "2", "--force", "65", "--seed", "2")
    part = dict(bpm=120, division=16, repeats=2, steps=phrase["notes"].split())
    settings = dict(preset="sub", pitch=50, force=65, seed=2, music=part)
    out = home / "Bass loop.wav"
    cli("audio", "preview", *flags, "--out", out)
    bass = samples(out, 1000)
    take = call("preview", **phrase)
    assert take["bloodsynth"] == settings and take["duration_ms"] == 1000
    assert workspace in Path(take["path"]).resolve().parents
    assert samples(take["path"], 1000) == bass
    cli("audio", "preview", *flags, "--out", out, success=False)
    assert samples(out, 1000) == bass
    outside = home / "unrequested.wav"
    call("preview", **phrase, path=str(outside), error=True)
    assert not outside.exists() and not project.exists()

    note = call("preview", instrument="pad", notes="C#4", division=1)
    chord = call("preview", instrument="pad", notes="C#4:maj7", division=1)
    assert samples(note["path"], 2000) != samples(chord["path"], 2000)
    # Export the whole score even when the desktop audition would stop earlier.
    long_note = call("preview", instrument="sub", notes="Bb2", bpm=60, division=1, repeats=5)
    assert long_note["duration_ms"] == 20000 and samples(long_note["path"], 20000)
    drums = dict(instrument="kit", notes="kick+closed-hat . snare open-hat", division=8)
    beat = samples(call("preview", **drums)["path"], 1000)
    assert beat != bass

    cli("init", "Music", "--id", "reel", "--empty", "--fps", "24")
    cli("shot", "add", "reel", "--id", "shot-01", "--name", "One", "--kind", "title_card", "--duration-ms", "4000")
    cli("audio", "music", "reel", *flags, "--name", "Low line", "--volume", "53", "--anchor", "shot-01@625")
    call("add", project_id="reel", **drums, start_ms=250)
    first, second = clips()
    assert (first["track"], first["name"], first["start_ms"], first["volume"]) == ("music", "Low line", 625, 53)
    assert first["bloodsynth"] == settings and samples(first["path"], 1000) == bass
    assert (second["track"], second["start_ms"], second["volume"]) == ("music", 250, 70)
    assert samples(second["path"], 1000) == beat

    # Change time, then pitches and instrument. Keep omitted settings and placement.
    cli("audio", "rerun", "reel", first["id"], "--bpm", "80")
    timed, _ = clips()
    assert timed["bloodsynth"] == dict(settings, music=dict(part, bpm=80))
    assert timed["duration_ms"] == 1500
    call("update", project_id="reel", clip_id=first["id"], notes="C4:min7  ~ . G4", instrument="pad")
    changed, _ = clips()
    expected = dict(settings, preset="pad", music=dict(part, bpm=80, steps=["C4:min7", "~", ".", "G4"]))
    assert changed["bloodsynth"] == expected
    assert all(changed[key] == first[key] for key in ("id", "name", "start_ms", "volume", "anchor"))
    assert samples(changed["path"], 1500) != samples(timed["path"], 1500)
    Path(second["path"]).unlink()
    cli("audio", "rerun", "reel", second["id"])
    assert samples(clips()[1]["path"], 1000) == beat

    # Reject mixed provider requests, malformed notes and writes to the wrong clip type.
    cli("audio", "effect", "reel", "--preset", "wood")
    effect = clips()[-1]
    before = project.read_bytes()
    for invalid in (("--notes", "C4"), ("--instrument", "sub"), (*flags, "--prompt", "Door"),
                    (*flags, "--pitch", "51"), (*flags, "--seed", "9"), (*flags, "--division"),
                    (*flags, "--anchor", "shot-01", "--at", "0")):
        cli("audio", "music", "reel", *invalid, success=False)
    cli("audio", "rerun", "reel", first["id"], "--preset", "wood", success=False)
    cli("audio", "rerun", "reel", first["id"], "--feedback", "faster", success=False)
    cli("audio", "rerun", "reel", effect["id"], "--notes", "C2", success=False)
    for change in (dict(notes=""), dict(notes=["C4"]), dict(notes="C7"), dict(notes="C2:bad"),
                   dict(notes="C2 " * 17), dict(notes="~ C2"), dict(instrument="unknown"), dict(instrument="kit"),
                   dict(bpm=59), dict(bpm=241), dict(division=1), dict(division=3), dict(repeats=0),
                   dict(repeats=9), dict(force=101), dict(seed=2147483648), dict(bpm=60, division=4, repeats=8, notes="C2 " * 8)):
        call("add", project_id="reel", error=True, **dict(phrase, **change))
    call("add", **phrase, error=True)
    call("add", project_id=" ", **phrase, error=True)
    call("preview", instrument="sub", error=True)
    call("preview", notes="A4", error=True)
    call("preview", instrument="pad", notes="C4", pitch=50, error=True)
    call("update", project_id="reel", clip_id=effect["id"], notes="C4", error=True)
    call("update", project_id="reel", clip_id=first["id"], start_ms=0, error=True)
    call("update", project_id="reel", clip_id=second["id"], notes="snare+bogus", error=True)
    for name in ("crimson_add_music", "crimson_add_sound"):
        mixed = rpc("tools/call", name=name, arguments=dict(project_id="reel", prompt="Door", **phrase))
        assert mixed["isError"] and "crimson_instrument" in mixed["content"][0]["text"]
    wrong_tool = rpc("tools/call", name="crimson_bloodsynth",
                     arguments=dict(action="update", project_id="reel", clip_id=first["id"], seed=42))
    assert wrong_tool["isError"]
    assert project.read_bytes() == before
    print("Bloodsynth music passed. Offline notes, chords, patterns and edits through the CLI and MCP.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson Music ") as temp:
        exercise(Path(temp).resolve())
