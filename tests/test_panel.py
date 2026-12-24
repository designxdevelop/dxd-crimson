#!/usr/bin/env python3
"""Checks who the panel server of native/port/panel.c talks to, and what it lets a page say.

    python3 tests/test_panel.py        (Linux and Windows; needs a C compiler, no browser)
"""
import http.client
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"


class Panel:
    def __init__(self, program, env):
        self.p = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env)
        self.said = {"reply": queue.Queue(), "picture": queue.Queue(), "done": queue.Queue()}
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            what, text = line.decode().rstrip("\r\n").split(" ", 1)
            self.said[what].put(text)

    def tell(self, message):
        self.p.stdin.write((json.dumps(message) + "\n").encode())
        self.p.stdin.flush()
        code, url = self.said["done"].get(timeout=10).split(" ")
        at = urlparse(url)
        self.port, self.home = at.port, at.path
        return int(code)

    def reply(self, seconds=5):
        return json.loads(self.said["reply"].get(timeout=seconds))

    def silent(self, seconds=0.4):
        try:
            raise AssertionError("unexpected reply: " + self.said["reply"].get(timeout=seconds))
        except queue.Empty:
            return True

    def ask(self, method, path, body=None, home=None, **headers):
        """Asks as the browser would; a header set to None is left out."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        given = {"Host": "127.0.0.1:%d" % self.port}
        if method == "POST":
            given["Origin"] = "http://127.0.0.1:%d" % self.port
        given.update({k.replace("_", "-"): v for k, v in headers.items()})
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode() if body is not None else b""
        c.putrequest(method, (self.home if home is None else home) + path, skip_host=True, skip_accept_encoding=True)
        for k, v in given.items():
            if v is not None:
                c.putheader(k, v)
        c.putheader("Content-Length", str(len(data)))
        c.endheaders(data)
        r = c.getresponse()
        text = r.read()
        c.close()
        return r.status, dict(r.getheaders()), text

    def say(self, page, message):
        status, _, text = self.ask("POST", "say?%d" % page, message)
        assert status == 200, (status, text)
        return json.loads(text)

    def hello(self):
        return json.loads(self.ask("POST", "hello", {})[2])

    def hear(self, page):
        """What the page is told, until the connection ends."""
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "%shear?%d" % (self.home, page))
        r, heard = c.getresponse(), queue.Queue()

        def listen():
            try:
                for line in r:
                    if line.startswith(b"data: "):
                        heard.put(json.loads(line[6:]))
            except (OSError, ValueError, AttributeError):
                pass
        threading.Thread(target=listen, daemon=True).start()
        return c, r, heard


def main():
    folder = Path(tempfile.mkdtemp(prefix="crimson panel "))
    program = str(folder / ("panel.exe" if WINDOWS else "panel"))
    cc = os.environ.get("CC") or shutil.which("clang") or "cc"
    flags = ["-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-D_CRT_SECURE_NO_WARNINGS", "-lws2_32", "-luser32", "-lshell32"] if WINDOWS else ["-lm", "-lpthread"]
    subprocess.run([cc, "-std=c2x", "-g", "-Wall", "-o", program, *[str(ROOT / f) for f in ("tests/test_panel.c", "native/port/json.c", "native/port/sys.c")], *flags], check=True)

    assets = folder / "assets"
    assets.mkdir()
    (assets / "logo.png").write_bytes(b"logo")
    (folder / "outside.png").write_bytes(b"outside")
    # The browser of this test ends at once, as one does that hands over to a window which is open already.
    browser = str(folder / ("browser.exe" if WINDOWS else "browser"))
    subprocess.run([cc, "-x", "c", "-", "-o", browser], input=b"int main(void) { return 0; }", check=True)
    env = dict(os.environ, CRIMSON_CHROME=browser, CRIMSON_CACHE_DIR=str(folder / "cache"),
               PICK_FILE=str(folder / "outside.png"), PICK_FOLDER=str(folder))
    panel = Panel(program, env)
    shot = {"id": "a", "kind": "media", "image_path": "/still.png", "video_path": "/film.mp4", "trim_in_ms": 250, "duration_ms": 4000}
    payload = {"kind": "motion", "project": {"id": "tour", "format": {"fps": 25}, "shots": [{"id": "z"}, shot]}, "repo_root": str(ROOT), "assets": str(assets)}

    def opened(kind="motion"):
        assert panel.tell(dict(payload, kind=kind)) == 2
        page = panel.hello()
        assert page["payload"]["kind"] == kind and page["page"] > 0
        ears = panel.hear(page["page"])
        time.sleep(0.1)
        return page["page"], ears

    try:
        assert panel.tell({"kind": "raise"}) == 0, "nothing is open"
        page, (c, r, heard) = opened()

        # Nobody else gets in.
        assert panel.ask("GET", "")[0] == 200
        for name in ("motion/index.html", "motion/editor.js", "output/style.css", "panel/panel.js"):
            status, headers, body = panel.ask("GET", name)
            assert status == 200 and body == (ROOT / "web" / name).read_bytes(), name
            assert headers["X-Content-Type-Options"] == "nosniff" and headers["Referrer-Policy"] == "no-referrer"
        for name in ("app.js", "index.html", "motion/../app.js", "motion/..%2fapp.js", "../LICENSE", "motion/", "motion", "looks/x.png", "panel/.html", "x" * 9000):
            assert panel.ask("GET", name)[0] in (404, 403) if len(name) < 8000 else True, name
        good = panel.home
        for home in ("/", "/" + "0" * 32 + "/", good[:-2] + ("0" if good[-2] != "0" else "1") + "/", good[:-1]):
            assert panel.ask("GET", "panel/panel.js", home=home)[0] == 404, home
            assert panel.ask("POST", "hello", {}, home=home)[0] == 404, home
        port = panel.port
        for host in ("localhost:%d" % port, "crimson.example:%d" % port, "127.0.0.1", "127.0.0.1:%d" % (port - 1), "", None):
            assert panel.ask("GET", "", Host=host)[0] == 403, host
        for origin in (None, "null", "", "http://localhost:%d" % port, "http://127.0.0.1:%d" % (port - 1), "https://127.0.0.1:%d" % port, "http://evil.example"):
            assert panel.ask("POST", "say?%d" % page, {"type": "cancel"}, Origin=origin)[0] == 403, origin
        assert panel.ask("GET", "", Origin="http://evil.example")[0] == 403
        assert panel.ask("PUT", "hello", {}, Origin="http://127.0.0.1:%d" % port)[0] == 403
        assert panel.silent()

        # A page says only what its editor can say, and never in the name of another project or with a file of its own.
        for message in ({"type": "export"}, {"type": "error", "error": "x"}, {"type": "capture", "path": "/etc/passwd"}, {"type": "document", "action": "open", "path": "/x"},
                        {"type": "files", "paths": ["/x"]}, {"type": "models"}, {"type": "copyExports"}, {"type": ""}, {"type": " "}, {"type": "apply "}, {"type": 3}, {}, "[1]", "no json", ""):
            assert panel.say(page, message) in ({}, {"type": "close"}), message
        assert panel.say(page + 1, {"type": "cancel"}) == {"type": "close"} and panel.say(0, {"type": "cancel"}) == {"type": "close"}
        assert panel.silent()

        # Pictures.
        layers = [{"type": "group", "layers": [{"type": "image", "path": str(assets / "logo.png")}]}]
        got = panel.say(page, {"type": "preview", "id": 7, "shotId": "a", "width": 640, "height": 360, "timeMS": 1000.5, "motion": {}, "layers": layers})
        assert got == {"note": "", "dataURL": "data:", "type": "preview", "id": 7}
        asked = json.loads(panel.said["picture"].get(timeout=5))
        assert asked["clip"] == {"path": "/film.mp4", "still": "/still.png", "original": "/still.png", "rendered": "/film.mp4", "motion_offset_ms": 0,
                                 "motion_span_ms": 0, "in_ms": 250, "len_ms": 4000, "fps": 25, "motion": {}}
        assert asked["request"]["timeMS"] == 1000.5 and asked["request"]["layers"] == layers
        panel.say(page, {"type": "preview", "id": 8, "shotId": "a", "motion": {"scale": 120}})
        assert json.loads(panel.said["picture"].get(timeout=5))["clip"]["path"] == "/still.png", "a photo that moves is made from the photo"
        for path in (str(folder / "outside.png"), str(assets / ".." / "outside.png"), str(assets), "/etc/passwd", "logo.png"):
            got = panel.say(page, {"type": "preview", "id": 9, "shotId": "a", "layers": [{"type": "group", "layers": [{"overrides": {"9:16": {"path": path}}}]}]})
            assert "assets folder" in got["error"] and got["id"] == 9, path
        assert "error" in panel.say(page, {"type": "preview", "id": 9, "shotId": "nobody"})
        assert panel.said["picture"].empty()
        assert panel.say(page, {"type": "pickImage", "path": "/etc/passwd"}) == {}
        picked = heard.get(timeout=5)
        assert picked["type"] == "pickImage" and picked["name"] == "outside.png" and (picked["width"], picked["height"]) == (320, 200)
        assert Path(picked["path"]).parent == assets and Path(picked["path"]).read_bytes() == b"outside"

        # What it decides, once. Closing is the last thing it hears.
        assert panel.tell({"kind": "close"}) == 1 and heard.get(timeout=5) == {"type": "cancel"}
        raw = '{"type":"apply","type":"document","project_id":"other","error":"no","path":"/x","motions":{"a":{"scale":101.5,"n":3,"on":true,"off":null}},"layers":[],"headMS":40}'
        assert panel.say(page, raw) == {}
        assert panel.reply() == {"type": "apply", "project_id": "tour", "motions": {"a": {"scale": 101.5, "n": 3, "on": True, "off": None}}, "layers": [], "headMS": 40}
        assert heard.get(timeout=5) == {"type": "close"}
        assert panel.say(page, {"type": "apply"}) == {"type": "close"} and panel.hello() == {} and panel.silent()

        # Loading the page again keeps the editor open, closing the window does not.
        first, (c, r, heard) = opened("output")
        second = panel.hello()["page"]
        assert heard.get(timeout=5) == {"type": "close"} and panel.say(first, {"type": "save"}) == {"type": "close"}
        c, r, heard = panel.hear(second)
        assert panel.silent(3)
        assert panel.say(second, {"type": "copyExports"}) == {} and panel.reply() == {"type": "copyExports", "project_id": "tour", "path": str(folder)}
        assert panel.tell({"kind": "copied", "message": "Done"}) == 1 and heard.get(timeout=5)["data"]["message"] == "Done"
        r.close()
        c.close()
        assert panel.reply(8) == {"type": "cancel"}

        # A page that goes says so, which is quicker; one that comes back within the second was only loaded again.
        page, ears = opened("output")
        assert panel.say(page, {"type": "stay"}) == {} and panel.reply() == {"type": "stay"}
        assert panel.say(page, {"type": "bye"}) == {}
        page = panel.hello()["page"]
        ears = panel.hear(page)
        assert panel.silent(1.5)
        assert panel.say(page, {"type": "bye"}) == {} and panel.reply(2) == {"type": "cancel"}

        page, (c, r, heard) = opened("providers")
        assert panel.say(page, {"type": "models", "provider": "zen\",\"x\":\""}) == {} and panel.reply() == {"type": "models", "project_id": "tour", "provider": ""}
        assert panel.tell({"kind": "catalog", "catalog": [1], "error": ""}) == 1 and heard.get(timeout=5)["data"]["catalog"] == [1]
        assert panel.tell({"kind": "close"}) == 1 and panel.reply() == {"type": "cancel"} and heard.get(timeout=5) == {"type": "close"}

        # The address is not on the browser's command line, and nobody else can read where it is.
        page = next((folder / "cache").rglob("motion.html"))
        assert panel.home in page.read_text("utf-8")
        assert WINDOWS or page.parent.stat().st_mode & 0o77 == 0
        panel.p.stdin.close()
        assert panel.p.wait(10) == 0
    finally:
        panel.p.kill()
        shutil.rmtree(folder, ignore_errors=True)
    print("panel: ok")


if __name__ == "__main__":
    sys.exit(main())
