"""Exercise Mac release packaging offline. Only tiny test sources run in temporary directories."""
import gzip
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
NAME = "Crimson-macOS-FFmpeg-sources"


def source(path, prefix, files):
    with tarfile.open(path, "w:gz" if path.suffix == ".gz" else "w:xz") as tar:
        for name, text in files.items():
            item = tarfile.TarInfo(f"{prefix}/{name}")
            item.mode = 0o755 if name == "configure" else 0o644
            data = text.encode()
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))


@unittest.skipUnless(sys.platform == "darwin", "Mac release packaging")
class MacFFmpeg(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="codec package ")
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        (root / "scripts").mkdir()
        (root / "bridges/ffmpeg").mkdir(parents=True)
        for name in ("scripts/package-mac-ffmpeg.py", "bridges/ffmpeg/README.md", "LICENSE", "THIRD-PARTY-NOTICES.txt"):
            shutil.copyfile(ROOT / name, root / name)
        script = (ROOT / "scripts/build-ffmpeg.sh").read_text()
        version = re.search(r"(?m)^FFMPEG=(.+)$", script)[1]
        rev = re.search(r"(?m)^X264=(.+)$", script)[1][:7]
        self.cache = root / "Library/Caches/com.designxdevelop.crimson-build" / f"ffmpeg-{version}-x264-{rev}"
        (self.cache / "source").mkdir(parents=True)
        self.ff = self.cache / "source" / f"ffmpeg-{version}.tar.xz"
        self.x = self.cache / "source" / f"x264-{rev}.tar.gz"
        self.calls = root / "configure.log"
        # Both stand-ins are already installed Mach-O executables. No compiler,
        # signing identity, download, app assembly or real cache is involved.
        source(self.ff, "ffmpeg-" + version, {
            "COPYING.GPLv2": "ffmpeg license",
            "configure": ('#!/bin/sh\n# require_pkg_config libx264 x264 "stdint.h x264.h" x264_encoder_encode\n'
                          'grep -q "^# require libx264 .*x264_encoder_encode -lx264" "$0" || exit 1\n'
                          'echo "ffmpeg $*" >> "$CALLS"\n'),
            "Makefile": "all:\n\tcp /usr/bin/true ffmpeg\n\tcp /usr/bin/false ffprobe\n",
        })
        source(self.x, "x264", {
            "COPYING": "x264 license",
            "configure": '#!/bin/sh\necho "x264 $*" >> "$CALLS"\n',
            "Makefile": "install:\n\ttrue\n",
        })
        for key, data in [("FFMPEG_SHA", self.ff.read_bytes()), ("X264_TAR_SHA", gzip.decompress(self.x.read_bytes()))]:
            script = re.sub(rf"(?m)^{key}=.+$", f"{key}={sha256(data).hexdigest()}", script)
        (root / "scripts/build-ffmpeg.sh").write_text(script)
        self.bundle = root / "dist" / f"{NAME}.tar.gz"
        self.bridge = root / "Unsigned staged bridge"
        self.env = dict(os.environ, HOME=str(root), CALLS=str(self.calls), TMPDIR=str(root))

    def build(self, *args, cwd=None, error=None):
        result = subprocess.run(["/bin/bash", "scripts/build-ffmpeg.sh", *args], cwd=cwd or self.root,
                                env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode != 0, error is not None, result.stdout + result.stderr)
        if error:
            self.assertIn(error, result.stderr)

    def test_release_seals_the_matching_tools_and_rebuilds_offline(self):
        self.bundle.parent.mkdir()
        other = self.bundle.parent / "Crimson-FFmpeg-sources.tar.gz"
        other.write_bytes(b"linux and windows")
        # Pre-receipt cache. Ordinary developer builds keep the fast path.
        for tool in ("ffmpeg", "ffprobe", "COPYING.txt"):
            (self.cache / tool).write_bytes(b"old")
            (self.cache / tool).chmod(0o755)
        self.build()
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.bundle.exists())
        self.build("--release", self.bridge)
        original = self.bundle.read_bytes()
        flags = self.calls.read_text()
        self.assertEqual(len(flags.splitlines()), 2)
        self.assertIn("--enable-videotoolbox", flags)
        self.assertIn("--enable-libx264", flags)
        self.assertNotIn("--enable-libx265", flags)
        (self.bridge / "ffprobe").write_bytes(b"stale")
        self.build("--release", self.bridge)
        self.assertEqual(self.calls.read_text(), flags)
        self.assertEqual(self.bundle.read_bytes(), original)
        self.assertEqual((self.bridge / "ffprobe").read_bytes(), Path("/usr/bin/false").read_bytes())
        self.assertEqual(other.read_bytes(), b"linux and windows")
        self.assertEqual(self.bundle.with_suffix(".gz.sha256").read_text(),
                         f"{sha256(original).hexdigest()}  {self.bundle.name}\n")
        (self.cache / "ffprobe").write_bytes(b"changed")
        self.build("--release", self.bridge)
        self.assertEqual(len(self.calls.read_text().splitlines()), 4)

        with tarfile.open(self.bundle) as tar:
            for item in tar:
                self.assertTrue(item.isfile() and item.name.startswith(NAME + "/"))
                self.assertNotIn("..", Path(item.name).parts)
                self.assertNotIn(Path(item.name).name, ("ffmpeg", "ffprobe", "build-receipt"))
        subprocess.run(["tar", "-xzf", self.bundle], cwd=self.root, check=True)
        source_root = self.root / NAME
        subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS.txt"], cwd=source_root,
                       check=True, capture_output=True)
        self.assertEqual((source_root / "COPYING.x264.txt").read_text(), "x264 license")
        self.build("--offline", cwd=source_root)
        self.assertEqual(len(self.calls.read_text().splitlines()), 6)
        self.assertTrue((source_root / "bridges/ffmpeg/ffmpeg").exists())
        (source_root / "source" / self.x.name).unlink()
        self.build("--offline", cwd=source_root, error="Missing source/")

    def test_bad_sources_cannot_replace_the_last_verified_attachment(self):
        self.build("--release", self.bridge)
        valid = self.bundle.read_bytes()
        ffmpeg = self.ff.read_bytes()
        self.ff.write_bytes(b"wrong ffmpeg")
        self.build("--release", self.bridge, error="checksum")
        self.ff.write_bytes(ffmpeg)
        self.x.write_bytes(gzip.compress(b"wrong x264"))
        self.build("--release", self.bridge, error="does not match x264")
        self.assertEqual(self.bundle.read_bytes(), valid)
        self.assertEqual(len(self.calls.read_text().splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
