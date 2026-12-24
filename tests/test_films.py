"""Make films with a cast against a local double of Gemini and count what would have been paid for.

Run with python3 tests/test_films.py. No Crimson app, network request or Keychain lookup: a temporary copy of
the program calls this file instead of curl. Needs ffmpeg.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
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
KEYS = {"GEMINI_API_KEY": "synthetic-gemini-credential", "OPENAI_API_KEY": "sk-synthetic-openai-credential", "OPENCODE_API_KEY": "oc_synthetic_credential"}
GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
ZEN = "https://opencode.ai/inference/google/v1beta/models/gemini-nano-banana-3:generateContent"
OPENAI = "https://api.openai.com/v1/images/generations"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, capture_output=True, stdin=subprocess.DEVNULL)


def mock_curl(work, args):
    """Only the program under test calls this, with an empty environment. Every call is written down."""
    os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
    lines = [line.split(" = ", 1) for line in sys.stdin.read().splitlines()]
    fields = {name: json.loads(value) for name, value in lines}
    url = args[args.index("--url") + 1] if "--url" in args else fields["url"]
    assert not any(k in repr(args) for k in KEYS.values())
    body = json.loads("".join(json.loads(value) for name, value in lines if name == "json"))
    call = {"url": url, "pictures": 0, "aspect": ""}
    status, answer = 200, {}
    if url.endswith(":generateContent"):
        call["kind"] = "picture"
        parts = body["contents"][0]["parts"]
        call["pictures"] = sum("inlineData" in p for p in parts)
        call["prompt"] = "\n".join(p.get("text", "[picture]") for p in parts)
        call["aspect"] = body["generationConfig"]["imageConfig"]["aspectRatio"]
        data = base64.b64encode((work / "picture.png").read_bytes()).decode()
        answer = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": data}}]}, "finishReason": "STOP"}]}
    elif url == OPENAI:
        call.update(kind="picture", prompt=body["prompt"])
        answer = {"data": [{"b64_json": base64.b64encode((work / "picture.png").read_bytes()).decode()}]}
    else:
        assert url == GOOGLE + "/interactions", url
        call["kind"] = body["response_format"]["type"]
        if call["kind"] == "video":
            seconds = body["response_format"]["duration"].rstrip("s")
            call.update(seconds=int(seconds), aspect=body["response_format"]["aspect_ratio"])
            parts = body["input"] if isinstance(body["input"], list) else [{"type": "text", "text": body["input"]}]
            call["pictures"] = sum(p["type"] == "image" for p in parts)
            call["prompt"] = parts[-1]["text"]
            film = work / f"film-{seconds}.mp4"
            if not film.exists():
                ffmpeg("-f", "lavfi", "-i", f"testsrc=s=320x180:r=24:d={seconds}", "-f", "lavfi", "-i", f"sine=440:d={seconds}",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", film)
            block = {"type": "video", "data": base64.b64encode(film.read_bytes()).decode()}
        else:
            call["prompt"] = body["input"] if isinstance(body["input"], str) else json.dumps(body["input"])
            block = {"type": "text", "text": (work / "answer.json").read_text()}
        answer = {"status": (work / "status").read_text() if (work / "status").exists() else "completed",
                  "steps": [{"type": "model_output", "content": [block]}], "usage": {"input_tokens": 10, "output_tokens": 20}}
    # A file named "refuse" holds words of the requests that Google turns down.
    if (work / "refuse").exists() and (work / "refuse").read_text() in call["kind"] + " " + call["prompt"]:
        status, answer = 400, {"error": {"message": "Refused by the double."}}
        call["refused"] = True
    with (work / "calls.jsonl").open("a") as log:
        log.write(json.dumps(call) + "\n")
    sys.stdout.write(json.dumps(answer) + "\n" + str(status))


def build(work):
    """A copy of the program that talks to the double. Which test is calling shows in the folder it runs in."""
    blood = shutil.which("blood") or str(Path.home() / ".blood" / "bin" / "blood")
    for part in ("src", "native", "bridges", "web"):
        shutil.copytree(ROOT / part, work / part)
    for part in ("package.blood", "package.lock"):
        shutil.copyfile(ROOT / part, work / part)
    double = work / "curl-double"
    double.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, str(Path(__file__).resolve()), "--mock"]) + ' "$@"\n')
    double.chmod(0o700)
    for name, old, new in (("providers", "/usr/bin/curl", double), ("doctor", "/usr/bin/security", "/usr/bin/false")):
        path = work / f"src/{name}.blood"
        text = path.read_text()
        if text.count(f'"{old}"') != 1:
            raise RuntimeError(f"{old} is called differently now. No test will be run until this file is updated.")
        path.write_text(text.replace(f'"{old}"', json.dumps(str(new))))
    subprocess.run([blood, "build", "dxd_crimson.main", "-o", "bin/crimson"], cwd=work, env=clean_env(), check=True, capture_output=True, text=True, timeout=600)


def clean_env():
    return {k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "TMPDIR", "BLOOD_HOME", "BLOOD_TOOLCHAIN", "DEVELOPER_DIR")}


class Bench:
    """One test's workspace, and the log of what it asked for."""

    def __init__(self, program, work):
        work.mkdir()
        self.program, self.work = program, work
        self.env = {**clean_env(), **KEYS, "CRIMSON_HOME": str(work / "home"), "CRIMSON_ROOT": str(program)}
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=1376x768", "-frames:v", "1", work / "picture.png")

    def run(self, *args, ok=True, stdin=""):
        out = subprocess.run([self.program / "bin/crimson", *args], cwd=self.work, env=self.env, input=stdin, capture_output=True, text=True, timeout=300)
        if (self.work / "failure").exists():
            raise AssertionError((self.work / "failure").read_text())
        assert (out.returncode == 0) == ok, out.stdout[-3000:] + out.stderr[-3000:]
        assert not any(k in out.stdout + out.stderr for k in KEYS.values())
        return out.stdout + out.stderr

    def file(self, pid):
        return self.work / "home/projects" / pid / "project.json"

    def load(self, pid):
        return json.loads(self.file(pid).read_text())

    def edit(self, pid, change):
        p = self.load(pid)
        change(p)
        self.file(pid).write_text(json.dumps(p))

    def paid(self):
        """What was asked for since the last look."""
        log = self.work / "calls.jsonl"
        calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        log.unlink(missing_ok=True)
        return calls

    def refuse(self, words):
        path = self.work / "refuse"
        path.write_text(words) if words else path.unlink(missing_ok=True)


