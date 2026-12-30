"""Exercise the packaged studio renderer without a compiler or provider key.

Set CRIMSON_BIN to a packaged CLI, then run python3 tests/test_bloodshot.py.
"""
import json
import os
from pathlib import Path
import shutil
import tempfile

from test_story_length import cli, environment, manifest
from test_studio import run


def tool(env, name):
    # Windows CreateProcess does not use the child's PATH to find its executable.
    program = shutil.which(name, path=env["PATH"])
    assert program, name
    return program


def check(env, path, width, height, frames):
    stream = json.loads(run(env, tool(env, "ffprobe"), "-v", "error", "-count_frames", "-select_streams", "v:0",
                            "-show_entries", "stream=width,height,nb_read_frames", "-of", "json", path))["streams"][0]
    assert (stream["width"], stream["height"], int(stream["nb_read_frames"])) == (width, height, frames), stream
    pixels = run(env, tool(env, "ffmpeg"), "-v", "error", "-i", path, "-vf", "scale=128:72,format=gray",
                 "-frames:v", "1", "-f", "rawvideo", "-")
    assert len(pixels) == 128 * 72 and max(pixels) - min(pixels) > 40, path


def studio_tools(env):
    # Look up the film and the title-card bridge relative to the application, never the checkout or cwd.
    env.pop("CRIMSON_ROOT", None)
    tools = json.loads(cli(env, "doctor", "--json"))["tools"]
    assert tools["bloodshot"]["available"], tools["bloodshot"]
    assert tools["ffmpeg"]["available"], tools["ffmpeg"]
    env["PATH"] = str(Path(tools["ffmpeg"]["path"]).parent) + os.pathsep + env["PATH"]
    return Path(tools["bloodshot"]["path"]).parents[2]


def smoke(home):
    env = environment(home)
    studio_tools(env)
    cli(env, "init", "Studio", "--id", "reel", "--size", "640x360", "--fps", "24")
    file = manifest(env)
    pic = file.parent / "assets" / "crimson #4 = screen.png"
    run(env, tool(env, "ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180", "-frames:v", "1", pic)
    cases = [
        ("product", "product_turntable", "--shape", "vessel", "--headline", "An object", "--orbit", "-60"),
        ("type", "title_monolith", "--headline", "Crimson"),
        ("display", "device_showcase", "--image", str(pic)),
    ]
    for shot, template, *flags in cases:
        cli(env, "shot", "add", "reel", "--id", shot, "--name", shot, "--kind", "bloodshot_3d",
            "--template", template, "--duration-ms", "1000", "--samples", "3", *flags)
        for draft in (True, False):
            cli(env, "render", "reel", "--shot", shot, "--budget", "0", *(["--preview"] if draft else []))
            saved = json.loads(file.read_text())["shots"][-1]
            assert saved["kind"] == "bloodshot_3d" and saved["render_key"].endswith("-draft") == draft
            check(env, file.parent / saved["video_path"], 640, 360, 8 if draft else 24)
    prior = file.read_bytes()
    cli(env, "shot", "add", "reel", "--name", "Unsupported", "--kind", "bloodshot_3d",
        "--template", "world", success=False)
    assert file.read_bytes() == prior
    print("Bloodshot passed. Product and overlay, lettering, screen artwork, draft and final frames, invalid scene rollback.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson studio ") as tmp:
        smoke(Path(tmp).resolve())
