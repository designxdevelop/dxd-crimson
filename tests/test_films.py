"""Make films with a cast, and worlds, against local doubles of Gemini and Baku. Counts what would have been paid for.

Run with python3 tests/test_films.py. No Crimson app, network request, Keychain lookup or Blender: a temporary copy of
the program calls this file instead of curl and ba. Needs ffmpeg.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
from stand_in import EXE, clean_env, copy_package, stand_in
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "ci") not in sys.path:
    sys.path.insert(0, str(ROOT / "ci"))
from package_inputs import FILM_FIXTURE_DIRS

FIXTURE_IMAGE_NAMES = ("picture.png", "picture.jpg")
PROGRAM = "bin/crimson" + EXE
TOOLS = str(ROOT / "bridges/ffmpeg")
if os.name != "nt":
    TOOLS += ":/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
KEYS = {"GEMINI_API_KEY": "synthetic-gemini-credential", "OPENAI_API_KEY": "sk-synthetic-openai-credential", "OPENCODE_API_KEY": "oc_synthetic_credential"}
GOOGLE = "https://generativelanguage.googleapis.com/v1beta"
ZEN = "https://opencode.ai/inference/google/v1beta/models/gemini-nano-banana-3:generateContent"
OPENAI = "https://api.openai.com/v1/images/generations"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, capture_output=True, stdin=subprocess.DEVNULL)


def mime(data):
    return "image/jpeg" if base64.b64decode(data)[:3] == b"\xff\xd8\xff" else "image/png"


def note(log, call):
    """A file for every call: when several programs add to one at the same time, Windows loses lines."""
    log.mkdir(exist_ok=True)
    (log / f"{time.time_ns()}-{os.getpid()}.json").write_text(json.dumps(call))


def noted(log):
    calls = [json.loads(path.read_text()) for path in sorted(log.glob("*.json"))]
    shutil.rmtree(log, ignore_errors=True)
    return calls


def mock_curl(work, args):
    """Only the program under test calls this, with an empty environment. Every call is written down."""
    os.environ["PATH"] = TOOLS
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
        elif call["kind"] == "audio":
            call["prompt"] = body["input"][0]["content"][0]["text"]
            seconds = 2.25 if call["prompt"] == "First." else 1.25
            wav = work / "read.wav"
            ffmpeg("-f", "lavfi", "-i", f"sine=440:r=24000:d={seconds}", wav)
            block = {"type": "audio", "data": base64.b64encode(wav.read_bytes()).decode()}
        elif call["kind"] == "music":
            call["prompt"] = body["input"]
            # Every packaged encoder supports AAC. The mock needs only a duration.
            ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=40", work / "bed.m4a")
            block = {"type": "audio", "data": base64.b64encode((work / "bed.m4a").read_bytes()).decode()}
        else:
            call["prompt"] = body["input"] if isinstance(body["input"], str) else json.dumps(body["input"])
            call["schema"] = body["response_format"]["schema"]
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
    note(work / "calls", call)
    sys.stdout.write(json.dumps(answer) + "\n" + str(status))


def mock_baku(work, args):
    """Baku without a Blender. A list in trouble.json says what goes wrong next: [["render.frame", "INVALID_STATE"], …]"""
    os.environ["PATH"] = TOOLS
    assert args[0] == "--session", args
    name, start, args = args[1], "--no-start" not in args, [a for a in args[2:] if a != "--no-start"]
    command, given = args[0], {k[2:]: v for k, v in zip(args[1::2], args[2::2])}
    scene, trouble = work / f"{name}.session", work / "trouble.json"
    note(work / "baku", {"do": command, "session": name, **given})

    def wrong(code, message="Something is wrong."):
        sys.stderr.write(json.dumps({"ok": False, "error": {"code": code, "message": message, "fix_hint": ""}}))
        sys.exit(1)
    if command == "session.shutdown":
        if not scene.exists():
            wrong("NOT_FOUND")
        scene.unlink()
        return sys.stdout.write("{}")
    if not scene.exists():
        # The real one starts an empty Blender here when it may, and renders that.
        assert command == "session.reset" or not start, f"{command} may start an empty Blender"
        if command != "session.reset":
            wrong("CONNECTION_ERROR", f"session '{name}' is not running (and --no-start was passed)")
    if command == "session.ping":
        assert not start, "A liveness check started a new session"
        return sys.stdout.write(json.dumps({"pong": True, "running": json.loads(scene.read_text()).get("running")}))
    blank = []
    ahead = json.loads(trouble.read_text()) if trouble.exists() else []
    if ahead and ahead[0][0] == command:
        code = ahead.pop(0)[1]
        trouble.write_text(json.dumps(ahead))
        if code == "DEATH":
            scene.unlink()
            wrong("CONNECTION_ERROR", "daemon closed the socket before responding")
        if code == "NO_CARD":
            scene.write_text(json.dumps({**json.loads(scene.read_text()), "card": False}))
            wrong("INVALID_STATE", "No GPU backend could be initialised; the scene is still available on CPU")
        if code == "MISMATCH":
            wrong("INVALID_STATE", "render base differs after load: expected aaa, got bbb")
        if code == "HOLD":
            held = work / "held"
            held.touch()
            until = time.monotonic() + 20
            while held.exists() and time.monotonic() < until:
                time.sleep(.05)
            assert not held.exists(), "Timed out waiting for the other render"
        elif code.startswith("BLANK "):
            blank = [int(frame) for frame in code.split()[1:]]
        elif code:
            wrong(code)
    if command == "session.reset":
        scene.write_text(json.dumps({**given, "card": not scene.exists() or json.loads(scene.read_text())["card"]}))
    if command == "session.open":
        shutil.copyfile(given["path"], scene)
        return sys.stdout.write("{}")
    size = json.loads(scene.read_text())
    if command == "session.info":
        return sys.stdout.write(json.dumps({"gpu": {"enabled": size["card"]}}))
    if command.startswith("render."):
        assert "built" in size, "Rendered without a scene"
        picture = work / f"{size['width']}x{size['height']}.png"
        if not picture.exists():
            ffmpeg("-f", "lavfi", "-i", f"color=red:s={size['width']}x{size['height']}", "-frames:v", "1", picture)
    if command == "script.run":
        source = Path(given["path"]).read_text()
        assert source.startswith("const PARAMS = ") and f'"card":{json.dumps(size["card"])}' in source.replace(r'\"', '"'), source[:900]
        scene.write_text(json.dumps({**size, "built": True}))
        return sys.stdout.write(json.dumps({"result": {"arrival": 3}}))
    if command == "render.sequence":
        span = range(int(given["frame_start"]), int(given["frame_end"]) + 1)
        for n in span:
            shutil.copyfile(picture, Path(given["out_dir"]) / f"frame_{n:04}.png")
        device = "CPU" if given.get("device") == "CPU" or not size["card"] else "METAL"
        return sys.stdout.write(json.dumps({"device": device, "frames_rendered": len(span), "blank_frames": blank}))
    elif "path" in given:
        shutil.copyfile(picture if command == "render.frame" else scene, given["path"])
    sys.stdout.write("{}")


def mock_codex(work, args):
    """Codex's app server, as far as a sound effect needs it, and the place its sounds are fetched from."""
    os.environ["PATH"] = TOOLS
    if args != ["app-server"]:
        assert args[-1] == "https://sounds.test/effect?sig=1", args
        return ffmpeg("-f", "lavfi", "-i", f"sine=440:d={(work / 'seconds').read_text()}", "-af", "volume=-30dB", args[args.index("-o") + 1])
    thread = ""
    for line in sys.stdin:
        ask = json.loads(line)
        if ask["method"] == "thread/start":
            assert ask["params"] == {"ephemeral": True, "sandbox": "read-only", "approvalPolicy": "never"}
            thread = "thread-7"
            print(json.dumps({"method": "thread/started", "params": {"id": 2}}, separators=(",", ":")))
            answer = {"thread": {"id": thread, "preview": ""}}
        elif ask["method"] == "mcpServer/tool/call":
            given = ask["params"]
            if "signed out" in given["arguments"]["caption"]["description"]:
                print(json.dumps({"error": {"code": -32603, "message": "unknown MCP server 'codex_apps'"}, "id": ask["id"]}, separators=(",", ":")), flush=True)
                continue
            assert (given["threadId"], given["server"], given["tool"]) == (thread, "codex_apps", "sound.generate_audio")
            (work / "seconds").write_text(str(given["arguments"]["seconds"]))
            note(work / "calls", {"kind": "effect", "prompt": given["arguments"]["caption"]["description"]})
            full = "refuse" in given["arguments"]["caption"]["description"]
            answer = {"content": [{"type": "text", "text": "Your limit resets at noon."}], "isError": True} if full else {"content": [
                {"type": "resource_link", "name": f"a.{kind}", "_meta": {"openai/downloadUrl": url}} for kind, url in (("dat", "https://sounds.test/no"), ("wav", "https://sounds.test/effect?sig=1"))]}
        else:
            answer = {}
        if "id" in ask:
            print(json.dumps({"id": ask["id"], "result": answer}, separators=(",", ":")), flush=True)


