#!/usr/bin/env python3
"""Build the offline Words listener. No model or audio goes into the app."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.9.6"
SHA = "7ab15dc88022d2425ad94dcffd8abbf1b6d7018089b4e48d6b40780738e0b445"
URL = f"https://codeload.github.com/ggml-org/whisper.cpp/tar.gz/refs/tags/v{VERSION}"


def main():
    dest = ROOT / "bridges/speech"
    with tempfile.TemporaryDirectory(prefix="crimson-listener-") as tmp:
        work = Path(tmp)
        archive = work / "source.tar.gz"
        urllib.request.urlretrieve(URL, archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
            raise SystemExit("The whisper.cpp source archive has changed.")
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
        src = work / f"whisper.cpp-{VERSION}"
        build = work / "build"
        flags = ["-DBUILD_SHARED_LIBS=OFF", "-DCMAKE_BUILD_TYPE=Release", "-DWHISPER_BUILD_TESTS=OFF",
                 "-DWHISPER_BUILD_SERVER=OFF", "-DGGML_NATIVE=OFF", "-DGGML_OPENMP=OFF", "-DGGML_CCACHE=OFF"]
        if sys.platform == "darwin":
            flags += ["-DGGML_METAL=OFF", "-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0"]
        if os.name == "nt":
            flags += ["-A", "x64", "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW", "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded"]
        subprocess.run(["cmake", "-S", src, "-B", build, *flags], check=True)
        subprocess.run(["cmake", "--build", build, "--config", "Release", "--target", "whisper-cli", "--parallel", "4"], check=True)
        name = "whisper-cli.exe" if os.name == "nt" else "whisper-cli"
        shutil.copy2(next((build / "bin").rglob(name)), dest / name)
        shutil.copy2(src / "LICENSE", dest / "whisper-LICENSE.txt")
        # Public-domain speech sample for the end-to-end test. Never packaged.
        (ROOT / "bin").mkdir(exist_ok=True)
        shutil.copy2(src / "samples/jfk.wav", ROOT / "bin/jfk.wav")


if __name__ == "__main__":
    main()
