#!/usr/bin/env python3
"""Records a screen with native/port/capture.c, clicks on it, and looks at the films.

    python3 tests/test_capture.py [FOLDER]     (Windows, or Linux with Xvfb; needs a C compiler, ffmpeg and ffplay)
    python3 tests/test_capture.py --wayland [FOLDER]     (a Sway display of its own, shared through its portal and PipeWire)

The films stay in FOLDER when one is given.
"""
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

ROOT = Path(__file__).resolve().parent.parent
WINDOWS = os.name == "nt"
TITLE = "Crimson records this"
# Left a plain color, right something that moves.
PICTURE = "color=0x3060a0:s=320x360:r=60,format=bgr0[a];testsrc2=s=320x360:r=60,format=bgr0[b];[a][b]hstack"
AT, SIZE = (200, 120), (640, 360)


class Recorder:
    def __init__(self, program):
        self.p = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.said = queue.Queue()
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            self.said.put(json.loads(line))

    def tell(self, step, **more):
        self.p.stdin.write((json.dumps({"kind": "capture", "step": step, **more}) + "\n").encode())
        self.p.stdin.flush()

    def hear(self, kind, phase=None, seconds=40):
        """The next reply of a kind. The recorder says nothing else before it but how far it is."""
        end = time.monotonic() + seconds
        while True:
            got = self.said.get(timeout=max(0.1, end - time.monotonic()))
            if got["type"] == kind and phase in (None, got.get("phase")):
                return got
            assert got["type"] == "recorder", got

    def start(self, path, source, **more):
        order = dict(project_id="p1", path=str(path), source=source, lines=2160, fps=30, delay=0, cursor=False, clicks=True, sound=False, microphone=False)
        self.tell("start", **{**order, **more})


def look_at(film):
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-count_frames", "-show_entries",
                          "stream=codec_name,pix_fmt,width,height,r_frame_rate,duration,nb_read_frames,color_space,color_primaries,color_transfer,color_range", "-of", "json", film],
                         capture_output=True, check=True)
    return json.loads(out.stdout)["streams"][0]


def frame(film, at, w, h):
    out = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % at, "-i", film, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
    assert len(out) == w * h * 3, (film, at, len(out))
    return lambda x, y: tuple(out[(y * w + x) * 3:(y * w + x) * 3 + 3])


def near(a, b, most=6):
    return all(abs(p - q) <= most for p, q in zip(a, b))


def build(folder):
    program = str(folder / ("capture.exe" if WINDOWS else "capture"))
    cc = os.environ.get("CC") or shutil.which("clang") or "cc"
    more = ["-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-D_CRT_SECURE_NO_WARNINGS", *("-l" + n for n in "advapi32 dwmapi gdi32 ole32 shell32 user32 uuid ws2_32".split())] if WINDOWS \
        else ["-I/usr/include/pipewire-0.3", "-I/usr/include/spa-0.2", "-lwayland-client", "-lxcb", "-lm"]
    sources = ("tests/test_capture.c", "tests/midi_harness_stub.c", "native/port/desk.c",
               "native/port/sound.c", "native/port/sys.c", "native/port/json.c")
    subprocess.run([cc, "-std=c2x", "-O2", "-g", "-Wall", "-o", program,
                    *(str(ROOT / f) for f in sources), *more], check=True)
    return program


def look(r):
    r.tell("look")
    return r.hear("recorder", "choose")


def show(r, title=TITLE, picture=PICTURE):
    p = subprocess.Popen(["ffplay", "-v", "error", "-noborder", "-left", str(AT[0]), "-top", str(AT[1]), "-window_title", title, "-f", "lavfi", "-i", picture],
                         stdin=subprocess.DEVNULL, env={**os.environ, "SDL_AUDIODRIVER": "dummy"})
    began = time.monotonic()
    while title not in [s["name"] for s in look(r)["sources"]]:  # on a new machine that takes a while
        assert p.poll() is None, "ffplay did not start"
        if time.monotonic() - began > (40 if WINDOWS or shutil.which("openbox") else 3):
            break  # without a window manager there is no list
        time.sleep(0.2)
    print("     %s: there after %.1f s" % (title, time.monotonic() - began))
    time.sleep(1)
    return p


