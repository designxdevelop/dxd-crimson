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


def mime(data):
    return "image/jpeg" if base64.b64decode(data)[:3] == b"\xff\xd8\xff" else "image/png"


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
        sent = [p["inlineData"] for p in parts if "inlineData" in p]
        assert all(p["mimeType"] == mime(p["data"]) for p in sent), [p["mimeType"] for p in sent]
        call["pictures"] = len(sent)
        call["prompt"] = "\n".join(p.get("text", "[picture]") for p in parts)
        call["aspect"] = body["generationConfig"]["imageConfig"]["aspectRatio"]
        # Google sends a JPEG when it likes, and Crimson calls every picture .png.
        data = base64.b64encode((work / "picture.jpg").read_bytes()).decode()
        answer = {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/jpeg", "data": data}}]}, "finishReason": "STOP"}]}
    elif url == OPENAI:
        call.update(kind="picture", prompt=body["prompt"])
        answer = {"data": [{"b64_json": base64.b64encode((work / "picture.png").read_bytes()).decode()}]}
    else:
        assert url == GOOGLE + "/interactions", url
        call["kind"] = body["response_format"]["type"] if "response_format" in body else "music"
        if call["kind"] == "video":
            seconds = body["response_format"]["duration"].rstrip("s")
            call.update(seconds=int(seconds), aspect=body["response_format"]["aspect_ratio"])
            parts = body["input"] if isinstance(body["input"], list) else [{"type": "text", "text": body["input"]}]
            sent = [p for p in parts if p["type"] == "image"]
            assert all(p["mime_type"] == mime(p["data"]) for p in sent), [p["mime_type"] for p in sent]
            call["pictures"] = len(sent)
            call["prompt"] = parts[-1]["text"]
            film = work / f"film-{seconds}.mp4"
            if not film.exists():
                ffmpeg("-f", "lavfi", "-i", f"testsrc=s=320x180:r=24:d={seconds}", "-f", "lavfi", "-i", f"sine=440:d={seconds}",
                       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", film)
            block = {"type": "video", "data": base64.b64encode(film.read_bytes()).decode()}
        elif call["kind"] == "music":
            call["prompt"] = body["input"]
            ffmpeg("-f", "lavfi", "-i", "sine=220:d=40", work / "music.mp3")
            block = {"type": "audio", "data": base64.b64encode((work / "music.mp3").read_bytes()).decode()}
        else:
            call["prompt"] = body["input"] if isinstance(body["input"], str) else json.dumps(body["input"])
            block = {"type": "text", "text": (work / "answer.json").read_text()}
        answer = {"status": (work / "status").read_text() if (work / "status").exists() else "completed",
                  "steps": [{"type": "model_output", "content": [block]}], "usage": {"input_tokens": 10, "output_tokens": 20}}
    # A file named "meanwhile" holds the name of a video that somebody changes while Crimson waits for an answer.
    if (work / "meanwhile").exists():
        path = work / "home/projects" / (work / "meanwhile").read_text() / "project.json"
        p = json.loads(path.read_text())
        p["shots"][0]["subheadline"] += "+"
        path.write_text(json.dumps(p))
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
    for part in ("src", "native", "bridges", "web", "fonts"):
        shutil.copytree(ROOT / part, work / part)
    for part in ("package.blood", "package.lock"):
        shutil.copyfile(ROOT / part, work / part)
    double = work / "curl-double"
    double.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, str(Path(__file__).resolve()), "--mock"]) + ' "$@"\n')
    double.chmod(0o700)
    for name, old, new in (("providers", "std.sys.command(curl_bin())", f"std.sys.command({json.dumps(str(double))})"), ("doctor", '"/usr/bin/security"', '"/usr/bin/false"')):
        path = work / f"src/{name}.blood"
        text = path.read_text()
        if text.count(old) != 1:
            raise RuntimeError(f"{old} is called differently now. No test will be run until this file is updated.")
        path.write_text(text.replace(old, new))
    subprocess.run([blood, "build", "dxd_crimson.main", "-o", "bin/crimson"], cwd=work, env=clean_env(), check=True, capture_output=True, text=True, timeout=600)


