# Baku templates

Psychoscript scenes for Baku (headless Blender 5.3). Verified on `ba 0.6.1 (6f66abc 2026-12-13)`.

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
second line; it is off by default. `image_path` must be absolute; a missing file fails the run. `card` is `false` where
Blender has no graphics card to use (`gpu.enabled` of `session.info`): then Cycles renders on the processor.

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

- **There is no `session.close` in 0.6.1.** It exits 2 with `UNKNOWN_COMMAND`. `session.shutdown` stops the daemon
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
