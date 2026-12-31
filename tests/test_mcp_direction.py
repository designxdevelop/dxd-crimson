"""Offline public MCP contract. Run python3 tests/test_mcp_direction.py after building Crimson.

Only data is exchanged. The test supplies a Film control listing so every
renderer guide is covered on machines without those engines.
"""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile

from stand_in import EXE, stand_in
from test_direction import response, shot
from test_story_length import cli, environment, manifest
from test_studio import BINARY, ROOT, run


def exercise(home):
    film = stand_in(home, "film", __file__, "--film")
    encoder = home / ("ffmpeg" + EXE)
    shutil.copy2(film, encoder)
    env = dict(environment(home), BAKU_BIN=str(BINARY), BLENDER_BIN=str(BINARY),
               CRIMSON_BLOODSHOT_BIN=str(film), FFMPEG_BIN=str(encoder))
    file = manifest(env)

    def rpc_raw(method, **params):
        request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        data = run(env, BINARY, "mcp", data=json.dumps(request).encode() + b"\n")
        assert data.count(b"\n") == 1, "MCP stdio responses must stay on one line"
        return json.loads(data)

    def rpc(method, **params):
        payload = rpc_raw(method, **params)
        assert "result" in payload, payload
        return payload["result"]

    def call(name, /, *, error="", **args):
        before = file.read_bytes() if error else None
        result = rpc("tools/call", name="crimson_" + name, arguments={"project_id": "reel", **args})
        text = result["content"][0]["text"]
        if error:
            assert result["isError"] and error in text, (name, error, text[:500])
            assert file.read_bytes() == before, name
            return text
        assert not result["isError"], (name, text[:500])
        return json.loads(text)

    tools = {tool["name"]: tool["inputSchema"] for tool in rpc("tools/list")["tools"]}
    prompts = rpc("prompts/list")["prompts"]
    assert [prompt["name"] for prompt in prompts] == ["create_video"], prompts
    assert prompts[0]["arguments"][0]["name"] == "idea" and not prompts[0]["arguments"][0]["required"]
    starter = rpc("prompts/get", name="create_video", arguments={"idea": "a quiet film about a lighthouse keeper"})
    words = starter["messages"][0]["content"]["text"]
    assert "a quiet film about a lighthouse keeper" in words
    assert "not a launch-reel or ad template" in words and "shaders and materials" in words.lower()
    for concept in ("creative direction", "crimson_create_project", "crimson_generate_storyboard",
                    "crimson_preview_film", "prefer_local_3d", "mixed_3d", "site_use", "question tool"):
        assert concept in words, concept
    assert "crimson_generate_image" not in words
    for word in words.split():
        if word.startswith("crimson_"):
            assert word.rstrip(".,;:)") in tools, word
    blank = rpc("prompts/get", name="create_video", arguments={"idea": "   "})["messages"][0]["content"]["text"]
    assert "nothing yet" in blank and "{{IDEA}}" not in blank
    unknown = rpc_raw("prompts/get", name="launch_reel", arguments={"product": "a.example"})
    assert "Prompt not found" in unknown["error"]["message"], unknown
    command = (ROOT / ".opencode/commands/crimson.md").read_text()
    assert "$ARGUMENTS" in command and "description:" in command and "not a launch-reel or ad template" in command
    assert "agent:" not in command.split("---", 2)[1]
    for concept in ("`question` tool", "crimson_create_project", "crimson_generate_storyboard", "crimson_preview_film"):
        assert concept in command, concept
    skill = (ROOT / "skills/crimson/SKILL.md").read_text()
    head = skill.split("---", 2)[1]
    assert "name: crimson" in head and "/crimson" in head and "make a video with Crimson" in head
    for concept in ("## Guided start with `/crimson`", "## Keep going", "crimson_generate_storyboard", "crimson_assemble_video"):
        assert concept in skill, concept
    assert "crimson-video" in (ROOT / ".opencode/skills/crimson-video/SKILL.md").read_text()
    for banned in ("Made for autumn", "Tom: I thought", "Rosa, Tom", "Launch Reel", "dog, product or drawing"):
        assert banned not in skill, banned
    bloodshot_guide = (ROOT / "bridges/bloodshot/SCENE.md").read_text()
    baku_guide = (ROOT / "bridges/baku/SCENE.md").read_text()
    mcp_doc = (ROOT / "docs/mcp.md").read_text()
    assert "First choice on Apple silicon for one product" not in bloodshot_guide
    assert "machined dial" not in bloodshot_guide
    assert "Keep the mark unreadable" not in baku_guide and '"lantern"' not in baku_guide
    assert "perfume" not in mcp_doc.lower() and "perfumer" not in mcp_doc.lower()
    for name in ("direction", "cinemify_storyboard", "scene", "convert_shot", "preview_film", "make_local_preview", "provider_preview"):
        assert tools["crimson_" + name]["additionalProperties"] is False
    add = tools["crimson_add_shot"]["properties"]
    assert "design" in add["bloodshot"]["properties"] and "local" in add["render_override"]["enum"]
    assert {"world", "scene", "reset_world"} <= add.keys()
    instructions = rpc("initialize")["instructions"]
    assert "crimson_cinemify_storyboard" in instructions and "crimson_make_local_preview" in instructions
    assert all("mixed_3d" in guide and "Gemini is the default" in guide for guide in (instructions, words, command, skill))
    assert "turn on prefer_local_3d" not in instructions
    assert "30-second" in instructions and "eight specified shots" in instructions
    device = tools["crimson_make_local_preview"]
    assert device["required"] == ["project_id", "brief"]
    assert device["properties"]["site_use"]["enum"] == ["", "story"]
    assert device["properties"]["silent"]["type"] == "boolean"
    provider = tools["crimson_provider_preview"]
    assert provider["required"] == ["project_id", "brief", "via"]
    assert provider["properties"]["via"]["enum"] == ["provider", "opencode"]
    assert provider["properties"]["approval"]["additionalProperties"] is False
    assert "crimson_provider_preview" in instructions

    cli(env, "init", "Letter", "--empty", "--id", "reel", "--fps", "24")
    vision = "Etched paper. Keep the light at the right edge."
    initial = call("direction")
    assert call("direction", updated_at_ms=initial["updated_at_ms"]) == initial
    direction = call("direction", creative_direction=vision, updated_at_ms=initial["updated_at_ms"],
                     render_3d={"quality": "custom", "long_edge": 960, "samples": 36, "fps": 24})
    assert direction["creative_direction"] == vision and not direction["prefer_local_3d"]
    profile = call("direction", render_3d={"review": 2})["render_3d"]
    assert profile["review"] == 2 and profile["samples"] == 36
    call("direction", updated_at_ms=1, prefer_local_3d=True, error="stale_direction")
    call("direction", project_id=None, prefer_local_3d=True, error="bad_field")
    call("direction", render_3d={"review": 3}, error="bad_review")
    call("direction", render_3d={"quality": "draft", "samples": 7}, error="bad_quality")
    call("direction", render_3d={"samples_per_pixel": 7}, error="bad_field")
    call("direction", prefer_local_3d="true", error="bad_field")
    call("direction", skip=["shot-01"], error="bad_shot")

    # Use a private reference path to detect accidental exposure in the planner context.
    private_asset = home / "unshared-reference.png"
    private_asset.write_bytes(b"not-public")
    for name in ("Lift", "Rest"):
        call("add_shot", kind="gemini_image", name=name, prompt=f"A letter. {name}.")
    call("add_shot", kind="gemini_image", name="Witness", prompt="Someone watches.",
         direction="The reverse angle.", independent=True, image_path=str(private_asset))
    before = file.read_bytes()
    request = call("cinemify_storyboard")
    assert request == json.loads(cli(env, "cinemify", "reel", "--request"))
    assert request["schema"]["additionalProperties"] is False and vision in request["prompt"]
    prompt = request["prompt"]
    assert "## blender_3d" not in prompt
    for engine in ("baku", "bloodshot"):
        assert "## " + engine + "_3d" in prompt, engine
    incompatible = dict(env, CRIMSON_BLOODSHOT_BIN=str(BINARY))
    other = json.loads(cli(incompatible, "cinemify", "reel", "--request"))["prompt"]
    assert "## bloodshot_3d" not in other and "## baku_3d" in other
    if sys.platform != "darwin":
        # Same libx264 capability, but the wrong executable name for Film.
        other = json.loads(cli(dict(env, FFMPEG_BIN=str(film)), "cinemify", "reel", "--request"))["prompt"]
        assert "## bloodshot_3d" not in other and "## baku_3d" in other
    assert str(home) not in prompt and "unshared-reference" not in prompt and "gemini_text_model" not in prompt
    assert json.loads(prompt.split("Editorial input:\n")[-1])["requested_ids"] == ["shot-01", "shot-02"]
    call("cinemify_storyboard", source="wrong", response=response(), error="stale_direction")
    call("cinemify_storyboard", source=request["source"], response={**response(), "script": "no"}, error="bad_field")
    call("cinemify_storyboard", include_references=True, error="bad_field")
    call("cinemify_storyboard", clip_id="", error="bad_shot")
    bad = response()
    bad["shots"][0]["manual"] = True
    call("cinemify_storyboard", source=request["source"], response=bad, error="bad_field")
    bad = response()
    bad["shots"][0]["scene_json"] = json.dumps({"camera": {"script": "no"}})
    call("cinemify_storyboard", source=request["source"], response=bad, error="bad_scene")
    preview = call("cinemify_storyboard", source=request["source"], response=response())
    assert file.read_bytes() == before and preview["shots"][1]["scene"]["camera"]["lens"] == 70
    forged = deepcopy(preview)
    forged["shots"][0]["script_path"] = "unsafe"
    call("direction", proposal=forged, error="bad_field")
    call("direction", proposal=preview, skip=["shot-03"], error="bad_shot")
    saved = call("direction", proposal=preview)
    assert saved["shots"][0]["standby"] == "baku_3d" and saved["shots"][1]["method"] == "gemini_image"
    call("direction", proposal=preview, error="stale_direction")

    # Activate the same approved data at shot scope and then at board scope.
    call("edit_clip", clip_id="Lift", set={"render_override": "local"})
    shots = call("direction")["shots"]
    assert shots[0]["method"] == "baku_3d" and shots[1]["method"] == "gemini_image"
    active = call("direction", prefer_local_3d=True)
    assert active["shots"][1]["method"] == "baku_3d" and "blocked" in active["shots"][2]
    assert active["shots"][2]["direction"] == "The reverse angle."
    # A zero budget exercises the route guard without authorizing any provider fallback.
    result = call("make_clip", clip_id="Witness", preview=True, budget_usd=0, error="local_3d_required")
    assert "No provider was called" in result
    call("edit_clip", clip_id="Witness", set={"render_override": "cloud"}, error="bad_override")
    call("edit_clip", clip_id="Witness", set={"render_override": "keep"})
    assert not call("direction")["shots"][2]["local_required"]
    call("edit_clip", clip_id="Witness", set={"render_override": ""})
    assert call("direction")["shots"][2]["local_required"]

    scene = call("scene", clip_id="Rest")
    assert scene["delta"] == {"camera": {"lens": 70}}
    assert scene["scene"]["objects"][0]["position"] == [1, 2, 3]
    assert scene["scene"] == json.loads(cli(env, "scene", "reel", "shot-02"))
    close = call("scene", clip_id="Rest", source=scene["source"], patch={"camera": {"lens": 95}})
    assert close["scene"]["camera"]["lens"] == 95 and close["scene"]["objects"] == scene["scene"]["objects"]
    call("scene", clip_id="Rest", source=scene["source"], reset_world=True, error="stale_direction")
    reset = call("scene", clip_id="Rest", reset_world=True)
    assert "position" not in reset["scene"]["objects"][0]
    call("scene", clip_id="Rest", patch={"camera": {"path": "do not read"}}, error="bad_scene")
    call("scene", clip_id="Rest", scene={}, patch={}, error="bad_scene")
    call("scene", clip_id="Rest", scene="program", error="bad_scene")
    call("scene", clip_id="Rest", world="unknown", error="bad_scene")
    assert call("direction")["shots"][1]["protected"]

    # A targeted, approved camera revision keeps manually entered unrelated fields.
    request = call("cinemify_storyboard", clip_id="Rest", instruction="Use a wider lens.")
    wire = {"bible": "", "worlds": [], "shots": [shot("shot-02", {"camera": {"lens": 32}})]}
    proposal = call("cinemify_storyboard", clip_id="Rest", source=request["source"], response=wire)
    applied = call("direction", proposal=proposal)
    assert applied["creative_direction"] == vision and applied["creative_bible"] == saved["creative_bible"]
    assert applied["shots"][1]["protected"]
    assert call("scene", clip_id="Rest")["delta"]["camera"]["lens"] == 32
    assert json.loads(file.read_bytes())["shots"][1]["prompt"] == "A letter. Rest."

    studio = json.loads((ROOT / "examples/direction/bloodshot/amber.json").read_text())
    call("add_shot", kind="bloodshot_3d", name="Flacon", bloodshot=studio)
    detail = call("scene", clip_id="Flacon", patch={"design": {"lens": 95}})
    studio["design"]["lens"] = 95
    assert detail["scene"] == studio
    call("scene", clip_id="Flacon", patch={"design": {"program": "no"}}, error="bad_studio_design")
    call("edit_clip", clip_id="Flacon", set={"bloodshot": {"unsupported": 1}}, error="bad_studio_design")
    call("add_shot", kind="bloodshot_3d", name="Bad", bloodshot={"unsupported": 1}, error="bad_studio_design")

    # Creation of a hand-authored shot is also transactional.
    call("add_shot", kind="baku_3d", name="Reverse", world="press", render_override="local",
         scene={"camera": {"lens": 85}})
    reverse = call("scene", clip_id="Reverse")
    assert reverse["scene"]["camera"]["lens"] == 85 and reverse["scene"]["materials"][0]["id"] == "paper"
    call("add_shot", kind="baku_3d", name="Bad", scene={"camera": {"python": "no"}}, error="bad_scene")
    call("add_shot", kind="bloodshot_3d", name="Bad", world="press", error="bad_scene")
    call("add_shot", kind="baku_3d", name="Bad", world="missing", error="bad_scene")

    # Exclude an eligible shot without copying it into a replacement proposal.
    before = call("direction")
    request = call("cinemify_storyboard")
    ids = json.loads(request["prompt"].split("Editorial input:\n")[-1])["requested_ids"]
    assert ids == ["shot-01"], ids
    wire = {"bible": "Same light, quieter ending.", "worlds": [], "shots": [shot(ids[0], {"camera": {"lens": 24}})]}
    proposal = call("cinemify_storyboard", source=request["source"], response=wire)
    after = call("direction", proposal=proposal, skip=ids)
    assert after["creative_bible"] == wire["bible"] and after["shots"] == before["shots"]
    planning = tools["crimson_generate_storyboard"]["properties"]
    assert planning["site_use"]["enum"] == ["", "story", "show"] and planning["prefer_local_3d"]["type"] == "boolean"
    assert planning["mixed_3d"]["type"] == tools["crimson_direction"]["properties"]["mixed_3d"]["type"] == "boolean"
    call("generate_storyboard", mixed_3d="true", error="bad_field")
    call("generate_storyboard", prefer_local_3d=True, mixed_3d=True, error="bad_field")
    call("direction", prefer_local_3d=True, mixed_3d=True, error="bad_field")
    call("generate_storyboard", site_use="promo", error="bad_site_use")
    call("generate_storyboard", prefer_local_3d="false", error="bad_field")
    call("generate_storyboard", via="device", error="bad_field")
    call("make_local_preview", brief="A river", cloud=True, error="bad_field")
    call("make_local_preview", brief="A river", silent="false", error="bad_field")
    call("make_local_preview", brief="A river", story_length={"minutes": 2}, error="bad_field")
    call("make_local_preview", brief="A river", site_use="show", error="bad_site_use")
    call("make_local_preview", brief="A river", updated_at_ms=1, error="stale_direction")
    call("make_local_preview", brief="  ", error="empty_brief")
    call("make_local_preview", brief="A two minute film", shot_count=3, error="shot_count")
    paid = dict(brief="A two minute film", via="provider")
    quote = call("provider_preview", **paid)
    assert quote["provider"] == "gemini" and quote["requests"] == 4
    assert quote["source"] and quote["updated_at_ms"] == after["updated_at_ms"]
    call("provider_preview", brief="A film", via="device", error="invalid_planner")
    call("provider_preview", brief="A film", error="invalid_planner")
    call("provider_preview", **paid, approval=dict(quote, cloud=True), error="bad_field")
    call("provider_preview", **paid, approval=dict(quote, requests=1), error="stale_direction")
    call("provider_preview", **paid, approval=quote, shot_count=21, error="stale_direction")
    call("provider_preview", **paid, approval=quote, style="Another world", error="stale_direction")
    call("make_local_preview", brief="A film", approval=quote, error="bad_field")
    call("preview_film", cloud=True, error="bad_field")
    call("convert_shot", clip_id="Flacon", to="title", updated_at_ms=1, error="stale_direction")
    call("convert_shot", clip_id="Flacon", to="title", render=True, error="bad_field")
    swap = call("convert_shot", clip_id="Flacon", to="title", updated_at_ms=after["updated_at_ms"])
    assert swap["shots"][3]["medium"] == "title" and swap["shots"][3]["alternatives"] == ["local"]
    back = call("convert_shot", clip_id="Flacon", to="local")
    assert back["shots"][3]["method"] == "bloodshot_3d" and call("scene", clip_id="Flacon")["scene"] == studio
    mixed = call("direction", mixed_3d=True)
    assert mixed["mixed_3d"] and not mixed["prefer_local_3d"] and mixed["shots"][3]["local_required"]
    assert call("direction")["mixed_3d"]
    assert not call("direction", prefer_local_3d=True)["mixed_3d"]
    print("MCP passed. Offline request and review, shot overrides, shared poses, safe patches and local-only blocking.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--film", "-hide_banner", "-v", "error", "-encoders"]:
        print(" V..... libx264 H.264")
        sys.exit(0)
    if sys.argv[1:] == ["--film", "--params", "--json"]:
        print('{"params":[{"name":"film"}]}')
        sys.exit(0)
    assert "--film" not in sys.argv
    with tempfile.TemporaryDirectory(prefix="Crimson MCP direction ") as temp:
        exercise(Path(temp))