def clean_env():
    return {k: v for k, v in os.environ.items() if k in ("HOME", "PATH", "TMPDIR", "BLOOD_HOME", "BLOOD_TOOLCHAIN", "BLOOD_CC", "CRIMSON_CLANG", "DEVELOPER_DIR")}


class Bench:
    """One test's workspace, and the log of what it asked for."""

    def __init__(self, program, work):
        work.mkdir()
        self.program, self.work = program, work
        self.env = {**clean_env(), **KEYS, "CRIMSON_HOME": str(work / "home"), "CRIMSON_ROOT": str(program)}
        for name in ("picture.png", "picture.jpg"):
            ffmpeg("-f", "lavfi", "-i", "testsrc=s=1376x768", "-frames:v", "1", work / name)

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


ANSWER = {
    "base": "cinematic", "bpm": 72, "seconds": 30,
    "cast": [
        {"name": "Ida", "kind": "person", "voice": "low, dry and a little hoarse, in no hurry",
         "look": "A woman of about 75, small and upright, with a narrow weathered face, gray eyes and a short white braid. She wears a dark blue wool sweater with patched elbows, a mustard yellow raincoat and black rubber boots."},
        {"name": "Lighthouse", "kind": "place", "voice": "",
         "look": "A round white tower with a rusty red gallery on flat black rocks, a low stone house with a green door leaning against it, short yellow grass, gray sea on three sides."},
        {"name": "Bottle", "kind": "thing", "voice": "",
         "look": "A palm-sized bottle of thick sea-green glass, scratched dull by the sand, with a dark cork sealed in red wax and a rolled sheet of cream paper inside."},
    ],
    "shots": [
        {"name": "Last light", "kind": "gemini_image", "beats": 5, "motion": "push_in", "enter": "fade", "fade_ms": 1200, "cast": ["Lighthouse"], "sound": "Opening: one held piano note over a low drone",
         "prompt": "Very wide, from the water: Lighthouse small against a huge evening sky, one window lit. Blue hour, the last orange line on the horizon."},
        {"name": "Name of the film", "kind": "title_card", "beats": 4, "look": "soft", "headline": "Ida's Answer", "enter": "fade", "fade_ms": 900},
        {"name": "The find", "kind": "gemini_veo", "beats": 5, "enter": "cut", "cast": ["Ida", "Bottle"],
         "prompt": "Medium shot from knee height on a stony beach: Ida bends down, pulls Bottle out of the seaweed and holds it against the light. Cold morning sun from the left. The camera stands still. Small waves on pebbles, a gull far away."},
        {"name": "The letter", "kind": "gemini_veo", "beats": 6, "enter": "cut", "cast": ["Ida", "Bottle"], "dialogue": "Ida: \"Is anybody there?\" That's all it says.", "say": "She had not spoken for days.",
         "prompt": "Close-up at a kitchen table, slightly from the side: Ida unrolls a small sheet of paper next to Bottle and reads. A lamp from the right, the window behind her is black. The camera moves in very slowly. A clock ticks."},
        {"name": "Ink", "kind": "gemini_image", "beats": 4, "motion": "left", "enter": "cut", "cast": ["Bottle"], "sound": "Swell: the strings come in",
         "prompt": "Extreme close-up of a fountain pen on cream paper beside Bottle, wet ink shining in lamplight, everything behind it dark."},
        {"name": "The throw", "kind": "gemini_veo", "beats": 5, "enter": "cut", "cast": ["Ida", "Lighthouse", "Bottle"], "dialogue": "Ida: I am.", "sound": "Peak: full strings",
         "prompt": "Wide from behind: Ida stands on the rocks below Lighthouse and throws Bottle far out into the sea. Low sun ahead of her, spray in the light. The camera rises a little. Wind and surf."},
        {"name": "A second light", "kind": "gemini_veo", "beats": 9, "enter": "fade", "fade_ms": 1200, "cast": ["Ida", "Lighthouse"], "sound": "Quiet: only the piano is left",
         "prompt": "Wide at night from the gallery of Lighthouse, over the shoulder of Ida: the beam sweeps over black water, and far out a second light blinks back. The camera stands still. Wind, the hum of the lamp."},
    ],
    "voice": "Charon", "delivery": "quiet", "music": "Solo piano, strings and a low drone in D minor, intimate and patient.",
    "brand": {"name": "", "tagline": "", "color": "#d9a441", "background": "#0c1418", "ink": "#f2ead8"},
}