def end(p):
    if WINDOWS:  # ffplay.exe may only be what starts the real one
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    p.kill()


def check(r, folder):
    seen = look(r)
    print("     sources:", [(s["id"], s["name"], s["w"], s["h"]) for s in seen["sources"]], seen["note"])
    display = next(s for s in seen["sources"] if s["display"])
    window = next((s for s in seen["sources"] if s["name"] == TITLE), None)
    assert seen["clicks"] and not seen["picker"]

    # A display, with a click in the middle of the plain part.
    film, middle = folder / "display.mp4", (AT[0] + 160, AT[1] + 180)
    r.start(film, display["id"], clicks=True)
    r.hear("recorder", "recording")
    began = time.monotonic()
    time.sleep(1.2)
    r.tell("press", x=middle[0], y=middle[1], down=True)
    time.sleep(0.6)
    r.tell("press", x=middle[0], y=middle[1], down=False)
    time.sleep(1.2)
    r.tell("stop")
    took = time.monotonic() - began
    done = r.hear("capture")
    assert done == {"type": "capture", "project_id": "p1", "path": str(film), "error": ""}, done
    info = look_at(film)
    print("     display:", info, "%.2f s" % took)
    w, h = info["width"], info["height"]
    k = w / display["w"]
    assert (w, h) == (display["w"] // 2 * 2, display["h"] // 2 * 2) or max(w, h) == 3840
    assert info["codec_name"] == "h264" and info["pix_fmt"] == "yuv420p" and info["r_frame_rate"] == "30/1", info
    assert info["color_space"] == info["color_primaries"] == info["color_transfer"] == "bt709" and info["color_range"] == "tv", info
    assert abs(float(info["duration"]) - took) < 0.25 and int(info["nb_read_frames"]) == round(float(info["duration"]) * 30), (info, took)
    before, during, after = (frame(film, at, w, h) for at in (0.5, 1.6, 2.7))
    x, y = int(middle[0] * k), int(middle[1] * k)
    radius = max(14, min(w, h) * 0.02)
    ring = [(int(x + radius * a), int(y + radius * b)) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1))]
    plain = (0x30, 0x60, 0xa0)
    assert near(before(x, y), plain) and near(after(x, y), plain), (before(x, y), after(x, y))
    assert all(near(before(*p), plain) and near(after(*p), plain) for p in ring), "a ring where nobody clicks"
    assert all(min(during(*p)) > 150 for p in ring), ("no ring around a click", [during(*p) for p in ring])
    print("ok   a display, in its colors and in time, with a ring around a click")

    # Thrown away while it counts down, and while it records: nothing stays.
    for wait in (["countdown"], ["recording"]):
        r.start(folder / "dropped.mp4", display["id"], delay=0 if wait == ["recording"] else 3)
        for phase in wait:
            r.hear("recorder", phase)
        r.tell("start", project_id="p2", path=str(folder / "second.mp4"), source=display["id"])
        r.hear("refused")
        time.sleep(0.4)
        r.tell("drop")
        assert r.hear("capture") == {"type": "capture", "project_id": "p1", "path": "", "error": ""}
        assert not [f.name for f in folder.iterdir() if "dropped" in f.name or "second" in f.name]
    print("ok   a take that nobody wants leaves nothing, and there is only one at a time")

    # Smaller, faster, with sound: there may be none here, but then it says so.
    r.start(folder / "small.mp4", display["id"], lines=240, fps=60, microphone=True, sound=True)
    said = r.said.get(timeout=40)
    if said["type"] == "capture":
        assert said["error"] and not said["path"], said
        print("     no sound here:", said["error"])
        r.start(folder / "small.mp4", display["id"], lines=240, fps=60)
        said = r.hear("recorder", "recording")
        sound = False
    else:
        sound = True
    time.sleep(2)
    r.tell("stop")
    assert r.hear("capture")["path"]
    info = look_at(folder / "small.mp4")
    assert max(info["width"], info["height"]) <= 427 and min(info["width"], info["height"]) <= 240 and info["r_frame_rate"] == "60/1", info
    if sound:
        tracks = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_name,channels,duration", "-of", "json", folder / "small.mp4"], capture_output=True, check=True)
        track = json.loads(tracks.stdout)["streams"][0]
        assert track["codec_name"] == "aac" and track["channels"] == 2 and abs(float(track["duration"]) - float(info["duration"])) < 0.1, (track, info)
    print("ok   a smaller one with 60 pictures a second" + (" and sound" if sound else ""))

    r.start(folder / "gone.mp4", "w:1")
    said = r.hear("capture")
    assert not said["path"] and "no longer there" in said["error"], said
    return window, not seen["note"]