def build(work):
    """A copy of the program that talks to the double. Which test is calling shows in the folder it runs in."""
    blood = shutil.which("blood") or str(Path.home() / ".blood" / "bin" / "blood")
    for part in FILM_FIXTURE_DIRS:
        shutil.copytree(ROOT / part, work / part)
    copy_package(ROOT, work)
    double = stand_in(work, "curl", __file__, "--mock")
    stand_in(work, "baku", __file__, "--baku")
    codex = stand_in(work, "codex", __file__, "--codex")
    for name, old, new in (
        ("providers", "std.sys.command(curl_bin())", f"std.sys.command({json.dumps(double.as_posix())})"),
        ("effects", "run_cmd(curl_bin(),", f"run_cmd({json.dumps(codex.as_posix())},"),
        ("doctor", '"/usr/bin/security"', '"/usr/bin/false"'),
        ("doctor", "else { saved_secret(account) }", 'else { "" }'),
    ):
        path = work / f"src/{name}.blood"
        text = path.read_text(encoding="utf-8")
        if text.count(old) != 1:
            raise RuntimeError(f"{old} is called differently now. No test will be run until this file is updated.")
        path.write_text(text.replace(old, new), encoding="utf-8")
    (work / "bin").mkdir()
    subprocess.run([blood, "build", "dxd_crimson.main", "-o", PROGRAM], cwd=work, env=clean_env(), check=True, timeout=600)


def prepare_fixture_images(directory):
    """Generate the deterministic fixture image pair once per invocation."""
    directory.mkdir(parents=True, exist_ok=True)
    generated = {}
    for name in FIXTURE_IMAGE_NAMES:
        target = directory / name
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=1376x768", "-frames:v", "1", target)
        generated[name] = target
    return generated


