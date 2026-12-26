#!/usr/bin/env python3
"""Build editable local film examples with the Crimson CLI. No rendering or model requests."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


@dataclass(frozen=True)
class Shot:
    id: str
    name: str
    ms: int
    engine: str
    world: str = ""
    prompt: str = ""
    direction: str = ""
    headline: str = ""
    inherit_scene: bool = False


AUTUMN = (
    Shot("wide", "The paper moon", 1500, "blender", world="paper-stage", inherit_scene=True,
         prompt="A red thread ball falls beneath a paper moon. Let its first rebounds unfold in a still wide shot.",
         direction="Hold the horizon and the gold line of the hills. The ginkgo turns in a crosswind."),
    Shot("kinetic-close", "The last bounce", 2500, "blender", world="paper-stage",
         prompt="Cut in on the diminishing bounce until the ball rolls out. Keep the leaves drifting.",
         direction="Lower the eye close to the lake. Continue the same motion from one and a half seconds."),
)


AFTERLIGHT = (
    Shot("ink", "Lantern migration", 3000, "baku"),
    Shot("tide", "Tide clock", 3000, "baku"),
    Shot("crossing", "The crossing", 2000, "blender"),
    Shot("sky-tide", "The sounding", 2000, "blender"),
    Shot("bloom", "Desert bloom", 3000, "baku"),
    Shot("swing", "The falling shadow", 1750, "blender", world="atrium"),
    Shot("return", "The return", 1750, "blender", world="atrium"),
    Shot("studio", "The ceramicist", 2500, "blender"),
    Shot("prism", "Prism", 2000, "bloodshot"),
    Shot("amber", "Vesper", 2000, "bloodshot", headline="VESPER"),
)

# The original prompts are independent of a lighting revision to the first
# shot. The other two visits receive the new glass and reflections at the cut.
GLASSWING = (
    Shot("stir", "One small light", 1500, "blender", world="glasswing_conservatory",
         prompt="Close on the sleeping moth. A tiny light wakes in its mechanical heart. Keep some wings out of frame.",
         direction="Hold on the ember. Let a narrow reflection of moonlight catch the eye and the brass. "
                   "Keep the warmth and uneven dye in the poured panes."),
    Shot("open", "The mechanism", 2250, "blender", world="glasswing_conservatory",
         prompt="A high three-quarter shot. The moth unfolds its two large hinged wings. "
                "The colored segments glint and the mechanism catches.",
         direction="Cut on the tick. Creep in on the same axis and let the two halves form the rose window."),
    Shot("rise", "An answer", 2000, "blender", world="glasswing_conservatory",
         prompt="Continue exactly where we left off. The moth slowly lifts clear of its support. "
                "Amber glints answer from among the distant plants.",
         direction="Hold on the first upstroke. Let the feet leave the perch before following the moth."),
)

# Keep the writing separate from the two sparse scene edits. These notes are
# editable through the same per-shot direction control as a filmmaker's notes.
MURMURATION = (
    Shot("flock", "The pull", 2000, "blender", world="flooded-press",
         prompt=(
             "In the vast indigo room with the amber slit of a window, a school of folded copper "
             "leaves rises, pulled as if by a tide, from the ink-black surface."
         ),
         direction=(
             "Locked wide plate from low over the ink, 28 mm, deep focus. The eye lands on the amber "
             "slit at right of centre and slides down its reflection to the leaves floating in a long "
             "comma that runs from the slit's foot back to lower left. They lift in held steps, the "
             "leaves nearest the window first, so the rise travels toward us like a tide line coming "
             "in; each pose flips a leaf's roll, and the copper flickers bright and dark against the "
             "indigo hatch. By the end the comma has become an arc climbing up and right into the "
             "light, the lead leaves burning out near the window. The addition is an omission: at "
             "lower left the last leaf in the line, tip already turned away from the slit and propped "
             "slightly proud of the ink, gets no step at all while its neighbours leave. Nothing "
             "ripples. The cut comes mid-rise, on a held pose, and goes straight in along the same "
             "axis to that unmoved leaf."
         )),
    Shot("single", "The exception", 1800, "blender", world="flooded-press",
         prompt=(
             "Cut in close to the one folded leaf that refused to fly. The others soften behind it. A "
             "tiny shudder, then still."
         ),
         direction=(
             "Same axis, cut in to 2.3 m, 35 mm at f/1.4, camera 0.4 m above the ink and locked. The "
             "leaf sits left of centre and low, sharp enough to read the burin lines and the crease of "
             "its spine; its tip points screen left, against the current, with its own reflection "
             "under it. Behind it the slit is a soft amber bar at right with its streak running down "
             "the ink, and the flock is a scatter of out-of-focus embers that go on stepping up and "
             "away toward it, smaller each pose. Hold for half a second with nothing. Then five held "
             "frames: the tip lifts, the fold rocks one way, then the other, less each time, and the "
             "leaf returns to exactly the pose it had in the wide. The remaining third of the shot is "
             "stillness while the embers keep leaving. End on the hold; no move, no fade."
         )),
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def storyboard(film, master):
    if film == "afterlight":
        brief = ""
        shots = AFTERLIGHT
        board = {
            "creative_direction": (
                "Follow light as a physical thing. Begin in a nocturnal ink sea, travel into "
                "sunlight, finish with a luminous object in the dark."
            ),
            "creative_bible": (
                "Give the eye one place to land at each cut. Echo warm light against a cool "
                "environment. Keep intentional differences in the substance of each world. "
                "The pendulum sequence is a continuous movement through one set."
            ),
            "prefer_local_3d": True,
            "worlds": [{"id": "atrium", "renderer": "blender_3d", "scene": read_json(HERE / "blender/atrium.json")}],
        }
        profile = {"quality": "custom", "samples": 20, "long_edge": 1920, "fps": 24, "review": 1}
    elif film == "autumn":
        brief = "A single bounce carries us from a paper landscape down to the surface of its lake."
        shots = AUTUMN
        stage = read_json(HERE / "blender/kinetic.json")
        board = {
            "creative_direction": stage["intent"],
            "creative_bible": (
                "Hold both cameras still. Use the sharp bounce of the thread ball against the slow drift "
                "of the ginkgo. Keep a single clock for gravity, wind and spin across the cut. The surface "
                "holds a reflection like wet ink. Gold and red stay isolated against the indigo mountains."
            ),
            "prefer_local_3d": True,
            "worlds": [{"id": "paper-stage", "renderer": "blender_3d", "scene": stage}],
        }
        profile = {"quality": "custom", "samples": 32, "long_edge": 1920, "fps": 24, "review": 1}
    elif film == "glasswing":
        brief = "A stained-glass moth wakes and lifts off in a dark conservatory."
        shots = GLASSWING
        board = read_json(HERE / "glasswing/direction.json")
        profile = {"quality": "final", "review": 2}
    else:
        brief = "Two shots. One tide draws a flock of folded copper leaves toward the window. One stays behind."
        shots = MURMURATION
        board = read_json(HERE / "copper/direction.json")
        profile = {"quality": "final", "review": 2}
    board["render_3d"] = profile if master else {"quality": "draft", "review": 0}
    return brief, board, shots


def make_film(film, workspace, master):
    if any(folder.suffix.lower() == ".crimson" for folder in (workspace, *workspace.parents)):
        raise ValueError("Choose a workspace directory outside any .crimson document.")
    destination = workspace / "projects" / film
    if os.path.lexists(destination):
        raise FileExistsError(f"{destination} already exists. Use a different workspace to make another copy.")
    build = ROOT / "bin" / ("crimson.exe" if os.name == "nt" else "crimson")
    binary = os.environ.get("CRIMSON_BIN") or (build if build.is_file() else shutil.which("crimson"))
    if not binary:
        raise FileNotFoundError("Build bin/crimson or set CRIMSON_BIN to a Crimson executable.")

    brief, board, shots = storyboard(film, master)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Let Crimson validate the whole film in private. Publish the project folder
    # in one move only after the last shot has passed. A failed import is retryable.
    with tempfile.TemporaryDirectory(prefix=".film-", dir=destination.parent) as tmp:
        stage = Path(tmp)

        def crimson(*args):
            result = subprocess.run(
                [binary, *args, "--workspace", stage],
                env={**os.environ, "CRIMSON_ROOT": str(ROOT), "CRIMSON_HOME": tmp},
                capture_output=True, encoding="utf-8", errors="replace",
            )
            if result.returncode:
                raise ValueError((result.stderr or result.stdout).strip() or f"Crimson {args[0]} failed.")

        direction = stage / "direction.json"
        direction.write_text(json.dumps(board), encoding="utf-8")
        crimson("init", film.title(), "--id", film, "--empty", "--brief", brief, "--size", "1920x1080", "--fps", "24")
        crimson("direction", film, "--file", direction)
        for shot in shots:
            folder = {"murmuration": "copper", "glasswing": "glasswing"}.get(film, shot.engine)
            scene = HERE / folder / f"{shot.id}.json"
            flags = [] if shot.inherit_scene else ["--scene", scene]
            for field in ("world", "prompt", "direction", "headline"):
                value = getattr(shot, field)
                if value:
                    flags.extend([f"--{field}", value])
            crimson("shot", "add", film, "--id", shot.id, "--name", shot.name, "--kind", shot.engine + "_3d",
                    "--duration-ms", str(shot.ms), *flags)
        project = stage / "projects" / film
        saved = read_json(project / "project.json")
        if (not saved.get("prefer_local_3d") or saved.get("creative_bible") != board["creative_bible"]
                or [s["id"] for s in saved["shots"]] != [s.id for s in shots]):
            raise ValueError("This Crimson binary did not save the local storyboard. Rebuild bin/crimson.")
        project.rename(destination)
    print(f"Created {film.title()} · {len(shots)} shots · {board['render_3d']['quality']} · no media generated")
    print(destination / "project.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("film", choices=("afterlight", "murmuration", "glasswing", "autumn"))
    parser.add_argument("--workspace", required=True, type=Path, help="Workspace to create or add a new project to")
    parser.add_argument("--master", action="store_true", help="Use the original quality and review settings instead of Draft")
    args = parser.parse_args()
    try:
        make_film(args.film, args.workspace.expanduser().resolve(), args.master)
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
