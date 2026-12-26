"""Exercise setup, MCP and website capture with the tools Crimson finds on a clean computer:

    creative.py CRIMSON OUT [--3d]

--3d also renders with Baku and, when available, the legacy Blender bridge. That takes long without a graphics card, so do it by hand and not in CI."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread

binary = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True, parents=True)
solid = "--3d" in sys.argv
tests = Path(__file__).resolve().parents[1] / "tests"


def run(*args):
    return subprocess.run(args, check=True, text=True, encoding="utf-8", stdout=subprocess.PIPE, timeout=900).stdout


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html")
        self.end_headers()
        self.wfile.write(b"<!doctype html><style>body{margin:0;height:300vh;background:#158253}</style>")


def film_page(ffmpeg, home):
    # Chromium treats *.localhost as loopback. Use no external page or account.
    with ThreadingHTTPServer(("127.0.0.1", 0), Page) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            run(binary, "shot", "add", "titles", "--id", "page", "--name", "Website", "--kind", "website",
                "--duration-ms", "500", "--prompt", f"http://crimson.localhost:{server.server_port}/")
            run(binary, "render", "titles", "--shot", "page")
        finally:
            server.shutdown()
            thread.join()
    data = json.loads((Path(home) / "projects/titles/project.json").read_text(encoding="utf-8"))
    film = next(s["video_path"] for s in data["shots"] if s["id"] == "page")
    pixel = subprocess.check_output([ffmpeg, "-v", "error", "-i", film, "-frames:v", "1", "-vf", "scale=1:1",
                                     "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], timeout=30)
    assert len(pixel) == 3 and pixel[1] > pixel[2] > pixel[0] and pixel[1] > 100, list(pixel)
    print("Captured and decoded a website from the local browser.")


with tempfile.TemporaryDirectory(prefix="crimson-test-") as home:
    os.environ["CRIMSON_HOME"] = home
    for provider in ("GEMINI", "OPENAI", "OPENCODE", "ANTHROPIC"):
        os.environ[provider + "_API_KEY"] = "no key"
    with tempfile.TemporaryFile() as log:
        setup = subprocess.run([binary, "setup"], stderr=log, timeout=900)
        if setup.returncode:
            log.seek(0)
            raise SystemExit(log.read()[-1500:].decode("utf-8", "replace"))
    tools = json.loads(run(binary, "doctor", "--json"))["tools"]
    legacy = tools.get("blender", {}).get("available", False)
    for tool in ("ffmpeg", "words", "chrome", "baku"):
        if not tools[tool]["available"]:
            raise SystemExit(f"{tool} still unavailable after setup: {tools[tool]['detail']}")

    # First go through the app with the original PATH and its own tool discovery.
    run(binary, "init", "Titles", "--id", "titles", "--size", "320x180", "--fps", "12")
    calls = [("initialize", {}), ("tools/list", {})]
    if solid:
        run(binary, "shot", "add", "titles", "--id", "gold", "--name", "Title", "--kind", "baku_3d",
            "--duration-ms", "500", "--headline", "CRIMSON", "--template", "gold")
        # Render through the installed MCP server. This goes through the same compositor as the CLI.
        calls.append(("tools/call", {"name": "crimson_render_baku", "arguments": {
            "project_id": "titles", "shot_id": "gold", "preview": True}}))
    stdin = "".join(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n"
                    for i, (method, params) in enumerate(calls, 1))
    reply = subprocess.run([binary, "mcp"], input=stdin, stdout=subprocess.PIPE, check=True, encoding="utf-8", timeout=480)
    hello, listed, *rendered = [json.loads(line)["result"] for line in reply.stdout.splitlines() if line.strip()]
    assert hello["serverInfo"]["name"] == "dxd-crimson"
    names = {t["name"] for t in listed["tools"]}
    assert {"crimson_render_baku", "crimson_render_blender", "crimson_resolve_export"} <= names
    print(f"MCP advertised {len(names)} tools.")

    film_page(tools["ffmpeg"]["path"], home)
    suites = ["test_bridges.ResolveBridgeTest"]
    if solid:
        assert len(rendered) == 1 and not rendered[0].get("isError"), rendered
        project = json.loads((Path(home) / "projects/titles/project.json").read_text(encoding="utf-8"))
        film = next(s["video_path"] for s in project["shots"] if s["id"] == "gold")
        run(tools["ffmpeg"]["path"], "-v", "error", "-y", "-i", film, "-ss", "0.25", "-frames:v", "1", out / "title.png")
        if not (out / "title.png").is_file():
            raise SystemExit("The 3D title has no frame at a quarter second")
        # These also check tall titles, every world, playback and reopening saved .blend files.
        suites += ["test_bridges.BakuBridgeTest", "test_baku_optics.LocalOptics",
                   "test_directed_baku.DirectedBaku", "test_baku_models.ModelFrames", "test_model_finishes.ModelFinishes",
                   "test_baku_panorama.PanoramaFrames", "test_baku_water.WaterContact",
                   "test_baku_finish.FinishFrames", "test_baku_projection.ProjectionFrames"]
        if legacy:
            suites += ["test_bridges.BlenderBridgeTest", "test_directed_blender.CyclesBridge"]

    extras = ["blender"] if legacy else []
    folders = [str(Path(tools[t]["path"]).parent) for t in ["ffmpeg", "baku", *extras]]
    os.environ["PATH"] = os.pathsep.join([*folders, os.environ["PATH"]])
    for tool in ("ffmpeg", "ffprobe", "ba", *extras):
        if not shutil.which(tool):
            raise SystemExit(f"Missing {tool} for bridge tests")
    subprocess.run([sys.executable, "-X", "utf8", "-m", "unittest", "-v", *suites], cwd=tests, check=True, timeout=900)
