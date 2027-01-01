"""Crimson: DaVinci Resolve 21.1+ bridge.

  ResolvePython resolve_bridge.py --mode status
  ResolvePython resolve_bridge.py --mode sync   --project-json project.json --fcpxml timeline.fcpxml [--lut grade.cube]
  ResolvePython resolve_bridge.py --mode render --project-json project.json [--fcpxml timeline.fcpxml]
      [--lut grade.cube] --render-out deliver.mp4 [--preset "H.264 Master"]

ResolvePython comes with Resolve:
  macOS    /Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Applications/ResolvePython
  Windows  C:/Program Files/Blackmagic Design/DaVinci Resolve/ResolvePython/ResolvePython.exe
  Linux    /opt/resolve/bin/ResolvePython

sync    opens (or creates) this project's own Resolve project and adds a new timeline from the FCPXML,
        falling back to the shot media in project.json. Earlier timelines are never touched.
render  with --fcpxml, syncs that cut as a new timeline and delivers it. Without --fcpxml, delivers the
        project's current timeline, so grading done in Resolve is kept.

Prints exactly one JSON object on stdout (Resolve's own chatter goes to stderr).
Exit 0: done, or Resolve is unreachable ("connected": false). Exit 1: anything else that failed.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
import time
import uuid

LUT_ROOT = {
    "darwin": "/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT",
    "win32": os.path.join(os.environ.get("PROGRAMDATA", "C:\\ProgramData"), "Blackmagic Design", "DaVinci Resolve", "Support", "LUT"),
}.get(sys.platform, "/opt/resolve/LUT")
DEFAULT_PRESET = "H.264 Master"
RENDER_TIMEOUT_S = 6 * 3600
STALL_S = 30  # not rendering and not finished for this long: the job never started
POLL_S = 1.0
BY_HAND = "In the Free edition, import the exported .fcpxml by hand with File > Import > Timeline."
NOT_CONNECTED = (
    "DaVinci Resolve is not reachable. Open DaVinci Resolve Studio, wait for it to finish loading, and set "
    "Preferences > System > General > External scripting using to Local. " + BY_HAND
)


class BridgeError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise BridgeError(message)


def parse_args(argv):
    p = Parser(prog="resolve_bridge.py", add_help=False)
    p.add_argument("--mode", choices=("status", "sync", "render"), default="status")
    for flag in ("--project-json", "--fcpxml", "--lut", "--render-out", "--preset"):
        p.add_argument(flag, default="")
    args = p.parse_args(argv)
    if args.mode != "status":
        if not args.project_json:
            raise BridgeError(f"--mode {args.mode} needs --project-json")
        # A missing FCPXML is an error, never a silent fallback to loose media.
        for flag in ("project_json", "fcpxml", "lut"):
            path = getattr(args, flag)
            if path:
                path = os.path.abspath(path)
                if not os.path.isfile(path):
                    raise BridgeError(f"--{flag.replace('_', '-')} not found: {path}")
                setattr(args, flag, path)
    if args.mode == "render":
        if not args.render_out:
            raise BridgeError("--mode render needs --render-out")
        args.render_out = os.path.abspath(args.render_out)
        if not os.path.splitext(args.render_out)[1]:
            raise BridgeError("--render-out needs a file extension such as .mp4 or .mov")
    return args


def load_project_json(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or not (data.get("id") or data.get("name")):
        raise BridgeError("project.json must be an object with an id or a name")
    return data


def connect():
    try:
        import DaVinciResolveScript as dvr  # found out of the box by ResolvePython 21.1+
        return dvr.scriptapp("Resolve")
    except ImportError as err:
        print(f"DaVinciResolveScript unavailable: {err}", file=sys.stderr)
        return None


# ---------- project ----------

def resolve_project_name(data):
    """The id keeps two projects with one name apart, and keeps clear of the user's own projects."""
    pid, name = str(data.get("id") or ""), str(data.get("name") or "")
    label = f"{name} ({pid})" if name and pid and name != pid else name or pid
    return "".join("-" if c in '/\\:*?"<>|' else c for c in label).strip()


