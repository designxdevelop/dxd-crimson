#!/usr/bin/env python3
"""Sits in front of Crimson's window on Linux, on a display of its own, with a keyboard: a new size while nobody touches it, the
picture, the clock and a split after a pause, and what is left when it ends. Needs Xvfb, xdotool and ffmpeg:

    python3 tests/test_window.py [program] [folder for the pictures] [--wayland]

For Wayland, Sway runs on that same private display. Only the test driver sees X11.
"""
import json
import os
from pathlib import Path
from stand_in import install_claude
import random
import re
import signal
import subprocess
import sys
import tempfile
import time

PROGRAM = Path(sys.argv[1] if len(sys.argv) > 1 else "bin/crimson").resolve()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "out").resolve()
FPS, FRAMES, BITS = 30, 900, 10
WAYLAND = "--wayland" in sys.argv[3:]


def run(*args, data=None):
    return subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True, timeout=120).stdout


def make_film(path):
    """Every picture says which one it is: its number in black and white under a strip of magenta."""
    data = bytearray()
    for n in range(FRAMES):
        number = b"".join((b"\xff" if n >> (BITS - 1 - i) & 1 else b"\0") * 96 for i in range(BITS))
        data += b"\xff\0\xff" * 320 * 30 + number * 90 + b"\xff\0\xff" * 320 * 60
    run("ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "320x180", "-r", str(FPS), "-i", "-",
        "-vf", "scale=out_color_matrix=bt709", "-c:v", "libx264", "-crf", "12", "-pix_fmt", "yuv420p", path, data=data)


class Window:
    def __init__(self, home, project, wait=6, **more):
        env = {**os.environ, "HOME": str(home), "CRIMSON_HOME": str(home),
               "PATH": str(home) + os.pathsep + os.environ["PATH"], **more}
        if WAYLAND:
            env.pop("DISPLAY")
        self.log = open(OUT / "app.log", "w")
        self.app = subprocess.Popen([PROGRAM, "app", project], env=env, stdout=self.log, stderr=self.log)
        target = ["--maxdepth", "1", "--name", ""] if WAYLAND else ["--pid", str(self.app.pid)]
        try:
            self.id = run("xdotool", "search", "--sync", "--onlyvisible", *target).split()[-1].decode()
            run("xdotool", "mousemove", "5", "5", "windowfocus", "--sync", self.id)
        except Exception:
            self.app.kill()
            self.app.wait()
            raise
        self.file = home / "projects" / project / "project.json"
        time.sleep(wait)  # it looks for its tools, and draws the filmstrip

    def keys(self, *names):
        run("xdotool", "key", "--delay", "1", *names)

    def size(self, w, h):
        run("xdotool", "windowsize", self.id, str(w), str(h))
        self.w, self.h = w, h

    def look(self, name=None):
        """The window's pixels, three bytes each. With a name they are kept as a picture too."""
        pixels = run("ffmpeg", "-v", "error", "-f", "x11grab", "-draw_mouse", "0", "-window_id", self.id,
                     "-i", os.environ["DISPLAY"], "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-")
        assert len(pixels) == self.w * self.h * 3, (name, len(pixels))
        if name:
            run("ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{self.w}x{self.h}",
                "-i", "-", "-frames:v", "1", OUT / f"{name}.png", data=pixels)
        return pixels

    def picture(self, px):
        """Which picture of the film is in the viewer, None when there is none."""
        row = self.w * 3
        for y in range(0, self.h, 4):
            strip = re.search(rb"(?:[\xc0-\xff][\0-\x50][\xc0-\xff]){300,}", px[y * row:(y + 1) * row])
            if strip:
                x, w = strip.start() // 3, len(strip[0]) // 3
                line = (y + int(w * 9 / 16 * .35)) * row
                return sum((px[line + int(x + w * (i + .5) / BITS) * 3] > 127) << (BITS - 1 - i) for i in range(BITS))
        return None

    def cuts(self):
        """Where the clips of the project begin, in frames."""
        at, all_ = 0, []
        for shot in json.loads(self.file.read_text())["shots"]:
            all_.append(round(at * FPS / 1000))
            at += shot["duration_ms"]
        return all_


def check_sizes(win):
    """The window has to look right by itself, and not only when something else happens."""
    for w, h in [(1100, 760), (1500, 940), (720, 760), (480, 520), (1240, 700), (1440, 900)]:
        win.size(w, h)
        time.sleep(.7)
        alone = win.look(f"size-{w}x{h}")
        win.keys("n", "n")  # nothing changes, but it draws
        time.sleep(.7)
        top = w * 3 * (h - 260)  # the filmstrips below may still have been on their way
        assert alone[:top] == win.look(f"size-{w}x{h}-later")[:top], f"{w}x{h}: it only looks right after something else has happened"
    print("A new size: the window is laid out for it at once")


