"""End-to-end direction tests using the offline planner double in test_films.

Run alone with python3 tests/test_direction.py, or in test_story_length.py
--with-mock. The package under test has no production network transport or
Keychain reader. The only HTTP requests go to its loopback Web Studio.
"""
from copy import deepcopy
import json
from pathlib import Path
import tempfile

from test_films import ANSWER, KEYS, PROGRAM, build, ffmpeg, noted
from test_studio import run, studio


def scene():
    return {"version": 1, "camera": {"position": [0, -4, 2], "target": [0, 0, 0], "lens": 40},
            "objects": [{"id": "letter", "type": "box", "size": [2, 1, .03], "material": "paper"}],
            "materials": [{"id": "paper", "color": "#bfa77a"}], "lights": []}


def shot(sid, change):
    return {"id": sid, "treatment": "Watch the letter, not the flame.", "renderer": "baku_3d",
            "template": "directed", "world": "press", "reset_world": False, "scene_json": json.dumps(change),
            "bloodshot_json": "", "limitation": ""}


def response():
    start = {"objects": [{"id": "letter", "keys": [{"t": 1, "position": [1, 2, 3]}]}]}
    return {"bible": "Wax seals. Blue in the edges of the light.",
            "worlds": [{"id": "press", "renderer": "baku_3d", "scene_json": json.dumps(scene())}],
            "shots": [shot("shot-01", start), shot("shot-02", {"camera": {"lens": 70}})]}