def keep_open_work(pm, current):
    """Switching projects drops unsaved changes: save first, or refuse."""
    if not current or pm.SaveProject():
        return
    root = current.GetMediaPool().GetRootFolder()
    if current.GetTimelineCount() or root.GetClipList() or root.GetSubFolderList():
        raise BridgeError(f'could not save the open Resolve project "{current.GetName()}": '
                          "save it in Resolve, then run this again")


def open_project(pm, data, warnings):
    name = resolve_project_name(data)
    project = pm.GetCurrentProject()
    if not project or project.GetName() != name:
        keep_open_work(pm, project)
        project = pm.LoadProject(name) or pm.CreateProject(name)
        if not project:
            raise BridgeError(f'Resolve could neither load nor create the project "{name}"')
    if not project.GetTimelineCount():  # the frame rate is locked once a timeline exists
        fmt = data.get("format") or {}
        fps_num = float(fmt.get("fps_num") or 0)
        fps_den = float(fmt.get("fps_den") or 0)
        fps_val = (fps_num / fps_den) if (fps_num > 0 and fps_den > 0) else float(fmt.get("fps") or 30)
        fps_str = f"{fps_val:.3f}".rstrip("0").rstrip(".") if fps_den == 1001 else f"{fps_val:g}"
        settings = {"timelineResolutionWidth": str(int(fmt.get("width") or 1920)),
                    "timelineResolutionHeight": str(int(fmt.get("height") or 1080)),
                    "timelineFrameRate": fps_str}
        if not project.SetSettings(settings):
            warnings.append("Resolve refused the project resolution or frame rate")
    return project


# ---------- sync ----------

def timeline_name(project, base):
    taken = {project.GetTimelineByIndex(i).GetName() for i in range(1, int(project.GetTimelineCount()) + 1)}
    name, n = base, 1
    while name in taken:
        n += 1
        name = f"{base} v{n}"
    return name


def timeline_from_shots(pool, name, data, project_dir):
    """Cuts only: transitions and audio live in the FCPXML."""
    fps = float((data.get("format") or {}).get("fps") or 30)
    infos, missing = [], []
    for shot in data.get("shots") or []:
        media = shot.get("video_path") or shot.get("image_path") or ""
        path = os.path.join(project_dir, media)
        items = pool.ImportMedia([{"FilePath": path}]) if media and os.path.isfile(path) else None
        if not items:
            missing.append(str(shot.get("id") or "?"))
            continue
        frames = max(1, round(float(shot.get("duration_ms") or 3000) * fps / 1000))
        first = int(float(shot.get("trim_in_ms") or 0) * fps / 1000)
        if shot.get("video_path"):
            # ponytail: assumes the clip runs at the timeline rate, as every Crimson render does
            available = str(items[0].GetClipProperty("Frames") or "")
            if available.isdigit() and int(available):
                first = min(first, int(available) - 1)
                frames = min(frames, int(available) - first)
        infos.append({"mediaPoolItem": items[0], "startFrame": first, "endFrame": first + frames - 1})
    if not infos:
        raise BridgeError("no timeline: the FCPXML gave none and no shot has rendered media")
    return pool.CreateTimelineFromClips(name, infos), missing


def video_clips(timeline):
    items = [item for track in range(1, int(timeline.GetTrackCount("video")) + 1)
             for item in timeline.GetItemListInTrack("video", track) or []]
    return [item for item in items if item.GetMediaPoolItem()]


def sync(project, data, args, warnings, out):
    pool = project.GetMediaPool()
    name = timeline_name(project, str(data.get("name") or data["id"]))
    timeline = None
    if args.fcpxml:
        timeline = pool.ImportTimelineFromFile(args.fcpxml, {"timelineName": name, "importSourceClips": True})
        if not timeline:
            out["fallback_used"] = True
            warnings.append("Resolve rejected the FCPXML, so the timeline was cut from the shot media")
    if not timeline:
        timeline, missing = timeline_from_shots(pool, name, data, os.path.dirname(args.project_json))
        out["clips_missing"] = missing
        if missing:
            warnings.append("shots without importable media: " + ", ".join(missing))
    if not timeline:
        raise BridgeError("Resolve could not create the timeline")
    if not project.SetCurrentTimeline(timeline):
        raise BridgeError(f'Resolve could not open the timeline "{timeline.GetName()}"')
    return timeline