def check_edits(win):
    """A timeline, not a text field, owns the shortcuts. Use the real keyboard and context menu."""
    def expect(cuts):
        until = time.monotonic() + 5
        while win.cuts() != cuts and time.monotonic() < until:
            time.sleep(.1)
        assert win.cuts() == cuts, (win.cuts(), cuts)

    win.keys("shift+Right", "shift+Right", "shift+Right", "s")
    expect([0, 30])
    win.keys("ctrl+a", "ctrl+d")
    expect([0, 30, 900, 930])
    win.keys("ctrl+z")
    expect([0, 30])
    run("xdotool", "mousemove", "--window", win.id, "400", "750", "click", "3")
    time.sleep(.5)
    menu = win.look("context-menu")
    win.keys("Escape")
    time.sleep(.5)
    closed = win.look()
    # A menu above the second clip changes its pixels well above the timeline.
    def panel(image):
        return b"".join(image[(y * win.w + 400) * 3:(y * win.w + 650) * 3] for y in range(450, 600))
    assert sum(a != b for a, b in zip(panel(menu), panel(closed))) > 5000, "no clip menu or Escape did not close it"
    win.keys("ctrl+z", "Home")
    expect([0])
    print("Multiple clips duplicated and undone. Right click opened the clip menu and Escape closed it.")


def check_agent(win, home):
    """Select a clip, then open it with the local Claude Code stand-in."""
    run("xdotool", "mousemove", "--window", win.id, "400", "750", "click", "1")
    time.sleep(.4)
    win.look("selected")
    # The clip inspector starts with the 28 px Convert shot row, 8 px gap,
    # and the Clip | Timing | Look | Frame tab row (48 px total offset) above the prompt and actions.
    agent_y = 233 + 28 + 8 + 48
    run("xdotool", "mousemove", "--window", win.id, "1352", str(agent_y), "click", "1")
    opened = home / "agent.json"
    until = time.monotonic() + 6
    while not opened.exists() and time.monotonic() < until:
        time.sleep(.1)
    assert opened.exists() and json.loads(opened.read_text()) == "Film: A", "wrong clip or no Claude window"
    win.keys("Home")
    print("The Claude Code button passed the selected clip and project to a local stand-in.")


def check_pauses(win):
    """What the viewer shows after a pause is where a split falls."""
    random.seed(7)
    for i in range(14):
        win.keys("space")
        time.sleep(random.uniform(.5, 1.3))
        win.keys("space")
        time.sleep(.7)
        paused = win.look()
        win.keys("s")
        time.sleep(.8)  # the project is saved
        shown, cuts = (win.picture(paused), win.picture(win.look("pause"))), win.cuts()
        assert len(cuts) == i + 2 and shown == (cuts[-1], cuts[-1]), f"pause {i}: the viewer shows frame {shown[0]}, and {shown[1]} after the split, the cuts are at {cuts}"
    print("After a pause: the picture is the one where the split falls,", win.cuts())


def check_media(win, home):
    """A film from elsewhere is copied into the project, and a new timeline is a file of its own."""
    def click(x, y):
        run("xdotool", "mousemove", "--window", win.id, str(x), str(y), "click", "1")
        time.sleep(.5)

    def wait(done, what):
        until = time.monotonic() + 10
        while not done() and time.monotonic() < until:
            time.sleep(.1)
        assert done(), what

    def paths():
        return {shot["video_path"] for shot in json.loads(win.file.read_text())["shots"]}

    folder, before = win.file.parent, win.cuts()
    # Media is the fourth tile from the bottom, above Words, Style and Workshop.
    tile_height = min(58, max(27, (win.h - 8 - 31) / 16))
    click(42, round(8 + 22 + 12.5 * tile_height))
    win.look("media")
    # Below Import, Search input, Bin filter chips, Proxy row, and the media item row.
    click(1278, 344)
    wait(lambda: paths() != {str(home / "film.mp4")}, "the film was not copied into the project")
    copied = folder / "assets" / "film.mp4"
    assert copied.read_bytes() == (home / "film.mp4").read_bytes(), "the copy is not the film"
    assert all((folder / p).resolve() == copied.resolve() for p in paths()), paths()
    assert not list(folder.rglob("*.crimson-part")) and win.cuts() == before
    win.look("media-copied")
    saved = win.file.read_bytes()
    click(273, 26)
    win.look("timelines")
    click(550, 421)
    wait(lambda: (folder / "timeline-2.json").exists(), "no second timeline")
    win.look("timeline-2")
    click(290, 26)
    win.look("timelines-2")
    click(700, 411)
    wait(lambda: win.picture(win.look()) is not None, "the first timeline did not come back")
    assert win.file.read_bytes() == saved, "a new timeline changed the first one"
    print("The film was copied into the project, and a second timeline left the first one alone.")


