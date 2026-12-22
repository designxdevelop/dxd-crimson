# DXD Crimson — Architecture & Contracts

Open-source DXD marketing & video creation engine written in **Blood (`blood-lang.org` v0.0.19)**, orchestrating **OpenCode**, **Google Gemini** (Image Gen / Veo / Creative Director), **Baku** (headless Blender 5.3 + Psychoscript), **Blender 5.1+**, **DaVinci Resolve 21+**, and **FFmpeg**.

## Workspace Layout

Runtime project data lives under `<cwd>/.crimson/projects/<project_id>/` (or `$CRIMSON_HOME/projects/<project_id>/`):

```
.crimson/projects/<id>/
├── project.json
├── assets/         # Generated Gemini images, Veo videos, audio, LUTs, user media
├── renders/        # Per-shot rendered PNG/MP4, Baku .blend files, contact sheets
├── exports/        # Final master MP4, FCPXML 1.11, EDL, platform variants (16:9, 9:16, 1:1)
└── logs/           # Structured job logs
```

## Canonical `project.json` Schema

```json
{
  "id": "launch-reel-01",
  "name": "DXD Launch Reel",
  "brief": "15-second launch video for DXD...",
  "brand": {
    "name": "DXD",
    "primary_color": "#ff2e4c",
    "accent_color": "#f4f4f8",
    "bg_color": "#0b0b10",
    "tagline": "Design x Develop"
  },
  "format": {
    "width": 1920,
    "height": 1080,
    "fps": 30,
    "aspect": "16:9"
  },
  "provider": {
    "active": "gemini",
    "gemini_image_model": "gemini-2.5-flash-image",
    "gemini_text_model": "gemini-2.5-flash",
    "gemini_video_model": "veo-3.0-generate-preview",
    "opencode_model": "anthropic/claude-sonnet-5-6"
  },
  "audio_track": "",
  "shots": [
    {
      "id": "shot-01",
      "name": "Hero Reveal",
      "kind": "baku_3d",
      "duration_ms": 3000,
      "prompt": "Sleek obsidian product monolith with crimson rim light...",
      "headline": "MEET CRIMSON",
      "subheadline": "Code-driven cinema for DXD",
      "template": "product_turntable",
      "script_path": "",
      "blend_path": "",
      "image_path": "",
      "video_path": "",
      "transition": "crossfade",
      "transition_ms": 350,
      "camera_motion": "zoom_in",
      "status": "draft",
      "last_error": ""
    }
  ],
  "exports": {
    "master_mp4": "",
    "fcpxml_path": "",
    "edl_path": "",
    "contact_sheet": ""
  },
  "updated_at_ms": 0
}
```

### Supported Shot `kind` Values
- `gemini_image` — Google Gemini image gen -> animated still via FFmpeg camera motion (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`)
- `gemini_veo` — Google Gemini Veo motion clip (text-to-video or image-to-video from `image_path`)
- `baku_3d` — Headless Blender 5.3 render via Baku (`ba`) using `bridges/baku/<template>.js` or custom `script_path`
- `blender_3d` — Full Blender 5.1+ headless render via `bridges/blender/render_scene.py` or custom `blend_path`
- `title_card` — Fast kinetic marketing title card rendered directly via FFmpeg/Blender
- `media` — Existing local image/video clip imported onto the timeline

## Local Web Studio HTTP API (Served by Blood `pkg/http` on `127.0.0.1:4310`)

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
    "version": "0.1.0",
    "workspace": "/abs/path/.crimson",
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
      { "id": "gemini", "name": "Google Gemini (Image / Veo / Director)", "status": "ready" },
      { "id": "chatgpt_oauth", "name": "Login with ChatGPT (Planned — Disabled)", "status": "planned" }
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
- `POST /api/projects/:id/plan` -> body `{ "brief"?: string, "via"?: "gemini"|"opencode"|"template", "shot_count"?: number }` -> `200 { "ok": true, "project": Project, "timeline": TimelineSummary, "log": "..." }`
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

## Native MCP Tools (`crimson mcp`)
1. `crimson_doctor`
2. `crimson_list_projects`
3. `crimson_create_project`
4. `crimson_get_project`
5. `crimson_add_shot`
6. `crimson_generate_storyboard`
7. `crimson_generate_image`
8. `crimson_generate_video`
9. `crimson_render_baku`
10. `crimson_render_blender`
11. `crimson_assemble_video`
12. `crimson_resolve_export`

## Bridge Contracts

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
- `bridges/baku/device_showcase.js` — Sleek chamfered 3D display slab framed in dark anodized aluminum; loads `PARAMS.image_path` (if provided) onto the emissive screen material (else procedural brand UI shader), with smooth hero tilt & dolly.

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
