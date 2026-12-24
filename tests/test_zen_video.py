"""Exercise all four Zen video transports with a local curl double.

Run with python3 tests/test_zen_video.py. No Crimson app, network request or
Keychain lookup. The temporary package changes only the external executables,
so no endpoint override or test switch ships in the app.
"""
import base64
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import traceback

ROOT = Path(__file__).resolve().parents[1]
KEY = "oc_synthetic_video_credential"
BASE = "https://opencode.ai/inference"
GOOGLE = BASE + "/google/v1beta/interactions"
ROUTER = BASE + "/openrouter/api/v1/videos"
XAI = BASE + "/xai/v1/videos"
MM = BASE + "/minimax/v2/video_generation"
MM_POLL = BASE + "/minimax/v2/query/video_generation"
ID = "v1_TestJob-42"
CONTENT = f"{ROUTER}/{ID}/content?index=0"
GROK_CDN = "https://vidgen.x.ai/xai-vidgen-bucket/clip.mp4?signature=should-stay-private"
MM_CDN = "https://video-product.cdn.minimax.io/inference_output/job/out.mp4?signature=should-stay-private"
VIDEO = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2\x00\x00\x00\x08mdat"
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=")
FRAME = base64.b64encode(PNG).decode()
URI = "data:image/png;base64," + FRAME


def mock_curl(work, args):
    """Only the fixture process calls this function. It has an empty environment."""
    assert KEY not in repr(args) and "OPENCODE_API_KEY" not in os.environ
    assert "should-stay-private" not in repr(args)
    assert "-L" not in args and "--location" not in args and "--location-trusted" not in args
    assert args[0] == "-q" and "--globoff" in args and args[args.index("--proto") + 1] == "=https"
    lines = [line.split(" = ", 1) for line in sys.stdin.read().splitlines()]
    fields = {name: json.loads(value) for name, value in lines}
    url = args[args.index("--url") + 1] if "--url" in args else fields["url"]
    if url in (GROK_CDN, MM_CDN):
        assert set(fields) == {"url"} and KEY not in repr(lines)
    else:
        assert fields["header"] == f"Authorization: Bearer {KEY}"
    assert "should-stay-private" not in url or url in (GROK_CDN, MM_CDN)
    state_file = work / "state.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    status = 200
    if "json" in fields:
        body = json.loads("".join(json.loads(value) for name, value in lines if name == "json"))
        model = body["model"]
        assert KEY not in repr(body)
        if url == GOOGLE:
            assert model == "gemini-omni-1.2-flash"
            assert body["response_format"] == {"type": "video", "duration": "5s", "resolution": "720p", "aspect_ratio": "9:16"}
            assert body["input"][0] == {"type": "image", "mime_type": "image/png", "data": FRAME}
            assert body["generation_config"]["video_config"]["task"] == "image_to_video"
            prompt = body["input"][1]["text"]
            answer = {"id": ID, "status": "in_progress"}
            poll = GOOGLE
        elif url == MM:
            assert model == "minimax-h3-highspeed"
            assert body["duration"] == 5 and body["ratio"] == "3:4" and body["resolution"] == "768P"
            assert body["content"][0] == {"type": "image_url", "image_url": {"url": URI}, "role": "first_frame"}
            prompt = body["content"][1]["text"]
            answer = {"task_id": ID}
            poll = MM_POLL
        elif url == XAI + "/generations":
            assert model == "grok-imagine-video-1.5"
            assert body["duration"] == 5 and body["resolution"] == "720p"
            assert body["image"] == {"url": URI}
            prompt = body["prompt"]
            answer = {"request_id": ID}
            poll = XAI
        else:
            assert url == ROUTER and model in ("veo-3.1", "seedance-2.5-flash")
            prompt = body["prompt"]
            if model == "veo-3.1":
                assert body["frame_images"] == [{"type": "image_url", "frame_type": "first_frame", "image_url": {"url": URI}}]
                assert body["duration"] == 6 and body["aspect_ratio"] == "9:16"
            else:
                assert "frame_images" not in body and body["duration"] == 5
            answer = {"id": ID, "status": "pending"}
            poll = ROUTER
        state = {"poll": poll, "prompt": prompt, "polls": 0, "downloads": 0}
        with (work / "created").open("a") as log:
            log.write(model + "\n")
    elif "--output" in args:
        assert url == {MM_POLL: MM_CDN, XAI: GROK_CDN, ROUTER: CONTENT}[state["poll"]]
        target = Path(args[args.index("--output") + 1])
        assert target.parent == work and target.suffix == ".part"
        state["downloads"] += 1
        if state["prompt"] == "redirect":
            status = 302
        elif url == CONTENT and state["downloads"] == 1:
            status = 404
        target.write_bytes(VIDEO if status == 200 and state["prompt"] != "bad movie" else b"<html>Not a movie</html>")
        state_file.write_text(json.dumps(state))
        sys.stdout.write(str(status))
        return
    else:
        assert url == state["poll"] + "/" + ID
        state["polls"] += 1
        if state["prompt"] == "failed":
            answer = {"status": "failed", "error": "sensitive upstream details"}
        elif state["polls"] == 1:
            answer = {"status": "in_progress"}
        elif state["poll"] == GOOGLE:
            video = {"type": "video", "mime_type": "video/mp4", "data": base64.b64encode(VIDEO).decode()}
            answer = {"status": "completed", "steps": [{"type": "model_output", "content": [video]}]}
        elif state["poll"] == MM_POLL:
            answer = {"task": {"status": "succeeded", "content": {"url": MM_CDN}}}
        elif state["poll"] == XAI:
            answer = {"status": "done", "video": {"url": GROK_CDN, "respect_moderation": True}}
        else:
            answer = {"status": "completed", "unsigned_urls": [CONTENT], "usage": {"cost": 0}}
    state_file.write_text(json.dumps(state))
    sys.stdout.write(json.dumps(answer) + "\n" + str(status))