def film(pid="film", **more):
    """Three members, two film shots and a title."""
    def fill(p):
        p["cast"] = [
            {"name": "Rosa", "kind": "person", "look": "About 70, white braid, yellow raincoat.", "voice": "low and dry"},
            {"name": "Tom", "kind": "person", "look": "About 30, red beard, navy sweater.", "voice": "soft"},
            {"name": "Lighthouse", "kind": "place", "look": "A white tower on black rocks."},
        ]
        p["shots"] = [
            {"id": "shot-01", "name": "Title", "kind": "title_card", "headline": "The Answer", "duration_ms": 2000},
            {"id": "shot-02", "name": "Letter", "kind": "gemini_veo", "prompt": "Rosa reads a letter at the Lighthouse.", "cast": ["Rosa", "Lighthouse"],
             "dialogue": "I thought nobody would ever write.\nTom: Read it again.", "duration_ms": 4200},
            {"id": "shot-03", "name": "Boat", "kind": "gemini_veo", "prompt": "Tom rows toward the Lighthouse.", "cast": ["Tom", "Lighthouse"], "duration_ms": 3000},
        ]
        p.update(more)
    return fill


def kinds(calls):
    return [c["kind"] for c in calls]


def test_a_cast_is_made_once(b):
    b.run("init", "film", "--aspect", "9:16")
    b.edit("film", film())
    b.run("render", "film")
    calls = b.paid()
    assert kinds(calls) == ["picture", "picture", "picture", "video", "picture", "picture", "video"], kinds(calls)
    # Two people and a place, then each first frame with exactly those who are in it, in the shape of the film.
    assert [c["pictures"] for c in calls] == [0, 0, 2, 1, 0, 2, 1]
    assert [c["aspect"] for c in calls] == ["4:3", "16:9", "9:16", "9:16", "4:3", "9:16", "9:16"]
    frame, talk, silent = calls[2]["prompt"], calls[3]["prompt"], calls[6]["prompt"]
    assert "Rosa (person):\n[picture]" in frame and "Tom" not in frame and "commercial" not in frame
    assert '- Rosa (voice: low and dry): "I thought nobody would ever write."' in talk and "- Rosa: About 70" in talk
    assert '- Tom (voice: soft), heard but not seen: "Read it again."' in talk and calls[3]["seconds"] == 5
    assert "Nobody speaks." in silent and all("No music, no subtitles, no lettering" in t for t in (talk, silent))
    p = b.load("film")
    assert all(s["status"] == "rendered" and s["video_path"] for s in p["shots"]) and all(m["key"] and m["picture"] for m in p["cast"])
    assert Path(p["exports"]["master_mp4"]).stat().st_size > 10_000

    b.run("copy", "film")
    b.run("render", "film")
    b.run("render", "film-copy")
    assert b.paid() == [], "A second render made something again"

    def shaved(p):
        p["cast"][1]["look"] = "About 30, clean shaven, navy sweater."
    b.edit("film", shaved)
    b.run("render", "film")
    calls = b.paid()
    assert kinds(calls) == ["picture", "picture", "video"] and "clean shaven" in calls[2]["prompt"], "Tom is seen in one clip only"

    def other_words(p):
        p["shots"][1]["dialogue"] = "Rosa: Somebody wrote back."
    b.edit("film", other_words)
    b.run("render", "film")
    assert kinds(b.paid()) == ["video"], "New words keep the first frame"


