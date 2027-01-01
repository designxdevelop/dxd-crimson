"""Bridge tests: python3 -m unittest -v tests/test_bridges.py

Blender, Baku and `ResolvePython --mode status` run for real (skipped where the app is missing).
Resolve sync and render run against fakes whose signatures are checked against Blackmagic's own .pyi.
"""
import ast
import inspect
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
BRIDGES = ROOT / "bridges"
sys.dont_write_bytecode = True
sys.path.insert(0, str(BRIDGES / "resolve"))
import resolve_bridge as rb  # noqa: E402

BA = shutil.which("ba") or os.path.expanduser("~/.local/bin/ba")
BLENDER = shutil.which("blender") or "/opt/homebrew/bin/blender"
FFMPEG, FFPROBE = shutil.which("ffmpeg"), shutil.which("ffprobe")
RESOLVE_PYTHON = "/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Applications/ResolvePython"
STUBS = Path("/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/Scripting/DaVinciResolveScript.pyi")
RESULT_KEYS = {"ok", "connected", "version", "project_name", "timeline_name", "clips_imported",
               "render_job_id", "message", "warnings", "fallback_used", "clips_missing"}
LOOK = {"headline": "MEET CRIMSON", "subheadline": "Code-driven cinema", "primary_color": "#ff2e4c",
        "accent_color": "#f4f4f8", "bg_color": "#0b0b10", "fps": 30, "frames": 2, "samples": 4}