TEST = '''namespace dxd_crimson
test "offline paid video transport fixture" {
    provide { std.sys.Host } {
        provide { std.sys.Clock.Test } {
            let dir = __DIR__
            let src = "$dir/input.png"
            let dst = "$dir/output.mp4"
            for model in ["gemini-omni-1.2-flash", "minimax-h3-highspeed", "grok-imagine-video-1.5", "veo-3.1", "seedance-2.5-flash"] {
                let image = if model == "seedance-2.5-flash" { "" } else { src.clone() }
                let log = zen_generate_video("synthetic clip", model, image, "4:5", 4001, dir, dst)?
                assert log.contains(model) && !log.contains("synthetic_video_credential")
                assert std.sys.Fs.read(dst)? == std.sys.Fs.read("$dir/movie.bin")?
            }
            let model = "veo-3.1"
            for prompt in ["failed", "redirect", "bad movie"] {
                let result = try zen_generate_video(prompt, model, src, "4:5", 4001, dir, dst)
                let .Err(e) = result else { assert false; return }
                assert !e.message.contains("sensitive") && !e.message.contains("should-stay-private")
                assert std.sys.Fs.read(dst)? == std.sys.Fs.read("$dir/movie.bin")?
            }
            assert (try zen_generate_video(" ", model, src, "4:5", 4001, dir, dst)).is_err()
            assert (try zen_generate_video("too long", model, src, "4:5", 9001, dir, dst)).is_err()
            assert (try zen_generate_video("invalid image", model, "$dir/movie.bin", "4:5", 4001, dir, dst)).is_err()
            assert (try zen_generate_video("missing image", model, "$dir/missing.png", "4:5", 4001, dir, dst)).is_err()
        }
    }
}
'''


def main():
    blood = shutil.which("blood") or str(Path.home() / ".blood" / "bin" / "blood")
    with tempfile.TemporaryDirectory(prefix="crimson zen video ") as name:
        work = Path(name).resolve()
        for part in ("src", "native", "fonts"):
            shutil.copytree(ROOT / part, work / part)
        for part in ("package.blood", "package.lock"):
            shutil.copyfile(ROOT / part, work / part)
        path = work / "curl-double"
        args = [sys.executable, str(Path(__file__).resolve()), "--mock", str(work)]
        path.write_text("#!/bin/sh\nexec " + shlex.join(args) + ' "$@"\n')
        path.chmod(0o700)
        providers = work / "src/providers.blood"
        src = providers.read_text()
        if src.count("std.sys.command(curl_bin())") != 1:
            raise RuntimeError("Provider command changed. No test will be run until the mock is updated.")
        providers.write_text(src.replace("curl_bin()", json.dumps(str(path))))
        doctor = work / "src/doctor.blood"
        doctor.write_text(doctor.read_text().replace('"/usr/bin/security"', '"/usr/bin/false"'))
        (work / "src/zen_video_fixture_tests.blood").write_text(TEST.replace("__DIR__", json.dumps(str(work))))
        (work / "input.png").write_bytes(PNG)
        (work / "movie.bin").write_bytes(VIDEO)
        env = {k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "TMPDIR", "BLOOD_HOME", "BLOOD_TOOLCHAIN", "BLOOD_CC", "CRIMSON_CLANG", "DEVELOPER_DIR")}
        env.update(OPENCODE_API_KEY=KEY, CRIMSON_HOME=str(work))
        run = subprocess.run([blood, "test", "-k", "offline paid video transport fixture", "--timeout", "90"],
                             cwd=work, env=env, capture_output=True, text=True, timeout=180)
        if (work / "failure").exists():
            raise AssertionError((work / "failure").read_text())
        if run.returncode:
            raise AssertionError((run.stdout + run.stderr).replace(KEY, "[redacted]"))
        assert len((work / "created").read_text().splitlines()) == 8, "Duplicate or unrequested paid submission"
        assert not list(work.glob("*.part")), "Partial file leaked"
    print("Zen video transport passed with four synthetic providers and no live requests.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--mock"]:
        target = Path(sys.argv[2])
        try:
            mock_curl(target, sys.argv[3:])
        except Exception:
            (target / "failure").write_text(traceback.format_exc().replace(KEY, "[redacted]"))
            sys.exit(2)
    else:
        main()
