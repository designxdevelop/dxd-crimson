"""Crimson's headless Windows checks. Window and updater tests need a disposable desktop."""
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUITES = ("film_host", "character_film", "film_code", "mcp_direction", "directed_bloodshot",
          "color", "studio", "over", "motion_pixels", "words_port", "captions",
          "providers", "transcribe", "zen_video", "films", "bloodsynth", "bloodsynth_music", "audition")


def run(*args, env):
    print("+", *args, flush=True)
    subprocess.run(args, env=env, cwd=ROOT, check=True, timeout=1500)


def check_source():
    binary = ROOT / "bin/crimson.exe"
    env = dict(os.environ, CRIMSON_BIN=str(binary), CRIMSON_MCP_AUTO_SETUP="0",
               PATH=str(ROOT / "bridges/ffmpeg") + os.pathsep + os.environ["PATH"])
    commands = {
        "Blood": ("blood", "test"),
        "Home": (binary, "app", "--headless-render", "out/home.png"),
        "editor": (sys.executable, "-X", "utf8", "ci/editor.py", binary, "out"),
        "beats": (sys.executable, "-X", "utf8", "tests/test_beats.py", "--render"),
        "creative_24": (sys.executable, "-X", "utf8", "tests/test_24_creative.py", "--render"),
        "finishing_25": (sys.executable, "-X", "utf8", "tests/test_25_finishing.py", "--render"),
    }
    commands.update({name: (sys.executable, "-X", "utf8", "tests/test_" + name + ".py") for name in SUITES})
    failures = []
    for test, command in commands.items():
        try:
            run(*command, env=env)
        except (OSError, subprocess.SubprocessError) as exc:
            print(test, "failed:", exc, file=sys.stderr, flush=True)
            failures.append(test)
    if failures:
        raise RuntimeError("Failed Windows suites: " + ", ".join(failures))


def check_gpu(binary):
    # The downloaded package and its own DLLs must work without the build tools.
    for backend in ("vulkan", "d3d12"):
        env = dict(os.environ, CRIMSON_BIN=str(binary.resolve()), BLOODSHOT_WGPU_BACKEND=backend)
        env["PATH"] = str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32")
        for key in ("BLOOD_CC", "BLOOD_BIN", "BLOOD_STD_STORE", "BLOOD_CACHE_DIR", "BLOOD_PKG_CACHE",
                    "LIB", "INCLUDE", "VULKAN_SDK"):
            env.pop(key, None)
        print("Testing the packaged app on", backend, flush=True)
        for mode in ("--hardware", "--dci"):
            run(sys.executable, "-X", "utf8", "tests/test_film_gpu.py", mode, env=env)


if __name__ == "__main__":
    check_source()
