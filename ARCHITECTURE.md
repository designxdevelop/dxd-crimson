# How Crimson is built

One program written in [Blood](https://blood-lang.org/) 0.0.19 is the editor, the command line, the MCP server and the browser version. Everything it cannot do itself runs in another process: FFmpeg, Chrome, Blender, Baku, DaVinci Resolve, OpenCode, and `curl` for Gemini.

| File | What it does |
| --- | --- |
| `src/main.blood` | The command line |
| `src/desktop.blood`, `src/desktop_view.blood` | The editor: its state and every change to it, and how it is drawn. Nothing in here waits |
| `src/jobs.blood` | Slow work. `crimson job` is a second copy of the program that gets a project on stdin, makes files and reports on stdout. Only the editor saves the project |
| `src/player.blood`, `native/crimson_av.m` | Playback, film strips and wave forms through AVFoundation, and the text view for prompts |
| `src/edit.blood` | Trim, split, reorder, undo, and the fields an agent may change |
| `src/model.blood`, `src/store.blood`, `src/timing.blood` | The project, its file, exact frames and timecode |
| `src/storyboard.blood` | Reads a site, asks Gemini for a plan in beats, and turns it into clips, voice lines and music |
| `src/website.blood`, `bridges/web/` | Films pages and moving type in Chrome |
| `src/audio.blood` | Voices and music: ducking, cue points, and cutting a track so its drop lands on the cut |
| `src/ffmpeg.blood` | Stills with camera moves, punch and flash, the export, contact sheets |
| `src/gemini.blood` | Every call to Google |
| `src/baku.blood`, `src/blender.blood`, `src/resolve.blood`, `src/opencode.blood` | The other apps |
| `src/mcp.blood`, `src/server.blood` | MCP over stdio, and the browser version on `127.0.0.1` |
| `src/update.blood` | Keeps an installed app current |

## How a clip gets made

1. A clip stores what it should show. `shot_render_key` in `src/model.blood` hashes everything that changes its picture, and the clip keeps the key of what was last made. A different key means it is out of date.
2. The editor makes free clips again by itself shortly after a change. Anything that costs money waits for a click and shows its price.
3. An export first makes what is missing, then joins the clips with FFmpeg. Length and place on the timeline need no new render.

Pictures and sound from Gemini have keys of their own, so a new camera move over a picture never pays for the picture again.

## Filming a page

`bridges/web/record.py` starts a headless Chrome with an empty profile and speaks its debugging protocol over pipes. It puts a clock of its own under the page, so animation advances by exactly one frame per picture however long a picture takes. It declines cookie banners and hides chat bubbles, then pipes frames to FFmpeg.

`fly`, `wall` and moving titles are drawn by `bridges/web/scene.html`, filmed the same way. The pages in them are photographed first.

## Music on the beat

A storyboard counts in beats, so every cut falls on one. The music brief names a tempo and has a line for each cue:

```
128 BPM. Festival EDM, instrumental.
0:03.750 Drop: kick on every beat
0:15.000 Break: the kick drops out
0:26.250 Final hit: one impact, then echo
```

The model keeps the tempo exactly but not always the lengths. `src/audio.blood` finds the beats and the loud parts in what came back and cuts the track into pieces that put each cue where the video needs it. A cue is called what stands before its colon.

## Updates

An installed app asks GitHub for the newest release at start and once a day. The download is unpacked into `~/Library/Caches/com.designxdevelop.crimson/update` and kept only if `codesign` finds the identifier and team of Design X Develop and `spctl` finds Apple's notarization. It goes in when you restart from the message, or when the app closes, by two renames that are undone if the second fails. An app signed by anyone else never asks.

To publish a version:

1. Change `VERSION` in `src/update.blood`, and the same number in `package.blood` and `macos/Info.plist`.
2. `./scripts/build-macos-app.sh` builds and signs `dist/Crimson.app`.
3. `./scripts/notarize.sh` sends it to Apple with the account signed in to Xcode, waits, and staples the ticket. A few minutes.
4. `ditto -c -k --norsrc --keepParent dist/Crimson.app Crimson-macOS-arm64.zip`, then attach that file to a GitHub release tagged `v<version>`. Its name must stay the same.

## Where projects live

The installed app and its command line use `~/Movies/Crimson/projects/<project_id>/`. From a checkout it is `.crimson/projects/<project_id>/`. `$CRIMSON_HOME` or `--workspace` picks another place.

```
projects/<id>/
├── project.json
├── assets/         # AI pictures, voices, music, logos
├── renders/        # Every made clip, and the .blend files of 3D ones
├── exports/        # MP4, FCPXML 1.11, EDL, contact sheet, other shapes (9:16, 1:1)
└── logs/
```

## `project.json`

Paths are absolute. A path that begins with `assets/` or `renders/` is read from the project's own folder, so a project can travel: see `examples/`. Fields with a default can be left out; `src/model.blood` has them all.

```json
{
  "id": "launch",
  "name": "Launch reel",
  "brief": "A 20 second launch video for https://example.com",
  "brand": { "name": "Example", "tagline": "", "primary_color": "#ff2e4c", "accent_color": "#f4f4f8", "bg_color": "#0b0b10", "font": "" },
  "format": { "width": 1920, "height": 1080, "fps": 30, "aspect": "16:9" },
  "shots": [
    {
      "id": "shot-01",
      "name": "Homepage",
      "kind": "website",
      "duration_ms": 1875,
      "prompt": "https://example.com",
      "camera_motion": "fly",
      "transition": "cut"
    },
    {
      "id": "shot-02",
      "name": "Promise",
      "kind": "title_card",
      "duration_ms": 938,
      "headline": "Code you own",
      "template": "slam"
    }
  ],
  "audio_clips": [
    { "id": "audio-01", "track": "voice", "prompt": "Watch this.", "voice": "Puck", "style": "deadpan", "start_ms": 0 },
    { "id": "audio-02", "track": "music", "prompt": "128 BPM. Festival EDM, instrumental.\n0:01.875 Drop: kick on every beat", "volume": 70 }
  ]
}
```

### `kind`, what a clip is

- `website`: real pages. `prompt` is the address. `camera_motion` is `static`, `fly`, or `wall` with several addresses; anything else scrolls
- `title_card`: type. `template` is `title_card` (still), `slam`, `stack`, `rows` or `quote`; `title_accent`, `slam_accent` and so on put the brand's color behind it. A logo in `image_path` makes it an end card
- `baku_3d`: Baku, with `bridges/baku/<template>.js` or a script of your own in `script_path`
- `blender_3d`: Blender, with `bridges/blender/render_scene.py` or your own `blend_path`
- `gemini_image`: an AI picture with a camera move (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`)
- `gemini_veo`: AI video, from `prompt` and an optional first frame in `image_path`
- `media`: a picture or video you imported

### `transition`, how a clip comes in

`cut`, `punch` (lands too large and snaps to size) or `flash`. Moving pages and moving type land by themselves, and footage always cuts.

## The browser version (`crimson studio`, `127.0.0.1:4310`)

It binds to this Mac only, checks `Host` and `Origin`, takes only JSON for changes, serves media sandboxed, and runs one render at a time.

Static UI files:
- `GET /` -> `web/index.html`
- `GET /styles.css` -> `web/styles.css`
- `GET /app.js` -> `web/app.js`

JSON API:
- `GET /api/health` ->
  ```json
  {
    "ok": true,
    "name": "dxd-crimson",
    "version": "0.2.1",
    "workspace": "/abs/path",
    "tools": {
      "blood": { "available": true, "path": "...", "detail": "..." },
      "opencode": { "available": true, "path": "...", "detail": "..." },
      "baku": { "available": true, "path": "...", "detail": "..." },
      "blender": { "available": true, "path": "...", "detail": "..." },
      "resolve": { "available": true, "path": "...", "detail": "..." },
      "ffmpeg": { "available": true, "path": "...", "detail": "..." },
      "gemini_configured": false
    },
    "providers": [
      { "id": "gemini", "name": "Google Gemini", "status": "ready" }
    ]
  }
  ```
- `GET /api/projects` -> `{ "projects": [ { "id", "name", "brief", "shot_count", "aspect", "fps", "master_mp4", "updated_at_ms" } ] }`
- `POST /api/projects` -> body `{ "id"?: string, "name": string, "brief"?: string, "aspect"?: "16:9"|"9:16"|"1:1", "fps"?: number, "brand_name"?: string, "primary_color"?: string }` -> `201 { "project": Project, "timeline": TimelineSummary }`
- `GET /api/projects/:id` -> `200 { "project": Project, "timeline": TimelineSummary }`
- `PUT /api/projects/:id` -> body `Project` -> `200 { "project": Project, "timeline": TimelineSummary }`
- `DELETE /api/projects/:id` -> `200 { "deleted": true, "id": "..." }`
- `POST /api/projects/:id/shots` -> body `ShotInput` -> `201 { "project": Project, "timeline": TimelineSummary }`
- `PUT /api/projects/:id/shots/:shot_id` -> body `ShotInput` -> `200 { "project": Project, "timeline": TimelineSummary }`
- `DELETE /api/projects/:id/shots/:shot_id` -> `200 { "project": Project, "timeline": TimelineSummary }`
- `POST /api/projects/:id/plan` -> body `{ "brief"?: string, "via"?: "gemini"|"opencode"|"template", "shot_count"?: number }` (0 lets the planner decide) -> `200 { "ok": true, "project": Project, "timeline": TimelineSummary, "log": "..." }`
- `POST /api/projects/:id/shots/:shot_id/render` -> body `{ "preview"?: boolean }` -> `200 { "ok": boolean, "project": Project, "timeline": TimelineSummary, "output_path": "...", "log": "..." }`
- `POST /api/projects/:id/render-all` -> body `{ "preview"?: boolean }` -> `200 { "ok": boolean, "project": Project, "timeline": TimelineSummary, "master_mp4": "...", "fcpxml_path": "...", "edl_path": "...", "log": "..." }`
- `POST /api/projects/:id/assemble` -> body `{ "aspect"?: "16:9"|"9:16"|"1:1" }` -> `200 { "ok": boolean, "project": Project, "master_mp4": "...", "contact_sheet": "...", "log": "..." }`
- `POST /api/projects/:id/resolve/sync` -> body `{ "mode"?: "fcpxml"|"sync"|"render", "lut"?: string }` -> `200 { "ok": boolean, "fcpxml_path": "...", "edl_path": "...", "resolve_connected": boolean, "log": "..." }`
- `POST /api/projects/:id/opencode` -> body `{ "prompt": string, "model"?: string }` -> `200 { "ok": boolean, "output": "...", "log": "..." }`
- `GET /api/projects/:id/media/:bucket/:filename` -> streams file from `assets/`, `renders/`, or `exports/` (`bucket` MUST be one of `assets`, `renders`, `exports`; strict filename validation rejects `/`, `..`, NUL).

### `TimelineSummary` Object (Computed in Blood via `pkg/timeline`)
```json
{
  "fps": 30,
  "total_ms": 9000,
  "total_frames": 270,
  "timecode": "00:00:09:00",
  "shots": [
    {
      "id": "shot-01",
      "start_ms": 0,
      "end_ms": 3000,
      "start_frame": 0,
      "end_frame": 90,
      "frames": 90,
      "start_tc": "00:00:00:00",
      "end_tc": "00:00:03:00"
    }
  ]
}
```

## MCP (`crimson mcp`)

JSON-RPC 2.0 over stdio, with 16 tools: `crimson_doctor`, `crimson_list_projects`, `crimson_create_project`, `crimson_get_project`, `crimson_generate_storyboard`, `crimson_add_shot`, `crimson_edit_clip`, `crimson_make_clip`, `crimson_add_voiceover`, `crimson_add_music`, `crimson_generate_image`, `crimson_generate_video`, `crimson_render_baku`, `crimson_render_blender`, `crimson_assemble_video` and `crimson_resolve_export`. Projects are also resources at `crimson://projects/<id>`. [The skill](.opencode/skills/crimson-video/SKILL.md) has their arguments.

The Director is OpenCode with the agent in `.opencode/agents/director.md` and these tools. It never gets an OpenAI model.

## The bridges to other apps

### 1. Baku Psychoscript Templates (`bridges/baku/*.js`)
Blood prepends `const PARAMS = <json>;\n` to the template source and executes it inside a warm Baku (`ba`) Blender 5.3 session (`session.reset` -> `script.run` -> `render.frame` / `render.sequence`).
Each template MUST:
- Use Blender 5.3 Psychoscript globals (`D`, `C`, `bpy`, `Vector`, `Euler`, `Matrix`) — NO Python, NO filesystem writes outside Baku rules.
- Support `PARAMS`:
  - `headline` (string), `subheadline` (string)
  - `primary_color` (hex `#rrggbb`), `accent_color` (hex), `bg_color` (hex)
  - `image_path` (optional string path to PNG/JPG texture)
  - `width` (int), `height` (int), `fps` (int), `frames` (int), `samples` (int)
- Configure scene resolution, fps, `frame_start = 1`, `frame_end = PARAMS.frames`, camera, lighting, materials (using Blender 5.x Principled BSDF socket names!), and keyframe animation using Blender 5.x action slot API (`fcurve_ensure_for_datablock`).
- Return a concise JSON-serializable summary object `{ template, objects, frames, camera }`.

Templates:
- `bridges/baku/product_turntable.js` — Studio cyclorama, glossy obsidian/metallic product hero monolith + glowing accent ring + orbital 3D camera animation.
- `bridges/baku/title_monolith.js` — Extruded 3D typography (`headline` + `subheadline`) with dramatic crimson/brand rim lighting, reflective dark floor, and cinematic push-in camera move.
- `bridges/baku/device_showcase.js` — Sleek chamfered 3D display slab framed in dark anodized aluminum; loads `PARAMS.image_path` (if provided) onto the emissive screen material (without one, an interface in the brand's colors), with smooth hero tilt & dolly.

### 2. Blender 5.1+ Python Bridge (`bridges/blender/render_scene.py`)
Invoked as:
```sh
blender -b --factory-startup --python bridges/blender/render_scene.py -- \
  --config /path/to/config.json \
  --out /path/to/output.mp4 \
  --template product_hero \
  --save-blend /path/to/scene.blend
```
Or with an existing `.blend` file:
```sh
blender -b /path/to/existing.blend --python bridges/blender/render_scene.py -- \
  --config /path/to/config.json \
  --out /path/to/output.mp4 \
  --mode render_blend
```
Prints one final machine-readable JSON line prefixed with `CRIMSON_JSON:` containing `{ "ok": true, "out": "...", "blend": "...", "frames": N, "width": W, "height": H, "engine": "..." }`.

### 3. DaVinci Resolve Python Bridge (`bridges/resolve/resolve_bridge.py`)
Invoked via `/Applications/DaVinci Resolve/DaVinci Resolve.app/Contents/Applications/ResolvePython`:
```sh
ResolvePython bridges/resolve/resolve_bridge.py \
  --mode status|sync|render \
  --project-json /path/to/project.json \
  --fcpxml /path/to/timeline.fcpxml \
  [--lut /path/to/grade.cube] \
  [--render-out /path/to/deliver.mp4] \
  [--preset "H.264 Master"]
```
Always prints a clean JSON object on stdout:
`{ "ok": true, "connected": true|false, "version": "...", "project_name": "...", "timeline_name": "...", "clips_imported": N, "render_job_id": "...", "message": "..." }`
and exits 0 for `status` (even if Resolve is closed) and graceful non-crash JSON with instructions if Resolve is not running or Free edition.
