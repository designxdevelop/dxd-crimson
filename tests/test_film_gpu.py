"""Run with CRIMSON_BIN pointing at the packaged CLI.

No flags checks the isolated package without a display. --render also decodes
every frame. --hardware requires a real GPU, not just a successful GPU API call.
Use --wgpu for a software Vulkan runner. No user settings or cloud account.
"""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from test_bloodshot import check, tool
from test_story_length import cli, environment, manifest
from test_studio import BINARY, run


def verify(home, mode):
    env = environment(home)
    del env["CRIMSON_ROOT"]
    tools = json.loads(cli(env, "doctor", "--json"))["tools"]
    for name in ("bloodshot", "ffmpeg"):
        assert tools[name]["available"], tools[name]
    renderer = Path(tools["bloodshot"]["path"])
    definitions = json.loads(run(env, renderer, "--params", "--json"))
    assert "film" in {p["name"] for p in definitions["params"]}
    assert renderer.with_name("NOTICE.txt").stat().st_size > 1000
    if sys.platform != "darwin":
        assert (renderer.parents[2] / "scripts/portable-bloodshot-pose.blood").is_file()
    starter = home / "My scene.blood"
    run(env, BINARY, "film-code", "--starter", starter)
    assert "namespace bloodshot." in starter.read_text(encoding="utf-8")
    print("Packaged Film controls, renderer and starter found at", renderer.parent, flush=True)
    if mode is None:
        return

    if mode in ("hardware", "wgpu") and sys.platform != "darwin":
        env.update(BLOODSHOT_TRACE="wgpu", BLOODSHOT_GPU_INFO="1", CRIMSON_BLOODSHOT_FRESH="1")
        for name in ("BLOODSHOT_WGPU_BACKEND", "VK_DRIVER_FILES", "VK_ICD_FILENAMES", "XDG_RUNTIME_DIR"):
            if os.environ.get(name):
                env[name] = os.environ[name]
    cli(env, "init", "Film smoke", "--id", "reel", "--empty", "--size", "320x180", "--fps", "24")
    sequence = json.loads(cli(env, "film", "reel", "--demo"))
    # Retain the same cast, several camera moves, pool, fountain and sparks.
    # Exercise the snow and fire branches as well, all in one second of film.
    for shot in sequence["shots"]:
        shot.update(samples=2, duration_ms=333)
    # Multiple pools require separate full-resolution sampled meshes. A
    # legacy single-mesh host can silently lose all but the last surface.
    wet = next(shot["film"]["effects"] for shot in sequence["shots"]
               if any(f["kind"] == "pool" for f in shot["film"]["effects"]))
    pool = next(f for f in wet if f["kind"] == "pool")
    wet.append(dict(pool, at=[-1.8, 0.2, 0.4], size=0.46, seed=103))
    for index, kind in ((0, "snow"), (2, "fire")):
        fx = deepcopy(sequence["shots"][2]["film"]["effects"][-1])
        fx.update(kind=kind, count=12, at=[0.8, 2.8 if kind == "snow" else 0.1, 0.0])
        sequence["shots"][index]["film"]["effects"].append(fx)
    spec = home / "All effects.json"
    spec.write_text(json.dumps(sequence), encoding="utf-8")
    cli(env, "film", "reel", "--apply", spec)
    # Do not put a developer's encoder in PATH. The app must locate its own.
    result = subprocess.run([BINARY, "render", "reel", "--budget", "0", "--workspace", env["CRIMSON_HOME"]],
                            capture_output=True, cwd=home, env=env, timeout=900)
    assert result.returncode == 0, (result.stdout[-700:], result.stderr[-1600:])
    path = manifest(env)
    media = dict(env, PATH=str(Path(tools["ffmpeg"]["path"]).parent) + os.pathsep + env["PATH"])
    shots = json.loads(path.read_bytes())["shots"]
    assert len(shots) == 3
    for shot in shots:
        notes = shot["render_notes"]
        print(shot["id"], notes, flush=True)
        if env.get("BLOODSHOT_TRACE") == "wgpu":
            assert "wgpu" in notes and "CPU fallback" not in notes, notes
            if mode == "hardware":
                # wgpu-native 29 uses types 1 and 2 for discrete and integrated adapters.
                assert re.search(r"wgpu \(.+type=[12]\b", notes), notes
                assert not re.search(r"llvmpipe|lavapipe|swiftshader|warp adapter|basic render", notes, re.I), notes
        movie = path.parent / shot["video_path"]
        check(media, movie, 320, 180, 8)
        pixels = run(media, tool(media, "ffmpeg"), "-v", "error", "-i", movie, "-vf", "scale=96:54,format=gray",
                     "-f", "rawvideo", "-")
        frame = 96 * 54
        assert len(pixels) == 8 * frame
        for start in range(0, len(pixels), frame):
            values = pixels[start:start + frame]
            assert max(values) - min(values) > 40, (shot["id"], "blank frame", start // frame)
        assert sum(abs(a - b) for a, b in zip(pixels[:frame], pixels[-frame:])) > frame, "Frozen " + shot["id"]
    check(media, path.parent / "exports/reel-master.mp4", 320, 180, 24)
    print("Film render passed. Three moving shots, five effects and 24 exported frames.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group()
    for mode in ("render", "wgpu", "hardware"):
        options.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    with tempfile.TemporaryDirectory(prefix="Crimson GPU ") as folder:
        verify(Path(folder).resolve(), parser.parse_args().mode)