def test_nothing_paid_for_is_lost(b):
    b.run("init", "refused")
    b.edit("refused", film())
    b.refuse("video")
    b.run("render", "refused", ok=False)
    assert kinds(b.paid()).count("picture") == 5
    p = b.load("refused")
    assert p["shots"][1]["status"] == "error" and "first-frame-" in p["shots"][1]["image_path"]
    b.refuse("")
    b.run("render", "refused", "--shot", "shot-02")
    assert kinds(b.paid()) == ["video"], "The first frame was there already"

    # Somebody whose picture is turned down is named, and nothing else is bought for that clip.
    b.run("init", "nobody")
    b.edit("nobody", film())
    b.refuse("About 70")
    said = b.run("render", "nobody", "--shot", "shot-02", ok=False)
    assert kinds(b.paid()) == ["picture"] and "The picture of Rosa was not made" in said, said
    b.refuse("")


def test_the_app_gets_every_picture_as_it_comes(b):
    b.run("init", "app")
    b.edit("app", film())

    def job(ok=True):
        spec = {"kind": "shot", "root": str(b.work / "home"), "repo_root": str(b.program), "project": b.load("app"), "target": "shot-02"}
        said = b.run("job", ok=ok, stdin=json.dumps(spec))
        return [json.loads(line[1:]) for line in said.splitlines() if line.startswith("@{")]
    events = job()
    assert [m["name"] for e in events for m in e["cast"]] == ["Rosa", "Lighthouse"]
    assert events[2]["still"]["image_path"] == events[3]["shot"]["image_path"] and events[3]["shot"]["video_path"] and events[3]["done"]
    b.refuse("video")
    events = job(ok=False)
    assert events[2]["still"]["image_path"] and events[3]["error"] and not events[3]["shot"]
    b.refuse("")
    b.paid()


