"""Run python3 tests/test_captions.py after building bin/crimson, or set CRIMSON_BIN.

Exercise persisted Motion layers and SRT exports with a synthetic Words cache.
No media decoder, speech model, or provider account is required.
"""
import json
from pathlib import Path
import tempfile

from stand_in import isolated_home
from test_studio import BINARY, run


def cli(env, *args):
    return run(env, BINARY, *args, "--workspace", env["CRIMSON_HOME"]).decode().strip()


def interview(env, name, ms, words):
    cli(env, "init", name, "--id", name, "--fps", "30")
    path = Path(env["CRIMSON_HOME"]) / "projects" / name / "project.json"
    project = json.loads(path.read_bytes())
    film = path.parent / "assets/interview.mov"
    film.write_bytes(b"dummy")
    project["shots"] = [{"id": "shot-01", "name": "Interview", "kind": "media", "status": "ready",
                         "video_path": film.as_posix(), "duration_ms": ms, "source_ms": ms}]
    path.write_text(json.dumps(project), encoding="utf-8")
    # words_path uses xxh64("interview.mov|5||1", seed=0) for these five bytes and automatic language.
    cache = path.parent / "renders/words-6183110056069790134.json"
    cache.write_text(json.dumps({"words": words}), encoding="utf-8")
    return path


def check_groups(groups, count):
    assert all(group["type"] == "group" and 0 < len(group["layers"]) <= 1000 for group in groups)
    cues = [cue for group in groups for cue in group["layers"]]
    assert len(cues) == count and all(cue["type"] == "caption" for cue in cues)
    ids = [layer["id"] for layer in groups + cues]
    assert all(ids) and len(set(ids)) == len(ids), "Caption groups or cues share an ID"
    return cues


def block(number, second, start, end, text):
    stamp = f"00:{second // 60:02}:{second % 60:02}"
    return f"{number}\n{stamp},{start:03} --> {stamp},{end:03}\n{text}\n\n"


def long_captions(env):
    # Keep the two tracks apart so the exported order and absolute times are unambiguous.
    words, lines, spoken = [], [], []
    for i in range(1001):
        lines.append(block(i + 1, i, 125, 875, f"Line {i + 1}"))
        t = (1100 + i) * 1000
        words.append([t, t + 400, f"Word-{i}."])
        spoken.append(block(i + 1002, 1100 + i, 0, 800, f"Word-{i}."))
    path = interview(env, "long", 2_101_000, words)
    source = path.parent / "Imported captions.srt"
    expected = "".join(lines)
    source.write_text(expected, encoding="utf-8")
    cli(env, "captions", "long", "--import", source, "--layers")
    imported = json.loads(path.read_bytes())["layers"]
    check_groups(imported, 1001)
    assert Path(cli(env, "captions", "long")).read_text(encoding="utf-8") == expected

    for _ in range(2):  # Regeneration replaces only the previous Words groups.
        cli(env, "words", "long", "--captions")
        groups = json.loads(path.read_bytes())["layers"]
        assert all(group in groups for group in imported), "Words replaced imported captions"
        cues = check_groups(groups, 2002)
        assert sum("wordTimes" in cue for cue in cues) == 1001
    text = Path(cli(env, "captions", "long")).read_text(encoding="utf-8")
    assert text == expected + "".join(spoken)
    cli(env, "words", "long", "--cut", "Word-999.")
    groups = json.loads(path.read_bytes())["layers"]
    assert all(group in groups for group in imported)
    cues = check_groups(groups, 2001)
    assert cues[-2]["text"] == "Word-998." and cues[-1]["text"] == "Word-1000."
    assert groups[-1]["start_ms"] + cues[-1]["start_ms"] == 2_099_000


def successive_cuts(env):
    for fps in [24, 30, 60]:
        name = f"cuts{fps}"
        words = [[round((5 + i * 11) * 1000 / fps), round((14 + i * 11) * 1000 / fps), f"w{i}"]
                 for i in range(26)]
        path = interview(env, name, 16000, words)
        project = json.loads(path.read_bytes())
        project["format"]["fps"] = fps
        path.write_text(json.dumps(project), encoding="utf-8")
        cli(env, "words", name, "--captions")
        remaining = [w[2] for w in words]
        for i in [1, 4, 6, 7, 9, 12, 14, 16, 18, 21, 23]:
            cli(env, "words", name, "--cut", f"w{i}")
            remaining.remove(f"w{i}")
            groups = json.loads(path.read_bytes())["layers"]
            cues = [c for group in groups for c in group["layers"]]
            assert " ".join(c["text"] for c in cues).split() == remaining, (fps, i, cues)
            assert all(len(c["wordTimes"]) == len(c["text"].split()) for c in cues)


def cut_word(env):
    words = [[i * 500, i * 500 + 400, word] for i, word in enumerate("We really like the idea.".split())]
    path = interview(env, "talk", 3000, words)
    cli(env, "words", "talk", "--captions")
    old = Path(cli(env, "captions", "talk"))
    original = old.read_text(encoding="utf-8")
    assert "We really like the idea." in original
    assert Path(json.loads(path.read_bytes())["exports"]["subtitles"]) == old

    cli(env, "words", "talk", "--cut", "really")  # No explicit --captions this time.
    project = json.loads(path.read_bytes())
    assert sum(s["duration_ms"] for s in project["shots"]) == 2500
    assert not project["exports"]["subtitles"], "An outdated SRT is still current"
    cue, = check_groups(project["layers"], 1)
    assert cue["text"] == "We like the idea." and cue["wordTimes"] == [0, 500, 1000, 1500], cue
    new = Path(cli(env, "captions", "talk"))
    assert new.read_text(encoding="utf-8") == "1\n00:00:00,000 --> 00:00:02,300\nWe like the idea.\n\n"
    assert old.read_text(encoding="utf-8") == original

    # A manual rewrite no longer maps one-to-one to the timed transcript.
    project["layers"][0]["layers"][0]["text"] = "I agree."
    path.write_text(json.dumps(project), encoding="utf-8")
    message = cli(env, "words", "talk", "--cut", "like")
    assert "Review edited captions in Motion" in message
    assert json.loads(path.read_bytes())["layers"][0]["layers"][0]["text"] == "I agree."


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="crimson captions ") as tmp:
        home = Path(tmp).resolve()
        (home / "bridges/speech").mkdir(parents=True)  # A cache miss must fail without starting a listener.
        env = dict(isolated_home(home), CRIMSON_HOME=str(home / "workspace"), CRIMSON_ROOT=str(home))
        long_captions(env)
        cut_word(env)
        successive_cuts(env)
    print("Captions passed. Long SRT and Words groups, independent imports, synced cuts and SRT exports.")
