"""Local Film CLI + MCP round trip. Add --render to decode the full demo on any desktop."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from test_bloodshot import check, studio_tools, tool
from test_story_length import cli, environment, manifest
from test_studio import BINARY, run


def verify(home, render):
    env = environment(home)
    env.pop("CRIMSON_ROOT")
    cli(env, "init", "Courtyard", "--id", "reel", "--empty", "--size", "640x360", "--fps", "24")
    path = manifest(env)

    def call(method, **params):
        req = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        data = run(env, BINARY, "mcp", data=json.dumps(req).encode() + b"\n")
        return json.loads(data)["result"]

    def film(action, error=False, **args):
        before = path.read_bytes()
        reply = call("tools/call", name="crimson_film", arguments={"project_id": "reel", "action": action, **args})
        content = reply["content"][0]["text"]
        assert bool(reply.get("isError")) == error, content[:350]
        if error:
            assert before == path.read_bytes(), "failed request changed the project"
            return
        return json.loads(content)

    tools = {row["name"] for row in call("tools/list")["tools"]}
    assert "crimson_film" in tools and "crimson_film_code" not in tools
    demo = json.loads(cli(env, "film", "reel", "--demo"))
    assert film("read") == demo
    assert len(demo["shots"]) == 3 and len(demo["sets"]) == len(demo["actors"]) == 1
    film("demo", error=True)
    film("apply", error=True, sequence={"source": "bad.blood"})
    film("add", error=True, source="bad.blood")
    for change in ({"set": "missing"}, {"camera": [{"t": 0.7}]}, {"actors": [{"id": "Pip", "keys": []}]},
                   {"camera": [{"eye": [1, 2, 3], "script": "ignored?"}]}, {"effects": [{"count": 129}]}):
        bad = deepcopy(demo)
        bad["shots"][1]["film"].update(change)
        film("apply", error=True, sequence=bad)
    updated = film("apply", sequence={"actors": [{"id": "Pip", "style": "sprout", "color": "#F3BC41"}]})
    assert updated["shots"] == demo["shots"] and updated["actors"][0]["style"] == "sprout"
    spec = home / "three shots.json"
    spec.write_text(json.dumps(demo))
    assert json.loads(cli(env, "film", "reel", "--apply", spec)) == demo
    assert json.loads(cli(env, "film", "reel")) == demo
    if render:
        studio_tools(env)
        # A cold Vulkan pipeline can take longer than the ordinary 120-second CLI timeout.
        subprocess.run([BINARY, "render", "reel", "--budget", "0", "--workspace", env["CRIMSON_HOME"]],
                       cwd=env["HOME"], env=env, check=True, timeout=900)
        clips = json.loads(path.read_text())["shots"]
        assert len(clips) == 3
        for shot, n in zip(clips, [58, 43, 58]):
            video = path.parent / shot["video_path"]
            assert "character film" in shot["render_notes"]
            check(env, video, 640, 360, n)
            pixels = run(env, tool(env, "ffmpeg"), "-v", "error", "-i", video, "-vf", "scale=96:54,format=gray",
                         "-f", "rawvideo", "-")
            frame = 96 * 54
            assert len(pixels) == frame * n
            # The same test catches a frozen camera or a static renderer fallback.
            assert sum(abs(a - b) for a, b in zip(pixels[:frame], pixels[-frame:])) > frame * 2
        check(env, path.parent / "exports/reel-master.mp4", 640, 360, 160)
    continuation = film("add")["shots"][-1]["film"]
    assert continuation["set"] == "Courtyard" and continuation["actors"][0]["keys"][0]["pose"] == "wave"
    assert continuation["camera"][0]["t"] == 0 and continuation["offset"] > 6
    assert len(continuation["effects"]) == 3 and all(e["age"] > 0 for e in continuation["effects"])
    print("Character film passed. Shared definitions, camera and actor continuity, strict CLI and MCP edits"
          + (", full Film render and decoded export." if render else "."))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="Crimson film ") as folder:
        verify(Path(folder).resolve(), "--render" in sys.argv or "--metal" in sys.argv)