class Bench:
    """One test's workspace, and the log of what it asked for."""

    def __init__(self, program, work, fixture_images=None):
        work.mkdir()
        self.program, self.work = program, work
        self.env = {**clean_env(), **KEYS, "CRIMSON_HOME": str(work / "home"), "CRIMSON_ROOT": str(program), "BAKU_BIN": str(program / ("baku-double" + EXE)), "CODEX_BIN": str(program / ("codex-double" + EXE))}
        if fixture_images is None:
            for name in FIXTURE_IMAGE_NAMES:
                ffmpeg("-f", "lavfi", "-i", "testsrc=s=1376x768", "-frames:v", "1", work / name)
        else:
            for name in FIXTURE_IMAGE_NAMES:
                shutil.copyfile(fixture_images[name], work / name)

    def run(self, *args, ok=True, stdin=""):
        out = subprocess.run([self.program / PROGRAM, *args], cwd=self.work, env=self.env, input=stdin, capture_output=True, encoding="utf-8", timeout=300)
        if (self.work / "failure").exists():
            raise AssertionError((self.work / "failure").read_text())
        assert (out.returncode == 0) == ok, out.stdout[-3000:] + out.stderr[-3000:]
        assert not any(k in out.stdout + out.stderr for k in KEYS.values())
        self.stdout, self.stderr = out.stdout, out.stderr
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
        return noted(self.work / "calls")

    def baku(self, *trouble):
        """What Baku was asked since the last look, and what it stumbles over next."""
        calls = noted(self.work / "baku")
        (self.work / "trouble.json").write_text(json.dumps(trouble))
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
        {"name": "Last light", "kind": "gemini_image", "beats": 5, "motion": "push_in", "enter": "fade", "fade_ms": 1200, "cast": ["Lighthouse"], "sound": "Opening: one held piano note over a low drone", "credit": "Directed by\nIda Berg",
         "prompt": "Very wide, from the water: Lighthouse small against a huge evening sky, one window lit. Blue hour, the last orange line on the horizon."},
        {"name": "Name of the film", "kind": "title_card", "beats": 4, "look": "gold", "headline": "Ida's Answer", "enter": "fade", "fade_ms": 900},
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


def test_world_direction_comes_from_this_brief(b):
    b.run("init", "hillside")
    scene = ("A misty nocturnal cemetery on a dark obsidian hillside with minimalist geometric stone monoliths, "
             "soft neon-green fireflies drifting through low volumetric fog, cool moonlight overhead.")
    direction = "Trace a single firefly as it lights up a different inscription at each stop."
    unwanted = scene[:-1] + ", slow forward tracking camera gliding straight through a glowing green archway into the next shot."
    reply = {"base": direction, "bpm": 90, "shots": [
        {"name": "Hillside", "kind": "baku_3d", "look": "world", "beats": 8, "prompt": unwanted},
        {"name": "Close", "kind": "gemini_veo", "beats": 8, "prompt": "Close-up of the inscription.", "enter": "through"},
    ]}
    (b.work / "answer.json").write_text(json.dumps(reply))
    said = b.run("plan", "hillside", "--brief", scene)
    request, = b.paid()
    schema = request["schema"]["properties"]
    assert "enum" not in schema["base"] and direction in said
    assert "through" not in schema["shots"]["items"]["properties"]["enter"]["enum"]
    assert scene in request["prompt"] and "THE STYLE" not in request["prompt"]
    # A provider can still return an entrance outside the allowed list.
    project = b.load("hillside")
    assert project["story_direction"] == direction
    assert project["shots"][0]["prompt"] == scene
    assert project["shots"][1]["transition"] == "cut" and not project["style"]
    job = b.run("world", "hillside", "shot-01")
    assert scene in job and all(word not in job for word in ["s.opening(", "archway", "Into the next clip"])
    b.run("plan", "hillside", "--brief", scene + " Use a Through transition.", "--style", "Etched woodcuts")
    request, = b.paid()
    assert "Etched woodcuts" in request["prompt"]
    assert direction not in request["prompt"]
    assert "through" in request["schema"]["properties"]["shots"]["items"]["properties"]["enter"]["enum"]
    assert b.load("hillside")["shots"][0]["prompt"] == unwanted
    assert "s.opening(" in b.run("world", "hillside", "shot-01")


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
    assert (p["shots"][1]["kind"], p["shots"][1]["template"]) == ("baku_3d", "gold")
    assert [l["text"] for l in p["layers"]] == ["Directed by", "Ida Berg"]
    assert not [a for a in p["audio_clips"] if a["track"] == "voice"], "The narrator talks over the dialogue"
    # 5 + 5 + 5 + 7 seconds of film, 2 pictures, 4 first frames, 3 pictures of the cast and the music.
    # The writing estimate goes to stderr before planning. The video estimate
    # must remain the last line on stdout, including for callers piping it.
    assert "up to one writing request. Provider charges may apply." in b.stderr, b.stderr
    assert b.stdout.rstrip().endswith("Making it costs about $1.91."), b.stdout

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


def test_voice_imports_pick_free_time_unless_given_an_explicit_start(b):
    b.run("init", "timing")
    path = b.work / "line.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=440:r=24000:d=1.25", path)
    for args in [[], [], ["--at", "0"]]:
        b.run("audio", "import", "timing", "--track", "voice", "--file", str(path), *args)
    arguments = {"project_id": "timing", "path": str(path), "track": "voice"}
    for extra in [{}, {"start_ms": 0}]:
        ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "crimson_add_sound", "arguments": {**arguments, **extra}}}
        b.run("mcp", stdin=json.dumps(ask) + "\n")
    assert [c["start_ms"] for c in b.load("timing")["audio_clips"]] == [0, 1250, 0, 2500, 0]
    assert not b.paid()


