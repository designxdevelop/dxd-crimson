"""Small film-frame comparisons using Baku in an isolated CPU session."""
import json
import os
from pathlib import Path
import shutil
from statistics import fmean
import subprocess
import tempfile
import unittest
import uuid

if __package__:
    from . import test_directed_baku as baku
else:
    import test_directed_baku as baku


def crop(rgb, x, y, w, h):
    return b"".join(rgb[3 * (256 * row + x):3 * (256 * row + x + w)] for row in range(y, y + h))


def difference(a, b):
    return fmean(abs(x - y) for x, y in zip(a, b))


@unittest.skipUnless(os.access(baku.BA, os.X_OK) and shutil.which("ffmpeg"), "needs local Baku and ffmpeg")
class CpuFrames(unittest.TestCase):
    build = baku.DirectedBaku.build
    probe = baku.DirectedBaku.probe

    def setUp(self):
        self.session = "crimson-baku-" + uuid.uuid4().hex[:12]
        folder = tempfile.TemporaryDirectory(prefix="crimson-baku-")
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name).resolve()
        self.addCleanup(self.ba, "session.shutdown")
        for name in ("stage.js", "scene_spec.js", "surfaces.js", "finish.js"):
            shutil.copyfile(baku.BRIDGE / name, self.dir / name)

    def ba(self, *args, error=False):
        run = subprocess.run([baku.BA, "--session", self.session, *args], env={**os.environ, "BAKU_GPU": "0"},
                             text=True, capture_output=True, timeout=180)
        self.assertEqual(run.returncode != 0, error, run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(run.stderr if error else run.stdout)

    def render(self, name, scene=None, frame=1, **options):
        if scene:
            self.build(scene, review=0, samples=16, **options)
        path = self.dir / (name + ".png")
        report = self.ba("render.frame", "--frame", str(frame), "--path", str(path), "--attach", "none", "--device", "CPU")
        self.assertEqual(report["device"], "CPU")
        pixels = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", path, "-f", "rawvideo",
                                          "-pix_fmt", "rgb24", "-"], timeout=20)
        self.assertEqual(len(pixels), 256 * 144 * 3)
        return pixels
