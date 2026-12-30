"""Run python3 tests/test_film_host.py after building Crimson.

Use a local renderer stand-in to check the desktop launch contract without a GPU.
Real compute, picture and timing checks belong to the packaged renderer tests.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from stand_in import EXE, stand_in
from test_story_length import cli, environment
from test_studio import BINARY


def record(path, args):
    if "--params" in args:
        print('{"params":[{"name":"film"}]}')
        return
    # Stop after accepting the request. Even a failed take must clean up its file.
    params = Path(args[args.index("--params-json") + 1])
    path.write_text(json.dumps({
        "file": str(params),
        "film": json.loads(params.read_bytes())["film"],
        "path": os.environ["PATH"],
        "trace": os.environ.get("BLOODSHOT_TRACE"),
        "settings": str(Path(os.environ["BLOODSHOT_PARAMS"]).resolve()),
    }), encoding="utf-8")
    sys.exit(17)


def check(home):
    share = home / "Crimson Test" / "share"
    film = share / "bridges" / "bloodshot" / ("crimson_studio" + EXE)
    ffmpeg = share / "bridges" / "ffmpeg" / ("ffmpeg" + EXE)
    for program in (film, ffmpeg):
        program.parent.mkdir(parents=True)
    result = home / "request.json"
    stand_in(home, "renderer", __file__, "--record", result).rename(film)
    stand_in(home, "encoder", __file__, "--encoders").rename(ffmpeg)
    env = dict(environment(home), CRIMSON_ROOT=str(share), BLOODSHOT_TRACE="wgpu")

    def doctor(**changes):
        return json.loads(cli({**env, **changes}, "doctor", "--json"))["tools"]["bloodshot"]

    ready = doctor()
    assert ready["available"] and Path(ready["path"]).samefile(film), ready
    assert not doctor(CRIMSON_BLOODSHOT_BIN=str(ffmpeg))["available"]
    broken = stand_in(home, "unloadable", __file__, "--missing-library")
    report = doctor(CRIMSON_BLOODSHOT_BIN=str(broken))
    assert not report["available"] and "missing renderer library" in report["detail"], report
    override = home / ("other film" + EXE)
    shutil.copy2(film, override)
    assert Path(doctor(CRIMSON_BLOODSHOT_BIN=str(override))["path"]).samefile(override)
    assert not doctor(CRIMSON_BLOODSHOT_BIN=override.name)["available"]
    assert not doctor(CRIMSON_BLOODSHOT_BIN=str(home / "missing"))["available"]
    if sys.platform != "darwin":
        # An executable with no H.264 support cannot finish Film output.
        broken_dir = home / "Incomplete encoder"
        broken_dir.mkdir()
        small = broken_dir / ffmpeg.name
        shutil.copy2(broken, small)
        report = doctor(FFMPEG_BIN=str(small))
        assert not report["available"] and "H.264" in report["detail"], report
    if os.name == "nt":
        # --params can load before the GPU or media libraries are resolved.
        (share / "VERSION").write_text("2.1.0\n", encoding="utf-8")
        report = doctor()
        assert not report["available"] and "wgpu_native.dll" in report["detail"], report
        assert doctor(CRIMSON_BLOODSHOT_BIN=str(override))["available"]
        (film.parent / "wgpu_native.dll").write_bytes(b"gpu")
        report = doctor()
        assert not report["available"] and "avcodec-" in report["detail"], report
        for lib in ("avcodec-62", "avformat-62", "avutil-60", "swscale-9"):
            (film.parent / (lib + ".dll")).write_bytes(b"media")
        assert doctor()["available"]

    cli(env, "init", "Cast", "--id", "reel", "--empty", "--fps", "24", "--size", "320x180")
    demo = json.loads(cli(env, "film", "reel", "--demo"))
    # A valid take longer than the Windows command line even before quote escaping.
    actors = [dict(demo["actors"][0], id=f"Pip{i}") for i in range(6)]
    tracks = [dict(id=actor["id"], keys=[
        dict(t=t / 64, at=[i - 2.5, 0.0, 0.0], pose="wave", face="happy", yaw=0.0, weight=1.0)
        for t in range(64)]) for i, actor in enumerate(actors)]
    first = demo["shots"][0]
    first["film"]["actors"] = tracks
    scene = home / "six actors.json"
    scene.write_text(json.dumps(dict(sets=demo["sets"], actors=actors, shots=[first])), encoding="utf-8")
    cli(env, "film", "reel", "--apply", scene)
    # The Windows host changes cwd before launch. Keep a relative override
    # pointing at the original file, even with a namesake beside the encoder.
    settings = home / "studio settings.json"
    settings.write_text('{"exposure":1}', encoding="utf-8")
    (ffmpeg.parent / settings.name).write_text('{"exposure":2}', encoding="utf-8")
    env["BLOODSHOT_PARAMS"] = settings.name
    render = ["render", "reel", "--shot", first["id"], "--budget", "0"]
    cli(env, *render, success=False)
    call = json.loads(result.read_bytes())
    assert not Path(call["file"]).exists()
    assert Path(call["settings"]).samefile(settings)
    assert len(call["film"]) > 32767 and call["trace"] == "wgpu"
    assert json.loads(call["film"])["actors"] == [dict(**actor, keys=track["keys"]) for actor, track in zip(actors, tracks)]
    if sys.platform != "darwin":
        assert Path(call["path"].split(os.pathsep)[0]).samefile(ffmpeg.parent)
        result.unlink()
        alternate = home / "Other encoder" / ffmpeg.name
        alternate.parent.mkdir()
        shutil.copy2(ffmpeg, alternate)
        cli(dict(env, FFMPEG_BIN=str(alternate.relative_to(home))), *render, success=False)
        call = json.loads(result.read_bytes())
        selected = Path(call["path"].split(os.pathsep)[0])
        assert selected.is_absolute() and selected.samefile(alternate.parent), selected
        assert Path(call["settings"]).samefile(settings)

    # A valid override and the default encoder coexist. A host that launches
    # "ffmpeg" by name would silently run the second one instead of ffmpeg-8.
    result.unlink()
    custom = ffmpeg.with_name("ffmpeg-8" + EXE)
    shutil.copy2(ffmpeg, custom)
    readiness = doctor(FFMPEG_BIN=str(custom))
    rejected = subprocess.run([BINARY, *render, "--workspace", env["CRIMSON_HOME"]],
                              env=dict(env, FFMPEG_BIN=str(custom)), cwd=home, capture_output=True, timeout=60)
    assert rejected.returncode != 0
    if sys.platform == "darwin":
        # The native encoder never searches for a literal ffmpeg.
        assert readiness["available"] and result.exists(), readiness
    else:
        assert not readiness["available"] and "FFMPEG_BIN" in readiness["detail"], readiness
        error = rejected.stdout + rejected.stderr
        assert b"FFMPEG_BIN" in error and ffmpeg.name.encode() in error, error[-900:]
        assert not result.exists(), "renderer started with an ambiguous encoder"
    print("Film host passed. Trusted lookup, encoder selection, large take, child environment and cleanup.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--missing-library"]:
        print("missing renderer library", file=sys.stderr)
        sys.exit(127)
    elif sys.argv[1:2] == ["--record"]:
        record(Path(sys.argv[2]), sys.argv[3:])
    elif sys.argv[1:2] == ["--encoders"]:
        print(" V..... libx264 H.264")
    else:
        with tempfile.TemporaryDirectory(prefix="Crimson Film ") as folder:
            check(Path(folder).resolve())
