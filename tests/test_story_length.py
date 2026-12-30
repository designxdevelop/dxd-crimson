"""Run python3 tests/test_story_length.py after building bin/crimson.

CRIMSON_BIN may point at a packaged CLI. Add --with-mock to build the existing
test_films double in a temporary copy and check multi-request planning too.
Only the local automation API on loopback is used. No provider account or credentials needed.
"""
import argparse
import json
from pathlib import Path
import tempfile

from stand_in import isolated_home
from test_studio import BASE, BINARY, ROOT, run, studio


def limits(low=0, target=0, high=0):
    return {"min_ms": low, "target_ms": target, "max_ms": high}


def environment(home):
    # An explicit invalid value also prevents falling back to a system key store.
    # Disposable MCP clients have no need to prefetch optional desktop tools.
    return dict(isolated_home(home), CRIMSON_HOME=str(home / "workspace"), CRIMSON_ROOT=str(ROOT),
                CRIMSON_MCP_AUTO_SETUP="0",
                GEMINI_API_KEY="no key", OPENAI_API_KEY="no key", ANTHROPIC_API_KEY="no key", OPENCODE_API_KEY="no key")


def cli(env, *args, success=True, binary=BINARY):
    return run(env, binary, *args, "--workspace", env["CRIMSON_HOME"], success=success)


def manifest(env):
    return Path(env["CRIMSON_HOME"]) / "projects/reel/project.json"


def schedule(result, length, frames, count=None):
    project, timeline = result["project"], result["timeline"]
    assert project["story_length"] == length, project["story_length"]
    assert project["format"]["fps"] == timeline["fps"] == 24
    assert timeline["total_frames"] == frames, (timeline["total_frames"], frames)
    assert timeline["total_ms"] == frames * 1000 // 24
    ids = [s["id"] for s in project["shots"]]
    assert ids and len(set(ids)) == len(ids) and ids == [s["id"] for s in timeline["shots"]]
    if count is not None:
        assert len(ids) == count, (len(ids), count)
    cursor = 0
    for shot in timeline["shots"]:
        assert shot["start_frame"] == cursor and shot["frames"] > 0
        cursor += shot["frames"]
        assert shot["end_frame"] == cursor
    assert cursor == frames
    return project


def packaged(env):
    cli(env, "init", "Lighthouse", "--id", "reel", "--fps", "24", "--brief", "A keeper lights the lamp.")
    path = manifest(env)

    def show():
        return json.loads(cli(env, "show", "reel", "--json"))

    def outline(*args):
        cli(env, "plan", "reel", "--template", *args)
        result = show()
        assert json.loads(path.read_bytes())["story_length"] == result["project"]["story_length"]
        return result

    initial = show()
    half_hour = outline("--target", "30m")
    schedule(half_hour, limits(target=1800000), 43200, 360)
    assert half_hour["timeline"]["timecode"] == "00:30:00:00"
    # Loading a saved target in another invocation keeps the same duration.
    schedule(outline("--brief", "A ship finds its way home."), limits(target=1800000), 43200, 360)
    span = limits(low=180000, high=300000)
    schedule(outline("--auto-length", "--min", "3:00", "--max", "5m"), span, 4320)
    schedule(outline("--target", "240s", "--shots", "60"), limits(180000, 240000, 300000), 5760, 60)
    # A fractional maximum is rounded down, never up across the constraint.
    schedule(outline("--auto-length", "--max", "1.999"), limits(high=1999), 47)
    schedule(outline("--auto-length"), limits(), initial["timeline"]["total_frames"], len(initial["project"]["shots"]))

    before = path.read_bytes()
    for args in (("--min", "5m", "--max", "3m"), ("--min", "3m", "--target", "90"),
                 ("--target", "30:60"), ("--target", "1:00:01"), ("--target", "30m", "--shots", "1"),
                 ("--min", "2.001", "--max", "2.003")):  # no whole frame fits
        cli(env, "plan", "reel", "--template", "--brief", "Must not be saved.", *args, success=False)
        assert path.read_bytes() == before, args
    print("CLI passed. Half-hour outline, saved constraints, exact frame bounds and invalid edits.")


