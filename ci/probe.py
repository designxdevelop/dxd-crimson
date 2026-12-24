"""For a while: what Baku does on a machine without a graphics card, before and after a reset, and when it is told so."""
import json, os, subprocess, sys, time
from pathlib import Path
BA = sys.argv[1]; HERE = Path("probe").resolve(); HERE.mkdir(exist_ok=True)
SCENE = """
const s = C.scene; s.render.engine = '%s'; s.cycles.samples = 4; s.eevee.taa_render_samples = 4;
const cam = D.cameras.new('c'); const ob = D.objects.new('c', cam); s.collection.objects.link(ob); ob.location = [0, -6, 1]; ob.rotation_euler = [1.4, 0, 0]; s.camera = ob;
const sun = D.objects.new('l', D.lights.new('l', 'SUN')); s.collection.objects.link(sun);
return (await ba.session.info({})).gpu;
"""
def ba(session, *args, env={}):
    t = time.time()
    r = subprocess.run([BA, "--session", session, *args], env={**os.environ, **env}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
    said = (r.stdout or r.stderr).decode(errors="replace")
    try:
        v = json.loads(said); said = json.dumps(v.get("gpu") or v.get("result") or v.get("error") or {k: v[k] for k in list(v)[:6]})
    except ValueError: pass
    print(f"{session}: {' '.join(args)[:70]} -> {r.returncode} in {time.time() - t:.1f} s: {said[:700]}", flush=True)
for session, env in (("asis", {}), ("told", {"BAKU_GPU": "0"})):
    for engine in ("CYCLES", "BLENDER_EEVEE"):
        for turn in (1, 2):
            path = HERE / f"{engine}.js"; path.write_text(SCENE % engine)
            ba(session, "session.reset", "--width", "320", "--height", "180", env=env)
            ba(session, "script.run", "--path", str(path), env=env)
            ba(session, "render.frame", "--frame", "1", "--path", str(HERE / f"{session}-{engine}-{turn}.png"), "--attach", "none", env=env)
            ba(session, "session.info", env=env)
    ba(session, "session.shutdown", env=env)
