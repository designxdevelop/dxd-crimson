#!/usr/bin/env python3
"""Editing by the words, on macOS 26 after building: python3 tests/test_words.py

A film in which the Mac says a few sentences with a long pause between them. The words have to be written down once,
quotes have to cut the film where they are said, and what is left has to say the rest.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile

BINARY = Path(os.environ.get("CRIMSON_BIN", Path(__file__).resolve().parents[1] / "bin" / "crimson")).resolve()
SPEECH = "Welcome to the kitchen. [[slnc 1800]] Today we bake a chocolate cake. The weather is terrible. Then we eat all of it."


def main():
    with tempfile.TemporaryDirectory(prefix="crimson-words-") as folder:
        home = Path(folder).resolve()
        env = {"HOME": str(home), "CRIMSON_HOME": str(home / "w"), "PATH": os.environ["PATH"], "TMPDIR": os.environ.get("TMPDIR", "/tmp")}

        def go(*args, ok=True):
            r = subprocess.run([BINARY, *map(str, args)], env=env, cwd=home, capture_output=True, text=True, timeout=120)
            if (r.returncode == 0) != ok:
                raise SystemExit(f"{args}: {r.returncode} {r.stdout} {r.stderr}")
            return r.stdout + r.stderr

        go("init", "talk", "Talk")
        file = home / "w/projects/talk/project.json"
        film, voice = file.parent / "assets/talk.mov", home / "voice.aiff"
        subprocess.run(["say", "-v", "Samantha", "-o", voice, SPEECH], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30", "-i", voice, "-shortest", "-c:v", "mpeg4", "-c:a", "aac", film], check=True)
        ms = int(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", film], check=True, capture_output=True, text=True).stdout) * 1000)
        project = json.loads(file.read_text())
        project["shots"] = [{"id": "shot-01", "name": "Talk", "kind": "media", "prompt": "", "video_path": str(film), "duration_ms": ms, "source_ms": ms, "status": "ready"}]
        file.write_text(json.dumps(project))
        length = lambda: sum(s["duration_ms"] for s in json.loads(file.read_text())["shots"])

        text = go("words", "talk", "--language", "en-US")
        cache = next((file.parent / "renders").glob("words-*.json"))
        print("Local listener:", json.loads(cache.read_text()).get("listener", "Apple Speech"))
        plain = text.lower()
        assert "welcome to the kitchen" in plain and "chocolate cake" in plain and " s)" in plain, text
        assert length() == ms and len(list((file.parent / "renders").glob("words-*.json"))) == 1

        assert "Nobody says" in go("words", "talk", "--language", "en-US", "--cut", "goodbye", ok=False)
        assert length() == ms
        text = go("words", "talk", "--language", "en-US", "--cut", "the weather is terrible", "--no-pauses", "--captions")
        assert "Long pauses shortened: 1" in text and "weather" not in text.split("\n\n", 1)[1].lower(), text
        project = json.loads(file.read_text())
        assert ms - 5000 < length() < ms - 2000, (ms, length())
        cues = [c["text"] for l in project["layers"] if l["type"] == "group" for c in l["layers"]]
        assert any("kitchen" in c for c in cues) and not any("weather" in c for c in cues) and all("wordTimes" in c for l in project["layers"] for c in l["layers"]), cues

        # What is left really says it: written down again from the export.
        go("assemble", "talk")
        master = next((file.parent / "exports").glob("*.mp4"))
        go("init", "check", "Check")
        check = home / "w/projects/check/project.json"
        copy = json.loads(check.read_text())
        copy["shots"] = [{"id": "one", "name": "Export", "kind": "media", "video_path": str(master),
                          "duration_ms": length(), "source_ms": length(), "status": "ready"}]
        check.write_text(json.dumps(copy))
        go("words", "check", "--language", "en-US")
        again = json.loads(next((check.parent / "renders").glob("words-*.json")).read_text())
        said = " ".join(w[2] for w in again["words"]).lower()
        assert "welcome to the kitchen" in said and "cake" in said and "then we eat" in said and "weather" not in said and "terrible" not in said, said
        print("editing by the words works:", said)


if __name__ == "__main__":
    main()
