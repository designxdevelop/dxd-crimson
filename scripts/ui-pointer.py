"""Compile Blood UI's desktop host with its right mouse button enabled.

Blood 0.0.21 decodes the button in HostEvent.mods bits 16..17, but only
emits the left button on these desktops. Keep the package cache untouched.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def adapt(source, target, *edits):
    text = source.read_text(encoding="utf-8")
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"Check the mouse button handling in the new {source.name}: {old}")
        text = text.replace(old, new)
    (target / source.name).write_text(text, encoding="utf-8")


def compile_host(command, tmp):
    src = next(Path(arg) for arg in command if arg.endswith(("shell_linux.c", "shell_win.c")))
    if src.name == "shell_linux.c":
        # Both backends are included by shell_linux.c.
        adapt(src, tmp)
        adapt(src.with_name("x11_linux.c"), tmp,
              ("if (bp->detail == 1) {", "if (bp->detail == 1 || bp->detail == 3) {"),
              ("EV_DOWN : EV_UP, x11_pointer_mods(s, bp->state),",
               "EV_DOWN : EV_UP, x11_pointer_mods(s, bp->state) | (bp->detail == 3 ? 1u << 16 : 0u),"))
        adapt(src.with_name("wayland_linux.c"), tmp,
              ("if (button == 0x110u) {", "if (button == 0x110u || button == 0x111u) {"),
              ("EV_DOWN : EV_UP, xkb_mods(s->xkb_st),",
               "EV_DOWN : EV_UP, xkb_mods(s->xkb_st) | (button == 0x111u ? 1u << 16 : 0u),"))
    else:
        changes = []
        for event in ("DOWN", "UP"):
            changes += [(f"case WM_LBUTTON{event}:", f"case WM_RBUTTON{event}: case WM_LBUTTON{event}:"),
                        (f".kind = EV_{event},\n                .mods = win_current_mods(),",
                         f".kind = EV_{event},\n                .mods = win_current_mods() | (msg == WM_RBUTTON{event} ? 1u << 16 : 0u),")]
        adapt(src, tmp, *changes)
    # Clang still reports the real package paths in the dependency file.
    files = [{"type": "file", "name": src.resolve().with_name(f.name).as_posix(),
              "external-contents": f.as_posix()} for f in tmp.iterdir()]
    overlay = tmp / "ui.json"
    overlay.write_text(json.dumps({"version": 0, "use-external-names": False, "roots": files}), encoding="utf-8")
    return subprocess.call([command[0], "-ivfsoverlay", str(overlay), *command[1:]])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="crimson-input-") as tmp:
        sys.exit(compile_host(sys.argv[1:], Path(tmp)))
