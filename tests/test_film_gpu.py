"""Run with CRIMSON_BIN pointing at the packaged CLI.

No flags checks the isolated package without a display. --render also decodes
every frame. --hardware requires a real GPU, not just a successful GPU API call.
Use --wgpu for a software Vulkan runner. No user settings or cloud account.
--pools runs only the three fixed-camera water stills. --hardware includes them.
--dci checks a full 4096x2160 encoded frame on a capable hardware adapter.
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


def hardware_adapter(info, backend=None):
    # wgpu-native 29 uses types 1 and 2 for discrete and integrated adapters.
    assert re.search(r"\btype=[12]\b", info), info
    assert not re.search(r"llvmpipe|lavapipe|swiftshader|warp adapter|basic render", info, re.I), info
    if backend and backend.lower() != "auto":
        # Stills and DCI emit raw lines. The CLI stores the same label in render notes.
        labels = re.findall(r"(?:^compute: |wgpu \()([A-Za-z0-9]+) ", info, re.M)
        assert {name.lower() for name in labels} == {backend.lower()}, (backend, info)
        if backend.lower() == "d3d12":
            assert "compiler=dxc" in info and "compiler=fxc" not in info, info


def check_pool_pixels(frames):
    # At 192x108 these rectangles lie entirely inside the water, clear of the
    # rims and floor. Blue is on the left, orange on the right.
    assert all(len(frame) == 192 * 108 * 3 for frame in frames)
    for name, cx, sign, changed, held in (("left", 52, 1, 1, 2), ("right", 140, -1, 2, 1)):
        region = [3 * (y * 192 + x) for y in range(39, 72) for x in range(cx - 21, cx + 21)]
        luma = []
        for index, frame in enumerate(frames):
            colored = sum(sign * (frame[p + 2] - frame[p]) > 32 for p in region)
            assert colored > len(region) // 2, (name, "missing pool", index, colored)
            luma.append([(frame[p] + 2 * frame[p + 1] + frame[p + 2]) / 4 for p in region])
        delta = [a - b for a, b in zip(luma[changed], luma[0])]
        movement = sum(map(abs, delta)) / len(region)
        noise = sum(abs(a - b) for a, b in zip(luma[held], luma[0])) / len(region)
        print(f"{name} pool mean pixel change {movement:.2f}, control {noise:.2f}", flush=True)
        assert movement > max(4, 4 * noise), (name, "frozen or coupled pools", movement, noise)
        # Moving ripples redistribute highlights in both directions. Reject a
        # uniform brightness change or a handful of isolated noisy pixels.
        for direction in (-1, 1):
            assert sum(direction * d > 10 for d in delta) > len(region) // 20, (name, "missing ripples", direction)


def verify_pools(home, env, renderer, ffmpeg, hardware):
    # Keep the camera, frame and sampling seed fixed. Advance one simulation
    # clock at a time, so the other pool is a control for renderer noise.
    def pool(x, color, seed, age):
        return dict(kind="pool", at=[x, 0.23, 0], size=0.97, color=color, count=24,
                    seed=seed, age=age, speed=1, start=0, end=1)

    film = dict(set=dict(id="Studio", sky="#455A71", floor="#22272B", key="#FFFAF5", power=1, props=[]),
                actors=[], offset=0, camera=[dict(t=0, eye=[0, 4.25, -3.5], aim=[0, 0.23, 0],
                                                 lens=44, focus=0, aperture=0)])
    frames = []
    for i, (left, right) in enumerate(((0, 0), (0.21, 0), (0, 0.21))):
        film["effects"] = [pool(1.16, "#089DE7", 31, left), pool(-1.16, "#F55711", 23, right)]
        path = home / f"Pools {i}.png"
        result = subprocess.run([renderer, "--still", path, "--at", "0s", "--size", "192x108",
                                 "--fps", "24", "--set", "duration=1000ms", "--set", "samples=8",
                                 "--set", "film=" + json.dumps(film, separators=(",", ":"))],
                                capture_output=True, cwd=home, env=env, timeout=600)
        log = result.stderr.decode("utf-8", "replace")
        assert result.returncode == 0, (i, log[-1600:])
        if env.get("BLOODSHOT_TRACE") == "wgpu":
            assert "trace: wgpu " in log and "trace: CPU (" not in log, log[-1600:]
            if hardware:
                hardware_adapter(log, env.get("BLOODSHOT_WGPU_BACKEND"))
        frames.append(run(env, ffmpeg, "-v", "error", "-i", path, "-frames:v", "1",
                          "-pix_fmt", "rgb24", "-f", "rawvideo", "-"))
    check_pool_pixels(frames)
    print("Both water surfaces changed independently under the fixed camera.", flush=True)


def verify_dci(home, env, renderer, ffmpeg):
    movie = home / "DCI 4K.mp4"
    media = dict(env, PATH=str(Path(ffmpeg).parent) + os.pathsep + env["PATH"])
    result = subprocess.run([renderer, "--render", movie, "--size", "4096x2160", "--fps", "10",
                             "--set", "shape=perfume", "--set", "duration=100ms", "--set", "samples=1"],
                            capture_output=True, cwd=home, env=media, timeout=600)
    log = result.stderr.decode("utf-8", "replace")
    assert result.returncode == 0, log[-1800:]
    if media.get("BLOODSHOT_TRACE") == "wgpu":
        assert "trace: wgpu " in log and "trace: CPU (" not in log, log[-1600:]
        hardware_adapter(log, media.get("BLOODSHOT_WGPU_BACKEND"))
    check(media, movie, 4096, 2160, 1)
    print("Decoded a full 4096x2160 Film frame.", flush=True)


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
        assert (renderer.parents[2] / "scripts/portable-bloodshot-canvas.h").is_file()
    starter = home / "My scene.blood"
    run(env, BINARY, "film-code", "--starter", starter)
    assert "namespace bloodshot." in starter.read_text(encoding="utf-8")
    print("Packaged Film controls, renderer and starter found at", renderer.parent, flush=True)
    if mode is None:
        return

    if mode in ("hardware", "wgpu", "pools", "dci") and sys.platform != "darwin":
        env.update(BLOODSHOT_TRACE="wgpu", BLOODSHOT_GPU_INFO="1", CRIMSON_BLOODSHOT_FRESH="1")
        for name in ("BLOODSHOT_WGPU_BACKEND", "VK_DRIVER_FILES", "VK_ICD_FILENAMES", "XDG_RUNTIME_DIR"):
            if os.environ.get(name):
                env[name] = os.environ[name]
    if mode == "dci":
        return verify_dci(home, env, renderer, tools["ffmpeg"]["path"])
    if mode in ("hardware", "pools"):
        verify_pools(home, env, renderer, tools["ffmpeg"]["path"], mode == "hardware")
        if mode == "pools":
            return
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
                assert "wgpu (" in notes, notes
                hardware_adapter(notes, env.get("BLOODSHOT_WGPU_BACKEND"))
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
    for mode in ("render", "wgpu", "hardware", "pools", "dci"):
        options.add_argument("--" + mode, action="store_const", const=mode, dest="mode")
    with tempfile.TemporaryDirectory(prefix="Crimson GPU ") as folder:
        verify(Path(folder).resolve(), parser.parse_args().mode)