# ---------- LUT ----------

def install_lut(path):
    """SetLUT only accepts files Resolve has discovered, so the LUT goes into its LUT folder.

    The content hash keeps an edited LUT from changing the grade of older projects."""
    if os.path.realpath(path).startswith(os.path.realpath(LUT_ROOT) + os.sep):
        return path
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:8]
    stem, ext = os.path.splitext(os.path.basename(path))
    target = os.path.join(LUT_ROOT, "Crimson", f"{stem}-{digest}{ext}")
    if not os.path.isfile(target):
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copyfile(path, target)
        except PermissionError:
            raise BridgeError(f"Resolve takes LUTs only from {LUT_ROOT}, and you may not write there. "
                              f"Make {os.path.dirname(target)} a folder of yours, then run this again")
    return target


def apply_lut(project, timeline, path):
    installed = install_lut(path)
    project.RefreshLUTList()
    clips = video_clips(timeline)
    done = sum(bool(clip.GetNodeGraph().SetLUT(1, installed)) for clip in clips)
    if not clips or done < len(clips):
        raise BridgeError(f"LUT applied to {done} of {len(clips)} clips: {installed}")


# ---------- render ----------

def choose_format(project, ext):
    """Keeps the preset's codec when it already writes this kind of file."""
    formats = project.GetRenderFormats() or {}
    current = project.GetCurrentRenderFormatAndCodec() or {}
    fmt = str(current.get("format") or "")
    if ext in (fmt.lower(), str(formats.get(fmt, "")).lower()):
        return
    if ext not in [str(e).lower() for e in formats.values()]:
        raise BridgeError(f"Resolve cannot render .{ext} files")
    codecs = list((project.GetRenderCodecs(ext) or {}).values())
    codec = next((c for c in codecs if c == "H264"), codecs[0] if codecs else "")
    if not codec or not project.SetCurrentRenderFormatAndCodec(ext, codec):
        raise BridgeError(f"Resolve refused the render format {ext}/{codec or 'no codec'}")


def wait_for_job(project, job):
    deadline = time.monotonic() + RENDER_TIMEOUT_S
    idle_since = None
    while True:
        status = project.GetRenderJobStatus(job) or {}
        state = str(status.get("JobStatus") or "")
        if state == "Complete":
            return
        if state == "Failed" or "Cancelled" in state:
            raise BridgeError(f"render {state.lower()}: {status.get('Error') or 'no details from Resolve'}")
        now = time.monotonic()
        if project.IsRenderingInProgress():
            idle_since = None
        else:
            idle_since = idle_since or now
            if now - idle_since > STALL_S:
                raise BridgeError(f"render stopped without finishing (status: {state or 'unknown'})")
        if now > deadline:
            project.StopRendering()
            raise BridgeError(f"render timed out after {RENDER_TIMEOUT_S} s")
        time.sleep(POLL_S)