def test_real_voice_lengths_move_the_following_line(b):
    b.run("init", "reads")
    (b.work / "answer.json").write_text(json.dumps({"bpm": 120, "shots": [
        {"kind": "title_card", "headline": "First", "beats": 2, "say": "First."},
        {"kind": "title_card", "headline": "Second", "beats": 8, "say": "Second."},
    ]}))
    b.run("plan", "reads", "--brief", "Two cards and a narrator.")
    assert [c["start_ms"] for c in b.load("reads")["audio_clips"]] == [0, 1000]
    b.run("render", "reads", "--preview")
    assert kinds(b.paid()) == ["text", "audio", "audio"]
    made = b.load("reads")
    a, b_line = made["audio_clips"]
    assert a["duration_ms"] == a["source_ms"] == 2250
    assert b_line["planned_ms"] == 1000 and b_line["start_ms"] == 2250 and b_line["duration_ms"] == 1250
    assert Path(made["exports"]["master_mp4"]).is_file()


def test_missing_audio_stops_export_before_any_paid_render(b):
    b.run("init", "missing")
    master = b.file("missing").parent / "exports/missing-master.mp4"
    master.write_bytes(b"last good export")
    voice = {"id": "vo", "track": "voice", "name": "Opening line", "path": str(b.work / "gone.wav")}
    batch = [{"codec": "png"}, {"codec": "h264"}]
    b.edit("missing", film(audio_clips=[voice], presets=batch, exports={"master_mp4": str(master)}))
    original = b.load("missing")
    spec = {"kind": "export", "root": str(b.work / "home"), "repo_root": str(b.program),
            "project": original, "deliveries": batch}
    for message in (b.run("render", "missing", ok=False), b.run("job", stdin=json.dumps(spec), ok=False),
                    b.run("assemble", "missing", "--batch", ok=False)):
        assert "Opening line" in message and "gone.wav" in message and "mute" in message, message
    assert b.paid() == [] and b.load("missing") == original
    assert list(master.parent.iterdir()) == [master] and master.read_bytes() == b"last good export"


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


def test_chat_stays_on_the_selected_clip(b):
    b.run("init", "chat")
    b.edit("chat", lambda p: p["shots"][0].update(kind="gemini_image", prompt="A white room.",
                                                 image_path=(b.work / "picture.jpg").as_posix()))
    original = b.load("chat")
    spec = {"kind": "talk", "root": (b.work / "home").as_posix(), "repo_root": b.program.as_posix(),
            "project": original, "target": "talk:shot-01", "text": "Still too bright",
            "talk": [{"clip": "shot-01", "you": "Dim the lamps", "said": "Lamps dimmed."},
                     {"clip": "shot-02", "you": "Off topic", "said": "Other clip."}]}

    def reply(clip, ok):
        edit = {"clip_id": clip, "field": "prompt", "value": "A dark room."}
        (b.work / "answer.json").write_text(json.dumps({"answer": "Darker now.", "edits": [edit]}))
        said = b.run("job", stdin=json.dumps(spec), ok=ok)
        events = [json.loads(line[1:]) for line in said.splitlines() if line.startswith("@{")]
        return events[-1]

    done = reply("shot-01", True)
    assert done["done"] and done["log"] == "Darker now." and done["edits"][0]["value"] == "A dark room.", done
    asked, = b.paid()
    assert "Still too bright" in asked["prompt"] and "Dim the lamps" in asked["prompt"]
    assert "Off topic" not in asked["prompt"] and "image" in asked["prompt"]
    assert "Only the selected clip" in reply("shot-02", False)["error"]
    assert b.load("chat") == original  # The editor applies a proposal as one undoable change.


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


def frames(calls):
    return [(int(c["frame_start"]), int(c["frame_end"])) for c in calls if c["do"] == "render.sequence"]


def picture_size(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_frames", "-show_entries", "stream=width,height,r_frame_rate,nb_read_frames", "-of", "csv=p=0", path],
                         check=True, capture_output=True, text=True).stdout.strip()
    return out


