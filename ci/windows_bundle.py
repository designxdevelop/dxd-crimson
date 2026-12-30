"""Bind the disposable unsigned Windows ZIP to the exact trusted build and updater."""
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import stat
import zipfile

ARCHIVE = "Crimson-Windows-x86_64.zip"
PROGRAMS = ("Crimson.exe", "bin/crimson.exe", "share/bridges/ffmpeg/ffmpeg.exe",
            "share/bridges/ffmpeg/ffprobe.exe", "share/bridges/speech/whisper-cli.exe",
            "share/bridges/bloodshot/crimson_studio.exe")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def receipt(sha):
    if not re.fullmatch("[0-9a-f]{40}", sha):
        raise ValueError("Expected a full commit ID")
    return json.dumps({"commit": sha, "checks": "crimson-windows-v1",
                       "vulkan": ["hardware", "dci"], "d3d12": ["hardware", "dci"]},
                      sort_keys=True).encode()


def mark(path, sha):
    # Only call after the exact packaged programs have passed both physical GPU runs.
    # The signing job builds a new ZIP from the signed files, without this comment.
    with zipfile.ZipFile(path, "a") as archive:
        archive.comment = receipt(sha)


def verify(path, sha, key, root, expected_digest=None):
    actual = digest(path)
    if expected_digest is not None and expected_digest != actual:
        raise ValueError("Windows transfer digest mismatch")
    if not key or not key.isascii():
        raise ValueError("Missing public updater key")
    version = re.search(r'(?m)^    version: "([\d.]+)"$', (root / "package.blood").read_text())[1]
    with zipfile.ZipFile(path) as archive:
        if archive.comment != receipt(sha):
            raise ValueError("Windows checks did not match this commit")
        seen = set()
        for item in archive.infolist():
            name = PureWindowsPath(item.filename)
            if (name.drive or name.root or name.parts[:1] != ("Crimson",) or ".." in name.parts
                    or ":" in item.filename or name in seen or stat.S_ISLNK(item.external_attr >> 16)):
                raise ValueError("Unexpected Windows package entry")
            seen.add(name)
        if archive.read("Crimson/share/VERSION").decode("utf-8-sig").strip() != version:
            raise ValueError("Wrong Windows app version")
        for name in PROGRAMS:
            data = archive.read("Crimson/" + name)
            if not data.startswith(b"MZ") or (name == "bin/crimson.exe" and key.encode() not in data):
                raise ValueError("Unexpected Windows executable: " + name)
        for name in ("crimson-film-code.py", "portable-bloodshot-canvas.h", "portable-bloodshot-pose.blood"):
            if archive.read("Crimson/share/scripts/" + name) != (root / "scripts" / name).read_bytes():
                raise ValueError("Wrong Film support file: " + name)
        if archive.testzip():
            raise ValueError("Windows ZIP failed its integrity test")
    return actual


if __name__ == "__main__":
    import os
    verify(Path(ARCHIVE), os.environ["GITHUB_SHA"], os.environ["CRIMSON_PUBLIC_KEY"],
           Path(__file__).resolve().parents[1], os.environ["DIGEST"])
