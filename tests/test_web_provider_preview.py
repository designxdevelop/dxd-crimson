"""Provider-written, locally rendered previews. Run test_story_length.py --with-mock.

Only an isolated test_films build may use these synthetic keys. The provider
and Baku sessions are doubles. Scene validation, storage and assembly are real.
"""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess
import wave

from stand_in import EXE, stand_in
from test_direction import response
from test_films import ANSWER, KEYS, PROGRAM, noted
from test_story_length import cli, environment, limits, manifest, schedule
from test_studio import ROOT, run, studio


def private_environment(home, program):
    home.mkdir()
    binary = program / PROGRAM
    # A packaged binary could place genuine orders. Use the private transport only.
    transport = program / ("curl-double" + EXE)
    if not (transport.is_file() and (program / ("baku-double" + EXE)).is_file()
            and transport.as_posix().encode() in binary.read_bytes()):
        raise RuntimeError("These tests require the isolated test_films build.")
    writer = stand_in(home, "preview-writer", Path(__file__).with_name("test_local_story.py"), "--writer", home)
    return dict(environment(home), CRIMSON_HOME=str(home / "home"), CRIMSON_ROOT=str(program),
               BAKU_BIN=str(program / ("baku-double" + EXE)), CRIMSON_BLOODSHOT_BIN=str(home / "missing"),
               OPENCODE_BIN=str(writer),
               FFMPEG_BIN=shutil.which("ffmpeg") or str(ROOT / "bridges/ffmpeg/ffmpeg"))


def planned_audio():
    shots = [dict(name=name, kind="baku_3d", look="world", prompt=name) for name in ("Fold", "Release")]
    shots[0]["say"] = "Fold."
    return dict(ANSWER, seconds=4, music="A gentle, slow swell.", cast=[], shots=shots, production=response())


def verify_provider_cli(home, program):
    env = dict(private_environment(home, program), **KEYS)
    binary = program / PROGRAM
    cli(env, "init", "Press", "--id", "reel", "--size", "320x180", "--fps", "24", binary=binary)
    path = manifest(env)
    before = path.read_bytes()
    plan = ("plan", "reel", "--brief", "A four second film about a letter", "--shots", "2", "--local", "--silent")
    draft = planned_audio()
    answer = home / "answer.json"

    def stop(error, *flags, expected=()):
        result = subprocess.run([binary, *plan, *flags], cwd=home, env=env, text=True, capture_output=True, timeout=45)
        assert result.returncode and f"[{error}]" in result.stderr, result.stderr
        assert tuple(c["kind"] for c in noted(home / "calls")) == expected
        assert not noted(home / "baku") and not (home / "failure").exists()

    for mode, kind in (("--preview", "gemini_image"), ("--render", "gemini_veo")):
        blocked = deepcopy(draft)
        blocked["shots"][1]["kind"] = kind
        blocked["production"]["shots"][1].update(renderer="", template="", world="", scene_json="",
                                                 limitation="A live performer is required.")
        answer.write_text(json.dumps(blocked))
        stop("writing_quote", mode)
        stop("writing_quote", mode, "--approve-writing", "2")
        stop("needs_setup", mode, "--approve-writing", "1", expected=("text",))
        assert path.read_bytes() == before

    # Approval for text authoring cannot authorize a voice, a score or
    # cloud video. Save the usable scenes so a retry needs no more writing.
    answer.write_text(json.dumps(draft))
    stop("missing_audio", "--render", "--approve-writing", "1", expected=("text",))
    saved = json.loads(path.read_bytes())
    assert saved["prefer_local_3d"] and [s["kind"] for s in saved["shots"]] == ["baku_3d", "baku_3d"]
    assert {"voice", "music"} == {c["track"] for c in saved["audio_clips"] if c["prompt"] and not c["path"]}
    quote = json.loads(cli(env, "render", "reel", "--budget", "0", "--dry-run", binary=binary))
    assert quote["pending_sound"] and quote["estimated_cents"] == 0
    assert not noted(home / "calls") and not noted(home / "baku")

    # A draft can play with unmade sound. A silent production can finish
    # the full local route. Each new plan still buys at most one text call.
    for mode in ("--preview", "--render"):
        if mode == "--render":
            draft["music"] = draft["shots"][0]["say"] = ""
            answer.write_text(json.dumps(draft))
        output = cli(env, *plan, mode, "--approve-writing", "1", binary=binary)
        movie = Path(output.decode().splitlines()[-1])
        assert movie.is_file()
        assert [c["kind"] for c in noted(home / "calls")] == ["text"]
        assert any(c["do"] == "render.sequence" for c in noted(home / "baku"))
        project = json.loads(path.read_bytes())
        assert len(project["shots"]) == 2 and all(s["kind"] == "baku_3d" for s in project["shots"])
        if mode == "--preview":
            assert not project["exports"]["master_mp4"] and all(not c["path"] for c in project["audio_clips"])
        else:
            assert Path(project["exports"]["master_mp4"]) == movie and not project["audio_clips"]
    print("CLI writing approvals passed. Exactly one text call per approved plan, no paid media.")


