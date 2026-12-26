"""Render a real shot through the editor job and exercise its frame stream."""
import base64
import json
import os
from pathlib import Path
import subprocess
import sys


def check_monitor(binary, env, manifest, count):
    before = manifest.read_bytes()
    project = json.loads(before)
    first = project["shots"][0]
    assert first["kind"] in ("baku_3d", "bloodshot_3d") and not first.get("image_path")
    assert not first.get("script_path")
    spec = dict(kind="shot", preview=False, target=first["id"], monitor=True, root=env["CRIMSON_HOME"],
                repo_root=env["CRIMSON_ROOT"], project=project)

    def cmd(*args, data=None):
        return subprocess.run([binary, *args], input=data, cwd=manifest.parent, env=env, capture_output=True,
                              check=True, timeout=240).stdout
    lines = cmd("job", data=json.dumps(spec).encode()).splitlines(keepends=True)
    events = [(i, json.loads(line[1:])) for i, line in enumerate(lines) if line.startswith(b"@{")]
    last = events[-1][1]
    assert last["done"] and not last["error"] and last["shot"]["video_path"]
    assert manifest.read_bytes() == before, "only the editor may save a result"
    samples = [(i, event["sample"]) for i, event in events if event.get("sample")]
    assert samples and samples[0][1]["number"] == 1
    previous = 0
    for _, sample in samples:
        assert previous < sample["number"] < count and sample["count"] == count
        previous = sample["number"]
        jpeg = base64.b64decode(sample["jpeg"], validate=True)
        assert jpeg.startswith(b"\xff\xd8") and jpeg.endswith(b"\xff\xd9") and len(jpeg) <= 262144
    assert not list((manifest.parent / "renders").rglob("*-proof.jpg"))
    assert "sample" not in last["shot"]
    if sys.platform == "darwin" or os.getenv("CRIMSON_TEST_WINDOW") == "1":
        prefix = manifest.parent / "progress.ndjson"
        prefix.write_bytes(b"".join(lines[:samples[0][0] + 1]))
        photo = manifest.parent / "proof.png"
        cmd("app", manifest.parent, "--headless-render", photo, "--size", "900x720", "--job-log", prefix)
        assert photo.read_bytes().startswith(b"\x89PNG")
        assert manifest.read_bytes() == before
    return Path(last["shot"]["video_path"])