def test_a_picture_of_your_own(b):
    b.run("init", "dog")
    own = b.work / "home/projects/dog/assets/reference-1.png"
    own.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(b.work / "picture.png", own)
    b.edit("dog", film())
    b.edit("dog", lambda p: p["cast"][0].update(picture=str(own)))
    b.run("render", "dog")
    calls = b.paid()
    assert kinds(calls).count("picture") == 4 and kinds(calls).count("video") == 2
    assert b.load("dog")["cast"][0]["picture"] == str(own) and b.load("dog")["cast"][0]["key"] == ""

    # A first frame picked by hand is used as it is.
    b.edit("dog", lambda p: p["shots"][1].update(image_path=str(own)))
    b.run("render", "dog")
    calls = b.paid()
    assert kinds(calls) == ["video"] and calls[0]["pictures"] == 1
    assert b.load("dog")["shots"][1]["image_path"] == str(own)


def test_nobody_is_surprised_by_the_price(b):
    b.run("init", "dear")
    b.edit("dear", film())
    # 5 + 3 seconds of film, 2 first frames, 3 pictures of the cast.
    said = b.run("render", "dear", "--budget", "0.50", ok=False)
    assert "costs about 71¢" in said and "--budget 1" in said, said

    def longer(p):
        for n in range(3):
            p["shots"].append({"id": f"shot-1{n}", "name": "More", "kind": "gemini_veo", "prompt": "Rosa walks.", "cast": ["Rosa"], "duration_ms": 10_000})
    b.edit("dear", longer)
    said = b.run("render", "dear", ok=False)
    assert "$2.90" in said and "Nothing was made" in said and "--budget 3" in said, said

    def make(clip, **more):
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "crimson_make_clip", "arguments": {"project_id": "dear", "clip_id": clip, **more}}}
        answer = json.loads(b.run("mcp", stdin=json.dumps(call) + "\n").splitlines()[0])["result"]
        return answer.get("isError", False), answer["content"][0]["text"]
    refused, said = make("shot-03")
    assert refused and "30¢" in said and "$2.90" in said and "ask" in said, said
    assert make("shot-03", budget_usd=0.2)[0], "Above the budget"
    assert not make("shot-01")[0], "What is free needs no budget"
    assert b.paid() == []
    assert not make("shot-03", budget_usd=1)[0]
    assert kinds(b.paid()) == ["picture", "picture", "picture", "video"]
    b.run("render", "dear", "--budget", "3")
    assert kinds(b.paid()).count("video") == 4


def test_other_picture_models(b):
    b.run("init", "words")
    b.edit("words", film())
    b.edit("words", lambda p: p["provider"].update(images="openai"))
    said = b.run("render", "words")
    calls = b.paid()
    assert kinds(calls) == ["picture", "video"] * 2 and calls[0]["url"] == OPENAI
    assert "About 70, white braid" in calls[0]["prompt"] and "reference pictures" not in calls[0]["prompt"]
    assert "This picture model only reads" in said

    b.run("init", "zen")
    b.edit("zen", film())
    b.edit("zen", lambda p: p["provider"].update(images="zen"))
    b.run("render", "zen", "--shot", "shot-02")
    calls = b.paid()
    assert [c["pictures"] for c in calls] == [0, 0, 2, 1] and calls[2]["url"] == ZEN


def main():
    tests = {name[5:].replace("_", " "): test for name, test in globals().items() if name.startswith("test_")}
    with tempfile.TemporaryDirectory(prefix="crimson films ") as name, ThreadPoolExecutor(4) as pool:
        program = Path(name).resolve()
        build(program)
        running = [(said, pool.submit(test, Bench(program, program / f"test-{n}"))) for n, (said, test) in enumerate(tests.items())]
        for said, result in running:
            result.result()
            print("ok", said)
    print("Films passed against a local double, with no live requests.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--mock"]:
        target = Path.cwd()
        try:
            mock_curl(target, sys.argv[2:])
        except Exception:
            (target / "failure").write_text(traceback.format_exc())
            sys.exit(2)
    else:
        main()