def web(env):
    path = manifest(env)
    with studio(env) as request:
        project = request("GET", BASE)["project"]
        before = path.read_bytes()
        # Estimating a dictated brief never reads the website, edits the film
        # or starts a planner. Durations and shot counts can each drive cost.
        brief = "A two minute brand film for a.example"
        local = {"brief": brief, "prefer_local_3d": True}
        for options, length, calls in [
            ({}, limits(target=120000), 4),
            ({"shot_count": 33}, limits(target=120000), 5),
            ({"story_length": limits(high=300000)}, limits(high=300000), 1),
            ({"story_length": limits(target=45000)}, limits(target=45000), 2),
            ({"prefer_local_3d": False}, limits(target=120000), 1),
            ({"prefer_local_3d": False, "mixed_3d": True}, limits(target=120000), 4),
            ({"via": "device"}, limits(target=120000), 0),
            ({"via": "template"}, limits(target=120000), 0),
        ]:
            info = request("POST", "/api/plan-info", dict(local, **options))
            assert info == {"story_length": length, "writer_parts": calls}, info
        # Wrong endpoint, stale quote or stale version all stop before a
        # writer could run, on machines with or without an on-device model.
        request("POST", BASE + "/plan", local, headers={"X-Crimson-Writing-Requests": "1"}, status=409)
        request("POST", "/api/plan-info", {"brief": brief, "mixed_3d": True, "via": "device"}, status=400)
        request("POST", BASE + "/plan", {"brief": brief, "mixed_3d": True}, headers={"X-Crimson-Writing-Requests": "1"}, status=409)
        request("POST", BASE + "/plan", dict(local, mixed_3d=True), status=400)
        request("POST", BASE + "/plan", dict(local, via="device"), status=400)
        request("POST", BASE + "/cinemify", dict(local, via="device"), status=400)
        preview = BASE + "/provider-preview"
        for via in ("", "device", "template"):
            request("POST", preview, dict(local, via=via), status=400)
        request("POST", preview, dict(local, via="provider", prefer_local_3d=False), status=400)
        request("POST", preview, dict(local, via="provider", mixed_3d=True), status=400)
        paid = dict(local, via="provider")
        quote = request("POST", preview, paid)
        assert quote["provider"] == "gemini" and quote["requests"] == 4
        assert quote["updated_at_ms"] == project["updated_at_ms"]
        request("POST", preview, dict(paid, approval=dict(quote, requests=3)), status=409)
        request("POST", preview, dict(paid, approval=quote, style="Different treatment"), status=409)
        request("POST", preview, dict(paid, approval=quote, site_use="show"), status=409)
        request("POST", BASE + "/plan", dict(paid, approval=quote), status=400)
        request("POST", BASE + "/cinemify", dict(paid, approval=quote), status=400)
        routed = request("POST", preview, dict(local, via="opencode", shot_count=33))
        assert routed["provider"] == "opencode" and routed["requests"] == 5
        make = BASE + "/make-local-preview"
        request("POST", make, dict(local, via="device", approval=quote), status=400)
        request("POST", make, local, headers={"X-Crimson-Revision": "1"}, status=409)
        for bad in ({"brief": "   "}, {"via": "provider"}, {"prefer_local_3d": False}, {"mixed_3d": True},
                    {"shot_count": 2}, {"site_use": "promo"}, {"silent": "true"},
                    {"shot_count": 25}, {"story_length": limits(target=125000)}, {"site_use": "show"}):
            request("POST", make, dict(local, **bad), status=400)
        assert path.read_bytes() == before
        result = request("POST", BASE + "/plan", {"via": "template", "brief": "A two minute film about rain"})
        schedule(result, limits(target=120000), 2880)
        project = result["project"]
        project["story_length"] = limits(90000, 180000, 300000)
        # The local API save duration action updates the project without replacing the edit.
        saved = request("PUT", BASE, project)["project"]
        assert saved["story_length"] == project["story_length"] and saved["shots"] == project["shots"]
        assert not saved["prefer_local_3d"]
        before = path.read_bytes()
        for draft in [{"brief": "   "}, {"brief": "Test", "story_length": limits(5000, 3000)}]:
            request("POST", BASE + "/cinemify", draft, status=400)
            assert path.read_bytes() == before
        body = {"via": "template", "brief": "The tide turns.", "prefer_local_3d": True}
        result = request("POST", BASE + "/plan", body)
        assert result["ok"] and result["project"]["prefer_local_3d"]
        schedule(result, project["story_length"], 4320, 36)
        target = limits(180000, 300000, 360000)
        result = request("POST", BASE + "/plan", dict(body, story_length=target, shot_count=75, prefer_local_3d=False))
        assert not result["project"]["prefer_local_3d"]
        assert result["ok"]
        schedule(result, target, 7200, 75)
        schedule(request("GET", BASE), target, 7200, 75)
        before = path.read_bytes()
        for bad in ({"story_length": limits(300000, 180000)}, {"story_length": limits(high=3600001)}, {"shot_count": 181}):
            request("POST", BASE + "/plan", {**body, **bad}, status=400)
            assert path.read_bytes() == before, bad
    schedule(json.loads(cli(env, "show", "reel", "--json")), target, 7200, 75)
    print("Local API passed. Saved timing, offline planning, invalid requests and reopening in the CLI.")