def check_signal(win):
    """The end of a session closes the window as its button does. What was changed a moment before is saved."""
    before = win.cuts()
    win.keys("End", *["Left"] * 20)  # no cut is there yet
    time.sleep(.5)
    win.keys("s")
    time.sleep(.05)
    win.app.terminate()
    assert win.app.wait(10) == 0 and len(win.cuts()) == len(before) + 1, f"it ended with {win.app.returncode}, the cuts are at {win.cuts()}"
    print("SIGTERM right after a split: the split is saved")


def check_leftovers(home):
    """Whatever a job of the editor has started ends with the editor, also when that is killed. Here the job looks for tools,
    and one of them takes its time."""
    tool = home / "ba"
    tool.write_text("#!/bin/sh\nsleep 8.25 &\nwait\n")
    tool.chmod(0o755)

    def running():
        return subprocess.run(["pgrep", "-fx", "sleep 8.25"], stdout=subprocess.PIPE).stdout.split()

    for how in (signal.SIGTERM, signal.SIGKILL):
        win = Window(home, "film", 0, BAKU_BIN=str(tool))
        until = time.time() + 8
        while not running() and time.time() < until:
            time.sleep(.05)
        assert running(), "the job never came to that tool"
        win.app.send_signal(how)
        win.app.wait(10)
        time.sleep(.5)
        assert not running(), f"{how.name}: a tool goes on without the editor"
    print("Nothing goes on without the editor")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ.pop("WAYLAND_DISPLAY", None)
    screen = subprocess.Popen(["Xvfb", "-displayfd", "1", "-screen", "0", "1600x1000x24", "-nolisten", "tcp"],
                              stdout=subprocess.PIPE)
    win = sway = None
    with tempfile.TemporaryDirectory() as home:
        try:
            home = Path(home)
            display = screen.stdout.readline().strip()
            assert display.isdigit(), "Xvfb could not open a display"
            os.environ["DISPLAY"] = ":" + display.decode()
            if WAYLAND:
                os.environ["XDG_RUNTIME_DIR"] = str(home)
                config = home / "sway.conf"
                config.write_text("output * mode 1440x900\ndefault_border none\nxwayland disable\n")
                sway = subprocess.Popen(["sway", "-c", config], env=dict(os.environ, WLR_BACKENDS="x11",
                                        WLR_RENDERER="pixman", WLR_X11_OUTPUTS="1", WLR_LIBINPUT_NO_DEVICES="1"))
                for _ in range(100):
                    sockets = [f for f in home.glob("wayland-*") if f.is_socket()]
                    if sockets or sway.poll() is not None:
                        break
                    time.sleep(.1)
                assert sockets, "Sway could not open its display"
                os.environ["WAYLAND_DISPLAY"] = sockets[0].name
            # Keep the entire header in the pixel comparison. A live setup download
            # would move the progress bar between captures even at a stable size.
            (home / "curl").symlink_to("/bin/false")
            install_claude(home)
            os.environ["TERMINAL"] = str(home / "kitty")
            folder = home / "projects" / "film"
            folder.mkdir(parents=True)
            make_film(home / "film.mp4")
            (folder / "project.json").write_text(json.dumps({
                "id": "film", "name": "Film", "format": {"aspect": "16:9", "width": 1920, "height": 1080, "fps": FPS},
                "shots": [{"id": "a", "name": "A", "kind": "media", "duration_ms": FRAMES * 1000 // FPS, "video_path": str(home / "film.mp4")}]}))
            win = Window(home, "film")
            win.size(1440, 900)
            time.sleep(1)
            assert win.picture(win.look("start")) == 0, "the viewer does not show the film"
            check_sizes(win)
            check_edits(win)
            check_agent(win, home)
            check_pauses(win)
            check_media(win, home)
            check_signal(win)
            check_leftovers(home)
        finally:
            if win:
                win.app.kill()
                win.app.wait()
            if sway:
                sway.terminate()
                sway.wait(timeout=10)
            screen.terminate()
            screen.wait(timeout=10)


if __name__ == "__main__":
    main()