def test_a_story_from_one_sentence(b):
    b.run("init", "story")
    (b.work / "answer.json").write_text(json.dumps(ANSWER))
    said = b.run("plan", "story", "--brief", "A 30-second short film about an old lighthouse keeper who finds a message in a bottle and answers it.")
    asked = b.paid()
    assert kinds(asked) == ["text"] and "\nA STORY\n" in asked[0]["prompt"] and "NO WEBSITE" in asked[0]["prompt"] and "THE CAST SO FAR" not in asked[0]["prompt"]
    p = b.load("story")
    assert [m["name"] for m in p["cast"]] == ["Ida", "Lighthouse", "Bottle"] and p["cast"][0]["voice"].startswith("low, dry")
    # 38 beats were planned for 30 seconds, which are 36.
    assert abs(sum(s["duration_ms"] for s in p["shots"]) - 30_000) < 100 and "7 shots, 0:30 long, cinematic" in said
    letter = p["shots"][3]
    assert letter["cast"] == ["Ida", "Bottle"] and letter["dialogue"] == "Ida: “Is anybody there?” That’s all it says." and p["shots"][1]["headline"] == "Ida’s Answer"
    assert not [a for a in p["audio_clips"] if a["track"] == "voice"], "The narrator talks over the dialogue"
    # 5 + 5 + 5 + 7 seconds of film, 2 pictures, 4 first frames, 3 pictures of the cast and the music.
    assert said.rstrip().endswith("Making it costs about $1.91."), said

    # All of it for one word, and nothing twice.
    b.run("render", "story", "--preview", "--budget", "2")
    made = kinds(b.paid())
    assert [made.count(k) for k in ("picture", "video", "music")] == [9, 4, 1], made
    b.run("render", "story", "--preview")
    assert b.paid() == []

    # Cut off, one way or the other: an error, and the project as it was.
    before = b.file("story").read_bytes()
    (b.work / "status").write_text("incomplete")
    (b.work / "answer.json").write_text(json.dumps(ANSWER)[:1500])
    assert "cut off" in b.run("plan", "story", "--brief", "A film.", ok=False)
    (b.work / "status").unlink()
    b.run("plan", "story", "--brief", "A film.", ok=False)
    assert b.file("story").read_bytes() == before and "THE CAST SO FAR" in b.paid()[0]["prompt"]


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


def test_what_somebody_changes_meanwhile_stays(b):
    b.run("init", "busy")
    b.edit("busy", film())
    b.edit("busy", lambda p: p["shots"][0].update(subheadline=""))
    (b.work / "meanwhile").write_text("busy")
    b.run("render", "busy")
    b.run("audio", "music", "busy", "--prompt", "Piano")
    b.run("audio", "music", "busy", "--prompt", "Strings")
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "crimson_make_clip", "arguments": {"project_id": "busy", "clip_id": "audio-01"}}}
    b.run("mcp", stdin=json.dumps(call) + "\n")
    p = b.load("busy")
    assert kinds(b.paid()) == ["picture", "picture", "picture", "video", "picture", "picture", "video", "music", "music", "music"]
    assert p["shots"][0]["subheadline"] == "+" * 10, p["shots"][0]
    assert all(s["status"] == "rendered" for s in p["shots"]) and all(m["picture"] for m in p["cast"]) and p["exports"]["master_mp4"]
    assert [a["id"] for a in p["audio_clips"]] == ["audio-01", "audio-02"] and all(a["path"] for a in p["audio_clips"])


def test_many_save_at_once(b):
    b.run("init", "crowd")
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda _: b.run("canvas", "crowd", "--fps", "24"), range(32)))
    assert b.load("crowd")["format"]["fps"] == 24 and not list(b.file("crowd").parent.glob("*.tmp"))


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


