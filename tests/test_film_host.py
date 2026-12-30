"""Run python3 tests/test_film_host.py after building Crimson.

Use a local renderer stand-in to check the desktop launch contract without a GPU.
Real compute, picture and timing checks belong to the packaged renderer tests.
"""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

from stand_in import EXE, stand_in
from test_story_length import cli, environment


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
    cli(env, "render", "reel", "--shot", first["id"], "--budget", "0", success=False)
    call = json.loads(result.read_bytes())
    assert not Path(call["file"]).exists()
    assert len(call["film"]) > 32767 and call["trace"] == "wgpu"
    assert json.loads(call["film"])["actors"] == [dict(**actor, keys=track["keys"]) for actor, track in zip(actors, tracks)]
    if sys.platform != "darwin":
        assert Path(call["path"].split(os.pathsep)[0]).samefile(ffmpeg.parent)
    print("Film host passed. Trusted executable lookup, large take, child environment and cleanup.")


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