def test_a_world_gets_finished_whatever_baku_says(b):
    b.run("init", "w")
    b.run("canvas", "w", "--fps", "24")
    b.edit("w", lambda p: p.update(shots=[{"id": "gate", "name": "Gate", "kind": "baku_3d", "template": "world", "prompt": "A gate.", "duration_ms": 500}]))
    scene = b.work / "gate.js"
    scene.write_text("return 1;\n")
    # No place on the graphics card, twice; an error for no reason; a Blender that dies. Nobody has to know.
    b.baku(["render.frame", "SESSION_CAPACITY"], ["render.frame", "SESSION_CAPACITY"], ["render.frame", "INVALID_STATE"], ["render.frame", ""], ["render.frame", "DEATH"])
    said = b.run("world", "w", "gate", "--scene", str(scene))
    assert "Waiting for the graphics card" in said and "Restarting Baku" in said and "has this scene now" in said, said
    assert [c["do"] for c in b.baku()].count("session.reset") == 2
    # A scene that is wrong is wrong, and is not tried again.
    b.baku(["script.run", "SCRIPT_ERROR"])
    b.run("world", "w", "gate", "--scene", str(scene), ok=False)
    assert [c["do"] for c in b.baku()].count("script.run") == 1

    b.baku(["render.sequence", ""], ["render.sequence", "SESSION_CAPACITY"], ["render.sequence", "INVALID_STATE"], ["render.sequence", ""], ["render.sequence", "DEATH"])
    b.run("render", "w", "--shot", "gate")
    calls = b.baku()
    assert frames(calls) == [(1, 4), (5, 8), (5, 8), (5, 8), (9, 12), (9, 12)], frames(calls)
    assert calls[0]["do"] == "session.ping", "Check for a surviving render without closing it"
    clip = b.load("w")["shots"][0]
    assert picture_size(clip["video_path"]) == "1920,1080,24/1,12" and Path(clip["blend_path"]).exists()
    renders = b.file("w").parent / "renders"
    # Only the Blender of the last look stays warm, for the next one.
    assert not list(renders.glob("*-frames")) and all("-look-" in s.name for s in b.work.glob("*.session")), "Nothing is left lying around"

    # Two Blenders in a row fail at the same picture. That is an error, and what is there is kept for the next time.
    def longer(p):
        p["shots"][0]["duration_ms"] = 1000
    b.edit("w", longer)
    b.baku(["render.sequence", ""], *[["render.sequence", "INVALID_STATE"]] * 2)
    b.run("render", "w", "--shot", "gate", ok=False)
    assert frames(b.baku())[-1] == (5, 8) and len(list(renders.glob("gate-*-frames/frame_*.png"))) == 4
    b.run("render", "w", "--shot", "gate")
    assert frames(b.baku())[0] == (5, 8), "Even frame 4 was already checked"
    assert picture_size(b.load("w")["shots"][0]["video_path"]) == "1920,1080,24/1,24" and not list(renders.glob("*-frames"))

    # Without a graphics card that works, the same Blender goes on with the processor: a new one would try the card again.
    # Extend past the existing footage so this is a repair, not a request for a new take.
    b.edit("w", lambda p: p["shots"][0].update(duration_ms=1200))
    b.baku(["render.sequence", "NO_CARD"], ["render.sequence", "BLANK 2"])
    b.run("render", "w", "--shot", "gate")
    calls = [c["do"] for c in b.baku()]
    assert calls.count("session.reset") == 2 and calls.count("session.shutdown") == 1 and calls[0] == "session.ping" and calls[-1] == "session.shutdown", calls

    # Pictures of another scene are of no use, and go.
    b.edit("w", lambda p: p["shots"][0].update(duration_ms=1500))
    b.baku(["render.sequence", ""], ["render.sequence", "JOB_CANCELLED"])
    assert "stopped" in b.run("render", "w", "--shot", "gate", ok=False)
    assert len(frames(b.baku())) == 2, "What somebody stopped is not started again"
    b.edit("w", lambda p: p["shots"][0].update(headline="Go on"))
    b.run("render", "w", "--shot", "gate")
    assert frames(b.baku())[0] == (1, 4) and not list(renders.glob("*-frames"))


def directed_baku_world(b):
    b.run("init", "night")
    stage = {"version": 1, "objects": [{"id": "star", "type": "box", "size": [1, 1, 1]}],
             "camera": {"position": [0, -4, 1], "target": [0, 0, 0]}}
    b.edit("night", lambda p: p.update(
        render_3d={"quality": "custom", "long_edge": 320, "fps": 24, "samples": 2},
        worlds=[{"id": "sky", "renderer": "baku_3d", "scene": stage}],
        shots=[{"id": "moon", "name": "Moon", "kind": "baku_3d", "world": "sky", "duration_ms": 500}]))


def test_mixed_preview_skips_new_footage_and_the_final_cut_contains_both(b):
    directed_baku_world(b)
    b.run("direction", "night", "--mixed")
    b.run("shot", "add", "night", "--kind", "gemini_veo", "--name", "Shore",
          "--prompt", "Waves break in moonlight.", "--duration-ms", "3000")
    report = json.loads(b.run("render", "night", "--dry-run"))
    assert report["mixed_3d"] and [item["requires_local"] for item in report["queue"]] == [True, False]
    assert report["estimated_cents"] == 21
    assert "over_budget" in b.run("render", "night", "--budget", "0", ok=False)
    assert not b.paid() and not b.baku()
    assert "needs_setup" in b.run("preview-film", "night", ok=False)
    local, film_shot = b.load("night")["shots"]
    assert Path(local["video_path"]).is_file() and not film_shot["video_path"]
    assert frames(b.baku()) and not b.paid()
    b.run("render", "night", "--budget", "1")
    p = b.load("night")
    assert kinds(b.paid()) == ["video"]
    assert [s["kind"] for s in p["shots"]] == ["baku_3d", "gemini_veo"]
    assert all(Path(s["video_path"]).is_file() for s in p["shots"])
    assert Path(p["exports"]["master_mp4"]).is_file()


def test_baku_reopens_only_before_pixels_and_checks_only_suspect_frames(b):
    directed_baku_world(b)
    render = ["render", "night", "--shot", "moon"]
    b.baku(["render.sequence", "MISMATCH"], ["render.sequence", "MISMATCH"],
           ["render.sequence", "BLANK 2 3"], ["render.sequence", "BLANK 2 3"],
           ["render.sequence", "BLANK 5 8"])
    b.run(*render)
    calls = b.baku()
    assert [c["do"] for c in calls].count("session.open") == 2
    assert frames(calls) == [(1, 4)] * 3 + [(2, 3), (5, 8), (5, 5), (8, 8), (9, 12)], frames(calls)
    assert [c.get("device", "AUTO") for c in calls if c["do"] == "render.sequence"] == [
        "AUTO", "AUTO", "AUTO", "CPU", "AUTO", "CPU", "CPU", "CPU"]
    assert b.paid() == []
    # A persistently incompatible GPU mirror is bounded. It can never restart the planner or the shot.
    b.edit("night", lambda p: p["shots"][0].update(duration_ms=1000))
    b.baku(*[["render.sequence", "MISMATCH"]] * 4)
    b.run(*render)
    calls = b.baku()
    assert [c["do"] for c in calls].count("session.open") == 3
    assert [c["do"] for c in calls].count("script.run") == 1
    assert [c.get("device", "AUTO") for c in calls if c["do"] == "render.sequence"] == ["AUTO"] * 4 + ["CPU"] * 6
    assert b.paid() == []