def mock_direction(home, env, binary):
    def invoke(*args, ok=True):
        return run(env, binary, *args, "--workspace", env["CRIMSON_HOME"], success=ok)

    def answer(data):
        (home / "answer.json").write_text(json.dumps(data))

    def calls():
        return noted(home / "calls")

    def saved():
        return json.loads(path.read_bytes())

    def scene_of(shot_id):
        return json.loads(invoke("scene", pid, shot_id))

    pid, vision = "press", "Etched paper and candlelight. No camera movement."
    api = "/api/projects/" + pid
    invoke("init", "Letter", "--empty", "--id", pid)
    for i, action in enumerate(["A letter drifts.", "It settles."], 1):
        invoke("shot", "add", pid, "--kind", "gemini_image", "--id", f"shot-0{i}", "--name", f"View {i}", "--prompt", action)
    path = Path(env["CRIMSON_HOME"]) / "projects" / pid / "project.json"
    before = path.read_bytes()
    answer(response())
    assert not calls()
    with studio(env, binary) as request:
        assert request("GET", api)["direction_scope"] == {"automatic": 2, "manual": 0, "requests": 1, "with_manual": 1}
        form = {"updated_at_ms": saved()["updated_at_ms"], "creative_direction": vision}
        preview = request("POST", api + "/cinemify-storyboard", form)
        assert preview["bible"] == response()["bible"] and path.read_bytes() == before
        call, = calls()
        assert call["kind"] == "text" and set(call["schema"]["required"]) == set(response())
        assert vision in call["prompt"] and "A letter drifts." in call["prompt"] and str(home) not in call["prompt"]
        malformed = deepcopy(response())
        malformed["shots"][1]["scene_json"] = '{"camera":{"script":"oops"}}'
        answer(malformed)
        request("POST", api + "/cinemify-storyboard", form, status=400)
        assert path.read_bytes() == before and len(calls()) == 1
        answer(response())
        # Apply a review without changing provider methods. Enabling the
        # preference later must use the approved scene data without a new call.
        body = {**form, "proposal": preview}
        project = request("POST", api + "/direction", body)["project"]
        assert project["creative_direction"] == vision and project["creative_bible"] == preview["bible"]
        assert all(s["standby"] and s["kind"] == "gemini_image" for s in project["shots"])
        stale = deepcopy(project)
        request("POST", api + "/direction", body, status=409)
        project = request("POST", api + "/direction", {"prefer_local_3d": True})["project"]
        assert [s["kind"] for s in project["shots"]] == ["baku_3d"] * 2
        stale["shots"][0]["name"] = "Accidental rename"
        revision = {"X-Crimson-Revision": str(stale["updated_at_ms"])}
        request("PUT", api + "/shots/shot-01", stale["shots"][0], headers=revision, status=409)
        request("PUT", api, stale, headers=revision, status=409)
        request("POST", api + "/shots/shot-01/render", {}, headers=revision, status=409)
        assert saved()["shots"][0]["world"] == "press" and saved()["shots"][0]["kind"] == "baku_3d"
        assert not calls()
        assert scene_of("shot-02")["objects"][0]["position"] == [1, 2, 3]
        assert scene_of("shot-02")["camera"]["lens"] == 70
        # The desktop and Web Studio share this camera path. Only the
        # requested overrides are stored, so later directions can still flow.
        optics = api + "/shots/shot-02/optics"
        current = request("GET", optics)
        assert float(current["lens"]) == 70 and not current["orthographic"]
        request("POST", optics, {**current, "id": "shot-01"}, status=400)
        request("POST", optics, {**current, "lens": "0"}, status=400)
        request("POST", optics, {**current, "aperture": "2.8", "focus": "4.75", "exposure": "-0.5"})
        request("POST", optics, current, status=409)
        new_view = scene_of("shot-02")
        assert new_view["camera"]["lens"] == 70 and new_view["camera"]["focus"] == 4.75
        assert new_view["camera"]["aperture"] == 2.8 and new_view["finish"]["exposure"] == -.5
        assert new_view["objects"][0]["position"] == [1, 2, 3]
        assert not calls()
        # A targeted revision from the provider sends a sparse patch. It
        # doesn't flatten the set, change the original actions or reset time.
        answer({"bible": "", "worlds": [], "shots": [shot("shot-02", {"camera": {"lens": 85}})]})
        revision = {"shot_id": "shot-02", "instruction": "Change just the lens."}
        preview = request("POST", api + "/cinemify-storyboard", revision)
        call, = calls()
        assert "current_view" in call["prompt"] and "Change just the lens" in call["prompt"]
        edited = request("POST", api + "/direction", {**revision, "proposal": preview})["project"]
        assert edited["creative_bible"] == project["creative_bible"] and edited["shots"][0] == project["shots"][0]
        assert scene_of("shot-02")["camera"]["lens"] == 85
        surfaces = api + "/shots/shot-02/materials"
        current = request("GET", surfaces)
        paper, = current["entries"]
        assert paper["id"] == "paper" and paper["color"] == "#bfa77a"
        request("POST", surfaces, {**current, "id": "shot-01"}, status=400)
        for bad in ({"texture": "missing"}, {"roughness": "2"}, {"color": "nope"}):
            request("POST", surfaces, {**current, "entries": [{**paper, **bad}]}, status=400)
        update = {**paper, "color": "#9b7245", "roughness": "0.65"}
        request("POST", surfaces, {**current, "entries": [update]})
        request("POST", surfaces, current, status=409)
        assert scene_of("shot-02")["materials"][0]["color"] == "#9b7245"
        assert scene_of("shot-01")["materials"][0]["color"] == "#bfa77a"
        assert scene_of("shot-02")["camera"]["lens"] == 85 and not calls()
        request("POST", api + "/shots", {"id": "unsafe", "name": "Out of scope", "kind": "gemini_veo", "prompt": "Talk."}, status=201)
        request("POST", api + "/shots/unsafe/render", {}, status=409)
        request("POST", api + "/render-all", {}, status=409)
        # A preflight refusal happens before even the first local scene runs.
        assert not any(s["video_path"] for s in saved()["shots"]) and not calls()
    invoke("render", pid, "--shot", "unsafe", "--budget", "0", ok=False)
    assert not calls()
    prior = path.read_bytes()
    invoke("direction", pid, "--quality", "custom", "--long-edge", "63", ok=False)
    assert path.read_bytes() == prior
    patch = home / "change.json"
    patch.write_text('{"materials":[{"id":"paper","roughness":0.87}]}')
    invoke("scene", pid, "shot-02", "--patch", str(patch))
    assert scene_of("shot-02")["materials"][0]["roughness"] == .87
    assert "roughness" not in scene_of("shot-01")["materials"][0]
    invoke("scene", pid, "shot-02", "--reset")
    assert "position" not in scene_of("shot-02")["objects"][0]
    assert scene_of("shot-02")["camera"]["lens"] == 85
    invoke("scene", pid, "shot-02", "--continue")
    assert scene_of("shot-02")["objects"][0]["position"] == [1, 2, 3]
    assert not calls()
    # Frame review is a separate, explicit opt-in. Bind it to the current
    # project, and test three actual decoded pictures (start, middle and end).
    invoke("cinemify", pid, "--review-frames", ok=False)
    invoke("cinemify", pid, "--shot", "shot-02", "--review-frames", ok=False)
    assert not calls()
    review = saved()
    external = home / "outside.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=2", "-c:v", "libx264", external)
    review["shots"][1].update(video_path=str(external), trim_in_ms=250, duration_ms=1500)
    path.write_text(json.dumps(review))
    invoke("cinemify", pid, "--shot", "shot-02", "--review-frames", ok=False)
    assert not calls()
    take_path = path.parent / "renders" / "saved.mp4"
    take_path.parent.mkdir(exist_ok=True)
    external.replace(take_path)
    review["shots"][1]["video_path"] = str(take_path)
    path.write_text(json.dumps(review))
    before = path.read_bytes()
    invoke("cinemify", pid, "--shot", "shot-02", "--change", "Only the lens")
    text, = calls()
    assert "Current take shot-02" not in text["prompt"] and str(take_path) not in text["prompt"]
    # The CLI can hand the three labelled stills to an offline writer.
    # A request without that flag remains strictly text only.
    import base64
    text_only = json.loads(invoke("cinemify", pid, "--shot", "shot-02", "--request"))
    assert "frames" not in text_only
    offline = json.loads(invoke("cinemify", pid, "--shot", "shot-02", "--request", "--review-frames"))
    assert offline["source"] == text_only["source"] and "do not invent motion" in offline["prompt"].lower()
    assert len(offline["frames"]) == 3 and str(take_path) not in json.dumps(offline)
    for at, frame in zip((150, 750, 1350), offline["frames"]):
        assert f"+{at} ms" in frame["label"] and frame["mime"] == "image/jpeg"
        assert base64.b64decode(frame["data"], validate=True).startswith(b"\xff\xd8\xff")
    assert not calls() and path.read_bytes() == before
    report = json.loads(invoke("cinemify", pid, "--shot", "shot-02", "--review-frames"))
    visual, = calls()
    assert "3 take frames" in report["log"]
    assert visual["prompt"].count("Current take shot-02") == 3 and str(take_path) not in visual["prompt"]
    for at in (150, 750, 1350):
        assert f"+{at} ms" in visual["prompt"]
    assert "do not invent motion" in visual["prompt"].lower()
    assert path.read_bytes() == before and not list((Path(env["CRIMSON_HOME"]) / "tmp").glob("take-*.jpg"))
    # The edit clock still runs forward when the selected take plays backwards.
    review["format"]["fps"] = 24
    review["shots"][1]["motion"] = {"reverse": True}
    path.write_text(json.dumps(review))
    reversed_source = path.read_bytes()
    invoke("cinemify", pid, "--shot", "shot-02", "--review-frames")
    backwards, = calls()
    positions = [backwards["prompt"].index(f"(source {ms} ms)") for ms in (1583, 958, 375)]
    assert positions == sorted(positions)
    assert path.read_bytes() == reversed_source
    assert not list((Path(env["CRIMSON_HOME"]) / "tmp").glob("take-*.jpg"))
    print("Direction passed. Review, atomic apply, local activation, refusal, lens edits, continuity and opt-in frames.")

    # Use the standalone planning route to exercise local planning in the
    # original single provider request. Reopen the edit in another process.
    pid = "local-plan"
    invoke("init", "Local plan", "--empty", "--id", pid)
    script = dict(ANSWER, cast=[], seconds=8, music="", shots=[
        {"name": "First", "kind": "baku_3d", "look": "world", "prompt": "A letter drifts."},
        {"name": "Second", "kind": "gemini_image", "prompt": "It settles."}], production=response())
    answer(script)
    invoke("plan", pid, "--local", "--vision", vision, "--brief", "A folded letter", "--shots", "2")
    call, = calls()
    assert call["kind"] == "text" and "production" in call["schema"]["required"] and vision in call["prompt"]
    project = json.loads(invoke("show", pid, "--json"))["project"]
    assert project["creative_direction"] == vision and project["creative_bible"] == response()["bible"]
    assert project["prefer_local_3d"] and all(s["kind"] == "baku_3d" for s in project["shots"])
    assert scene_of("shot-02")["objects"][0]["position"] == [1, 2, 3]
    assert not calls()
    print("AI Plan passed. Single writing request with ready-to-render local instructions.")

    pid = "outside"
    invoke("init", "Offline", "--empty", "--id", pid)
    for i in range(1, 3):
        invoke("shot", "add", pid, "--kind", "gemini_image", "--id", f"shot-0{i}", "--name", f"Shot {i}")
    invoke("direction", pid, "--local", "--vision", vision)
    exported = json.loads(invoke("cinemify", pid, "--request"))
    assert vision in exported["prompt"] and str(home) not in exported["prompt"]
    answer(response())
    args = ("cinemify", pid, "--response", str(home / "answer.json"), "--source")
    invoke(*args, "old-source", ok=False)
    proposal = home / "reviewed.json"
    proposal.write_bytes(invoke(*args, exported["source"]))
    invoke("cinemify", pid, "--apply", str(proposal), "--skip", "shot-02")
    assert scene_of("shot-01")["objects"][0]["keys"][0]["t"] == 1
    assert json.loads(invoke("show", pid, "--json"))["project"]["shots"][1]["kind"] == "gemini_image"
    assert not calls()
    print("Offline interchange passed. CLI request, response, stale-source refusal, selective application.")


if __name__ == "__main__":
    from test_story_length import environment
    with tempfile.TemporaryDirectory(prefix="crimson-direction-") as tmp:
        home = Path(tmp).resolve()
        program = home / "double"
        program.mkdir()
        build(program)
        mock_direction(home, dict(environment(home), **KEYS, CRIMSON_ROOT=str(program)), program / PROGRAM)