def test_the_cast_from_outside(b):
    def tool(called, ok=True, **args):
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": called, "arguments": {"project_id": "cast", **args}}}
        answer = json.loads(b.run("mcp", stdin=json.dumps(call) + "\n").splitlines()[0])["result"]
        assert answer.get("isError", False) != ok, answer
        return answer["content"][0]["text"]
    b.run("init", "cast")
    assert "Nobody" in b.run("cast", "cast")
    b.run("cast", "cast", "Bo", "--look", "A small brown dog with one white ear.", "--picture", str(b.work / "picture.png"))
    b.run("cast", "cast", "Rosa", "--look", "About 70.", "--voice", "dry")
    b.run("cast", "cast", "Rosa: the keeper", "--look", "About 70.", ok=False)
    b.run("cast", "cast", "bo", "--kind", "animal", ok=False)
    bo, rosa = b.load("cast")["cast"]
    assert bo["kind"] == "person" and "/assets/reference-" in bo["picture"] and rosa["voice"] == "dry"
    said = b.run("cast", "cast") + b.run("show", "cast")
    assert said.count("Bo  [person]  [own picture]  A small brown dog") == 2 and "Rosa  [person]  [no picture yet]" in said

    b.run("shot", "add", "cast", "--name", "Walk", "--kind", "gemini_veo", "--prompt", "Rosa walks Bo.", "--cast", "rosa, Bo", "--dialogue", "Rosa: Come on, Bo.")
    assert "There is Bo, Rosa" in b.run("shot", "add", "cast", "--kind", "gemini_veo", "--cast", "Tom", ok=False)
    b.run("cast", "cast", "bo", "--rename", "Balu")
    walk = b.load("cast")["shots"][-1]
    assert walk["cast"] == ["Rosa", "Balu"] and walk["prompt"] == "Rosa walks Balu." and walk["dialogue"] == "Rosa: Come on, Bo."

    # The same through the tools for agents.
    assert [m["name"] for m in json.loads(tool("crimson_cast"))] == ["Balu", "Rosa"]
    tool("crimson_cast", name="Boat", kind="thing", look="Red.")
    tool("crimson_cast", name="Boat", make="yes", ok=False)
    clip = json.loads(tool("crimson_add_shot", name="Row", kind="gemini_veo", cast=["rosa", "Boat"], dialogue="Rosa: Row!"))["project"]["shots"][-1]
    assert clip["cast"] == ["Rosa", "Boat"] and clip["dialogue"] == "Rosa: Row!"
    assert "not in the cast" in tool("crimson_edit_clip", clip_id=clip["id"], set={"cast": ["Tom"]}, ok=False)
    clip = json.loads(tool("crimson_edit_clip", clip_id=clip["id"], set={"cast": ["Balu"], "dialogue": ""}))["project"]["shots"][-1]
    assert clip["cast"] == ["Balu"] and not clip["dialogue"]
    assert b.paid() == []
    # A first frame that an agent takes from another clip is used as it is.
    tool("crimson_make_clip", clip_id=walk["id"])
    frame = next(s for s in b.load("cast")["shots"] if s["id"] == walk["id"])["image_path"]
    assert "/first-frame-" in frame and kinds(b.paid()) == ["picture", "picture", "video"]
    tool("crimson_make_clip", clip_id=clip["id"])
    assert kinds(b.paid()) == ["picture", "video"]
    tool("crimson_edit_clip", clip_id=clip["id"], set={"image_path": frame})
    tool("crimson_make_clip", clip_id=clip["id"])
    assert kinds(b.paid()) == ["video"] and b.load("cast")["shots"][-1]["image_path"] == frame
    tool("crimson_cast", name="Boat", make=True)
    boat = b.load("cast")["cast"][2]
    assert kinds(b.paid()) == ["picture"] and "/cast-" in boat["picture"] and boat["key"]
    # Making it again is another take, and its clips know.
    b.run("cast", "cast", "Boat", "--make")
    assert kinds(b.paid()) == ["picture"] and b.load("cast")["cast"][2]["key"].startswith(boat["key"] + "-")
    b.run("cast", "cast", "Boat", "--remove")
    b.run("cast", "cast", "Boat", "--remove", ok=False)
    b.run("cast", "cast", "Balu", "--picture", "none")
    assert [bool(m["picture"]) for m in b.load("cast")["cast"]] == [False, True]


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
