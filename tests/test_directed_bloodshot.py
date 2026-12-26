"""Offline studio contract and optional real Metal integration.

Run python3 tests/test_directed_bloodshot.py after building bin/crimson.
Add --metal on Apple silicon after building the pinned Bloodshot film.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile

from test_bloodshot import check
from test_story_length import cli, environment, manifest
from test_studio import BINARY, ROOT, run
from render_monitor import check_monitor


EXAMPLES = ROOT / "examples" / "direction" / "bloodshot"


def studio_contract(home, render, sections):
    env = environment(home)
    if render:
        # The local developer checkout can use Homebrew FFmpeg or the bundled copy.
        paths = [str(Path(tool).parent) for name in ("ffmpeg", "ffprobe") if (tool := shutil.which(name))]
        env["PATH"] = os.pathsep.join([str(ROOT / "bridges/ffmpeg"), *paths, env["PATH"]])
    cli(env, "init", "Studio", "--empty", "--id", "reel", "--size", "640x360", "--fps", "24")
    file = manifest(env)
    cli(env, "direction", "reel", "--local", "--review", "2")
    for path in (EXAMPLES / "amber.json", EXAMPLES / "prism.json"):
        shot = path.stem
        cli(env, "shot", "add", "reel", "--id", shot, "--name", shot, "--kind", "bloodshot_3d",
            "--template", "product_turntable", "--duration-ms", "500")

        def scene(*opts, success=True):
            return cli(env, "scene", "reel", shot, *opts, success=success)

        assert "design" not in json.loads(scene())
        scene("--file", path)
        recipe = json.loads(path.read_text())
        assert json.loads(scene()) == recipe
        changes = home / "small change.json"
        changes.write_text(json.dumps({"design": {"lens": 125, "shutter": 172}}))
        scene("--patch", changes)
        recipe["design"].update(lens=125, shutter=172)
        assert json.loads(scene()) == recipe
        assert json.loads(file.read_text())["shots"][-1]["bloodshot"] == recipe
        before = file.read_bytes()
        for invalid in ({"scene": "untrusted"}, {"design": {"program": ["run"]}},
                        {"design": {"artwork": "local.png"}}, {"design": {"frame_safe": "false"}},
                        {"design": {"aperture": 0.4}}, {"design": {"profile": [[0, 0], [1, 0], [1, 0], [0, 1]]}}):
            changes.write_text(json.dumps(invalid))
            scene("--patch", changes, success=False)
            assert file.read_bytes() == before, invalid
        if not render:
            continue
        report = cli(env, "render", "reel", "--shot", shot, "--preview", "--budget", "0")
        assert b"Opened the gate" in report, report
        saved = json.loads(file.read_text())["shots"][-1]
        assert saved["bloodshot"] == recipe, "scouting must not rewrite the artist's camera"
        clip = file.parent / saved["video_path"]
        # Prefer Local 3D + Auto previews the whole half second at 24 fps.
        check(env, clip, 640, 360, 12)
        rate = run(env, "ffprobe", "-v", "error", "-show_entries", "stream=avg_frame_rate,duration", "-of", "json", clip)
        stream = json.loads(rate)["streams"][0]
        assert stream["avg_frame_rate"] == "24/1" and float(stream["duration"]) == 0.5, stream
        pixels = run(env, "ffmpeg", "-v", "error", "-i", clip, "-vf", "scale=96:54,format=gray",
                     "-f", "rawvideo", "-")
        frame = 96 * 54
        delta = sum(abs(a - b) for a, b in zip(pixels[:frame], pixels[-frame:]))
        assert delta > frame, "turntable motion must reach the encoded clip"
        if sections and shot == "amber":
            changes.write_text(json.dumps({"samples": 40, "design": {"lens": 58}}))
            scene("--patch", changes)
            report = cli(env, "render", "reel", "--shot", shot, "--budget", "0")
            assert b"2 sections" in report, report
            clip = file.parent / json.loads(file.read_text())["shots"][-1]["video_path"]
            check(env, clip, 640, 360, 12)
            stream = json.loads(run(env, "ffprobe", "-v", "error", "-show_entries",
                                    "stream=avg_frame_rate,duration:frame=pts_time", "-of", "json", clip))
            assert stream["streams"][0]["avg_frame_rate"] == "24/1", stream
            assert float(stream["streams"][0]["duration"]) == 0.5, stream
            assert all(abs(float(f["pts_time"]) - i / 24) < 0.000001 for i, f in enumerate(stream["frames"])), stream
            assert not list(clip.parent.glob("*.parts"))
            cli(env, "direction", "reel", "--quality", "draft")
            cli(env, "render", "reel", "--shot", shot, "--budget", "0")
            assert file.parent / json.loads(file.read_text())["shots"][-1]["video_path"] != clip
            cli(env, "direction", "reel", "--quality", "auto")
            report = cli(env, "render", "reel", "--shot", shot, "--budget", "0")
            assert b"Reusing a verified local take" in report, report
            again = json.loads(file.read_text())["shots"][-1]
            assert file.parent / again["video_path"] == clip and len(again["takes"]) == 1
            # Rendering an already-current shot deliberately requests another take.
            assert check_monitor(BINARY, env, file, 12) != clip
    print("Bloodshot passed. Recipe persistence, non-destructive camera changes, rejected settings"
          + (" and real Metal previews with a safety-gate correction." if render else "."))


def two_angles(home, render):
    """Use one approved product over a cut, then edit its first shot."""
    env = environment(home)
    if render:
        paths = [str(Path(tool).parent) for name in ("ffmpeg", "ffprobe") if (tool := shutil.which(name))]
        env["PATH"] = os.pathsep.join([str(ROOT / "bridges/ffmpeg"), *paths, env["PATH"]])
    cli(env, "init", "Two angles", "--id", "angles", "--empty", "--size", "640x360", "--fps", "24")
    for name, prompt in [("wide", "The fluted bottle turns into the light."), ("near", "Cut closer to its label.")]:
        cli(env, "shot", "add", "angles", "--id", name, "--name", name, "--prompt", prompt,
            "--kind", "gemini_veo", "--duration-ms", "500")
    cli(env, "direction", "angles", "--vision", "Same amber glass and fill line on both angles.", "--local", "--review", "2")
    path = manifest(env).parent.parent / "angles/project.json"
    original = path.read_bytes()
    design = json.loads((EXAMPLES / "amber.json").read_text())
    copy = {"from": "wide", "patch": {"design": {"lens": 72}}}
    response = home / "studio.json"
    response.write_text(json.dumps({"bible": "A single fluted bottle. Track the reflections.", "worlds": [],
        "shots": [{"id": name, "renderer": "bloodshot_3d", "template": "product_turntable",
                   "world": "", "reset_world": False, "limitation": "", "scene_json": "",
                   "treatment": "Move closer." if name == "near" else "Hold on the turn.",
                   "bloodshot_json": json.dumps(data)} for name, data in [("wide", design), ("near", copy)]]}))
    key = json.loads(cli(env, "cinemify", "angles", "--request"))["source"]
    proposal = home / "proposal.json"
    proposal.write_bytes(cli(env, "cinemify", "angles", "--source", key, "--response", response))
    assert path.read_bytes() == original
    cli(env, "cinemify", "angles", "--apply", proposal)
    a, b = json.loads(path.read_text())["shots"]
    assert [a["kind"], b["kind"]] == ["bloodshot_3d"] * 2
    first = json.loads(cli(env, "scene", "angles", "wide"))
    second = json.loads(cli(env, "scene", "angles", "near"))
    assert first == design
    assert second == {**design, "design": {**design["design"], "lens": 72}}
    report = json.loads(cli(env, "render", "angles", "--dry-run", "--budget", "0"))
    assert report["estimated_cents"] == 0 and [s["frames"] for s in report["queue"]] == [12, 12]
    if render:
        for name in ("wide", "near"):
            cli(env, "render", "angles", "--shot", name, "--preview", "--budget", "0")
        cuts = json.loads(path.read_text())["shots"]
        for shot in cuts:
            check(env, path.parent / shot["video_path"], 640, 360, 12)
    response.write_text(json.dumps({"design": {"body": "#477885"}}))
    cli(env, "scene", "angles", "wide", "--patch", response)
    assert json.loads(cli(env, "scene", "angles", "near")) == second
    if render:
        assert [s["id"] for s in json.loads(cli(env, "render", "angles", "--dry-run", "--preview", "--budget", "0"))["queue"]] == ["wide"]
    print("Studio continuity passed. The second angle keeps its own copy after the first changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--metal", action="store_true", help="render and inspect local draft clips")
    parser.add_argument("--sections", action="store_true", help="also render a multi-section Metal final and check timestamps")
    opts = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="Crimson directed studio ") as tmp:
        studio_contract(Path(tmp).resolve(), opts.metal or opts.sections, opts.sections)
        two_angles(Path(tmp).resolve(), opts.metal or opts.sections)
