# Baku templates

Psychoscript scenes for Baku, Crimson’s on-demand headless 3D runtime. The [download pin](../../src/tools.blood) selects `ba 0.7.5 (9664773 2026-12-18)`. Crimson prefers its verified download, accepts an installed CLI reporting that version, and leaves other installations alone. Set `BAKU_BIN` to select a specific development build.

For storyboard-directed scenes, [read the scene guide](../../docs/baku-scenes.md)
and [field reference](SCENE.md). Crimson supplies the resolved JSON scene as
`PARAMS.scene` to the trusted `directed.js` interpreter. Stage `stage.js`, `scene_spec.js`,
`surfaces.js` and `finish.js` next to the entry script. The `kit` directory includes the
[bundled scans](surfaces/NOTICE.md). Use `JSON.parse` on the
serialized parameters to preserve data keys exactly.
The bridge also reads `quality`, `review` and the shared set's `elapsed_ms`.
The result adds a `review` message and returns `arrival` for a Through opening.
Run `python3 tests/test_directed_baku.py -v` to exercise the interpreter locally.

Crimson checks proposed Baku scenes before saving edits and checks the full
queue before rendering. Macs without Node use the system JavaScriptCore
framework. Other platforms need Node.js for this step. Missing checker files
stop the edit or queue. Restore the bundled bridges and retry.

To check a JSON array of resolved shots offline, run either command.

```sh
# macOS, including Macs without Node
/usr/bin/osascript -l JavaScript bridges/baku/validate.jxa bridges/baku/scene_spec.js shots.json
# Any platform with Node
node bridges/baku/validate.mjs shots.json
```

Each item has an `id` and a `scene`.
Provide `frames` (positive integer), `headline` (text), `image_path` (boolean or
path string), `surfaces` (a map of imported IDs to available channels) and
`clip` (true for a Through transition) for context. They default
to one frame, empty text, no image and no transition. Both commands use the
same `scene_spec.js` as Baku. Neither reads an asset or starts a render session.
Success is silent. The first failure writes the shot ID and reason to stderr
and exits with status 1. Baku still checks the built scene at render time.

## Motion and rendering

Draft keeps the whole action at up to 640 pixels on the long edge, 8 fps and
4 samples. Preview uses up to 1280 pixels, 24 fps and 16 samples. Neither
enlarges a smaller project. Use Preview to judge timing, or Custom to choose
the sampling rate and frame size independently.

For a directed shot on macOS, Baku can start a separate GPU worker on the
first frame. When the worker is cold, Crimson opens the editable checkpoint
once before sending frames. Only a clean, nonempty save at this job’s own
path qualifies. CPU sessions, already warm workers, legacy scripts and
unfinished saves skip this step. Asset and animation tracks remain editable.

A cold worker can still disagree about the saved scene. Crimson retains
bounded checkpoint reloads, checks suspect blank frames on CPU and resumes
only at a verified frame boundary. It stays on this machine. The remaining
time estimate uses Baku’s steady frame timing when available. For short
drafts, worker startup can take longer than rendering the individual frames.

The following templates continue to accept their original parameters.

| Template | Scene | `image_path` |
| --- | --- | --- |
| `product_turntable.js` | Obsidian monolith, glowing accent ring, orbiting camera | Set into the monolith's face |
| `title_monolith.js` | Extruded 3D headline, brand rim light, reflective floor, push-in | Dimmed backdrop |
| `device_showcase.js` | Aluminium display slab, hero tilt and dolly | The screen; without one, a brand interface |

`titles/` holds the cinematic titles, which are built with `stage.js` like the worlds: `gold.js` (gold letters in black
rock, a light passes), `molten.js` (hot metal runs into the letters) and `fog.js` (letters cut out of a wall, light behind).

## Script file

The runner writes one file: a `PARAMS` line, then the template source unchanged.

```js
const PARAMS = {"headline":"Crimson by DXD","subheadline":"Powered by Blood","droplet":true,"primary_color":"#ff2e4c","accent_color":"#f4f4f8","bg_color":"#0b0b10","image_path":"","width":1920,"height":1080,"fps":30,"frames":90,"samples":32};
```

Every key is optional. Missing or `null` keys use the values above, except that `headline` and `subheadline`
default to empty (`title_monolith` then sets `Crimson by DXD`). `droplet` puts a drop in the primary colour after the
second line. It is off by default. `image_path` must be absolute. A missing file fails the run. When Baku reports
`gpu.enabled` as `false` in `session.info`, Crimson sends `card: false` and the runtime uses the CPU.

## Commands

Run in this order. Use absolute paths. The first command starts the session's daemon by itself.

```sh
ba --session crimson-test session.reset --width 1920 --height 1080 --fps 30 --samples 32
ba --session crimson-test script.run --path /abs/scene.js
ba --session crimson-test render.frame --frame 1 --path /abs/still.png --attach none
ba --session crimson-test render.sequence --out_dir /abs/frames --frame_start 1 --frame_end 90 --encode_mp4 /abs/shot.mp4
ba --session crimson-test session.save --path /abs/shot.blend
ba --session crimson-test session.shutdown
```

- `session.shutdown` stops the daemon
  and discards unsaved work; it exits 3 (`NOT_FOUND`) when the session is not running, which is safe to ignore.
  `ba session.list` shows what is still running.
- Flags use underscores, as in `--out_dir` and `--encode_mp4`. `--encode_mp4` takes a path, not a boolean.
- `script.run` takes `--path FILE` or `--code SOURCE`, never both.
- `render.frame` and `render.sequence` use the resolution and samples the template set; `--width`, `--height` and
  `--samples` override them for one call. The MP4 uses the scene's frame rate unless `--fps` is given.
- `render.sequence` writes `frame_0001.png`, `frame_0002.png`, … and overwrites earlier ones. A shorter re-render
  leaves the old extra frames behind, so clear `--out_dir` first if you read the PNGs.
- `render.frame`, `render.sequence` and `session.save` overwrite existing files.
- Use one session per render running at the same time. An idle session keeps the last scene until `session.reset`.

## Output

Success: exit 0 and one JSON object on **stdout**, with no `ok` field.

| Command | Read |
| --- | --- |
| `script.run` | `result` = `{"template","objects","frames","camera"}` |
| `render.frame` | `path`, `width`, `height`, `stats.is_blank` |
| `render.sequence` | `video_path`, `frames_rendered`, `blank_frames` (only when there are some) |
| `session.save` | `path`, `bytes` |
| `session.shutdown` | `bye`, `exited` |

Failure: non-zero exit (1 when the command fails, 2 for a bad command or
parameter, 3 when `session.shutdown` finds no session), nothing on stdout, and
one JSON object on **stderr**:
`{"ok":false,"error":{"code":"SCRIPT_ERROR","message":"…","fix_hint":"…","retryable":false}}`.
A failed `script.run` rolls the scene back.

`tests/test_bridges.py` runs these commands against all templates and titles.
To exercise the CPU path for the original templates, titles and worlds on a
machine with a busy or unavailable GPU, run
`CRIMSON_TEST_BAKU_CPU=1 python3 tests/test_bridges.py BakuBridgeTest -v`.