class TempDir(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="crimson-test-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()

    def write(self, name, content):
        path = self.tmp / name
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        return str(path)

    def picture(self):
        path = self.tmp / "shot.png"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x200",
                        "-frames:v", "1", str(path)], check=True)
        return str(path)

    def assertPicture(self, path, size):
        """The right size, and not a flat or black frame."""
        gray = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                              capture_output=True, check=True).stdout
        self.assertEqual(len(gray), size[0] * size[1], path)
        self.assertGreater(max(gray) - min(gray), 60, f"{path} looks blank")

    def assertClip(self, path, size, frames):
        probe = subprocess.run([FFPROBE, "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                                "stream=width,height,nb_read_frames,color_transfer", "-of", "json", str(path)],
                               capture_output=True, text=True, check=True)
        stream = json.loads(probe.stdout)["streams"][0]
        self.assertEqual((stream["width"], stream["height"], int(stream["nb_read_frames"])), (*size, frames), path)
        self.assertEqual(stream["color_transfer"], "bt709", path)


# ---------- Resolve fakes: only the methods and parameters the real API has ----------

class FakeGraph:
    def __init__(self, item):
        self.item = item

    def SetLUT(self, nodeIndex, lutPath):
        self.item.lut = (nodeIndex, lutPath)
        return self.item.accepts_lut


class FakeMediaPoolItem:
    def __init__(self, path):
        self.path = path

    def GetClipProperty(self, propertyName=None):
        return "40"


class FakeTimelineItem:
    accepts_lut, lut = True, None

    def __init__(self, media):
        self.media = media

    def GetMediaPoolItem(self):
        return self.media

    def GetNodeGraph(self, layerIdx=None):
        return FakeGraph(self)


class FakeTimeline:
    def __init__(self, name, items):
        self.name, self.items = name, items

    def GetName(self):
        return self.name

    def GetTrackCount(self, trackType):
        return 1

    def GetItemListInTrack(self, trackType, index):
        return self.items


class FakeFolder:
    def GetClipList(self):
        return []

    def GetSubFolderList(self):
        return []


class FakeMediaPool:
    def __init__(self, project):
        self.project, self.accepts_fcpxml, self.imported, self.clip_infos = project, True, [], []

    def GetRootFolder(self):
        return FakeFolder()

    def ImportTimelineFromFile(self, filePath, importOptions=None):
        if not self.accepts_fcpxml:
            return None
        # A generator or title has no media pool item and must not count as a clip.
        return self._add(importOptions["timelineName"], [FakeMediaPoolItem("a"), FakeMediaPoolItem("b"), None])

    def ImportMedia(self, clipInfos):
        self.imported += [info["FilePath"] for info in clipInfos]
        return [FakeMediaPoolItem(info["FilePath"]) for info in clipInfos]

    def CreateTimelineFromClips(self, name, clipInfos):
        self.clip_infos = clipInfos
        return self._add(name, [info["mediaPoolItem"] for info in clipInfos])

    def _add(self, name, media):
        timeline = FakeTimeline(name, [FakeTimelineItem(m) for m in media])
        self.project.timelines.append(timeline)
        return timeline


class FakeProject:
    def __init__(self, name):
        self.name, self.timelines, self.current, self.settings = name, [], None, None
        self.pool, self.luts_refreshed = FakeMediaPool(self), False
        self.format, self.render_settings, self.started = {"format": "mov", "codec": "H264"}, None, None
        self.statuses, self.rendering = [{"JobStatus": "Rendering"}, {"JobStatus": "Complete"}], False

    def GetName(self):
        return self.name

    def GetMediaPool(self):
        return self.pool

    def GetTimelineCount(self):
        return len(self.timelines)

    def GetTimelineByIndex(self, idx):
        assert 1 <= idx <= len(self.timelines)
        return self.timelines[idx - 1]

    def GetCurrentTimeline(self):
        return self.current

    def SetCurrentTimeline(self, timeline):
        self.current = timeline
        return True

    def SetSettings(self, settings):
        assert all(isinstance(v, str) for v in settings.values())
        self.settings = settings
        return True

    def RefreshLUTList(self):
        self.luts_refreshed = True
        return True

    def GetRenderPresetList(self):
        return ["H.264 Master", "ProRes 422 HQ"]

    def LoadRenderPreset(self, presetName):
        return presetName in self.GetRenderPresetList()

    def GetRenderFormats(self):
        return {"MP4": "mp4", "QuickTime": "mov"}

    def GetRenderCodecs(self, renderFormatFileExtension):
        return {"H.265": "H265", "H.264": "H264"}

    def GetCurrentRenderFormatAndCodec(self):
        return self.format

    def SetCurrentRenderFormatAndCodec(self, format, codec):
        self.format = {"format": format, "codec": codec}
        return True

    def SetCurrentRenderMode(self, renderMode):
        return True

    def SetRenderSettings(self, settings):
        self.render_settings = settings
        return True

    def AddRenderJob(self):
        return "job-1"

    def StartRendering(self, jobIds, isInteractiveMode=False):
        self.started = jobIds
        return True

    def StopRendering(self):
        pass

    def IsRenderingInProgress(self):
        return self.rendering

    def GetRenderJobStatus(self, jobId):
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        if status["JobStatus"] == "Complete":
            s = self.render_settings
            Path(s["TargetDir"], f"{s['CustomName']}.{self.format['format']}").write_text("movie")
        return status


class FakeProjectManager:
    def __init__(self, current=None):
        self.current, self.library, self.saves, self.can_save = current, {}, 0, True

    def GetCurrentProject(self):
        return self.current

    def LoadProject(self, projectName):
        self.current = self.library.get(projectName, self.current)
        return self.library.get(projectName)

    def CreateProject(self, projectName, mediaLocationPath=None):
        self.current = self.library[projectName] = FakeProject(projectName)
        return self.current

    def SaveProject(self):
        self.saves += 1
        return self.can_save


class FakeResolve:
    def __init__(self, current=None, studio=True):
        self.pm, self.studio = FakeProjectManager(current), studio

    def GetProjectManager(self):
        return self.pm

    def GetVersionString(self):
        return "21.1.1.0001"

    def GetProductName(self):
        return "DaVinci Resolve Studio" if self.studio else "DaVinci Resolve"

    def IsStudio(self):
        return self.studio


FAKES = {"Resolve": FakeResolve, "ProjectManager": FakeProjectManager, "Project": FakeProject,
         "MediaPool": FakeMediaPool, "Folder": FakeFolder, "MediaPoolItem": FakeMediaPoolItem,
         "Timeline": FakeTimeline, "TimelineItem": FakeTimelineItem, "Graph": FakeGraph}


class ResolveBridgeTest(TempDir):
    def setUp(self):
        super().setUp()
        for name in ("one.mp4", "two.png"):
            self.write(name, "x")
        self.data = {"id": "reel-01", "name": "Launch: Reel", "format": {"width": 1080, "height": 1920, "fps": 24},
                     "shots": [{"id": "s1", "video_path": "one.mp4", "duration_ms": 3000},
                               {"id": "s2", "image_path": str(self.tmp / "two.png"), "duration_ms": 2000},
                               {"id": "s3", "duration_ms": 1000}]}
        self.args = ["--project-json", self.write("project.json", self.data),
                     "--fcpxml", self.write("timeline.fcpxml", "<fcpxml/>")]
        self.out = str(self.tmp / "exports" / "final.mp4")
        for name, value in (("POLL_S", 0), ("STALL_S", 0.05), ("LUT_ROOT", str(self.tmp / "LUT"))):
            patch = mock.patch.object(rb, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def bridge(self, resolve, mode, *extra, code=0, fcpxml=True):
        args = self.args if fcpxml else self.args[:2]
        result, got = rb.run(["--mode", mode, *args, *extra], lambda: resolve)
        self.assertEqual(set(result), RESULT_KEYS)
        self.assertEqual(got, code, result)
        self.assertEqual(result["ok"], code == 0 and result["connected"] or mode == "status", result)
        return result

    @unittest.skipUnless(STUBS.is_file(), "Resolve developer files not installed")
    def test_fakes_and_calls_match_the_real_api(self):
        api = {node.name: {f.name: [a.arg for a in f.args.args] for f in node.body if isinstance(f, ast.FunctionDef)}
               for node in ast.parse(STUBS.read_text()).body if isinstance(node, ast.ClassDef)}
        faked = set()
        for name, fake in FAKES.items():
            for method, fn in inspect.getmembers(fake, inspect.isfunction):
                if method[0].isupper():
                    faked.add(method)
                    self.assertEqual(list(inspect.signature(fn).parameters), api[name].get(method), f"{name}.{method}")
        called = {n.func.attr for n in ast.walk(ast.parse(Path(rb.__file__).read_text()))
                  if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr[0].isupper()}
        called -= {"ArgumentParser"}
        self.assertEqual(called - faked, set(), "called by the bridge but not covered by a checked fake")

    @unittest.skipUnless(os.access(RESOLVE_PYTHON, os.X_OK), "DaVinci Resolve not installed")
    def test_real_status(self):
        run = subprocess.run([RESOLVE_PYTHON, str(BRIDGES / "resolve" / "resolve_bridge.py"), "--mode", "status"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)  # the whole of stdout is one JSON object
        self.assertEqual(set(result), RESULT_KEYS)
        self.assertTrue(result["ok"])
        self.assertTrue(result["version"] if result["connected"] else "not reachable" in result["message"])

    def test_stdout_holds_only_json(self):
        fake = self.tmp / "fake"
        fake.mkdir()
        (fake / "DaVinciResolveScript.py").write_text(
            "import os\nos.write(1, b'native noise\\n')\ndef scriptapp(app):\n    print('noise')\n")
        run = subprocess.run([sys.executable, "-B", str(BRIDGES / "resolve" / "resolve_bridge.py"), "--mode", "status"],
                             capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(fake)})
        self.assertFalse(json.loads(run.stdout)["connected"])
        self.assertIn("native noise", run.stderr)

    def test_closed_resolve(self):
        self.assertTrue(self.bridge(None, "status")["ok"])
        for mode in ("sync", "render"):
            result = self.bridge(None, mode, "--render-out", self.out)
            self.assertFalse(result["ok"] or result["connected"])
            self.assertIn("Open DaVinci Resolve Studio", result["message"])

    def test_status_reports_the_open_project(self):
        project = FakeProject("Client film")
        project.current = FakeTimeline("Cut 3", [])
        result = self.bridge(FakeResolve(project), "status")
        self.assertEqual((result["project_name"], result["timeline_name"], result["version"]),
                         ("Client film", "Cut 3", "21.1.1.0001"))

    def test_free_edition_and_bad_arguments(self):
        self.assertIn("Studio", self.bridge(FakeResolve(studio=False), "sync", code=1)["message"])
        self.assertIn("--render-out", self.bridge(FakeResolve(), "render", code=1)["message"])
        self.assertIn("not found", self.bridge(FakeResolve(), "sync", "--lut", "/no/such.cube", code=1)["message"])

    def test_sync_imports_the_fcpxml_beside_earlier_timelines(self):
        resolve = FakeResolve(FakeProject("Client film"))
        first, second = self.bridge(resolve, "sync"), self.bridge(resolve, "sync")
        self.assertEqual(first["project_name"], "Launch- Reel (reel-01)")
        self.assertEqual((first["timeline_name"], second["timeline_name"]), ("Launch: Reel", "Launch: Reel v2"))
        self.assertEqual(first["clips_imported"], 2)
        project = resolve.pm.current
        self.assertEqual(project.settings, {"timelineResolutionWidth": "1080", "timelineResolutionHeight": "1920",
                                            "timelineFrameRate": "24"})
        self.assertEqual(project.pool.imported, [])  # the FCPXML already brought its media
        self.assertEqual(resolve.pm.saves, 3)  # the client's project before switching, then each sync

    def test_unsaved_work_blocks_the_switch(self):
        busy = FakeProject("Client film")
        busy.timelines.append(FakeTimeline("Cut", []))
        resolve = FakeResolve(busy)
        resolve.pm.can_save = False
        self.assertIn("Client film", self.bridge(resolve, "sync", code=1)["message"])
        self.assertIs(resolve.pm.current, busy)

    def test_timeline_without_media_is_a_failure(self):
        with mock.patch.object(FakeTimelineItem, "GetMediaPoolItem", lambda self: None):
            self.assertIn("no media", self.bridge(FakeResolve(), "sync", code=1)["message"])

    def test_sync_falls_back_to_shot_media(self):
        resolve = FakeResolve()
        project = resolve.pm.CreateProject("Launch- Reel (reel-01)")
        project.pool.accepts_fcpxml = False
        result = self.bridge(resolve, "sync")
        self.assertEqual(project.pool.imported, [str(self.tmp / "one.mp4"), str(self.tmp / "two.png")])
        # 72 frames wanted but the clip has 40; the still holds for its full 48.
        self.assertEqual([i["endFrame"] for i in project.pool.clip_infos], [39, 47])
        self.assertIn("rejected the FCPXML", result["message"])
        self.assertIn("s3", result["message"])
        self.assertTrue(result["fallback_used"])
        self.assertEqual(result["clips_missing"], ["s3"])
        self.assertTrue(any("FCPXML" in w for w in result["warnings"]))

    def test_lut_is_installed_and_applied_to_every_clip(self):
        lut = self.write("grade.cube", "LUT_3D_SIZE 2")
        resolve = FakeResolve()
        self.bridge(resolve, "sync", "--lut", lut)
        project = resolve.pm.current
        clips = [i for i in project.current.items if i.media]
        self.assertTrue(project.luts_refreshed)
        for clip in clips:
            self.assertEqual(clip.lut[0], 1)
            self.assertTrue(clip.lut[1].startswith(rb.LUT_ROOT) and os.path.isfile(clip.lut[1]))
        with mock.patch.object(FakeTimelineItem, "accepts_lut", False):
            self.assertIn("LUT applied to 0 of 2", self.bridge(resolve, "sync", "--lut", lut, code=1)["message"])

    def test_render_delivers_the_requested_file(self):
        resolve = FakeResolve()
        result = self.bridge(resolve, "render", "--render-out", self.out)
        project = resolve.pm.current
        self.assertEqual((result["render_job_id"], project.started), ("job-1", ["job-1"]))
        self.assertEqual(project.format, {"format": "mp4", "codec": "H264"})  # the preset had left it on mov
        self.assertEqual((project.render_settings["FormatWidth"], project.render_settings["FormatHeight"]), (1080, 1920))
        self.assertEqual(os.listdir(os.path.dirname(self.out)), ["final.mp4"])
        graded = self.bridge(resolve, "render", "--render-out", self.out, fcpxml=False)
        self.assertEqual((graded["timeline_name"], len(project.timelines)), ("Launch: Reel", 1))
        self.assertIn("already in Resolve", graded["message"])
        recut = self.bridge(resolve, "render", "--render-out", self.out)  # a given FCPXML is always the cut delivered
        self.assertEqual((recut["timeline_name"], project.current.name), ("Launch: Reel v2",) * 2)

    def test_render_failures_keep_the_last_good_file(self):
        os.makedirs(os.path.dirname(self.out))
        Path(self.out).write_text("last good")
        for statuses, expected in (([{"JobStatus": "Failed", "Error": "disk full"}], "disk full"),
                                   ([{"JobStatus": "Cancelled"}], "cancelled"),
                                   ([{"JobStatus": "Ready"}], "stopped without finishing")):
            with self.subTest(expected):
                resolve = FakeResolve()
                resolve.pm.CreateProject("Launch- Reel (reel-01)").statuses = statuses
                self.assertIn(expected, self.bridge(resolve, "render", "--render-out", self.out, code=1)["message"])
        resolve = FakeResolve()
        result = self.bridge(resolve, "render", "--render-out", self.out, "--preset", "Nope", code=1)
        self.assertIn("ProRes 422 HQ", result["message"])
        resolve.pm.current.rendering = True
        self.assertIn("already rendering", self.bridge(resolve, "render", "--render-out", self.out, code=1)["message"])
        self.assertEqual(Path(self.out).read_text(), "last good")


@unittest.skipUnless(os.access(BLENDER, os.X_OK) and FFMPEG and FFPROBE, "needs Blender, ffmpeg and ffprobe")
class BlenderBridgeTest(TempDir):
    def blender(self, *args, blend=None, code=0):
        scene = [blend] if blend else ["--factory-startup"]
        run = subprocess.run([BLENDER, "-b", *scene, "--python", str(BRIDGES / "blender" / "render_scene.py"),
                              "--", *args], capture_output=True, text=True, timeout=300)
        lines = [x for x in run.stdout.splitlines() if x.startswith("CRIMSON_JSON:")]
        self.assertEqual((run.returncode, len(lines)), (code, 1), run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(lines[0][len("CRIMSON_JSON:"):])

    def check_template(self, template, config, size):
        png, mp4, blend, again = (str(self.tmp / f"{template}{ext}") for ext in (".png", ".mp4", ".blend", "-again.mp4"))
        common = ["--config", config, "--template", template]
        still = self.blender(*common, "--out", png)
        self.assertEqual((still["ok"], still["frames"], still["width"], still["height"]), (True, 1, *size))
        self.assertEqual(still["engine"], "CYCLES")
        self.assertPicture(png, size)
        clip = self.blender(*common, "--out", mp4, "--save-blend", blend)
        self.assertEqual((clip["ok"], clip["out"], clip["blend"], clip["frames"]), (True, mp4, blend, 2))
        self.assertClip(mp4, size, 2)
        saved = self.blender("--config", config, "--out", again, "--mode", "render_blend", blend=blend)
        self.assertEqual((saved["ok"], saved["blend"]), (True, blend))
        self.assertClip(again, size, 2)

    def test_real_templates(self):
        wide = self.write("wide.json", {**LOOK, "width": 320, "height": 180})
        tall = self.write("tall.json", {**LOOK, "width": 180, "height": 320, "image_path": self.picture()})
        jobs = [("product_hero", wide, (320, 180)), ("title_card", wide, (320, 180)), ("image_card_3d", tall, (180, 320))]
        with ThreadPoolExecutor(len(jobs)) as pool:
            futures = [(job[0], pool.submit(self.check_template, *job)) for job in jobs]
        for name, future in futures:
            with self.subTest(name):
                future.result()

    def test_failure_is_json(self):
        config = self.write("bad.json", {"frames": 0})
        result = self.blender("--config", config, "--out", str(self.tmp / "x.png"), code=1)
        self.assertFalse(result["ok"])
        self.assertIn("frames", result["error"])


@unittest.skipUnless(os.access(BA, os.X_OK) and FFMPEG and FFPROBE, "needs ba, ffmpeg and ffprobe")
class BakuBridgeTest(TempDir):
    """The exact command lines documented in bridges/baku/README.md."""

    def setUp(self):
        super().setUp()
        self.session = f"crimson-test-{uuid.uuid4().hex[:8]}"
        self.cpu_only = os.environ.get("CRIMSON_TEST_BAKU_CPU") == "1"
        self.addCleanup(self.close)

    def ba(self, *args, code=0):
        if self.cpu_only and args[0] in {"render.frame", "render.sequence"}:
            args = (*args, "--device", "CPU")
        for _ in range(3):  # Baku refuses about one render in thirty for no reason, and Crimson asks again too.
            run = subprocess.run([BA, "--session", self.session, *args], capture_output=True, text=True, timeout=300)
            if "render base differs" not in run.stdout + run.stderr:
                break
        self.assertEqual(run.returncode, code, run.stdout[-2000:] + run.stderr[-2000:])
        return json.loads(run.stderr if code else run.stdout)

    def close(self):
        self.assertTrue(self.ba("session.shutdown")["exited"])
        sessions = subprocess.run([BA, "session.list"], capture_output=True, text=True, check=True).stdout
        self.assertNotIn(self.session, sessions)

    def render(self, template, **params):
        params = {**LOOK, "image_path": "", **params}
        size, name = (params["width"], params["height"]), f"{template}-{params['width']}"
        self.ba("session.reset", "--width", str(size[0]), "--height", str(size[1]), "--fps", "30", "--samples", "4")
        params["card"] = not self.cpu_only and self.ba("session.info")["gpu"]["enabled"]
        script = self.write(f"{name}.js", f"const PARAMS = {json.dumps(params)};\n"
                            + (BRIDGES / "baku" / f"{template}.js").read_text())
        png, mp4, blend = (str(self.tmp / f"{name}.{ext}") for ext in ("png", "mp4", "blend"))
        result = self.ba("script.run", "--path", script)["result"]
        self.assertEqual((result["template"], result["frames"], result["camera"]), (template, 2, "Camera"))
        self.assertGreater(result["objects"], 5)
        self.assertEqual(self.ba("render.frame", "--frame", "1", "--path", png, "--attach", "none")["path"], png)
        self.assertPicture(png, size)
        clip = self.ba("render.sequence", "--out_dir", str(self.tmp / f"{name}-frames"), "--frame_start", "1",
                       "--frame_end", "2", "--encode_mp4", mp4)
        self.assertEqual((clip["frames_rendered"], clip["video_path"]), (2, mp4))
        self.assertClip(mp4, size, 2)
        self.assertGreater(self.ba("session.save", "--path", blend)["bytes"], 0)

    def test_real_templates(self):
        picture = self.picture()
        for template in ("product_turntable", "title_monolith", "device_showcase"):
            with self.subTest(template):
                self.render(template, width=320, height=180)
            with self.subTest(template, image=True):
                self.render(template, width=180, height=320, image_path=picture, headline="", subheadline="")
        error = self.ba("script.run", "--path", self.write("bad.js", "throw new Error('boom')"), code=1)
        self.assertEqual((error["ok"], error["error"]["code"]), (False, "SCRIPT_ERROR"))

    def test_every_world_can_be_built(self):
        """The set and its scenes, small: each one gets a camera, and the gate opens onto the next clip."""
        shutil.copyfile(BRIDGES / "baku" / "stage.js", self.tmp / "stage.js")
        params = {**LOOK, "headline": "DEEP", "image_path": self.picture(), "width": 320, "height": 180, "fps": 24, "frames": 24,
                  "samples": 4, "draft": True, "clip": None, "kit": str(BRIDGES / "baku")}
        if self.cpu_only:
            params["card"] = False
        worlds = sorted((BRIDGES / "baku" / "worlds").glob("*.js"))
        self.assertGreaterEqual(len(worlds), 6)
        for world in worlds:
            with self.subTest(world.stem):
                script = self.write(f"{world.stem}.js", f"const PARAMS = {json.dumps(params)};\n" + world.read_text())
                self.ba("session.reset", "--width", "320", "--height", "180", "--fps", "24", "--samples", "4")
                result = self.ba("script.run", "--path", script)["result"]
                self.assertEqual((result["frames"], result["camera"]), (24, "Camera"), result)
                if world.stem == "gate":
                    self.assertTrue(12 < result["arrival"] <= 24, result)
                    png = str(self.tmp / "gate.png")
                    self.ba("render.frame", "--frame", "12", "--path", png, "--attach", "none")
                    self.assertPicture(png, (320, 180))

    def test_every_film_title_can_be_made(self):
        """Each one small, once wide with a second line and once tall with a long name."""
        shutil.copyfile(BRIDGES / "baku" / "stage.js", self.tmp / "stage.js")
        for look in sorted((BRIDGES / "baku" / "titles").glob("*.js")):
            for size, words in (((320, 180), ("Deep", "A film by Ida")), ((180, 320), ("The Answer to Everything", ""))):
                with self.subTest(look.stem, size=size):
                    params = {**LOOK, "headline": words[0], "subheadline": words[1], "image_path": "", "width": size[0], "height": size[1],
                              "fps": 24, "frames": 96, "samples": 4, "draft": True, "clip": None, "kit": str(BRIDGES / "baku")}
                    if self.cpu_only:
                        params["card"] = False
                    name = f"{look.stem}-{size[0]}"
                    script = self.write(f"{name}.js", f"const PARAMS = {json.dumps(params)};\n" + look.read_text())
                    self.ba("session.reset", "--width", str(size[0]), "--height", str(size[1]), "--fps", "24", "--samples", "4")
                    result = self.ba("script.run", "--path", script)["result"]
                    self.assertEqual((result["frames"], result["camera"]), (96, "Camera"), result)
                    png = str(self.tmp / f"{name}.png")
                    self.ba("render.frame", "--frame", "60", "--path", png, "--attach", "none")
                    self.assertPicture(png, size)


class SourceTest(unittest.TestCase):
    def test_crimson_identity(self):
        # Bloodshot is a renderer now. Keep it distinct from the app, its bundle
        # identifier, project namespace and environment variables.
        info = plistlib.loads((ROOT / "macos/Info.plist").read_bytes())
        self.assertEqual(info["CFBundleIdentifier"], "com.designxdevelop.crimson")
        self.assertEqual(info["CFBundleName"], "Crimson")
        self.assertIn("Name=Crimson", (ROOT / "scripts/crimson.desktop").read_text().splitlines())
        self.assertIn('name: "dxd_crimson"', (ROOT / "package.blood").read_text())
        former = r"blood[\s_-]?shot"
        stale = re.compile(rf"(?:dxd[-_]|com\.designxdevelop\.){former}\b|"
                           rf"\b{former}(?:\.app|\.exe|_HOME|_ROOT)\b", re.I)
        for folder in (BRIDGES, ROOT / "tests"):
            for p in folder.rglob("*"):
                if p.is_file() and p.suffix in {".py", ".js", ".m", ".c", ".sh", ".blood", ".md"}:
                    self.assertNotRegex(p.name + "\n" + p.read_text(encoding="utf-8"), stale, str(p))

    def test_baku_templates_share_one_rig(self):
        rigs = {p.read_text().split("// ---- shared rig")[1].split("// ---- end shared rig")[0]
                for p in (BRIDGES / "baku").glob("*.js") if p.name not in {"stage.js", "scene_spec.js", "surfaces.js", "finish.js", "directed.js"}}
        self.assertEqual(len(rigs), 1)


if __name__ == "__main__":
    unittest.main()
