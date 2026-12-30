"""Test the native preview mixer with synthetic PCM, without using speakers."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    flags = ["-std=c23", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Werror"]
    if sys.platform == "darwin":
        command = ["xcrun", "clang", *flags, "-fobjc-arc", "-mmacosx-version-min=15.0", "-Wl,-dead_strip"]
        for framework in ("Foundation", "AppKit", "CoreVideo", "CoreMedia", "AVFoundation", "ImageIO", "CoreGraphics"):
            command.extend(("-framework", framework))
        command.append("tests/test_audition.m")
    else:
        command = ["clang", *flags, "tests/test_audition.c", "native/port/sys.c", "native/port/json.c"]
        if sys.platform == "win32":
            command.extend(("-flto", "-fuse-ld=lld", "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-D_CRT_SECURE_NO_WARNINGS"))
        else:
            command.extend(("-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-lm", "-lpthread"))
    with tempfile.TemporaryDirectory(prefix="crimson-audition-") as work:
        program = Path(work) / ("audition.exe" if sys.platform == "win32" else "audition")
        subprocess.run([*command, "-o", program], cwd=ROOT, check=True)
        subprocess.run([program], cwd=ROOT, timeout=30, check=True)
    print("Native sound auditions passed")


if __name__ == "__main__":
    main()
