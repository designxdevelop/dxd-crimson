"""The whole way of an update on Linux or Windows: releases on a server of this computer, signed with a key that is thrown
away. `crimson update` with and without an open editor, an MCP server that goes on as the new version, and releases that
have to be refused.
  python3 tests/test_update.py [FOLDER]    builds Crimson once more, for that server and key. FOLDER is new, and stays."""
import base64, http.server, json, os, pathlib, re, shutil, subprocess, sys, tarfile, tempfile, threading, time, zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT / "ci") not in sys.path:
    sys.path.insert(0, str(ROOT / "ci"))
from package_inputs import UPDATE_FIXTURE_DIRS, UPDATE_FIXTURE_FILES
WINDOWS = os.name == "nt"
EXE = "crimson.exe" if WINDOWS else "crimson"
ASSET = "Crimson-Windows-x86_64.zip" if WINDOWS else f"Crimson-Linux-{'arm64' if os.uname().machine == 'aarch64' else 'x86_64'}.tar.gz"
work = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="crimson-update-")).resolve()
site, home, app = work / "site", work / "home", work / "home/apps/Crimson"
site.mkdir(parents=True), app.parent.mkdir(parents=True)


class Site(http.server.BaseHTTPRequestHandler):
    newest = "0.0.0"

    def do_GET(self):
        file = site / self.path.rsplit("/", 1)[-1]
        if self.path == "/releases/latest":
            self.send_response(302)
            self.send_header("Location", f"http://{self.headers['Host']}/releases/tag/v{Site.newest}")
            return self.end_headers()
        ok = self.path.startswith(f"/releases/download/v{Site.newest}/") and file.is_file()
        self.send_response(200 if ok else 404)
        self.end_headers()
        if ok: self.wfile.write(file.read_bytes())

    def log_message(self, *_): pass


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
threading.Thread(target=server.serve_forever, daemon=True).start()


def sign(archive, key):
    out = subprocess.run(["blood", "run", "scripts/sign-release.blood", "--", *([str(archive)] if archive else [])], cwd=ROOT, text=True,
                         capture_output=True, env={**os.environ, "CRIMSON_RELEASE_KEY": base64.b64encode(key).decode()})
    assert out.returncode == 0, out.stderr
    return re.search(r"public half: (\S+)", out.stderr)[1]


key, other = os.urandom(32), os.urandom(32)
src = work / "src"
shutil.copytree(ROOT, src, ignore=lambda d, names: [n for n in names if n in (".git", "bin", "dist", "projects", "out", ".crimson")])
code = src / "src/update.blood"
text = code.read_text(encoding="utf-8")
OLD = re.search(r'VERSION: str = "([\d.]+)"', text)[1]
OWN = 'RELEASE_KEY: str = ""' in text
for name, value in [("RELEASE_KEY", sign(None, key)), ("WEB", "=http"), ("RELEASES", f"http://127.0.0.1:{server.server_port}/releases")]:
    text, n = re.subn(rf'\b{name}: str = "[^"]*"', f'{name}: str = "{value}"', text)
    assert n == 1, name
code.write_bytes(text.encode())
# The update fixture only contacts the local release server. An installed MCP
# server also sets up optional tools, which would download a gigabyte and keep
# a Windows executable open while this test replaces its temporary app.
tools = src / "src/tools.blood"
text = tools.read_text(encoding="utf-8")
assert text.count("let todo = missing_tools()") == 1
tools.write_text(text.replace("let todo = missing_tools()", "let todo: Vec<Tool> = []"), encoding="utf-8")
(src / "bin").mkdir()
subprocess.run(["blood", "build", "dxd_crimson.main", "-o", f"bin/{EXE}"], cwd=src, check=True)
old = (src / "bin" / EXE).read_bytes()
# The next version is the same program with another number in it.
a, b, c = map(int, OLD.split("."))
NEW = f"{a}.{b}.{c + 1}" if len(str(c + 1)) == len(str(c)) else f"{a}.{b + 1}.0"
assert len(NEW) == len(OLD) and OLD.encode() in old
new = old.replace(OLD.encode(), NEW.encode())


