"""Run the media round trips and the films alone, for the video decoder of a virtual Mac fails under load, then the rest of the Mac suites three at a time."""
import os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
work = os.environ.get("CRIMSON_TEST_TMP", "/tmp")
env = {**os.environ, "PATH": os.path.expanduser("~/.blood/bin:") + os.environ["PATH"], "NODE_PATH": f"{work}/jsdom/node_modules",
       **{f"{k}_API_KEY": "no key" for k in ("GEMINI", "OPENAI", "OPENCODE", "ANTHROPIC")}}
tests = {"color": ["python3", "tests/test_color.py"], "studio": ["python3", "tests/test_studio.py"], "e2e": ["tests/test_e2e.sh"],
  "captions": ["python3", "tests/test_captions.py"],
  # The offline scene contracts and example builds need no GPU or API keys.
  "set_data": ["python3", "-m", "unittest", "tests.test_directed_blender.DirectedData", "tests.test_directed_baku.OfflineBaku", "tests.test_baku_models.ModelContract", "tests.test_baku_panorama.PanoramaPreflight", "tests.test_baku_finish.FinishContract", "tests.test_baku_projection.ProjectionPreflight", "tests.test_baku_optics.OfflineOptics"],
  "apple_director": ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_*director*.py"],
  "local_sound": ["python3", "tests/test_local_sound.py"],
  "bloodsynth": ["python3", "tests/test_bloodsynth.py"],
  "bloodsynth-music": ["python3", "tests/test_bloodsynth_music.py"],
  "beats": ["python3", "tests/test_beats.py", "--render"],
  "creative_24": ["python3", "tests/test_24_creative.py", "--render"],
  "finishing_25": ["python3", "tests/test_25_finishing.py", "--render"],
  "audition": ["python3", "tests/test_audition.py"],
  "local_story": ["python3", "tests/test_local_story.py"],
  "direction": ["python3", "tests/test_direction.py"],
  "film_permissions": ["python3", "tests/test_film_permissions.py"],
  "web_device": ["python3", "tests/test_web_device.py"],
  # Provider preview needs the transport double from test_story_length.py --with-mock.
  "prop_assets": ["python3", "tests/test_prop_assets.py"],
  "surface_assets": ["python3", "tests/test_surface_assets.py"],
  "import_mesh": ["python3", "tests/test_import_mesh.py"],
  "local_films": ["python3", "tests/test_direction_examples.py"],
  "character_film": ["python3", "tests/test_character_film.py"],
  "film_code": ["python3", "tests/test_film_code.py"],
  "bloodshot": ["python3", "tests/test_directed_bloodshot.py"],
  "bloodshot_upgrade": ["python3", "tests/test_bloodshot_upgrade.py"],
  "mac_ffmpeg": ["python3", "tests/test_mac_ffmpeg.py"],
  "mcp_direction": ["python3", "tests/test_mcp_direction.py"],
  "bridges": ["python3", "-m", "unittest", "tests/test_bridges.py", "tests/test_website_motion.py", "tests/test_site_source.py"], "providers": ["python3", "tests/test_providers.py"],
  "transcribe": ["python3", "tests/test_transcribe.py"], "zen_video": ["python3", "tests/test_zen_video.py"], "documents": ["tests/test_documents.sh"],
  "films": ["python3", "tests/test_films.py"], "capture": ["tests/test_capture.sh"], "motion": ["tests/test_motion.sh"], "voice": ["tests/test_voice.sh"],
  "pixels": ["python3", "tests/test_motion_pixels.py"], "over": ["python3", "tests/test_over.py"], "words": ["python3", "tests/test_words.py"]}
def one(name):
    t = time.time()
    with open(f"{work}/{name}.txt", "w") as log:
        try: code = subprocess.run(tests[name], stdout=log, stderr=subprocess.STDOUT, env=env, timeout=900, stdin=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired: code = "TIMEOUT"
    said = open(f"{work}/{name}.txt", errors="replace").read().strip().splitlines()
    print(f"{'ok  ' if code == 0 else 'FAIL'} {name:11} {time.time() - t:5.1f} s  {said[-1][:120] if said else ''}", flush=True)
    return code, name, said
serial = ["color", "films", "beats", "creative_24", "finishing_25"]
if "CRIMSON_TEST_TMP" in os.environ:
    # Exercise the offline export path without switching a real Resolve project.
    tests["e2e"] = ["sandbox-exec", "-p", '(version 1)(allow default)(deny file-read* (subpath "/Applications/DaVinci Resolve"))', *tests["e2e"]]
    serial.extend(["e2e", "bridges"])
done = [one(name) for name in serial]
with ThreadPoolExecutor(3) as pool: done.extend(pool.map(one, (name for name in tests if name not in serial)))
for code, name, said in done:
    if code: print(f"\n===== {name}: {code}", *said[-200:], sep="\n")
sys.exit(any(code for code, _, _ in done))
