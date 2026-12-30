#!/usr/bin/env python3
"""Stage the approved Bloodshot sources for a native Linux or Windows Film build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tarfile
import tempfile


BRIDGE = Path(__file__).resolve().parents[1] / "bridges/bloodshot"


def stage(target, archive=None):
    pin = json.loads((BRIDGE / "release.json").read_text())
    revision = pin["revision"]
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise SystemExit("Invalid Bloodshot revision.")
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise SystemExit(f"Choose a new build directory. {target} already exists.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix="bs-") as temporary:
        work = Path(temporary)
        if archive is None:
            archive = work / "source.tar.gz"
            subprocess.run([
                "curl.exe" if os.name == "nt" else "curl",
                "--fail", "--location", "--retry", "3", "--proto", "=https", "--tlsv1.2",
                f"https://codeload.github.com/anomalyco/bloodshot/tar.gz/{revision}",
                "-o", str(archive),
            ], check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != pin["archive_sha256"]:
            raise SystemExit("The Bloodshot archive does not match bridges/bloodshot/release.json.")

        # The pinned archive contains only directories and regular files. Extract those
        # explicitly so this works with older Python on release builders as well.
        prefix = f"bloodshot-{revision}"
        with tarfile.open(archive, mode="r:gz") as tar:
            for entry in tar:
                parts = entry.name.split("/")
                if (parts[0] != prefix or any(part in ("", ".", "..") for part in parts)
                        or "\\" in entry.name or ":" in entry.name or not (entry.isdir() or entry.isfile())):
                    raise SystemExit(f"Unexpected Bloodshot archive entry {entry.name!r}")
                out = work.joinpath(*parts)
                if entry.isdir():
                    out.mkdir(parents=True, exist_ok=True)
                else:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(entry) as src, out.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                    if entry.mode & 0o111:
                        out.chmod(0o755)
        tree = work / prefix
        version = re.search(r'^\s*toolchain:\s*"([0-9.]+)"', (tree / "workspace.blood").read_text(encoding="utf8"), re.M)
        compiler = (tree / "scripts/BLOOD_SHA").read_text().strip()
        if not version or f"blood-{version[1]}-{compiler[:9]}" != pin["compiler"]:
            raise SystemExit("Bloodshot compiler pin mismatch.")
        helper = runpy.run_path(str(Path(__file__).with_name("crimson-film-code.py")))
        helper["prepare_portable_pose"](tree, pin)
        # Linux's device is created in pkg/ui, populated later by setup.
        if os.name == "nt":
            helper["prepare_canvas"](tree, "Windows")
        examples = tree / "src/examples"
        shutil.copytree(BRIDGE / "bloodgrip", examples / "studies/bloodgrip")
        shutil.copyfile(BRIDGE / "crimson_studio.blood", examples / "flagship/crimson_studio.blood")
        notices = [tree / "LICENSE", tree / "THIRD-PARTY-NOTICES.md", BRIDGE / "bloodgrip/LICENSE"]
        (tree / "NOTICE.txt").write_bytes(b"\n".join(p.read_bytes() for p in notices))
        tree.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--archive", type=Path, help="Already downloaded source tarball. The same digest is required.")
    args = parser.parse_args()
    stage(args.target, args.archive)