def lay_out(at, program, version):
    # Windows can still have the image mapped briefly after the last MCP process exits.
    until = time.monotonic() + (5 if WINDOWS else 0)
    while at.exists():
        try:
            shutil.rmtree(at)
        except OSError as error:
            if time.monotonic() >= until or getattr(error, "winerror", None) not in (5, 32, 145):
                raise
            if error.winerror == 5 and error.filename and not os.access(error.filename, os.W_OK):
                os.chmod(error.filename, 0o600)
            time.sleep(.1)
    (at / "bin").mkdir(parents=True)
    for part in UPDATE_FIXTURE_DIRS: shutil.copytree(ROOT / part, at / "share" / part)
    for item in UPDATE_FIXTURE_FILES: shutil.copy(ROOT / item, at / "share")
    (at / "share/VERSION").write_text(version + "\n")
    if (ROOT / "bin").exists():
        for dll in (ROOT / "bin").glob("*.dll"): shutil.copy(dll, at / "bin")
    (at / "bin" / EXE).write_bytes(program)
    (at / "bin" / EXE).chmod(0o755)
    if WINDOWS:  # the app, for which Windows opens no console
        mark = int.from_bytes(program[0x3C:0x40], "little") + 0x5C
        (at / "Crimson.exe").write_bytes(program[:mark] + b"\x02" + program[mark + 1:])


def release(program=None, inside=None, by=None):
    """Puts a release with number NEW on the server."""
    lay_out(work / "pack/Crimson", program or new, inside or NEW)
    archive = site / ASSET
    if WINDOWS:
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for f in (work / "pack").rglob("*"): z.write(f, f.relative_to(work / "pack"))
    else:
        with tarfile.open(archive, "w:gz", compresslevel=1) as t: t.add(work / "pack/Crimson", "Crimson")
    sign(archive, by or key)
    Site.newest = NEW


env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "XDG_DATA_HOME": str(home / "data"), "XDG_CACHE_HOME": str(home / "cache"), "XDG_CONFIG_HOME": str(home / "config"), "LOCALAPPDATA": str(home / "local"),
       "CRIMSON_HOME": str(home / "videos")}
env.pop("CRIMSON_ROOT", None)


def crimson(*args, program=None):
    out = subprocess.run([str(program or app / "bin" / EXE), *args], env=env, cwd=home, text=True, encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    return out.stdout.strip()


def version(): return crimson("--version").split()[1], (app / "share/VERSION").read_text().strip()


def refused(what, why):
    said = crimson("update")
    assert why in said, (what, said)
    assert version() == (OLD, OLD) and not (app.parent / ".crimson-update/Crimson").exists(), what
    print("refused:", what)


def consoles():
    """The console windows that somebody at this Windows sees."""
    import ctypes
    user, seen, name = ctypes.windll.user32, set(), ctypes.create_unicode_buffer(99)

    def look(window, _):
        user.GetClassNameW(ctypes.c_void_p(window), name, 99)
        if name.value in ("ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS") and user.IsWindowVisible(ctypes.c_void_p(window)): seen.add(window)
        return True
    user.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)(look), None)
    return seen


def powershell(script):
    return subprocess.run(["powershell", "-NoProfile", "-Command", "$ErrorActionPreference = 'Stop'; " + script], check=True, text=True, stdout=subprocess.PIPE, timeout=90).stdout


def windows():
    """The processes of Crimson that show a window on Windows."""
    return {int(pid) for pid in powershell("Get-Process | Where-Object { $_.Name -eq 'Crimson' -and $_.MainWindowHandle -ne 0 } | ForEach-Object Id").split()}


def press(pid, name):
    """Presses a button in the window of a process on Windows, as soon as it is there."""
    powershell(f"""Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes; $ui = [Windows.Automation.AutomationElement]
$window = $ui::FromHandle((Get-Process -Id {pid}).MainWindowHandle)
$is = New-Object Windows.Automation.PropertyCondition $ui::NameProperty, '{name}'
foreach ($i in 1..100) {{ $button = $window.FindFirst('Descendants', $is); if ($button) {{ break }}; Start-Sleep -Milliseconds 200 }}
if (!$button) {{ $names = $window.FindAll('Descendants', [Windows.Automation.Condition]::TrueCondition) | ForEach-Object {{ $_.Current.Name }}; throw "Missing UI button '{name}'; visible accessibility names: $($names -join ', ')" }}
$button.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()""")


def wait_window():
    for _ in range(20):
        if found := windows(): return found
        time.sleep(.5)
    raise AssertionError("no window")


