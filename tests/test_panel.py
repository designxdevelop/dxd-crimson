#!/usr/bin/env python3
"""Checks who the panel server of native/port/panel.c talks to, what it lets a page say, and that no window is left behind.

    python3 tests/test_panel.py        (Linux and Windows; needs a C compiler)

With a browser (CRIMSON_CHROME, or one in its usual place) it also presses Escape in the real pages.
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
sys.path.insert(0, str(ROOT / "bridges" / "web"))
from record import Chrome, Problem  # noqa: E402
WINDOWS = os.name == "nt"
# Ends at once, as a browser does that hands over to one which is open already. Or it stays, and a file grows meanwhile.
BROWSER = b"""
#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>
#include <stdlib.h>
#ifdef _WIN32
#include <windows.h>
#define usleep(n) Sleep((n) / 1000)
#else
#include <unistd.h>
#endif
int main(void) {
    for (const char *stays = getenv("BROWSER_STAYS"); stays; usleep(50000)) { FILE *f = fopen(stays, "a"); if (f) { fputc('.', f); fclose(f); } }
    return 0;
}
"""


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


def real_browser():
    names = [shutil.which(n) for n in ("google-chrome", "chromium", "microsoft-edge")]
    places = [os.path.join(os.environ.get(root, ""), at) for root, at in (("ProgramFiles", "Google/Chrome/Application/chrome.exe"), ("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"))]
    return next(filter(None, [os.environ.get("CRIMSON_CHROME"), *names, *filter(os.path.isfile, places)]), None)


def escape(chrome, panel, payload, page, hold=None, stop=False):
    """Escape closes the editor, when it is there and while it waits for `hold`. A page that shows nothing yet does not get
    the key: then it stops the browser."""
    until = time.time() + 20

    def wait(what, there):
        while True:
            try:
                if there():
                    return
            except Problem:  # it is on its way to another page
                pass
            assert time.time() < until, (what, payload["kind"], hold, stop)
            time.sleep(0.05)

    page = page.with_name(payload["kind"] + ".html")
    page.unlink(missing_ok=True)
    assert panel.tell(payload) == 2
    wait("no page on the disk", lambda: page.exists() and page.read_text("utf-8").endswith("</script>"))
    chrome.events = []
    if hold is not None:
        chrome.do("Fetch.enable", patterns=[{"urlPattern": "http://127.0.0.1:%d%s%s" % (panel.port, panel.home, hold)}])
    chrome.do("Page.navigate", url=page.as_uri())
    if hold is None:
        wait("does not open", lambda: chrome.js("document.hasFocus() && document.activeElement?.tagName === 'IFRAME'"))
    while hold is not None and not any(m["method"] == "Fetch.requestPaused" for m in chrome.events):
        chrome.events.append(chrome.message(until))
    assert panel.silent(0.2)
    if stop:
        chrome.do("Page.stopLoading")
    for what in () if stop else ("rawKeyDown", "keyUp"):
        chrome.do("Input.dispatchKeyEvent", type=what, key="Escape", code="Escape", windowsVirtualKeyCode=27)
    if hold is not None:
        chrome.do("Fetch.disable")  # what it waits for may come now
    assert panel.reply(8) == {"type": "cancel"}, (payload["kind"], hold, stop)
    if hold != "panel/panel.js":  # there only ending the browser helps
        wait("an empty window stays", lambda: "This editor is closed" in chrome.js("document.body.innerText"))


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
    browser = str(folder / ("browser.exe" if WINDOWS else "browser"))
    subprocess.run([cc, "-x", "c", "-", "-o", browser], input=BROWSER, check=True)
    env = dict(os.environ, CRIMSON_CHROME=browser, CRIMSON_CACHE_DIR=str(folder / "cache"),
               PICK_FILE=str(folder / "outside.png"), PICK_FOLDER=str(folder))
    panel = Panel(program, env)
    grows = folder / "grows"
    stays = Panel(program, dict(env, BROWSER_STAYS=str(grows)))
    shot = {"id": "a", "kind": "media", "image_path": "/still.png", "video_path": "/film.mp4", "trim_in_ms": 250, "duration_ms": 4000}
    shot["takes"] = [{"id": "live", "video_path": "/original.mp4"}, {"id": "other", "video_path": "/alt.mp4", "trim_in_ms": 750}, {"id": "missing"}]
    payload = {"kind": "motion", "project": {"id": "tour", "format": {"fps": 25}, "shots": [{"id": "z"}, shot]}, "repo_root": str(ROOT), "assets": str(assets),
               "selectedId": "a", "currentTakeId": "live"}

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
        for name in ("motion/index.html", "motion/editor.js", "output/style.css", "panel/panel.js", "compare/index.html", "compare/compare.js", "compare/style.css"):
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

        # The same project supplies both rendered takes and the latest trim for the one now on the timeline.
        page, (c, r, heard) = opened("compare")
        request = {"type": "preview", "id": 4, "shotId": "a", "width": 640, "height": 360, "localMS": 126.5,
                   "layers": layers, "path": "/not-a-take.mp4", "motion": {"scale": 120}}
        for side, (take, path, trim) in enumerate((("live", "/film.mp4", 250), ("other", "/alt.mp4", 750))):
            assert panel.say(page, dict(request, takeId=take, side=side))["id"] == 4
            asked = json.loads(panel.said["picture"].get(timeout=5))
            assert asked["request"] == {"width": 640, "height": 360, "localMS": 126.5}
            assert asked["clip"]["path"] == path and asked["clip"]["in_ms"] == trim and not asked["clip"]["motion"]
        for shot_id, take in (("z", "other"), ("a", ""), ("a", "missing"), ("a", "unknown")):
            forbidden = dict(request, shotId=shot_id, takeId=take)
            assert "error" in panel.say(page, forbidden)
            assert panel.say(page, dict(forbidden, type="chooseTake")) == {}
        assert panel.said["picture"].empty() and panel.silent()
        assert panel.say(page, dict(request, type="chooseTake", takeId="other", project_id="wrong")) == {}
        assert panel.reply() == {"type": "chooseTake", "project_id": "tour", "shotId": "a", "takeId": "other"}
        assert heard.get(timeout=5) == {"type": "close"}

        page, (c, r, heard) = opened("output")
        assert panel.say(page, {"type": "reviewAt", "at_ms": 950, "project_id": "wrong"}) == {}
        assert panel.reply() == {"type": "reviewAt", "project_id": "tour", "at_ms": 950}
        assert heard.get(timeout=5) == {"type": "close"}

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

        # A window that is closed before its page came, and a page that never comes: the browser must not stay with an empty window.
        assert panel.tell(dict(payload, kind="output")) == 2 and panel.silent(3) and panel.reply(12) == {"type": "cancel"}
        assert stays.tell(dict(payload, kind="output")) == 2
        while not grows.exists():
            time.sleep(0.05)
        assert stays.silent(3) and stays.tell({"kind": "close"}) == 1 and stays.reply() == {"type": "cancel"}
        time.sleep(0.5)
        size = grows.stat().st_size
        time.sleep(0.5)
        assert grows.stat().st_size == size, "the browser still runs"

        # The address is not on the browser's command line, and nobody else can read where it is.
        page = next((folder / "cache").rglob("motion.html"))
        assert panel.home in page.read_text("utf-8")
        assert WINDOWS or page.parent.stat().st_mode & 0o77 == 0

        real = real_browser()
        if real:
            Chrome.chosen = real
            chrome = Chrome()
            try:
                chrome.do("Page.enable")
                chrome.do("Emulation.setFocusEmulationEnabled", enabled=True)
                for kind in ("motion", "compare", "output", "canvas", "providers"):
                    escape(chrome, panel, dict(payload, kind=kind), page)
                for hold in ("", "panel/panel.js", "hello", "hear*", "output/index.html", "output/output.js"):
                    escape(chrome, panel, dict(payload, kind="output"), page, hold, stop=True)
                for hold in ("hello", "hear*", "output/index.html", "output/output.js"):
                    escape(chrome, panel, dict(payload, kind="output"), page, hold)
            finally:
                chrome.close()
        panel.p.stdin.close()
        assert panel.p.wait(10) == 0
    finally:
        panel.p.kill()
        stays.p.kill()
        shutil.rmtree(folder, ignore_errors=True)
    print("panel: ok" + ("" if real else ", but without a browser nothing pressed Escape"))


if __name__ == "__main__":
    sys.exit(main())
