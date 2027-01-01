"""Exercise the native editor and tool sheets with a browser that fails on use."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if sys.argv[1] == "--unexpected-browser":
    Path(sys.argv[2]).touch()
    raise SystemExit(1)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from stand_in import stand_in

binary, out = map(Path, sys.argv[1:])
out.mkdir(exist_ok=True, parents=True)
if sys.platform == "darwin":
    linked = subprocess.check_output(["otool", "-L", binary], text=True)
    if "WebKit.framework/" in linked:
        raise SystemExit("The desktop editor links WebKit")

with tempfile.TemporaryDirectory(prefix="crimson-editor-") as workspace:
    opened = Path(workspace) / "browser-opened"
    browser = stand_in(Path(workspace), "browser", __file__, "--unexpected-browser", opened)
    env = dict(os.environ, CRIMSON_HOME=workspace, CRIMSON_CHROME=str(browser), CRIMSON_NO_UPDATE_CHECK="1")
    subprocess.run([sys.executable, "examples/motion-study/create.py", workspace], env=env, check=True)
    panels = ("editor", "timelines", "motion", "export", "canvas", "providers", "models", "compare", "workshop", "mixer", "templates")
    rendered = {}

    def render(panel, size):
        frame = out / f"{panel}-{size}.png"
        subprocess.run([binary, "app", "--headless-render", frame, "--panel", panel, "--size", size],
                       env=env, check=True, timeout=60)
        if opened.exists():
            raise SystemExit(f"{panel} tried to launch a browser")
        png = frame.read_bytes()
        if len(png) < 14000 or not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SystemExit(f"{size} {panel} looks empty")
        if png in rendered:
            raise SystemExit(f"{panel} rendered the same view as {rendered[png]}")
        rendered[png] = panel

    for panel, size in [(name, "1440x900") for name in panels] + [
        ("editor", "720x760"), ("editor", "480x520"), ("providers", "480x520"), ("models", "480x520"),
        ("mixer", "480x520"), ("templates", "480x520"), ("timing", "1440x900"), ("timing", "480x520"),
        ("look", "1440x900"), ("look", "480x520"), ("frame", "1440x900"), ("frame", "480x520"),
    ]:
        render(panel, size)

    for args in (("direction", "motion-study", "--mixed"),
                 ("shot", "add", "motion-study", "--kind", "baku_3d", "--template", "product_turntable", "--name", "Vase"),
                 ("shot", "add", "motion-study", "--kind", "gemini_veo", "--name", "Potter", "--prompt", "The potter waves.")):
        subprocess.run([binary, *args], env=env, check=True, stdout=subprocess.DEVNULL)
    for size in ("1440x900", "480x520"):
        render("ideas", size)
        render("plan", size)

    subprocess.run([binary, "audio", "music", "motion-study", "--instrument", "kit",
                    "--notes", "kick . . .", "--bpm", "120", "--division", "4", "--repeats", "4", "--at", "250"],
                   env=env, check=True, stdout=subprocess.DEVNULL)
    for size in ("1440x900", "720x760", "480x520"):
        render("beats", size)
        for panel in ("music", "music-loop", "music-library", "music-kits", "music-midi", "sounds", "effect-library"):
            render(panel, size)