class Mcp:
    def __init__(self, **how):
        self.p = subprocess.Popen([str(app / "bin" / EXE), "mcp"], env=env, cwd=home, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8", **how)
        self.n = 0

    def ask(self, method, **params):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n")
        self.p.stdin.flush()
        got = json.loads(self.p.stdout.readline())
        assert got["id"] == self.n, got
        return got["result"]

    def version(self): return self.ask("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "test", "version": "1"})["serverInfo"]["version"]

    def end(self):
        self.p.stdin.close()
        assert self.p.wait(20) == 0


try:
    # Releases that are not to be trusted.
    lay_out(app, old, OLD)
    assert version() == (OLD, OLD)
    release(by=other); refused("another key", "is not signed by Design X Develop")
    release()
    with open(site / ASSET, "ab") as f: f.write(b"\0")
    refused("changed after signing", "is not signed by Design X Develop")
    release(); (site / f"{ASSET}.sig").unlink(); refused("no signature", "did not download")
    release(old, OLD); refused("an old version under a new number", "does not run on this computer")
    release(b"for another system"); refused("a program for another system", "does not run on this computer")

    # The real one, while a server answers an agent.
    release()
    if WINDOWS: before = consoles()
    # Some agents have no console themselves.
    agent, second = Mcp(), Mcp(**({"creationflags": subprocess.DETACHED_PROCESS} if WINDOWS else {}))
    assert agent.version() == OLD and second.version() == OLD
    said = crimson("update")
    assert said.endswith(f"Crimson is now {NEW}: the app, the crimson command and the MCP server."), said
    assert version() == (NEW, NEW)
    assert agent.version() == NEW and second.version() == NEW and agent.p.poll() is None
    assert not WINDOWS or consoles() == before
    assert len(agent.ask("tools/list")["tools"]) > 10
    said = crimson("update")
    assert said.endswith(f"You have the newest Crimson, {NEW}."), said
    agent.end(), second.end()
    print("updated by the command, and the servers went on as", NEW)

    # An agent brings it.
    lay_out(app, old, OLD)
    agent = Mcp()
    got = agent.ask("tools/call", name="crimson_update", arguments={})["content"][0]["text"]
    assert f"Crimson is now {NEW}" in got, got
    assert agent.version() == NEW and version() == (NEW, NEW)
    agent.end()
    print("updated by an agent")

    # An open editor is left alone.
    lay_out(app, old, OLD)
    if WINDOWS:
        # It looks for a new version at once, with a job, curl, tar and that version. None of them may open a console.
        editor = subprocess.Popen([str(app / "Crimson.exe"), "app"], env=env, cwd=home)
        for _ in range(100):
            time.sleep(.1)
            assert consoles() == before and editor.poll() is None, editor.returncode
        assert (app.parent / ".crimson-update/Crimson/share/VERSION").exists()
        shown = subprocess.Popen(["cmd", "/c", "ping -n 9 127.0.0.1"], creationflags=subprocess.CREATE_NEW_CONSOLE)
        time.sleep(3)
        assert consoles() > before, "this test sees no consoles"
        shown.kill()
    else:
        import fcntl
        editor = open(app / "bin" / EXE, "rb")
        fcntl.flock(editor, fcntl.LOCK_SH)
    said = crimson("update")
    assert f"Crimson {NEW} is ready. The app is open, so it asks there when to restart." in said, said
    assert version() == (OLD, OLD)
    if WINDOWS:
        # Closed like by hand, it puts the new one in, although it still runs itself.
        subprocess.run(["taskkill", "/PID", str(editor.pid)], check=True)
        editor.wait(20)
    else:
        editor.close()
        assert f"Crimson is now {NEW}" in crimson("update")
    assert version() == (NEW, NEW)
    print("an open editor was left alone, and the update went in when it closed")

    if WINDOWS:
        # The previous case installed NEW on close and left its post-update
        # release-notes marker in LOCALAPPDATA. This case simulates an independent
        # installation of OLD, so it must not inherit that other install's cache.
        previous_marker = pathlib.Path(env["LOCALAPPDATA"]) / "Crimson/cache/just_updated"
        assert previous_marker.read_text(encoding="utf-8").strip() == NEW
        env["LOCALAPPDATA"] = str(work / "restart-local")
        # Restart now: it goes, and comes back as the new version.
        lay_out(app, old, OLD)
        editor = subprocess.Popen([str(app / "Crimson.exe"), "app"], env=env, cwd=home)
        assert wait_window() == {editor.pid}
        press(editor.pid, "Restart now")
        assert editor.wait(20) == 0 and version() == (NEW, NEW)
        back = wait_window()
        assert len(back) == 1 and editor.pid not in back, back
        # A real restart into NEW should show What's New exactly here.
        press(next(iter(back)), "Continue")
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(*back)])  # complains when one of its helpers ends by itself just now
        time.sleep(1)
        print("it restarted into the update and showed release notes")

    # What people build themselves stays.
    mine = ROOT / "bin" / EXE
    if OWN and mine.exists():
        lay_out(app, mine.read_bytes(), OLD)
        assert "You built this Crimson yourself, so it does not update itself" in crimson("update")
        print("an own build was left alone")
    print("ok: updates")
finally:
    server.shutdown()
    if len(sys.argv) < 2: shutil.rmtree(work, ignore_errors=True)