def test_baku_can_stop_and_recover_during_a_checkpoint_reload(b):
    directed_baku_world(b)
    render = ["render", "night", "--shot", "moon"]
    b.baku(["render.sequence", ""], ["render.sequence", "MISMATCH"], ["session.open", "JOB_CANCELLED"])
    assert "stopped" in b.run(*render, ok=False)
    calls = b.baku(["render.sequence", "MISMATCH"], ["session.open", "INTERNAL_ERROR"])
    assert frames(calls) == [(1, 4), (5, 8)]
    b.run(*render)
    calls = b.baku()
    assert frames(calls) == [(5, 8), (5, 8), (9, 12)], frames(calls)
    assert [c.get("device", "AUTO") for c in calls if c["do"] == "render.sequence"] == ["AUTO", "CPU", "CPU"]
    assert [c["do"] for c in calls].count("script.run") == 2 and b.paid() == []


def test_baku_all_black_legacy_world_is_checked_across_resumes(b):
    b.run("init", "fade")
    b.edit("fade", lambda p: p.update(render_3d={"quality": "custom", "long_edge": 320, "fps": 24, "samples": 2},
                                      shots=[{"id": "door", "name": "Door", "kind": "baku_3d", "template": "world",
                                              "prompt": "A door opens.", "duration_ms": 500}]))
    scene = b.work / "door.js"
    scene.write_text("return 1;\n")
    b.run("world", "fade", "door", "--scene", str(scene))
    render = ["render", "fade", "--shot", "door"]
    # A full chunk of intentional darkness can open a clip.
    b.baku(*[["render.sequence", "BLANK 1 2 3 4"]] * 2, ["render.sequence", "JOB_CANCELLED"])
    assert "stopped" in b.run(*render, ok=False)
    b.baku(*[["render.sequence", "BLANK 5 6 7 8"]] * 2, *[["render.sequence", "BLANK 9 10 11 12"]] * 2)
    assert "Nothing can be seen" in b.run(*render, ok=False)
    assert frames(b.baku()) == [(5, 8), (5, 8), (9, 12), (9, 12)]
    b.run(*render)
    assert frames(b.baku()) == [(9, 12)] and b.paid() == []


def test_two_baku_renders_cannot_reset_each_other(b):
    directed_baku_world(b)
    spec = json.dumps({"kind": "shot", "root": str(b.work / "home"), "repo_root": str(b.program),
                       "project": b.load("night"), "target": "moon"})
    b.baku(["render.sequence", "HOLD"])
    held = b.work / "held"
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(b.run, "job", stdin=spec)
        try:
            until = time.monotonic() + 15
            while not held.exists() and not first.done() and time.monotonic() < until:
                time.sleep(.05)
            assert held.exists(), first.result() if first.done() else "The first render did not start"
            marker, = (b.file("night").parent / "renders").glob(".baku-*.lock.pid")
            previous = marker.read_text()
            assert int(previous) > 0
            assert "already rendering" in b.run("job", stdin=spec, ok=False)
        finally:
            held.unlink(missing_ok=True)
        events = [json.loads(line[1:]) for line in first.result().splitlines() if line.startswith("@{")]
    calls = b.baku()
    assert frames(calls) == [(1, 4), (5, 8), (9, 12)]
    commands = [c["do"] for c in calls]
    for command in ["session.reset", "session.shutdown"]:
        assert commands.count(command) == 1, commands
    assert picture_size(events[-1]["shot"]["video_path"]) == "320,180,24/1,12"
    assert not marker.exists()
    # After the client dies its lock disappears, but Blender can still be rendering.
    session = next(c["session"] for c in calls if c["do"] == "session.reset")
    orphan = b.work / f"{session}.session"
    marker.write_text(previous)
    orphan.write_text(json.dumps({"running": {"command": "render.sequence"}, "card": True}))
    assert "already rendering" in b.run("job", stdin=spec, ok=False)
    assert [c["do"] for c in b.baku()] == ["session.ping"] and orphan.exists()
    assert marker.read_text() == previous
    orphan.write_text(json.dumps({"card": True}))
    b.run("job", stdin=spec)
    # A delayed shutdown addressed to the orphan cannot hit this new session.
    fresh = b.baku()
    assert fresh[0]["do"] == "session.ping" and fresh[0]["session"] == session
    assert all(c["session"] != session for c in fresh[1:])
    assert orphan.exists() and not marker.exists() and b.paid() == []


def test_a_world_in_4k(b):
    b.run("init", "big")
    b.run("canvas", "big", "--size", "4k", "--fps", "60")
    scene = b.work / "own.js"
    scene.write_text("return 1;\n")
    b.edit("big", lambda p: p.update(shots=[{"id": "a", "name": "A", "kind": "baku_3d", "template": "world", "prompt": "A gate.", "duration_ms": 350}]))
    b.run("world", "big", "a", "--scene", str(scene))
    b.run("render", "big", "--shot", "a")
    # 21 pictures of the video are 11 of the world.
    p = b.load("big")
    assert picture_size(p["shots"][0]["video_path"]) == "1920,1080,30/1,11", picture_size(p["shots"][0]["video_path"])
    b.run("render", "big")
    assert b.load("big")["shots"][0]["video_path"] == p["shots"][0]["video_path"], "It is finished"
    assert picture_size(b.load("big")["exports"]["master_mp4"]) == "3840,2160,60/1,21"
    b.edit("big", lambda p: p["shots"][0].update(full_size=True))
    b.baku()
    b.run("render", "big")
    assert frames(b.baku())[-1] == (21, 21) and picture_size(b.load("big")["shots"][0]["video_path"]) == "3840,2160,60/1,21"


