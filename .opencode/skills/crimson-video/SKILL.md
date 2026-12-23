---
name: crimson-video
description: Create, edit, render and deliver DXD marketing videos with DXD Crimson. Use for storyboards, filmed web pages, moving titles, 3D shots, AI pictures and video, voiceovers, music, MP4 export, and DaVinci Resolve handoff through the crimson_* MCP tools or the crimson CLI.
---

# Crimson video

Crimson keeps each video as a project: a `project.json` plus `assets/`, `renders/`, `exports/` and `logs/` under `.crimson/projects/<project_id>/` (or `$CRIMSON_HOME/projects/<project_id>/`). The app, the MCP tools, the CLI and the Web Studio all work on those same files. The Mac app keeps its projects in `~/Movies/Crimson/projects/`.

## Usual order

1. `crimson_doctor`: see which engines are installed and whether Gemini has a key.
2. `crimson_create_project`, or `crimson_list_projects` then `crimson_get_project`.
3. `crimson_generate_storyboard`: one sentence with a web address in it is enough for a whole plan with shots, voice and music. Or `crimson_add_shot` once per shot.
4. `crimson_make_clip` for each clip. `crimson render <project_id>` makes everything that is missing or out of date, sound included, and exports.
5. `crimson_assemble_video`: master MP4 and contact sheet.
6. `crimson_resolve_export`: FCPXML and EDL, with an optional live sync.

## MCP tools

OpenCode adds the server name in front of each tool, so `crimson_doctor` is listed as `crimson_crimson_doctor`. Required arguments are in bold.

| Tool | Arguments | Result |
| --- | --- | --- |
| `crimson_doctor` | none | Tool versions, paths and provider status |
| `crimson_list_projects` | none | Every project in the workspace |
| `crimson_create_project` | **name**, id, brief, aspect (`16:9`, `9:16`, `1:1`, `4k`), fps, brand_name, primary_color | A new project |
| `crimson_get_project` | **project_id** | The project, with exact frames and timecodes |
| `crimson_add_shot` | **project_id**, **name**, **kind**, duration_ms, prompt, headline, subheadline, template, camera_motion, transition, image_path, video_path, blend_path | One shot added at the end |
| `crimson_edit_clip` | **project_id**, **clip_id**, set, position, delete | One shot or sound changed, moved or deleted |
| `crimson_make_clip` | **project_id**, **clip_id**, preview | That clip filmed, rendered or generated |
| `crimson_generate_storyboard` | **project_id**, brief, shot_count | Shots, voice lines and a music brief. They replace the current ones |
| `crimson_generate_image` | **project_id**, **prompt**, filename, model, aspect | A Gemini still in `assets/` |
| `crimson_generate_video` | **project_id**, **prompt**, filename, image_path, model, aspect, duration_ms | 3 to 15 seconds of AI video. `image_path` becomes its first frame |
| `crimson_add_voiceover` | **project_id**, **text**, voice, style, start_ms, volume | A spoken line on the voice track |
| `crimson_add_music` | **project_id**, **prompt**, start_ms, volume | An instrumental on the music track |
| `crimson_render_baku` | **project_id**, **shot_id**, preview | A Baku render and a reusable `.blend` |
| `crimson_render_blender` | **project_id**, **shot_id**, preview | A render from stock Blender |
| `crimson_assemble_video` | **project_id**, aspect | Master MP4 and contact sheet |
| `crimson_resolve_export` | **project_id**, mode (`fcpxml`, `sync`, `render`), lut | FCPXML 1.11, EDL, and the Resolve result |

`crimson_render_baku` and `crimson_render_blender` set the shot's `kind` to their own engine first.

## Changing a clip that exists

`crimson_edit_clip` changes one shot (`shot-03`) or sound (`audio-02`). `set` holds only the fields that change, under the names `crimson_get_project` shows. A clip whose words, prompt or voice changed has to be made again: `crimson_make_clip`. A new length, place or volume needs nothing.

Don't edit `project.json` by hand while the app is open or a render is running: both save the whole project. For what no tool covers, such as the brand or the format, close them first. `format.aspect` goes with its size: 1920x1080, 1080x1920 or 1080x1080.

### Values

- `kind`: `website`, `title_card`, `baku_3d`, `blender_3d`, `gemini_image`, `gemini_veo`, `media`
- `prompt` of a `website`: the address. Several addresses with spaces between them make a wall
- `camera_motion` of a `website`: `static` holds the top of the page, `fly` swings it in, `wall` is a tilted wall of pages, anything else scrolls
- `camera_motion` of an AI picture: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`
- `template` of a `title_card`: `title_card` stands still, `slam` throws one word after the other, `stack` builds a sentence line by line, `rows` runs words past each other, `quote` lights up word by word. `title_accent`, `slam_accent` and so on put the brand color behind them
- `template` of a `baku_3d`: `product_turntable`, `title_monolith`, `device_showcase`. The screen of `device_showcase` shows the picture in `image_path`, or the page whose address is in `prompt`
- `template` of a `blender_3d`: `product_hero`, `title_card`, `image_card_3d`
- `transition`, how a shot comes in: `cut`, `punch` (lands too large and snaps to size), `flash`

### Voice and music

- `prompt` of a voice is spoken word for word. `style` directs it like an actor: who this is, attitude, pace, one habit. A key makes ten lines a minute; Crimson waits when there are more.
- The brief of a piece of music names the tempo ("128 BPM"), and changes get lines of their own that begin with their time in the video: `0:03.750 Drop: kick on every beat`, `0:26.250 Final hit: one impact, then echo`. The track is cut so that its drop and its last hit land there, and pictures pump on its beat.

## CLI

Run it as `./bin/crimson` from the repository. `crimson --help` is the authority if this list and the binary disagree.

```sh
crimson doctor [--json]
crimson app
crimson studio [--port 4310] [--open]
crimson mcp
crimson providers

