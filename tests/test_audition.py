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
        for framework in ("Foundation", "AppKit", "CoreVideo", "CoreMedia", "AVFoundation", "ImageIO", "CoreGraphics", "MediaToolbox"):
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
        if sys.platform != "darwin":
            output = Path(work) / ("output.exe" if sys.platform == "win32" else "output")
            sound = ["tests/test_midi_output.c" if arg == "tests/test_audition.c" else arg for arg in command]
            subprocess.run([*sound, "-o", output], cwd=ROOT, check=True)
            subprocess.run([output], cwd=ROOT, timeout=15, check=True)
        midi = Path(work) / ("midi.exe" if sys.platform == "win32" else "midi")
        driver = ["clang", *flags, "tests/test_midi.c"]
        if sys.platform == "darwin":
            driver = ["xcrun", "clang", *flags, "-fobjc-arc", "-mmacosx-version-min=15.0",
                      "-x", "objective-c", "tests/test_midi.c", "native/crimson_midi_mac.m",
                      "-framework", "CoreMIDI", "-framework", "AVFoundation", "-framework", "Foundation"]
        elif sys.platform == "win32":
            driver.extend(("-fuse-ld=lld", "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-lwinmm"))
        else:
            driver.extend(("-lm", "-pthread"))
        subprocess.run([*driver, "-o", midi], cwd=ROOT, check=True)
        subprocess.run([midi], cwd=ROOT, timeout=30, check=True)
    print("Native sound auditions, MIDI messages and polyphonic monitoring passed")


if __name__ == "__main__":
    main()
