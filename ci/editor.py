"""Keep the same editor views at desktop and tile sizes for visual review."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

binary, out = map(Path, sys.argv[1:])
out.mkdir(exist_ok=True, parents=True)
with tempfile.TemporaryDirectory(prefix="crimson-editor-") as workspace:
    env = dict(os.environ, CRIMSON_HOME=workspace)
    subprocess.run([sys.executable, "examples/motion-study/create.py", workspace], env=env, check=True)
    for size in ("1440x900", "720x760", "480x520"):
        frame = out / f"editor-{size}.png"
        subprocess.run([binary, "app", "--headless-render", frame, "--panel", "editor", "--size", size],
                       env=env, check=True, timeout=60)
        if frame.stat().st_size < 14000:
            raise SystemExit(f"{size} editor looks empty")