crimson init "Launch Reel" [--id ID] [--brief TEXT] [--aspect 16:9|9:16|1:1] [--fps 30] [--brand DXD] [--color "#ff2e4c"]
crimson list [--json]
crimson show <project_id> [--json]
crimson plan <project_id> [--brief TEXT] [--shots 12] [--template]
crimson shot add <project_id> --name NAME --kind KIND [--duration-ms 3000] [--prompt TEXT] [--headline TEXT] [--template NAME]

crimson render <project_id> [--shot ID] [--preview]
crimson gemini image --prompt TEXT --out FILE [--model MODEL] [--aspect 16:9]
crimson gemini video --prompt TEXT --out FILE [--image FILE] [--seconds 5] [--model MODEL] [--aspect 16:9]
crimson audio voice <project_id> --text TEXT [--voice Kore] [--style "warm, unhurried"] [--at MS] [--volume 100]
crimson audio music <project_id> --prompt TEXT [--at MS] [--volume 70]
crimson audio import <project_id> --file FILE [--track music|voice] [--at MS] [--volume 100]
crimson audio remove <project_id> <audio_id>
crimson audio voices
crimson baku run <project_id> <shot_id> [--preview]
crimson blender render <project_id> <shot_id> [--preview]
crimson blender open <blend_file>
crimson assemble <project_id> [--aspect 16:9|9:16|1:1]
crimson resolve export <project_id>
crimson resolve sync <project_id> [--mode sync|render|fcpxml] [--lut FILE]
crimson opencode direct <project_id> --prompt TEXT [--model MODEL]
```

`crimson plan --template` writes the starter storyboard offline, with no Gemini key.

## Baku and Psychoscript

Baku (`ba`) runs a warm, headless Blender 5.3 that you drive with JavaScript. Try a built-in template first. Write a custom script when no template gives the shot you want.

1. Prototype with the `baku` MCP server. OpenCode groups its tools under Code Mode as `tools.baku.<tool>`, with dots in Baku names written as underscores: `session_reset`, `script_run`, `render_frame`, `render_sequence`, `session_save`.
2. Start with `session_reset` at the project's width, height and fps. Use a session name of your own, such as `launch-reel-shot-02`.
3. Build the scene with `script_run`, then look at a `render_frame` still from the start, middle and end.
4. Save the script as `.crimson/projects/<project_id>/assets/<shot_id>.js`, set the shot's `script_path` to its absolute path, and render with `crimson_render_baku`.
5. Close only your own session, with `session_shutdown`.

Crimson puts `const PARAMS = {...};` in front of the script, so the saved file must not declare `PARAMS`. It holds `headline`, `subheadline`, `primary_color`, `accent_color`, `bg_color`, `image_path`, `width`, `height`, `fps`, `frames` and `samples`.

The script must:

- use the globals `D`, `C`, `bpy`, `Vector`, `Euler` and `Matrix`. It is JavaScript, not Python;
- set the resolution, fps, `frame_start = 1` and `frame_end = PARAMS.frames`;
- have a camera, lights, and at least one animated property;
- return `{ template, objects, frames, camera }`.

Blender 5 details that break older snippets:

- Find sockets by name: `inputs.get('Emission Color')`, `'Emission Strength'`, `'Specular IOR Level'`, `'Subsurface Weight'`.
- Make keys with `action.fcurve_ensure_for_datablock(ob, 'location', { index: 2 })`. Actions no longer have `.fcurves`.
- Vectors have no operators: use `v.add(u)` and `v.mul(2)`, not `v + u` or `v * 2`.
- `matrix_world` is stale after a transform until `C.view_layer.update()`.

Run `ba --help` for the full reference, and `ba describe <command>` for one command.

## Resolve handoff

`crimson_resolve_export` always writes `exports/*.fcpxml` (FCPXML 1.11) and `exports/*.edl` (CMX 3600). The mode decides what happens next:

| Mode | Effect |
| --- | --- |
| `fcpxml` | Files only. Resolve doesn't need to be open |
| `sync` | Imports the timeline and clips into the running Resolve, with an optional `.cube` LUT |
| `render` | Syncs, then renders in Resolve |

Live sync needs DaVinci Resolve Studio, open, with external scripting set to Local in Preferences > System > General. Read `resolve_connected` in the result: when it is `false`, nothing was synced. Give the user the FCPXML path and tell them to import it with File > Import > Timeline.

Render the shots before you export. A shot with no render has no clip to link, so it leaves a gap in the timeline.

## When something fails

- **The MCP tools show the wrong workspace or no Gemini key**: OpenCode's background service starts `crimson mcp` with the service's own environment, not your shell's. Export `CRIMSON_HOME` and `GEMINI_API_KEY`, then run OpenCode with `--standalone`.
- **Gemini key missing**: save it in the app under Settings, or set `GEMINI_API_KEY` in the environment that starts Crimson. Web pages, titles, 3D and media work without it.
- **A web page does not film**: that needs Google Chrome. Without it `slam`, `stack` and `rows` become still cards.
- **A shot has `status: "error"`**: read its `last_error`, fix the cause, and render that shot again.
- **Titles**: still ones are set with macOS CoreText (`bridges/title_card/render_card.js`), moving ones are filmed in Chrome (`bridges/web/scene.html`). For extruded 3D typography, use `baku_3d` (`title_monolith`) or `blender_3d` (`title_card`).
- **A Baku error**: it returns `code`, `message` and `fix_hint`. Apply the hint before you change anything else.
- **Models**: use Anthropic or Google. Crimson refuses OpenAI models.