def local_sections(home, env, binary):
    """Only the isolated transport may answer these provider requests."""
    from test_direction import response, scene, shot
    from test_films import ANSWER, noted

    def invoke(*args, success=True):
        return cli(env, *args, binary=binary, success=success)

    pid = "press-run"
    invoke("init", "Press", "--empty", "--id", pid, "--fps", "24")
    path = Path(env["CRIMSON_HOME"]) / "projects" / pid / "project.json"
    # The writer reuses a set in the project, with one moving letter per visit.
    original = json.loads(path.read_bytes())
    original["worlds"] = [{"id": "press", "renderer": "baku_3d", "scene": scene()}]
    path.write_text(json.dumps(original))
    before = path.read_bytes()

    def supply(n):
        paper = [dict(name=f"Pass {i}", prompt="Hold the letter.", kind="baku_3d",
                      look="world", beats=10) for i in range(1, n + 1)]
        angles = [shot(f"shot-{i:02d}", {"camera": {"lens": 40 + i}}) for i in range(1, n + 1)]
        angles[-1] = shot(f"shot-{n:02d}", {"objects": [{"id": "letter", "keys": [{"t": 1, "position": [1, 2, 3]}]}]})
        take = dict(ANSWER, cast=[], bpm=120, shots=paper, seconds=n * 5, music="",
                    brand=dict(name="Platen", color="#345678", tagline="In print."),
                    production=dict(response(), shots=angles, worlds=[]))
        (home / "answer.json").write_text(json.dumps(take))

    log = home / "calls"
    request = ("plan", pid, "--local", "--brief", "Track the letter through the press.", "--target", "2:00")
    explicit = (*request, "--shots", "24")
    # A full locally authored answer remains one source-bound exchange.
    supply(24)
    packet = json.loads(invoke(*explicit, "--request"))
    assert "SECTION 1 OF" not in packet["prompt"] and "Use exactly 24 shots" in packet["prompt"]
    validate = (*explicit, "--dry-run", "--response", home / "answer.json", "--source")
    invoke(*validate, "stale", success=False)
    assert len(json.loads(invoke(*validate, packet["source"]))["shots"]) == 24
    assert not noted(log) and path.read_bytes() == before

    # A stopped section never commits the preceding sections or their poses.
    supply(6)
    refuse = home / "refuse"
    refuse.write_text("SECTION 2 OF 4")
    invoke(*explicit, success=False)
    failed = noted(log)
    assert len(failed) == 2 and failed[-1]["refused"] and path.read_bytes() == before
    refuse.unlink()

    for plan in [explicit, request]:
        invoke(*plan)
        calls = noted(log)
        assert len(calls) == 4 and all(c["kind"] == "text" for c in calls)
        for i, call in enumerate(calls):
            prompt = call["prompt"]
            assert f"SECTION {i + 1} OF 4" in prompt and "Return 30 in seconds" in prompt
            assert ("Use exactly 6 shots" if plan == explicit else "Use at most 8 shots") in prompt
            assert "production" in call["schema"]["required"]
            if i:
                assert response()["bible"] in prompt and "Continue from this final shot" in prompt
                assert "Pass 3 → Pass 4" in prompt and "Platen" in prompt and "#345678" in prompt
                assert f'"elapsed_ms":{i * 30000}' in prompt and '"position":[1,2,3]' in prompt
            else:
                assert "Continuity at this cut" not in prompt and "Previous sections, in order" not in prompt
        result = json.loads(invoke("show", pid, "--json"))
        film = schedule(result, limits(target=120000), 2880, 24)
        assert len(film["worlds"]) == 1 and all(s["world"] == "press" for s in film["shots"])
        assert json.loads(invoke("scene", pid, "shot-19"))["objects"][0]["position"] == [1, 2, 3]

    # A shot count alone splits the response without creating a phantom 0:00
    # target or losing the previous cut's clock.
    supply(6)
    invoke("plan", pid, "--local", "--auto-length", "--shots", "18")
    calls = noted(log)
    assert len(calls) == 3 and all("Return the seconds for this part alone" in c["prompt"] for c in calls)
    schedule(json.loads(invoke("show", pid, "--json")), limits(), 2160, 18)
    print("Local writer passed. Four bounded 3D sections, camera continuity, rollback and offline exchange.")