def check_window(r, folder, window, player, whole):
    """It is closed in the end: what there is until then is kept. When it can be read by itself, another one lies over it."""
    film = folder / "window.mp4"
    cover = show(r, "Something else", "color=0x101010:s=300x300,format=bgr0") if whole else None
    r.start(film, window["id"])
    r.hear("recorder", "recording")
    time.sleep(2)
    end(player)
    assert r.hear("capture")["path"] == str(film)
    if cover:
        end(cover)
    info = look_at(film)
    assert abs(info["width"] - SIZE[0]) <= 2 and abs(info["height"] - SIZE[1]) <= 2 and float(info["duration"]) > 1.5, info
    at = frame(film, 1, info["width"], info["height"])
    assert near(at(100, 100), (0x30, 0x60, 0xa0)), at(100, 100)
    print("ok   a window, kept when it is closed" + (", without what lies over it" if cover else ""))


def wait_for(what, found, seconds=15):
    end = time.monotonic() + seconds
    while not (got := found()):
        assert time.monotonic() < end, "no " + what
        time.sleep(0.05)
    return got


def check_wayland(folder):
    """Runs in a D-Bus session of its own. The display changes its color halfway, and the film has to show both."""
    home = Path(tempfile.mkdtemp(prefix="crimson-sway-"))
    home.chmod(0o700)
    (home / "xdg-desktop-portal").mkdir()
    (home / "xdg-desktop-portal/portals.conf").write_text("[preferred]\ndefault=wlr\n")
    (home / "xdg-desktop-portal-wlr").mkdir()
    (home / "xdg-desktop-portal-wlr/config").write_text("[screencast]\nchooser_type=none\noutput_name=HEADLESS-1\nmax_fps=60\n")
    (home / "sway.conf").write_text("output HEADLESS-1 mode 960x540 bg #9944cc solid_color\n")
    os.environ.update(HOME=str(home), XDG_RUNTIME_DIR=str(home), XDG_CONFIG_HOME=str(home), XDG_CURRENT_DESKTOP="sway",
                      WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1")
    os.environ.pop("DISPLAY", None)
    running = []

    def begin(*command):
        name = Path(command[0]).name
        running.append(subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=open(folder / (name + ".log"), "wb"), stderr=subprocess.STDOUT))

    def program(name):
        places = [d for d in os.environ["PATH"].split(":")] + ["/usr/libexec", "/usr/lib"]
        return next(str(Path(d) / name) for d in places if (Path(d) / name).is_file())

    recorder = None
    try:
        begin("sway", "-c", str(home / "sway.conf"))
        os.environ["SWAYSOCK"] = str(wait_for("Sway", lambda: next(home.glob("sway-ipc*"), None)))
        os.environ["WAYLAND_DISPLAY"] = wait_for("display", lambda: next((f.name for f in home.glob("wayland-*") if f.is_socket()), None))
        begin("pipewire")
        wait_for("PipeWire", lambda: (home / "pipewire-0").exists())
        begin("wireplumber")
        begin(program("xdg-desktop-portal-wlr"), "-l", "DEBUG")
        time.sleep(1)
        begin(program("xdg-desktop-portal"), "-v")
        subprocess.run(["gdbus", "wait", "--session", "-t", "20", "org.freedesktop.portal.Desktop"], check=True)
        recorder = Recorder(build(folder))
        seen = look(recorder)
        assert seen["picker"] and not seen["clicks"] and not seen["note"], seen
        film = folder / "wayland.mp4"
        recorder.start(film, "", clicks=False, delay=1)
        # The portal sends a still screen once, and now and then before PipeWire has connected us. The next change brings another
        # picture. Do not have it begin anew instead: xdg-desktop-portal-wlr 0.8 does not survive that.
        time.sleep(1)
        begin("swaybg", "-o", "HEADLESS-1", "-m", "solid_color", "-c", "#9944cc")
        recorder.hear("recorder", "countdown", 15)
        recorder.hear("recorder", "recording", 15)
        time.sleep(1)
        # Over the old one. Told to change its own, Sway sets up the display anew, and xdg-desktop-portal-wlr crashes on that.
        begin("swaybg", "-o", "HEADLESS-1", "-m", "solid_color", "-c", "#27aa44")
        time.sleep(2)
        recorder.tell("stop")
        assert recorder.hear("capture") == {"type": "capture", "project_id": "p1", "path": str(film), "error": ""}
        info = look_at(film)
        assert (info["width"], info["height"], info["r_frame_rate"]) == (960, 540, "30/1") and 2.5 < float(info["duration"]) < 4, info
        first, last = (frame(film, at, 960, 540)(480, 270) for at in (0.3, float(info["duration"]) - 0.3))
        assert near(first, (0x99, 0x44, 0xcc)) and near(last, (0x27, 0xaa, 0x44)), (first, last)
        print("ok   a Wayland display through its portal, before and after it changes")
    finally:
        if recorder:
            recorder.p.kill()
        for p in reversed(running):
            p.terminate()
        for p in running:
            p.wait(10)
        shutil.rmtree(home, ignore_errors=True)


