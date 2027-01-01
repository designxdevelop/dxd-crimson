"""Exercise offline notes, chords and loops with bin/crimson or CRIMSON_BIN."""
import json
from pathlib import Path
import subprocess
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
    catalog = {row["id"]: row for row in rows}
    assert len(catalog) == 148 and sum(row["engine"] == "Blood Sound" for row in rows) == 135
    assert {key: len(catalog[key]["hits"]) for key in ("kit", "analog_drum_kit", "kit_jazz_brush")} == {
        "kit": 8, "analog_drum_kit": 12, "kit_jazz_brush": 41}
    assert sum("hits" in row for row in rows) == 12
    assert catalog["reese"]["engine"] == "Bloodsynth" and catalog["reese_bass"]["engine"] == "Blood Sound"
    assert b"sub\t" in cli("audio", "instruments")
    tools = {item["name"]: item for item in rpc("tools/list")["tools"]}
    schema = tools["crimson_instrument"]["inputSchema"]
    assert schema["properties"]["notes"]["type"] == "string"
    assert schema["properties"]["velocities"]["type"] == "string"
    assert "crimson_midi" in tools
    ports = json.loads(cli("audio", "midi", "--json"))
    listed = rpc("tools/call", name="crimson_midi", arguments=dict(action="list"))
    assert not listed["isError"] and json.loads(listed["content"][0]["text"]) == ports
    assert all(row["name"] and row["input"] == i for i, row in enumerate(ports, 1))
    # Invalid captures must fail before opening any real controller.
    # Make sure the CLI reaches the recorder without treating "record" as a video ID.
    invalid = subprocess.run([CLI, "audio", "midi", "record", "--input", "0", "--instrument", "kit"],
                             capture_output=True, timeout=10, env=env, cwd=home)
    assert invalid.returncode == 1 and b"[midi_record]" in invalid.stderr, invalid.stderr
    for bad in (dict(input=0), dict(input=1, layout="unknown"), dict(input=1, steps=17), dict(input=1, division=2)):
        request = dict(action="record", instrument="kit_studio_tight", **bad)
        assert rpc("tools/call", name="crimson_midi", arguments=request)["isError"]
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

    # The two entry points use the same renderer, even for instruments outside
    # the primary catalog and percussion beyond the original eight pads.
    for instrument, steps in (("jazz_grand", "C4:maj7 ~ . ."), ("bowed_cello", "D3 ~ ~ ."),
                              ("banjo", "G4 . . ."), ("single_coil_twang", "E3:5 . . ."),
                              ("kit_jazz_brush", "brush_sweep+ride_bell . gong ."),
                              ("analog_drum_kit", "cowbell . kick_punch+rimshot .")):
        preview = home / f"{instrument}.wav"
        cli("audio", "preview", "--instrument", instrument, "--notes", steps,
            "--division", "8", "--seed", "9", "--out", preview)
        take = call("preview", instrument=instrument, notes=steps, division=8, seed=9)
        assert take["engine"] == "Blood Sound" and take["bloodsynth"]["preset"] == instrument
        assert samples(take["path"], 1000) == samples(preview, 1000)
    assert samples(call("preview", instrument="reese", notes="C2")["path"], 500) != samples(
        call("preview", instrument="reese_bass", notes="C2")["path"], 500)
    assert not project.exists()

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

    # Migrate just this clip, recover a missing take and edit linked copies
    # from both surfaces. A detached copy must keep its original sound.
    result = cli("audio", "rerun", "reel", first["id"], "--instrument", "jazz_grand")
    assert b"Blood Sound" in result
    piano, untouched = clips()
    assert piano["bloodsynth"] == dict(expected, preset="jazz_grand")
    assert piano["render_key"].startswith("blood-sound-0.2.0-v1-")
    assert all(piano[key] == first[key] for key in ("id", "name", "start_ms", "volume", "anchor"))
    assert untouched["bloodsynth"] == second["bloodsynth"]
    original_pcm = samples(piano["path"], 1500)
    Path(piano["path"]).unlink()
    call("update", project_id="reel", clip_id=piano["id"])
    assert samples(clips()[0]["path"], 1500) == original_pcm
    copies = json.loads(cli("arrange", "reel", "loop", "repeat", piano["id"], "--count", "2"))["created"]
    cli("arrange", "reel", "loop", "detach", copies[1])
    times = {c["id"]: c["start_ms"] for c in clips()}
    call("update", project_id="reel", clip_id=piano["id"], instrument="banjo")
    arranged = {c["id"]: c for c in clips()}
    assert arranged[copies[0]]["bloodsynth"] == dict(expected, preset="banjo")
    assert arranged[copies[0]]["path"] == arranged[piano["id"]]["path"]
    cli("audio", "rerun", "reel", copies[0], "--instrument", "bowed_cello")
    arranged = {c["id"]: c for c in clips()}
    assert arranged[piano["id"]]["bloodsynth"] == dict(expected, preset="bowed_cello")
    assert arranged[copies[1]]["bloodsynth"] == piano["bloodsynth"]
    assert times == {key: c["start_ms"] for key, c in arranged.items()}
    assert json.loads(cli("verify", "reel", "--media"))["ok"]

    # The MIDI recorder and hand-edited parts share the same note/velocity contract.
    recorded = dict(instrument="jazz_grand", notes="C4+G4+E5 ~ . .", velocities="100+86+50 . . .", division=8)
    voiced = home / "Voicing.wav"
    cli("audio", "preview", "--instrument", recorded["instrument"], "--notes", recorded["notes"],
        "--velocities", recorded["velocities"], "--division", "8", "--out", voiced)
    assert samples(voiced, 1000) == samples(call("preview", **recorded)["path"], 1000)
    call("add", project_id="reel", **recorded)
    saved = clips()[-1]
    assert saved["bloodsynth"]["music"]["velocities"] == recorded["velocities"].split()
    cli("audio", "rerun", "reel", saved["id"], "--instrument", "rhodes_mk1")
    assert clips()[-1]["bloodsynth"]["music"] == saved["bloodsynth"]["music"]
    call("update", project_id="reel", clip_id=saved["id"], notes="D4 ~ . .")
    assert "velocities" not in clips()[-1]["bloodsynth"]["music"]
    beat = dict(instrument="kit_studio_tight", notes="kick+closed-hat . snare .",
                velocities="110+72 . 87 .", division=16)
    take = call("preview", **beat)
    assert take["duration_ms"] == 500 and samples(take["path"], 500)
    for bad in ("110 . 87 .", "0+4 . 76 .", "99+127 . 140 .", "104+60 30 54 ."):
        call("preview", **dict(beat, velocities=bad), error=True)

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
    for instrument, notes in (("kit_metal", "kick+kick"), ("analog_drum_kit", "gong"),
                              ("kit_jazz_brush", "kick ~"), ("jazz_grand", "kick"), ("kit_unknown", "snare")):
        call("update", project_id="reel", clip_id=first["id"], instrument=instrument, notes=notes, error=True)
    for name in ("crimson_add_music", "crimson_add_sound"):
        mixed = rpc("tools/call", name=name, arguments=dict(project_id="reel", prompt="Door", **phrase))
        assert mixed["isError"] and "crimson_instrument" in mixed["content"][0]["text"]
    wrong_tool = rpc("tools/call", name="crimson_bloodsynth",
                     arguments=dict(action="update", project_id="reel", clip_id=first["id"], seed=42))
    assert wrong_tool["isError"]
    assert project.read_bytes() == before
    print("Blood Sound and Bloodsynth music passed. Offline notes, chords, patterns and edits through the CLI and MCP.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson Music ") as temp:
        exercise(Path(temp).resolve())
