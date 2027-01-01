"""Shared source directories and files required by packaging and offline fixtures."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]

LINUX_SHARE_FILES = ("opencode.json",)
LINUX_SHARE_DIRS = ("bridges", "assets", "fonts", ".opencode", "skills")
LINUX_SHARE_INPUTS = LINUX_SHARE_FILES + LINUX_SHARE_DIRS

FILM_FIXTURE_DIRS = ("src", "native", "bridges", "fonts", "skills")
UPDATE_FIXTURE_DIRS = ("bridges", "fonts", ".opencode", "skills")
UPDATE_FIXTURE_FILES = ("opencode.json",)
ZEN_VIDEO_FIXTURE_DIRS = ("src", "native", "fonts")
STUDIO_FIXTURE_DIRS = ("assets",)

REQUIRED_DIRS = tuple(dict.fromkeys(
    LINUX_SHARE_DIRS
    + FILM_FIXTURE_DIRS
    + UPDATE_FIXTURE_DIRS
    + ZEN_VIDEO_FIXTURE_DIRS
    + STUDIO_FIXTURE_DIRS
))

REQUIRED_FILES = tuple(dict.fromkeys(
    LINUX_SHARE_FILES
    + UPDATE_FIXTURE_FILES
    + (
        "package.blood",
        "LICENSE",
        "THIRD-PARTY-NOTICES.txt",
        "src/bloodsynth/NOTICE.md",
        "src/blood_sound/NOTICE.md",
        "macos/AppIcon.svg",
        "scripts/crimson.desktop",
        "scripts/crimson-film-code.py",
        "scripts/portable-bloodshot-pose.blood",
        "scripts/portable-bloodshot-canvas.h",
        "scripts/linux-bloodshot-compat.h",
        "scripts/linux-bloodshot-half.wgsl",
        "bridges/bloodshot/crimson_studio.blood",
        "bridges/bloodshot/release.json",
        "examples/custom-film/scene.blood",
        "assets/demo/shot-01-intro.mp4",
        "assets/demo/shot-02-pip.mp4",
        "assets/demo/shot-03-finish.mp4",
    )
))


def missing_inputs(root=ROOT):
    base = Path(root)
    missing = []
    for rel in REQUIRED_DIRS:
        if not (base / rel).is_dir():
            missing.append(f"directory:{rel}")
    for rel in REQUIRED_FILES:
        if not (base / rel).is_file():
            missing.append(f"file:{rel}")
    return missing


def verify_inputs(root=ROOT):
    missing = missing_inputs(root)
    if missing:
        joined = ", ".join(missing)
        raise FileNotFoundError(f"Missing required packaging/fixture inputs: {joined}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--linux-share"]:
        for item in LINUX_SHARE_INPUTS:
            print(item)
    elif sys.argv[1:] == ["--check"]:
        verify_inputs(ROOT)
    else:
        raise SystemExit("Usage: python3 ci/package_inputs.py [--linux-share | --check]")
