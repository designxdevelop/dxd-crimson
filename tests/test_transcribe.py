"""Offline captions CLI smoke. All video, audio and subtitles are synthetic.

Run after building bin/crimson. No usable credential, Keychain lookup, HTTP,
or real project is needed. Paid actions hit local validation errors only.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


CRIMSON = Path(os.environ.get("CRIMSON_BIN", Path(__file__).resolve().parents[1] / "bin" / "crimson")).resolve()


def main():
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg and Path(ffmpeg).with_name("ffprobe").is_file(), "Install FFmpeg and ffprobe"
    with tempfile.TemporaryDirectory(prefix="crimson captions test ") as tmp:
        home = Path(tmp).resolve()
        env = {
            "HOME": str(home), "CRIMSON_HOME": str(home), "PATH": "/usr/bin:/bin",
            "FFMPEG_BIN": ffmpeg,
            # Reject a credential containing spaces even if local validation regresses.
            "OPENCODE_API_KEY": "synthetic invalid key",
        }

        def crimson(*args, error=None):
            result = subprocess.run(
                [str(CRIMSON), *args], cwd=home, env=env, capture_output=True, text=True, timeout=15,
            )
            output = result.stdout + result.stderr
            assert "synthetic invalid key" not in output
            if error:
                assert result.returncode != 0 and error.lower() in output.lower(), (args, output)
            else:
                assert result.returncode == 0, (args, output)
            return result.stdout.strip()

        crimson("init", "Captions", "--id", "test")
        crimson("shot", "add", "test", "--name", "Demo", "--kind", "title_card", "--duration-ms", "2000")
        crimson("provider", "test", "--caption-model", "whisper-large-v3")
        project = home / "projects" / "test" / "project.json"
        data = json.loads(project.read_text())
        assert data["provider"]["zen_caption_model"] == "whisper-large-v3"
        # Trim out the starter storyboard so the edit matches our two-second export.
        data["shots"] = [data["shots"][-1]]
        assert data["shots"][0]["duration_ms"] == 2000
        project.write_text(json.dumps(data))
        exports = project.parent / "exports"
        exports.mkdir(exist_ok=True)
        source = home / "Example captions.srt"
        source.write_bytes((
            "1\r\n00:00:00,050 --> 00:00:00,940\r\nOpening line\r\nSecond line\r\n\r\n"
            "2\r\n00:00:01,010 --> 00:00:03,000\r\nCut to Zürich 🍐\r\n"
        ).encode())
        original = source.read_bytes()
        command = ("captions", "test")
        crimson(*command, "--transcribe", error="Export")
        crimson(*command, "--import", str(source), "--transcribe", error="either")
        crimson(*command, "--layers", error="--layers")
        assert json.loads(project.read_text()) == data
        simple = Path(crimson(*command, "--import", str(source)))
        assert simple.parent == exports and source.read_bytes() == original
        normalized = simple.read_text()
        assert "Opening line\nSecond line" in normalized and "Cut to Zürich 🍐" in normalized
        assert "00:00:01,010 --> 00:00:02,000" in normalized
        assert not json.loads(project.read_text()).get("layers")
        grouped = Path(crimson(*command, "--import", str(source), "--layers"))
        assert grouped.read_text() == normalized
        saved = json.loads(project.read_text())
        assert saved["exports"]["subtitles"] == str(grouped)
        group = saved["layers"][-1]
        assert group["type"] == "group" and len(group["layers"]) == 2
        first, second = group["layers"]
        assert first["type"] == "caption" and (first["start_ms"], first["duration_ms"]) == (50, 890)
        assert (second["start_ms"], second["duration_ms"]) == (1010, 990)
        assert Path(crimson(*command)).read_text() == normalized

        # Stand in for the exporter, without launching a GUI or encoding user media.
        for audio, reason in ((False, "no audio"), (True, "silent")):
            movie = exports / ("silent.mp4" if audio else "mute.mov")
            generate = [
                ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-n", "-f", "lavfi", "-i",
                "color=size=64x64:d=2",
            ]
            if audio:
                generate.extend(["-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono:d=2", "-c:a", "aac"])
            generate.extend(["-c:v", "mpeg4", str(movie)])
            subprocess.run(generate, env=env, check=True, timeout=20)
            saved = json.loads(project.read_text())
            saved["exports"]["master_mp4"] = str(movie)
            project.write_text(json.dumps(saved))
            before = {p.name for p in exports.iterdir()}
            crimson(*command, "--transcribe", "--layers", error=reason)
            assert {p.name for p in exports.iterdir()} == before
            assert json.loads(project.read_text()) == saved
        assert source.read_bytes() == original
    print("Offline captions CLI smoke passed")


if __name__ == "__main__":
    main()