def mixed_sections(home, env, binary):
    from test_direction import response
    from test_films import ANSWER, noted
    from test_local_story import editor_job

    def invoke(*args, success=True):
        return cli(env, *args, binary=binary, success=success)

    pid = "mixed-press"
    brief = "Track a letter in 3D, cut to Ida speaking, then return to the press."
    invoke("init", "Mixed press", "--id", pid, "--empty", "--fps", "24")
    path = Path(env["CRIMSON_HOME"]) / "projects" / pid / "project.json"
    before = path.read_bytes()
    log = home / "calls"
    args = ("plan", pid, "--mixed", "--brief", brief, "--shots", "3", "--target", "12")
    for flag in ("--local", "--no-local", "--on-device", "--preview", "--render"):
        invoke(*args, flag, success=False)
    packet = json.loads(invoke(*args, "--request"))
    assert "production" in packet["schema"]["required"] and "gemini_veo" in packet["prompt"]
    assert not noted(log) and path.read_bytes() == before
    production = response()
    production["shots"][1]["id"] = "shot-03"
    production["shots"].insert(1, dict(id="shot-02", treatment="Match the light.", renderer="", template="",
                                        world="", reset_world=False, scene_json="", bloodshot_json="", limitation=""))
    local = dict(kind="baku_3d", look="world", beats=8)
    film = dict(kind="gemini_veo", name="Ida", beats=8, cast=["Ida"], dialogue="Ida: Look.", prompt="Ida waves.")
    answer = dict(ANSWER, cast=ANSWER["cast"][:1], seconds=12, bpm=120, music="", production=production,
                  shots=[dict(local, name="Press", prompt="Follow the letter."), film,
                         dict(local, name="Return", prompt="The letter settles.")])
    reply = home / "answer.json"
    reply.write_text(json.dumps(answer))
    invoke(*args, "--dry-run", "--response", reply, "--source", packet["source"])
    assert not noted(log) and path.read_bytes() == before
    invoke(*args)
    call, = noted(log)
    assert call["kind"] == "text" and "production" in call["schema"]["required"]
    kinds = call["schema"]["properties"]["shots"]["items"]["properties"]["kind"]["enum"]
    assert "gemini_veo" in kinds and "baku_3d" in kinds
    p = schedule(json.loads(invoke("show", pid, "--json")), limits(target=12000), 288, 3)
    assert p["mixed_3d"] and not p["prefer_local_3d"] and p["provider"]["active"] == "gemini"
    a, b, c = p["shots"]
    assert a["world"] == c["world"] == "press" and a["template"] == c["template"] == "directed"
    assert b["kind"] == "gemini_veo" and b["cast"] == ["Ida"] and b["dialogue"] == film["dialogue"]
    assert not b["render_override"] and not b["local_issue"] and b["treatment"] == "Match the light."
    assert json.loads(invoke("scene", pid, "shot-03"))["objects"][0]["position"] == [1, 2, 3]
    report = json.loads(invoke("render", pid, "--dry-run"))
    assert [s["requires_local"] for s in report["queue"]] == [True, False, True] and report["estimated_cents"] > 0
    assert not noted(log)
    # The native storyboard action sends just one writing request, even with AI dialogue.
    job = editor_job(env, binary, dict(p, worlds=[]), kind="plan", preview=False, text=brief)
    assert job[-1]["plan"]["shots"][1]["kind"] == "gemini_veo" and [c["kind"] for c in noted(log)] == ["text"]
    invoke("direction", pid, "--local")
    invoke("render", pid, "--dry-run", success=False)
    with studio(env, binary) as request:
        result = request("POST", "/api/projects/" + pid + "/plan", dict(brief=brief, mixed_3d=True, shot_count=3))
        assert result["project"]["mixed_3d"] and not result["project"]["prefer_local_3d"]
        assert [c["kind"] for c in noted(log)] == ["text"]
    print("Mixed storyboard passed. Shared 3D set, AI dialogue, native job, CLI and API. Only text requested.")