def test_a_scene_is_paid_for_once(b):
    b.run("init", "pay")
    b.edit("pay", lambda p: p.update(shots=[{"id": "a", "name": "A", "kind": "baku_3d", "template": "world", "prompt": "A gate.", "duration_ms": 500}]))
    (b.work / "answer.json").write_text(json.dumps({"seen": "A gate.", "good": True, "scene": "return 1;"}))
    # Nobody is asked for a scene while Blender does not answer.
    b.baku(["session.reset", "INTERNAL_ERROR"])
    b.run("render", "pay", "--shot", "a", ok=False)
    assert b.paid() == []
    # The model writes it and looks at it once, whatever Baku stumbles over.
    b.baku(["render.frame", "SESSION_CAPACITY"], ["render.frame", "INVALID_STATE"], ["render.frame", "DEATH"], ["render.sequence", "DEATH"])
    b.run("render", "pay", "--shot", "a")
    assert kinds(b.paid()) == ["text", "text"] and b.load("pay")["shots"][0]["status"] == "rendered"
    # And again from the start, when the scene itself brings Blender down: then the model is told to write another one.
    b.edit("pay", lambda p: p["shots"][0].update(prompt="A tower."))
    b.baku(["script.run", "DEATH"], ["script.run", "DEATH"])
    b.run("render", "pay", "--shot", "a")
    assert kinds(b.paid()) == ["text"] * 3 and b.load("pay")["shots"][0]["status"] == "rendered"
    assert not list(b.work.glob("*.session"))


def test_missing_cache_is_not_permission_to_buy_it_again(b):
    b.run("init", "cached", "--size", "320x180")
    shot = {"id": "iris", "kind": "gemini_image", "render_override": "keep", "name": "Iris", "duration_ms": 700, "prompt": "An iris."}
    b.edit("cached", lambda p: p.update(prefer_local_3d=True, shots=[shot]))
    for args in [("--budget=0",), ("--budget",), ("--shot",), ("--shot=iris", "--budget=0"),
                 ("--budget", "2", "--budget", "0"), ("--local",), ("--takes", "words")]:
        b.run("render", "cached", *args, ok=False)
        assert b.paid() == []
    b.run("render", "cached", "--shot=Iris", "--budget=.03")
    assert kinds(b.paid()) == ["picture"]
    still = Path(b.load("cached")["shots"][0]["image_path"])
    still.unlink()
    b.edit("cached", lambda p: p["shots"][0].update(camera_motion="push_in"))
    out = b.run("render", "cached", "--shot", "iris", "--budget", "0", ok=False)
    assert "saved picture" in out and "missing" in out and b.paid() == [], out


def test_edits_during_local_batch_cannot_purchase_video(b):
    directed_baku_world(b)
    b.edit("night", lambda p: p["shots"].append({"id": "last", "name": "End", "kind": "title_card", "duration_ms": 500, "headline": "End"}))
    b.baku(["render.sequence", "HOLD"])
    held = b.work / "held"
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(b.run, "render", "night", "--budget=0", ok=False)
        try:
            until = time.monotonic() + 20
            while not held.exists() and not first.done() and time.monotonic() < until:
                time.sleep(.05)
            assert held.exists(), first.result() if first.done() else "The first render did not start"
            changed = b.run("convert", "night", "last", "video")
            assert json.loads(changed)["shots"][1]["kind"] == "gemini_veo"
        finally:
            held.unlink(missing_ok=True)
        note = first.result()
    assert "changed" in note and b.paid() == [], note
    assert b.load("night")["shots"][1]["kind"] == "gemini_veo"


