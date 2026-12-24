"""For a while: does Baku work with Crimson on this system? python ci/baku.py PROGRAM"""
import os, subprocess, sys, time
from pathlib import Path
CRIMSON, HOME = str(Path(sys.argv[1]).resolve()), Path("baku-home").resolve()
ENV = {**os.environ, "CRIMSON_HOME": str(HOME), "CRIMSON_ROOT": os.getcwd()}
def run(*args, limit=600):
    print("$", *[a if len(a) < 90 else a[:90] + ".." for a in args], flush=True)
    t = time.time()
    try:
        r = subprocess.run(args, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=limit)
        said, how = (r.stdout[-1800:] + b"\n" + r.stderr[-1800:]).decode(errors="replace").strip(), r.returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        said, how = repr(e)[:600], "no end"
    print(f"{said}\n-> {how} after {time.time() - t:.1f} s\n", flush=True)
    return how
def left():
    names = subprocess.run(["tasklist"] if os.name == "nt" else ["ps", "-eo", "pid,ppid,pgid,sid,etimes,args"], stdout=subprocess.PIPE).stdout.decode(errors="replace").splitlines()
    print("still running:", *[n[:160] for n in names if ("ba.exe" in n or "ba-daemon" in n or "/ba " in n or "ba serve" in n) and "baku.py" not in n], "", sep="\n   ", flush=True)
run(CRIMSON, "doctor")
run(CRIMSON, "init", "World", "--id", "world", "--size", "320x180", "--fps", "12")
run(CRIMSON, "shot", "add", "world", "--id", "title", "--name", "Title", "--kind", "baku_3d", "--duration-ms", "500", "--headline", "BAKU", "--template", "title_monolith")
run(CRIMSON, "shot", "add", "world", "--id", "gate", "--name", "Gate", "--kind", "baku_3d", "--duration-ms", "500", "--prompt", "A gate.", "--template", "world")
run(CRIMSON, "world", "world", "gate", "--scene", "bridges/baku/worlds/gate.js", "--frames", "1")
left()
run(CRIMSON, "baku", "run", "world", "gate", "--preview")
run(CRIMSON, "baku", "run", "world", "title", "--preview")
left()
for path in HOME.rglob("*"):
    if path.is_file() and path.stat().st_size > 2000 and path.suffix in (".mp4", ".png", ".jpg"): print(path.relative_to(HOME), path.stat().st_size)
