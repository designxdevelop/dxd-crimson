#!/usr/bin/env python3
"""End-to-end Words test with the speech fixture from the pinned whisper.cpp sources."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson"))).resolve()


def main():
    with tempfile.TemporaryDirectory(prefix="crimson words ") as folder:
        home = Path(folder).resolve()
        env = {**os.environ, "HOME": folder, "USERPROFILE": folder, "CRIMSON_HOME": str(home / "w"),
               "LOCALAPPDATA": folder, "XDG_DATA_HOME": folder, "XDG_CONFIG_HOME": folder}
        if os.environ.get("CRIMSON_TEST_MODEL"):
            cache = home / ("Crimson" if os.name == "nt" else "crimson") / "tools/Words-base-1"
            cache.mkdir(parents=True)
            shutil.copyfile(os.environ["CRIMSON_TEST_MODEL"], cache / "ggml-base.bin")

        def go(*args):
            p = subprocess.run([BINARY, *args], cwd=home, env=env, capture_output=True, text=True, timeout=600)
            assert p.returncode == 0, (args, p.stdout, p.stderr)
            return p.stdout + p.stderr

        go("init", "words", "Words")
        file = home / "w/projects/words/project.json"
        film = file.parent / "assets/voice.mov"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=gray:s=320x180:r=30",
                        "-i", ROOT / "bin/jfk.wav", "-filter_complex",
                        "[1:a]atrim=end=3.49,apad=pad_dur=1.8[a];[1:a]atrim=start=3.49,asetpts=PTS-STARTPTS[b];"
                        "[a][b]concat=n=2:v=0:a=1[voice]", "-map", "0:v", "-map", "[voice]",
                        "-shortest", "-c:v", "mpeg4", "-c:a", "pcm_s16le", film], check=True)
        project = json.loads(file.read_text())
        project["format"].update(width=320, height=180, fps=30, aspect="16:9")
        project["shots"] = [{"id": "shot-01", "name": "Speech", "kind": "media", "prompt": "",
                             "video_path": film.as_posix(), "duration_ms": 12800, "source_ms": 12800, "status": "ready"}]
        file.write_text(json.dumps(project))
        plain = go("words", "words", "--language", "en-US").lower()
        assert "country" in plain and "fellow" in plain, plain
        kept, = (file.parent / "renders").glob("words-*.json")
        stamp = kept.stat().st_mtime_ns
        words = json.loads(kept.read_text(encoding="utf8"))["words"]
        assert len(words) >= 18 and all(0 <= start < end and word.strip() for start, end, word in words), words
        assert any(right[0] - left[1] >= 1750 for left, right in zip(words, words[1:])), words
        edits = go("words", "words", "--language", "en-US", "--cut", "my fellow", "--no-pauses", "--captions")
        assert "Long pauses shortened: 1" in edits, edits
        assert stamp == kept.stat().st_mtime_ns
        project = json.loads(file.read_text())
        assert 7000 < sum(s["duration_ms"] for s in project["shots"]) < 11000, project["shots"]
        cues = [c for layer in project["layers"] if layer["type"] == "group" for c in layer["layers"]]
        said = " ".join(c["text"] for c in cues).lower()
        assert "fellow" not in said and "country" in said and all(c["wordTimes"] for c in cues), said
        go("assemble", "words")
        master = next((file.parent / "exports").glob("*.mp4"))
        go("init", "check", "Check")
        check = home / "w/projects/check/project.json"
        copy = json.loads(check.read_text())
        duration = sum(s["duration_ms"] for s in project["shots"])
        copy["shots"] = [{"id": "one", "name": "Export", "kind": "media", "video_path": master.as_posix(),
                          "duration_ms": duration, "source_ms": duration, "status": "ready"}]
        check.write_text(json.dumps(copy))
        speech = go("words", "check", "--language", "en-US").lower()
        assert "country" in speech and "fellow" not in speech, speech
        print("Words passed with local speech, cached timestamps, pause removal, captions and a cut heard in the export.")


if __name__ == "__main__":
    main()