def test_three_takes_of_everything(b):
    b.run("init", "many")
    b.edit("many", lambda p: p.update(
        cast=[{"name": "Rosa", "kind": "person", "look": "About 70, white braid."}],
        shots=[{"id": "sea", "name": "Sea", "kind": "gemini_veo", "prompt": "A calm sea.", "duration_ms": 4000},
               {"id": "her", "name": "Her", "kind": "gemini_veo", "prompt": "Rosa waits.", "cast": ["Rosa"], "duration_ms": 4000},
               {"id": "drop", "name": "Drop", "kind": "gemini_image", "prompt": "A red drop.", "duration_ms": 1000},
               {"id": "end", "name": "End", "kind": "title_card", "headline": "End", "duration_ms": 1000}]))
    # Three times two films of 28 cents, a first frame each for one of them and a picture, and Rosa once.
    said = b.run("render", "many", "--takes", "3", "--budget", "1", ok=False)
    assert "3 takes of every film and picture, costs about $1.89" in said and b.paid() == [], said
    b.run("render", "many", "--takes", "3", "--budget", "1.89")
    assert sorted(kinds(b.paid())) == ["picture"] * 7 + ["video"] * 6
    p = b.load("many")
    takes = [s["takes"] for s in p["shots"]]
    assert p["takes_each"] == 3 and [len(t) for t in takes] == [3, 3, 3, 0]
    assert len({t["video_path"] for t in takes[0]}) == 3 and len({t["image_path"] for t in takes[1]}) == 3 and len({t["image_path"] for t in takes[2]}) == 3
    assert all(Path(t["video_path"]).exists() for shot in takes for t in shot) and p["shots"][0]["video_path"] == takes[0][-1]["video_path"]
    # Nothing twice. New words get three again, and one more of what is finished stays one.
    b.run("render", "many")
    assert b.paid() == []
    b.edit("many", lambda p: p["shots"][0].update(prompt="A storm."))
    b.run("render", "many", "--shot", "sea")
    b.run("render", "many", "--shot", "sea")
    assert kinds(b.paid()) == ["video"] * 4 and len(b.load("many")["shots"][0]["takes"]) == 7
    # An agent is told the price of all of them, and the video keeps what it asked for.
    b.edit("many", lambda p: p["shots"][0].update(prompt="Rain."))
    ask = lambda **more: b.run("mcp", stdin=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "crimson_make_clip", "arguments": {"project_id": "many", "clip_id": "sea", **more}}}) + "\n")
    assert "This clip costs about $1.12" in ask(takes=4, budget_usd=1) and b.paid() == []
    ask(takes=2, budget_usd=1)
    assert kinds(b.paid()) == ["video"] * 2 and b.load("many")["takes_each"] == 2
    saved = b.load("many")["shots"][0]["takes"]
    b.edit("many", lambda p: p["shots"][0].update(prompt="A sunrise."))
    ask(takes=4, budget_usd=2)
    updated = b.load("many")["shots"][0]["takes"]
    assert kinds(b.paid()) == ["video"] * 4 and len(updated) == len(saved) + 4
    assert all(Path(t["video_path"]).is_file() for t in updated) and all(t in updated for t in saved)
    # The app makes them side by side: every one is a file of its own, with a first frame of its own.
    b.edit("many", lambda p: p["shots"][1].update(prompt="Rosa laughs."))
    job = lambda n: b.run("job", stdin=json.dumps({"kind": "shot", "root": str(b.work / "home"), "repo_root": str(b.program), "project": b.load("many"), "target": "her", "again": n > 0}))
    with ThreadPoolExecutor(3) as pool:
        done = [json.loads(out.strip().splitlines()[-1][1:])["shot"] for out in pool.map(job, range(3))]
    assert len({s["video_path"] for s in done}) == len({s["image_path"] for s in done}) == 3 and sorted(kinds(b.paid())) == ["picture"] * 3 + ["video"] * 3


def test_a_sound_effect_in_words(b):
    b.run("init", "fx")
    b.run("audio", "effect", "fx", "--prompt", "A door as heavy as a house. It isn't \"small\"", "--seconds", "1.5", "--at", "700")
    c = b.load("fx")["audio_clips"][-1]
    assert (c["track"], c["start_ms"], c["duration_ms"], c["volume"], c["status"]) == ("effect", 700, 1500, 100, "ready"), c
    said = b.paid()
    assert kinds(said) == ["effect"] and said[0]["prompt"].startswith("A door as heavy as a house. It isn't \"small\". A sound effect"), said
    heard = subprocess.run(["ffmpeg", "-i", c["path"], "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
    assert float(heard.split("max_volume: ")[1].split(" dB")[0]) > -25, "It is still a whisper"
    # A render makes what a clip describes, once, and goes on when one cannot be made.
    b.edit("fx", lambda p: p["audio_clips"].extend([{"id": "wind", "track": "effect", "prompt": "Wind"}, {"id": "no", "track": "effect", "prompt": "refuse"}]))
    out = b.run("render", "fx", "--preview", ok=False)
    p = b.load("fx")
    assert "Your limit resets at noon." in out and p["audio_clips"][-2]["duration_ms"] == 2000 and Path(p["exports"]["master_mp4"]).exists()
    assert kinds(b.paid()) == ["effect"] * 2
    assert "has no Sound tool" in b.run("audio", "effect", "fx", "--prompt", "signed out", ok=False)
    asked = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "crimson_add_sound", "arguments": {"project_id": "fx", "prompt": "A bell", "seconds": 3, "start_ms": 50}}})
    b.run("mcp", stdin=asked + "\n")
    c = b.load("fx")["audio_clips"][-1]
    assert (c["name"], c["duration_ms"], c["start_ms"], c["ask_ms"]) == ("A bell", 3000, 50, 3000), c


def main():
    tests = {name[5:].replace("_", " "): test for name, test in globals().items() if name.startswith("test_")}
    workers = 1 if os.environ.get("CRIMSON_SERIAL_FILMS") == "1" else 4
    with tempfile.TemporaryDirectory(prefix="crimson-films-") as name, ThreadPoolExecutor(workers) as pool:
        # Keep spaces in the project paths to exercise argument quoting, outside Clang's dependency files.
        program = Path(name).resolve()
        build(program)
        fixture_images = prepare_fixture_images(program / "fixture-images")
        running = [
            (said, pool.submit(test, Bench(program, program / f"test {n}", fixture_images=fixture_images)))
            for n, (said, test) in enumerate(tests.items())
        ]
        for said, result in running:
            result.result()
            print("ok", said)
    print("Films passed against a local double, with no live requests.")


if __name__ == "__main__":
    if sys.argv[1:2] in (["--mock"], ["--baku"], ["--codex"]):
        target = Path.cwd() if sys.argv[1] == "--mock" else Path(os.environ["CRIMSON_HOME"]).parent
        try:
            {"--mock": mock_curl, "--baku": mock_baku, "--codex": mock_codex}[sys.argv[1]](target, sys.argv[2:])
        except Exception:
            (target / "failure").write_text(traceback.format_exc())
            sys.exit(2)
    else:
        main()