def mock_sections(home):
    # This build redirects the provider transport to a local executable and
    # disables system key lookups. Never give the packaged binary a provider task.
    from test_films import ANSWER, KEYS, PROGRAM, build, noted

    program = home / "double"
    program.mkdir()
    build(program)
    env = dict(environment(home), CRIMSON_ROOT=str(program))
    binary = program / PROGRAM

    def invoke(*args, success=True):
        return cli(env, *args, success=success, binary=binary)

    invoke("init", "Lighthouse", "--id", "reel", "--fps", "24")
    # The default Gemini route has no key. Its automatic local outline must
    # honor the requested duration without even invoking the transport.
    invoke("plan", "reel", "--brief", "Ida checks the lighthouse.", "--target", "3m")
    schedule(json.loads(invoke("show", "reel", "--json")), limits(target=180000), 4320, 36)
    assert not noted(home / "calls")
    # A starter outline cannot fulfill a mixed request. Keep the existing edit intact.
    before = manifest(env).read_bytes()
    invoke("plan", "reel", "--mixed", "--brief", "A 3D set and a filmed interview.", success=False)
    assert manifest(env).read_bytes() == before and not noted(home / "calls")
    env.update(KEYS)
    # Both editors request only text. A draft with a URL must neither film
    # a site nor change the on-disk edit, even if the provider answers badly.
    draft = {"brief": "A letterpress invitation. https://example.org", "style": "Dry humor",
             "aspect": "4:5", "story_length": limits(target=9000), "prefer_local_3d": True}
    notes = {"direction": "Stay on the paper as the type lifts.", "why": "The impression reveals the date."}
    before = manifest(env).read_bytes()
    (home / "answer.json").write_text(json.dumps(notes))
    with studio(env, binary) as request:
        assert request("POST", BASE + "/cinemify", draft) == notes
        call, = noted(home / "calls")
        assert call["kind"] == "text" and set(call["schema"]["required"]) == set(notes)
        assert json.loads(call["prompt"].splitlines()[-1]) == draft
        assert "Prefer locally rendered 3D" in call["prompt"] and "lighthouse" not in call["prompt"]
        assert manifest(env).read_bytes() == before
        (home / "answer.json").write_text('{"direction": "   ", "why": "Missing"}')
        request("POST", BASE + "/cinemify", draft, status=500)
        assert len(noted(home / "calls")) == 1 and manifest(env).read_bytes() == before
    (home / "answer.json").write_text(json.dumps(notes))
    project = json.loads(before)
    spec = {"kind": "cinemify", "root": env["CRIMSON_HOME"], "repo_root": str(program), "project": project}
    response = run(env, binary, "job", data=json.dumps(spec).encode()).decode()
    event, = [json.loads(line[1:]) for line in response.splitlines() if line.startswith("@{")]
    assert event["done"] and not event["error"] and not event["plan"]
    assert event["suggestion"]["notes"] == notes and event["suggestion"]["source"]["brief"] == project["brief"]
    call, = noted(home / "calls")
    assert call["kind"] == "text" and "Prefer locally" not in call["prompt"]
    assert manifest(env).read_bytes() == before
    print("Cinemify passed. One text request, draft-only review, no project writes or media.")
    # Twenty image shots per section. Only text planning requests are expected.
    shots = [{"name": f"Beacon {i + 1}", "kind": "gemini_image", "beats": 6, "cast": ["Ida"],
              "prompt": f"Ida walks through room {i + 1}."} for i in range(20)]
    shots[0]["credit"] = "Keeper"
    answer = dict(ANSWER, shots=shots, cast=ANSWER["cast"][:1], seconds=100, music="")
    (home / "answer.json").write_text(json.dumps(answer), encoding="utf-8")
    plan = ("plan", "reel", "--brief", "Ida checks the lighthouse.", "--target", "5m", "--shots", "60")
    before = manifest(env).read_bytes()
    refusal = home / "refuse"
    refusal.write_text("SECTION 2 OF 3", encoding="utf-8")
    invoke(*plan, success=False)
    failed = noted(home / "calls")
    assert len(failed) == 2 and failed[-1]["refused"]
    assert manifest(env).read_bytes() == before, "A partial response replaced the saved edit"
    refusal.unlink()
    invoke(*plan)
    calls = noted(home / "calls")
    assert [c["kind"] for c in calls] == ["text"] * 3
    for i, call in enumerate(calls, 1):
        prompt = call["prompt"]
        assert f"SECTION {i} OF 3" in prompt and "Use exactly 20 shots" in prompt
        if i > 1:
            assert "THE CAST SO FAR" in prompt and "Ida" in prompt
            assert "Continue from this final shot" in prompt and "Beacon 20" in prompt
    result = json.loads(invoke("show", "reel", "--json"))
    saved = schedule(result, limits(target=300000), 7200, 60)
    assert [m["name"] for m in saved["cast"]] == ["Ida"]
    assert [s["start_frame"] for s in result["timeline"]["shots"][::20]] == [0, 2400, 4800]
    assert len({layer["id"] for layer in saved["layers"]}) == 3
    assert [layer["start_ms"] // 100000 for layer in saved["layers"]] == [0, 1, 2]
    print("Mock planner passed. Offline fallback, section continuity, joined timeline, credits and failed section rollback.")
    local_sections(home, env, binary)
    mixed_sections(home, env, binary)
    from test_direction import mock_direction
    mock_direction(home, env, binary)
    from test_local_story import verify_preview, verify_writer
    verify_preview(home, env, binary)
    verify_writer(home, env, binary)
    from test_web_provider_preview import verify_provider_cli, verify_provider_preview
    verify_provider_cli(home / "provider-cli", program)
    verify_provider_preview(home / "provider-preview", program)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-mock", action="store_true", help="also build the isolated local provider double")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="crimson-story-") as tmp:
        env = environment(Path(tmp).resolve())
        packaged(env)
        web(env)
    if args.with_mock:
        # Also exercise the actual CLI and MCP with no keys. The provider
        # transport used by the remaining tests lives in a separate build.
        import unittest
        import test_film_permissions
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_film_permissions)
        if not unittest.TextTestRunner().run(suite).wasSuccessful():
            raise SystemExit(1)
        with tempfile.TemporaryDirectory(prefix="crimson-story-mock-") as tmp:
            mock_sections(Path(tmp).resolve())