def render(project, data, args, out):
    if project.IsRenderingInProgress():
        raise BridgeError("Resolve is already rendering: wait for it to finish")
    presets = project.GetRenderPresetList() or []
    preset = args.preset or (DEFAULT_PRESET if DEFAULT_PRESET in presets else "")
    if preset and not project.LoadRenderPreset(preset):
        raise BridgeError(f'render preset "{preset}" not found. Available: {", ".join(map(str, presets))}')
    folder, filename = os.path.split(args.render_out)
    stem, ext = os.path.splitext(filename)
    choose_format(project, ext[1:].lower())
    project.SetCurrentRenderMode(1)  # one file for the whole timeline
    os.makedirs(folder, exist_ok=True)
    # Rendered beside the target, then moved: a failed render never replaces the last good file.
    temp = f"{stem}-{uuid.uuid4().hex[:8]}"
    settings = {"SelectAllFrames": True, "TargetDir": folder, "CustomName": temp,
                "ExportVideo": True, "ExportAudio": True}
    fmt = data.get("format") or {}
    if fmt.get("width") and fmt.get("height"):
        settings.update(FormatWidth=int(fmt["width"]), FormatHeight=int(fmt["height"]))
    if not project.SetRenderSettings(settings):
        raise BridgeError("Resolve refused the render settings")
    job = project.AddRenderJob()
    if not job:
        raise BridgeError("Resolve could not queue the render job")
    out["render_job_id"] = job
    if not project.StartRendering([job], False):
        raise BridgeError("Resolve could not start the render")
    wait_for_job(project, job)
    rendered = [f for f in os.listdir(folder)
                if f.startswith(temp) and os.path.splitext(f)[1].lower() == ext.lower()]
    if len(rendered) != 1:
        raise BridgeError(f"Resolve reported a finished render but wrote {len(rendered)} files named {temp}*{ext}")
    os.replace(os.path.join(folder, rendered[0]), args.render_out)


# ---------- entry ----------

def run(argv, connect=connect):
    """Returns (result, exit code)."""
    out = {"ok": False, "connected": False, "version": "", "project_name": "", "timeline_name": "",
           "clips_imported": 0, "render_job_id": "", "message": "",
           "warnings": [], "fallback_used": False, "clips_missing": []}
    warnings = out["warnings"]
    try:
        args = parse_args(argv)
        data = load_project_json(args.project_json) if args.mode != "status" else {}
        resolve = connect()
        if not resolve:
            out.update(ok=args.mode == "status", message=NOT_CONNECTED)
            return out, 0
        out.update(connected=True, version=str(resolve.GetVersionString()))
        pm = resolve.GetProjectManager()
        if args.mode == "status":
            project = pm.GetCurrentProject()
            timeline = project.GetCurrentTimeline() if project else None
            out.update(ok=True, project_name=project.GetName() if project else "",
                       timeline_name=timeline.GetName() if timeline else "",
                       message=f"Connected to {resolve.GetProductName()}")
            return out, 0
        if not resolve.IsStudio():
            raise BridgeError("sync and render need DaVinci Resolve Studio. " + BY_HAND)

        project = open_project(pm, data, warnings)
        out["project_name"] = project.GetName()
        timeline = project.GetCurrentTimeline() if args.mode == "render" and not args.fcpxml else None
        reused = bool(timeline)
        if not timeline:
            timeline = sync(project, data, args, warnings, out)
            out["clips_imported"] = len(video_clips(timeline))
            if not out["clips_imported"]:
                raise BridgeError(f'the timeline "{timeline.GetName()}" has no media: check the paths in the FCPXML')
        out["timeline_name"] = timeline.GetName()
        if args.lut:
            apply_lut(project, timeline, args.lut)
        if args.mode == "render":
            render(project, data, args, out)
            message = f"Rendered {args.render_out}" + (" from the timeline already in Resolve" if reused else "")
        else:
            message = f"Synced {out['clips_imported']} clips"
        if not pm.SaveProject():
            warnings.append("Resolve did not save the project")
        out.update(ok=True, message=". ".join([message, *warnings]))
        return out, 0
    except Exception as err:  # the caller reads JSON, never a traceback
        message = str(err) if isinstance(err, BridgeError) else f"{type(err).__name__}: {err}"
        out.update(ok=False, message=". ".join([message, *warnings]))
        return out, 1


def main():
    # Resolve's library prints to fd 1: keep the real stdout for the JSON alone.
    sys.stdout.flush()
    real = os.dup(1)
    os.dup2(2, 1)
    result, code = run(sys.argv[1:])
    sys.stdout.flush()
    with os.fdopen(real, "w", encoding="utf-8") as stdout:
        stdout.write(json.dumps(result) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