def main():
    if os.environ.get("FFMPEG_BIN"):
        assert Path(os.environ["FFMPEG_BIN"]).samefile(shutil.which("ffmpeg")), "Unexpected FFmpeg"
    wayland = "--wayland" in sys.argv
    if wayland and "crimson-session" not in os.environ:
        os.execvpe("dbus-run-session", ["dbus-run-session", "--", sys.executable, *sys.argv], {**os.environ, "crimson-session": "1"})
    rest = [a for a in sys.argv[1:] if a != "--wayland"]
    keep = Path(rest[0]).resolve() if rest else None
    folder = keep or Path(tempfile.mkdtemp(prefix="crimson-capture-"))
    folder.mkdir(parents=True, exist_ok=True)
    if wayland:
        check_wayland(folder)
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
        return
    server = manager = None
    if not WINDOWS:
        os.environ.pop("WAYLAND_DISPLAY", None)
        r, w = os.pipe()
        server = subprocess.Popen(["Xvfb", "-displayfd", str(w), "-screen", "0", "1281x721x24", "-nolisten", "tcp"], pass_fds=[w], stderr=subprocess.DEVNULL)
        os.close(w)
        os.environ["DISPLAY"] = ":" + os.read(r, 10).decode().strip()
        if shutil.which("openbox"):  # any window manager that keeps a list of windows
            manager = subprocess.Popen(["openbox", "--sm-disable"], stderr=subprocess.DEVNULL)
            time.sleep(1)
    program = build(folder)
    if not WINDOWS:
        subprocess.run([program, "shared"], check=True)
        print("ok   pictures that a desktop shares, right and wrong")
    recorder, player = Recorder(program), None
    try:
        player = show(recorder)
        window, whole = check(recorder, folder)
        if window:
            check_window(recorder, folder, window, player, whole)
        else:
            assert not WINDOWS, "the window is not in the list"
            print("     no window manager here, so no list of windows")
    finally:
        recorder.p.kill()
        for p in (player, manager, server):
            if p:
                end(p)
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)
    print("capture: ok")


if __name__ == "__main__":
    main()
