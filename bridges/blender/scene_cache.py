"""Bounded, local checkpoints for interrupted Cycles animations.

Run folders are private and never reused as a render destination. Each finished
frame is journalled after Blender writes it. A retry can recover only the
contiguous, verified prefix of an unlocked run with an identical fingerprint.
"""
from contextlib import contextmanager, suppress
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
import time

try:
    import fcntl
except ImportError:  # No POSIX directory locks. Keep the original isolated temp workflow.
    fcntl = None


KEEP_BYTES = 8 * 1024**3
KEEP_RUNS = 8
MAX_AGE = 7 * 86400
RUN = re.compile(r"[a-f0-9]{24}-[a-z0-9_]{8}")
FRAME = re.compile(r"f[0-9]{6}\.png")


def checksum_stream(file):
    state = hashlib.sha256()
    for block in iter(lambda: file.read(262144), b""):
        state.update(block)
    return state.hexdigest()


def digest(path):
    with open(path, "rb") as source:
        return checksum_stream(source)


def identity(cfg, runtime, assets):
    """Include actual renderer sources and attached bytes, not file timestamps."""
    hashes = [digest(path) for path in sorted(Path(__file__).parent.glob("*.py"))]
    hashes.extend(digest(path) for path in assets)
    data = json.dumps([cfg, runtime, hashes], sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def private(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077


@contextmanager
def lease(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def discard(path):
    # Never recurse into user files, including unexpected links inside an old cache.
    for item in path.iterdir():
        if item.name == "frames" or FRAME.fullmatch(item.name):
            item.unlink()
    with suppress(OSError):
        path.rmdir()


class Frames:
    def __init__(self, folder, width, height, depth):
        self.folder = folder
        self.signature = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">IIBB", width, height, depth, 2)
        self.maximum = width * height * (7 if depth == 16 else 4) + height * 64 + 65536
        self.count = 0
        self.journal = None

    def checksum(self, path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > self.maximum:
            return None
        with path.open("rb") as file:
            if file.read(len(self.signature)) != self.signature:
                return None
            file.seek(-12, os.SEEK_END)
            if file.read() != b"\0\0\0\0IEND\xaeB\x60\x82":
                return None
            file.seek(0)
            return checksum_stream(file)

    def record(self, checksum):
        self.journal.write(checksum + "\n")
        self.journal.flush()
        self.count += 1

    def written(self, scene, *_):
        # The render_write callback can run even if a previous file failed.
        if not self.journal or scene.frame_current != self.count + 1:
            return
        try:
            checksum = self.checksum(self.folder / f"f{scene.frame_current:06d}.png")
            if checksum:
                self.record(checksum)
        except OSError as err:
            print(f"Crimson · checkpoint unavailable ({err})", flush=True)

    def invalidate(self):
        # A failed GPU render retries from frame 1. Never file CPU work under a GPU key.
        if self.journal:
            self.journal.truncate(0)
            self.journal.flush()
            self.journal = None
        self.count = 0

    def recover(self, path, key, count):
        index = path / "frames"
        if not stat.S_ISREG(index.lstat().st_mode):
            return
        with index.open("rb") as previous:
            if previous.readline(66) != (key + "\n").encode():
                return
            for frame in range(1, count + 1):
                line = previous.readline(66)
                if not re.fullmatch(b"[0-9a-f]{64}\n", line):
                    break
                source = path / f"f{frame:06d}.png"
                if not source.exists() or self.checksum(source) != line[:64].decode():
                    break
                os.replace(source, self.folder / source.name)
                self.record(line[:64].decode())

    def reclaim(self, tag, key, count):
        budget, slots = KEEP_BYTES - self.maximum * count, KEEP_RUNS - 1
        candidates = []
        for path in self.folder.parent.iterdir():
            if path != self.folder and RUN.fullmatch(path.name):
                with suppress(OSError):
                    if private(path):
                        candidates.append((path.stat().st_mtime, path))
        for stamp, path in sorted(candidates, reverse=True):
            with suppress(OSError), lease(path):
                if path.name.startswith(tag):
                    if not self.count:
                        self.recover(path, key, count)
                elif time.time() - stamp < MAX_AGE and slots > 0:
                    size = sum(f.lstat().st_size for f in path.iterdir())
                    if size <= budget:
                        budget -= size
                        slots -= 1
                        continue
                discard(path)


@contextmanager
def checkpoint(out, cfg, runtime, assets, temporary):
    width, height, depth, count = runtime["raster"]
    frames = Frames(Path(temporary), width, height, depth)
    if (not cfg.get("cache_id") or not fcntl or count > 8192 or frames.maximum * count > KEEP_BYTES):
        yield frames
        return
    root = Path(out).parent / ".crimson-cycles"
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        usable = private(root)
    except OSError:
        usable = False
    if not usable:
        print("Crimson · no private checkpoint directory, using temporary frames", flush=True)
        yield frames
        return
    key = identity(cfg, runtime, assets)
    scope = cfg["cache_id"] + ":" + cfg.get("quality", "preview")
    tag = hashlib.sha256(scope.encode()).hexdigest()[:24]
    folder = Path(tempfile.mkdtemp(prefix=tag + "-", dir=root))
    with lease(folder):
        frames.folder = folder
        complete = False
        try:
            with (folder / "frames").open("x", encoding="ascii") as journal:
                frames.journal = journal
                journal.write(key + "\n")
                journal.flush()
                frames.reclaim(tag, key, count)
                if frames.count:
                    print(f"Crimson · resumed {frames.count} verified frames of {count}", flush=True)
                yield frames
                complete = True
        finally:
            if complete or not frames.count:
                with suppress(OSError):
                    discard(folder)
                    root.rmdir()
            else:
                print(f"Crimson · kept {frames.count} frames for retry", flush=True)
