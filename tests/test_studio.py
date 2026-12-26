#!/usr/bin/env python3
"""Run after building Crimson with python3 tests/test_studio.py.

Exercise the command line and the loopback Web Studio API with synthetic media.
Set CRIMSON_BIN to test a packaged build. Requires FFmpeg with libx264.
"""
import base64
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import random
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
BINARY = Path(os.environ.get("CRIMSON_BIN", ROOT / "bin" / "crimson")).resolve()
HOST = "127.0.0.1"
BASE = "/api/projects/reel"
WIDTH, HEIGHT, FRAMES = 1536, 1024, 6
MIB = 1024 * 1024


def run(env, *args, data=None, success=True):
    result = subprocess.run(args, input=data, capture_output=True, timeout=120, cwd=env["HOME"], env=env)
    assert (result.returncode == 0) == success, (args, result.returncode, result.stdout[:500], result.stderr[:500])
    return result.stdout


@contextmanager
def studio(env, binary=BINARY):
    # No --open. Wait for this subprocess to announce the exact bind before use.
    with socket.socket() as s:
        s.bind((HOST, 0))
        port = s.getsockname()[1]
    log = Path(env["HOME"]) / "studio.log"
    with log.open("wb") as out:
        server = subprocess.Popen([binary, "studio", "--port", str(port)], env=env, cwd=env["HOME"],
                                  stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 15
            while True:
                if server.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError(f"Studio failed to start ({server.poll()}): {log.read_text()}")
                if f"Web Studio listening on http://{HOST}:{port}" in log.read_text():
                    try:
                        with socket.create_connection((HOST, port), timeout=1):
                            break
                    except ConnectionRefusedError:
                        pass
                time.sleep(.05)

            def request(method, path, body=None, *, status=200, headers=None, raw=False):
                fields = {"Content-Type": "application/json", **(headers or {})}
                payload = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
                connection = HTTPConnection(HOST, port, timeout=120)
                try:
                    connection.request(method, path, payload, fields)
                    response = connection.getresponse()
                    data = response.read()
                    assert response.status == status, (method, path, status, response.status, data[:350])
                    if raw:
                        return response.headers, data
                    return json.loads(data)
                finally:
                    connection.close()

            try:
                yield request
            except OSError as exc:
                raise RuntimeError(f"Studio request failed ({server.poll()}): {log.read_text()}") from exc
            assert server.poll() is None, log.read_text()
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


def media(request, project, file, mime):
    """Compare the complete chunked response and byte ranges spanning pull boundaries."""
    path = f"{BASE}/media/" + quote(file.relative_to(project).as_posix())
    original = file.read_bytes()
    size = len(original)
    assert size > 2 * MIB, (file, size)
    headers, body = request("GET", path, raw=True)
    assert headers["Transfer-Encoding"] == "chunked" and headers["Accept-Ranges"] == "bytes", headers
    assert headers.get_content_type() == mime and headers["Cache-Control"] == "no-store"
    assert headers["Content-Security-Policy"] == "sandbox" and headers["X-Content-Type-Options"] == "nosniff"
    assert body == original, (file, len(body), size)
    for spec, start, end in [("0-0", 0, 1), ("131069-262145", 131069, 262146),
                             ("-753", size - 753, size), (f"{size-35}-", size - 35, size),
                             (f"{size-2}-{size+99}", size - 2, size), ("0-", 0, min(size, 4 * MIB))]:
        head, data = request("GET", path, status=206, headers={"Range": "bytes=" + spec}, raw=True)
        assert head["Content-Range"] == f"bytes {start}-{end-1}/{size}", head
        assert head.get_content_type() == mime and data == original[start:end], (file, spec, len(data))
    for spec in ["-0", "20-10", f"{size}-", "wrong", "0-1,4-5"]:
        head, _ = request("GET", path, status=416, headers={"Range": "bytes=" + spec}, raw=True)
        assert head["Content-Range"] == f"bytes */{size}", head


def check_red(env, image):
    center = run(env, "ffmpeg", "-v", "error", "-i", "-", "-frames:v", "1", "-vf", "crop=4:4",
                 "-pix_fmt", "rgb24", "-f", "rawvideo", "-", data=image)
    assert len(center) == 48 and min(center[::3]) > 210 and max(center[1::3] + center[2::3]) < 50, center


def verify(tmp):
    # Keep real credentials, settings, package files and project media outside the test.
    home, repo = tmp / "Fixture.crimson", tmp / "resources"
    env = {"HOME": str(tmp), "PATH": os.environ["PATH"], "TMPDIR": str(tmp),
           "CRIMSON_ROOT": str(repo), "CRIMSON_HOME": str(home)}
    env.update({name: os.environ[name] for name in ("SYSTEMROOT", "TEMP", "USERPROFILE", "LOCALAPPDATA") if name in os.environ})  # Windows
    shutil.copytree(ROOT / "web", repo / "web")
    size = f"{WIDTH}x{HEIGHT}"
    run(env, BINARY, "init", "Test reel", "--id", "reel", "--size", size, "--fps", "30")
    project = home / "projects" / "reel"
    manifest = project / "project.json"
    footage = project / "assets" / "Noise and grain.mp4"
    # Random detail keeps both the encoded movie and individual PNGs above the
    # 2 MiB streaming threshold. Six frames keep the test quick.
    noise = random.Random(4310).randbytes(WIDTH * HEIGHT * 3 // 2 * FRAMES)
    run(env, "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", size,
        "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-qp", "10", footage, data=noise)
    red = run(env, "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1",
              "-c:v", "png", "-f", "image2pipe", "-")
    with studio(env) as request:
        for resource in ["motion/model.js", "output/output.js"]:
            _, script = request("GET", "/" + resource, raw=True)
            assert script == (repo / "web" / resource).read_bytes()
        samples = list((repo / "web/surfaces").glob("*.png"))
        assert len(samples) >= 8
        for image in samples:
            headers, data = request("GET", "/surfaces/" + image.name, raw=True)
            assert headers["Content-Type"] == "image/png" and data == image.read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[16:24] == bytes.fromhex("0000010000000060")
        request("GET", "/surfaces/app.js", status=404)
        request("GET", "/surfaces/scan-missing.png", status=404)
        data = request("GET", BASE)["project"]
        data["shots"] = [{"id": "noise", "kind": "media", "name": "Grain", "video_path": footage.as_posix(),
                          "duration_ms": 200, "status": "ready"}]
        updated = request("PUT", BASE, data)
        assert updated["timeline"]["total_frames"] == FRAMES
        estimate = request("GET", BASE + "/estimate")
        assert estimate == {"unmade": 0, "cents": 0, "silent": 0, "variable": False, "making": ""}, estimate
        upload = request("POST", BASE + "/motion-image", {"png": base64.b64encode(red).decode()})
        logo = Path(upload["path"])
        assert logo.parent == project / "assets" and logo.read_bytes() == red
        layers = [{"id": "logo", "type": "image", "path": logo.as_posix(), "x": 50, "y": 50, "width": 15, "height": 15,
                   "start_ms": 0, "duration_ms": 200}]
        motion = {"fit": "fill", "keyframes": [{"property": "scale", "time": 0, "value": 100, "easing": "easeInOut"},
                                              {"property": "scale", "time": 200, "value": 110}]}
        frame = {"shotId": "noise", "width": 384, "height": 256, "localMS": 100, "timeMS": 100,
                 "layers": layers, "motion": motion}
        preview = request("POST", BASE + "/preview", frame)
        assert preview["sourceWidth"] == WIDTH and preview["sourceHeight"] == HEIGHT and not preview["note"]
        header, jpeg = preview["dataURL"].split(",")
        assert header == "data:image/jpeg;base64"
        check_red(env, base64.b64decode(jpeg, validate=True))
        assert not request("GET", BASE)["project"]["layers"], "preview persisted an unsaved edit"

        patch = tmp / "motion.json"
        patch.write_text(json.dumps({"motions": {"noise": motion}, "layers": layers}))
        run(env, BINARY, "motion", "reel", "--file", patch)
        saved = request("GET", BASE)["project"]
        assert saved["layers"] == layers and saved["shots"][0]["motion"] == motion
        assert saved["shots"][0]["video_path"] == footage.as_posix()
        assert json.loads(manifest.read_text())["layers"][0]["path"] == "assets/" + logo.name
        # Preview is separate from delivery. Reassembling identical footage
        # must not rewrite its source, a prior export or the saved edit.
        keep = manifest.read_bytes()
        result = request("POST", BASE + "/preview-film", {})
        assert result["ok"] and result["master_mp4"].endswith("reel-local-preview.mp4")
        film = Path(result["master_mp4"])
        assert film.is_file() and manifest.read_bytes() == keep
        video = json.loads(run(env, "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", film))["streams"][0]
        assert (video["width"], video["height"], int(video["nb_frames"])) == (640, 426, FRAMES)
        assert b"reel-local-preview.mp4" in run(env, BINARY, "preview-film", "reel")
        assert manifest.read_bytes() == keep

        deliveries = [{"codec": "prores422hq"}, {"codec": "png"}]
        job = request("POST", BASE + "/assemble", {"make": False, "deliveries": deliveries})
        assert job["ok"] and job["project"]["exports"]["files"] == request("GET", BASE)["project"]["exports"]["files"]
        movie, first = map(Path, job["project"]["exports"]["files"])
        assert Path(job["master_mp4"]) == movie and movie.suffix == ".mov"
        assert first.name == "frame-0000001.png" and len(list(first.parent.glob("frame-*.png"))) == FRAMES
        check_red(env, first.read_bytes())
        media(request, project, footage, "video/mp4")
        media(request, project, movie, "video/quicktime")
        media(request, project, first, "image/png")

        # Even when a silent output comes first, a missing linked voice must
        # stop the whole batch before any project writes or replacement renders.
        clean = request("GET", BASE)["project"]
        missing = {"id": "line", "name": "Interview", "track": "voice", "duration_ms": 150,
                   "path": (project / "assets" / "offline.wav").as_posix()}
        request("PUT", BASE, {**clean, "audio_clips": [missing]})
        files = (manifest, movie, first)
        intact = [(path.stat().st_mtime_ns, path.read_bytes()) for path in files]
        for make in [False, True]:
            error = request("POST", BASE + "/assemble", {"make": make, "deliveries": deliveries[::-1]}, status=409)
            assert "missing_audio" in str(error) and "Interview" in str(error), error
            assert [(path.stat().st_mtime_ns, path.read_bytes()) for path in files] == intact
        request("PUT", BASE, {**request("GET", BASE)["project"], "audio_clips": clean["audio_clips"]})

        before = manifest.read_bytes()
        patch.write_text(json.dumps({"motions": {"unknown": motion}, "layers": []}))
        run(env, BINARY, "motion", "reel", "--file", patch, success=False)
        request("POST", "/api/projects", {"id": "another", "name": "Other"}, status=409)
        assert [p["id"] for p in request("GET", "/api/projects")["projects"]] == ["reel"]
        request("POST", BASE + "/motion-image", b"invalid", headers={"Content-Type": "multipart/form-data"}, status=415)
        request("POST", BASE + "/preview", {**frame, "shotId": "missing"}, status=404)
        request("PUT", BASE, b"{", status=400)
        request("GET", BASE + "/media/logs/diagnostics.txt", status=403)
        request("GET", f"{BASE}/media/exports/{first.parent.name}/other.png", status=400)
        request("POST", BASE + "/assemble", {"deliveries": [{"codec": "png", "color": "pq"}]}, status=400)
        request("POST", BASE + "/motion-image", {"png": "invalid"}, status=400)
        request("POST", BASE + "/preview", {**frame, "layers": [{"type": "image", "path": str(patch)}]}, status=400)
        assert manifest.read_bytes() == before, "invalid input changed a saved project"
        assert request("GET", BASE)["project"]["layers"] == layers

        # A form that knows nothing about the cast keeps it.
        request("PUT", BASE, {**request("GET", BASE)["project"], "cast": [{"name": "Rosa", "look": "About 70."}]})
        clip = request("POST", BASE + "/shots", {"kind": "gemini_veo", "cast": ["rosa"], "dialogue": "Rosa: Hello."}, status=201)["project"]["shots"][-1]
        path = f"{BASE}/shots/{clip['id']}"
        clip = request("PUT", path, {"kind": "gemini_veo", "prompt": "Rosa reads."})["project"]["shots"][-1]
        assert clip["cast"] == ["Rosa"] and clip["dialogue"] == "Rosa: Hello." and clip["prompt"] == "Rosa reads.", clip
        request("PUT", path, {**clip, "cast": ["Nobody"]}, status=400)
        clip = request("PUT", path, {**clip, "cast": [], "dialogue": ""})["project"]["shots"][-1]
        assert not clip["cast"] and not clip["dialogue"]
        assert request("GET", BASE + "/estimate")["making"] == "Making it costs about 21¢."


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="crimson-studio-") as scratch:
        verify(Path(scratch).resolve())
    print("CLI + Web Studio passed. Project, preview, batch, movie and PNG streams, ranges and invalid inputs.")