def verify_provider_preview(home, program):
    env = private_environment(home, program)
    binary = program / PROGRAM
    for pid in ("reel", "mcp", "office"):
        cli(env, "init", "Press", "--id", pid, "--fps", "24", "--size", "320x180", binary=binary)
    path = manifest(env)
    before = path.read_bytes()
    endpoint = "/api/projects/reel/provider-preview"
    inputs = dict(brief="A four second film about a letter", via="provider", shot_count=2, silent=True,
                  creative_direction="A warm folded sheet of paper.")
    body = dict(inputs, prefer_local_3d=True)
    calls, sessions = home / "calls", home / "baku"

    def writing_only():
        rows = noted(calls)
        assert [c["kind"] for c in rows] == ["text"], rows
        assert inputs["creative_direction"] in rows[0]["prompt"]

    # No Gemini key. An approved preview cannot switch to the starter template.
    with studio(env, binary) as request:
        quote = request("POST", endpoint, body)
        error = request("POST", endpoint, dict(body, approval=quote), status=409)
        assert "missing_key" in str(error)
        assert path.read_bytes() == before and not noted(calls) and not noted(sessions)

    env.update(KEYS)
    draft = planned_audio()
    answer = home / "answer.json"
    with studio(env, binary) as request:
        quote = request("POST", endpoint, body)
        assert quote["provider"] == "gemini" and quote["model"] and quote["requests"] == 1
        assert quote["updated_at_ms"] == json.loads(before)["updated_at_ms"] and quote["source"]
        approved = dict(body, approval=quote)
        for changed in (dict(approved, brief="Different story"), dict(approved, silent=False),
                        dict(approved, approval=dict(quote, requests=2)),
                        dict(approved, approval=dict(quote, model="another-model")),
                        dict(approved, via="opencode")):
            request("POST", endpoint, changed, status=409)
        assert not noted(calls) and not noted(sessions) and path.read_bytes() == before

        # An unusable shot must stop before rendering, saving or buying video.
        blocked = deepcopy(draft)
        blocked["shots"][1]["kind"] = "gemini_veo"
        blocked["production"]["shots"][1].update(renderer="", template="", world="", scene_json="",
                                                    limitation="A live performer is required.")
        answer.write_text(json.dumps(blocked))
        error = request("POST", endpoint, approved, status=409)
        assert "needs_setup" in str(error), error
        writing_only()
        assert path.read_bytes() == before and not noted(sessions)

        # An external editor can change the file without updating its timestamp.
        answer.write_text(json.dumps(draft))
        edit = home / "meanwhile"
        edit.write_text("reel")
        request("POST", endpoint, approved, status=409)
        edit.unlink()
        writing_only()
        assert json.loads(path.read_bytes())["shots"][0]["subheadline"].endswith("+") and not noted(sessions)
        request("POST", endpoint, approved, status=409)
        assert not noted(calls)
        fresh = request("POST", endpoint, body)
        result = request("POST", endpoint, dict(body, approval=fresh))
        writing_only()
        project = schedule(result, limits(target=4000), 96, 2)
        assert all(s["kind"] == "baku_3d" and Path(s["video_path"]).is_file() for s in project["shots"])
        assert any(c["do"] == "render.sequence" for c in noted(sessions))
        assert project["prefer_local_3d"] and Path(result["master_mp4"]).is_file()
        assert {"music", "voice"} <= {c["track"] for c in project["audio_clips"]}
        assert all(c["prompt"] and not c["path"] for c in project["audio_clips"])
        assert "prompts" in result["note"].lower()

        # The explicit CLI route uses its sandboxed writer. It cannot also
        # invoke the project's configured provider or purchase narration.
        office = "/api/projects/office"
        project = request("GET", office)["project"]
        project["provider"]["opencode_model"] = "openai/test-writer"
        # A sound clip the editor supplied must survive replanning and
        # suppress the optional draft soundtrack even when it is enabled.
        recording = path.parent.parent / "office" / "assets" / "room.wav"
        recording.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(recording), "wb") as audio:
            audio.setparams((1, 2, 48000, 24000, "NONE", "not compressed"))
            audio.writeframes(bytes(48000))
        project["audio_clips"] = [dict(id="room", track="effect", path=str(recording),
                                       duration_ms=500, source_ms=500, status="ready")]
        request("PUT", office, project)
        (home / "writer-reply").write_text(json.dumps(draft))
        cli_body = dict(body, via="opencode", silent=False)
        estimate = request("POST", office + "/provider-preview", cli_body)
        assert estimate["provider"] == "opencode" and estimate["model"] == "openai/test-writer"
        assert not noted(home / "writer-calls")
        result = request("POST", office + "/provider-preview", dict(cli_body, approval=estimate))
        assert Path(result["master_mp4"]).is_file()
        imported, = [c for c in result["project"]["audio_clips"] if c["path"]]
        assert imported["id"] == "room" and imported["path"] == str(recording)
        assert "No draft sound" not in result["note"]
        invocation, = noted(home / "writer-calls")
        assert inputs["brief"] in invocation["prompt"] and not noted(calls)
        assert any(c["do"] == "render.sequence" for c in noted(sessions))

    def mcp(**params):
        tool = {"name": "crimson_provider_preview", "arguments": dict(inputs, project_id="mcp", **params)}
        call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": tool}
        result = json.loads(run(env, binary, "mcp", data=json.dumps(call).encode() + b"\n"))["result"]
        assert not result["isError"], result
        return json.loads(result["content"][0]["text"])

    quote = mcp()
    assert quote["requests"] == 1 and quote["provider"] == "gemini" and not noted(calls)
    preview = mcp(approval=quote)
    writing_only()
    assert preview["total_ms"] == 4000 and Path(preview["master_mp4"]).is_file()
    assert any(c["do"] == "render.sequence" for c in noted(sessions))
    print("Confirmed writer previews passed. Text only, local assembly, pending sound, blocked mixed scenes and stale edits.")
