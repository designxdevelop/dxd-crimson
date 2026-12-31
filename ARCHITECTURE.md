# How Crimson is built

One [Blood](https://blood-lang.org/) 0.0.28 program runs the native desktop editor, command line, MCP server and optional local automation API. On a Mac it calls Objective-C for AppKit, ScreenCaptureKit, AVFoundation and the Core Image compositor, [elsewhere](#linux-and-windows) a part of its own in C. Other processes include FFmpeg, Chrome, Blender, Baku, DaVinci Resolve, OpenCode and provider clients.

| File | What it does |
| --- | --- |
| `src/main.blood` | The command line |
| `src/film_data.blood`, `src/film_direct.blood`, `src/film_checks.blood`, `src/film_command.blood` | Project-wide sets and cast, per-shot blocking and effects, continuity at cuts, strict sequence edits and the CLI/MCP sample |
| `src/film_ui.blood`, `src/film_ui_view.blood` | The Film inspector and transactional native edits |
| `src/bloodshot.blood`, `bridges/bloodshot/crimson_studio.blood` | Resolve the referenced designs into data for the bundled Film renderer. `src/studio_host.blood` launches the native process and reports GPU selection. Studio and character takes share preview, export and recovery. |
| `src/film_code.blood`, `scripts/crimson-film-code.py` | Explicit local CLI for trusted native source. It can import the resulting movie as normal media. There is no project or MCP code execution path. |
| `src/desktop.blood`, `src/desktop_view.blood` | The editor: its state and every change to it, and how it is drawn. Nothing in here waits |
| `src/jobs.blood` | Slow work. `crimson job` is a second copy of the program that gets a project on stdin, makes files and reports on stdout. Only the editor saves the project |
| `src/player.blood`, `native/crimson_av.m` | Playback, film strips and wave forms through AVFoundation, and the text view for prompts |
| `src/edit.blood` | Trim, split, reorder, undo, and the fields an agent may change |
| `src/beat_detection.blood`, `src/beat_cuts.blood`, `src/beat_commands.blood` | Offline onset detection (pure-Blood `audio.decode_wav` + `PolyphaseResampler` for WAV stems, FFmpeg fallback for compressed formats), score timing and the shared frame plan for the editor, CLI and MCP |
| `src/beat_panel.blood`, `src/beat_view.blood` | Temporary beat guides, cut review, optional snapping and one undoable edit |
| `src/speed_ramp.blood`, `src/effect_presets.blood`, `src/reframe.blood`, `src/music_arrange.blood` | 2.4 multi-point speed ramps (using Blood's `motion` package), copy-on-apply effect presets, saliency smart reframing (pure-Blood `image` decode/resize for stills), song sections and linked loops |
| `src/tracking.blood`, `src/masking.blood`, `src/color_grade.blood`, `src/graphics_v25.blood`, `src/audio_mixer.blood` | 2.5 2D NCC tracking, masks and Vision/pure-Blood multi-cue background segmentation (`image` PNG mattes for stills), linear-light color grading, shot matching and `.cube` LUTs (`color` + `image`), expanded templates, and pure-Blood 5-bus mixer/stems (`audio`) |
| `src/compositor_blood.blood`, `native/crimson_blood.h` | Shared pure-Blood `@export("crimson_blood_*")` C-ABI engine (transition easing, keyframe easing, speed-curve integration, SWAR `.cube` LUT loading, Rec.2020 <-> sRGB primary grade + tetrahedral 3D LUT, hex parsing, Rec.2020-aware luma key, chroma key with despill, and transition row compositing) called unconditionally by macOS (`native/*.m`) and Linux/Windows (`native/port/*.c`, multi-threaded via `parallel()`). |
| `src/creative_commands.blood`, `src/shot_tabs_view.blood`, `src/mixer_ui.blood`, `bridges/matte/` | Unified CLI/MCP dispatch for 2.4/2.5 (`save_edit_group`), cohesive `Clip \| Timing \| Look \| Frame` inspector tabs, `Mixer` sheet, focused `Templates` sheet and macOS Vision matte bridge |
| `src/playback_runs.blood` | The player and exporter decode unchanged, consecutive pieces of a take together to preserve camera timing |
| `src/timeline.blood` | Where everything lies on the timeline, and what a hand does to it there |
| `src/takes.blood` | Every version of a clip that was made. A take is the clip as it was then |
| `src/words.blood`, `src/words_panel.blood`, `bridges/speech/` | Local transcription and text-based edits. Apple Speech on macOS 26 or later, with a local Whisper listener for other systems and missing speech assets |
| `src/layers.blood` | What lies over the video, as the timeline sees it |
| `src/tools.blood` | Checks for existing tools and installs missing ones from pinned downloads. Verifies the SHA-256 of each download before use |
| `scripts/build-ffmpeg.sh`, `bridges/ffmpeg/` | FFmpeg and x264 from source, for the app |
| `src/which.blood` | Which video and which clip somebody means: by id, by name, by file, or the one open and selected in the editor, which it writes to `.open.json` in the workspace |
| `src/talk.blood` | The chat about one clip: what the model is told, the pictures it sees, and the changes it may make. Also opens Claude Code with that clip |
| `src/merge.blood` | Keeps both changes when the editor and an agent change a video at the same time |
| `src/turn.blood` | Turning a clip into another kind, and what of its picture the new one keeps |
| `src/model.blood`, `src/store.blood`, `src/timing.blood` | The project, its file, exact frames and timecode |
| `src/storyboard.blood` | Optionally reads a site, asks the selected planner for a plan in beats and creates clips, voice lines and a music brief |
| `src/cast.blood` | The cast of a film: its pictures, first frames, what a film model is told, and which clips a change touches |
| `src/style.blood` | What the planner is told about calm, upbeat, cinematic and hype videos, and the check that keeps a calm one calm |
| `src/website.blood`, `bridges/web/` | Films pages and moving type in Chrome |
| `src/audio.blood` | Voices, music and sound files: ducking, cue points, pure-Blood WAV `bass_of` / `fit_music` / loudness normalization (`audio` package, FFmpeg fallback for compressed audio) |
| `src/effects.blood` | Sound effects from the Sound tool of a ChatGPT plan. It starts `codex app-server` and calls the tool there, without a model in between |
| `src/ffmpeg.blood` | Pure-Blood RIFF/WAVE probing (`probe_wav_blood`) in `probe_media`; FFmpeg fallback for compressed codecs, stills with camera moves, export and contact sheets |
| `src/providers.blood`, `src/catalog.blood`, `src/provider_settings.blood` | Provider selection, model discovery, direct writing and Director routes |
| `src/gemini.blood`, `src/openai.blood`, `src/zen_video.blood`, `src/zen_voice.blood` | Generated media |
| `src/documents.blood`, `native/crimson_documents.m` | Home, recent projects, menus, Finder and package access |
| `native/crimson_capture.m` | Window and display recording with optional sound |
| `src/panels.blood`, `src/tool_ui.blood`, `src/motion_ui.blood`, `src/export_ui.blood`, `src/canvas_ui.blood`, `src/providers_ui.blood`, `src/compare_ui.blood`, `src/workshop_ui.blood` | Native Motion, canvas, export, model, Compare takes and 1.5 Workshop sheets |
| `src/story.blood`, `src/edit_plan.blood`, `src/job_ledger.blood`, `src/text_edit.blood` | 1.5 story workspace, typed edit plans, persistent job ledger and text-based edits/transitions |
| `src/graphics.blood`, `src/continuity.blood`, `src/shorts.blood` | 1.5 graphics templates/presets, continuity and shot lists, highlights and vertical shorts |
| `src/checkpoints.blood`, `src/project_portability.blood`, `src/render_cache.blood` | 1.5 checkpoints, content-hash media/manifests/publish staging and the verified render cache |
| `src/commands15.blood`, `src/mcp15.blood` | 1.5 CLI and MCP dispatchers |
| `src/captions.blood`, `src/transcribe.blood` | Local subtitle files and optional Zen transcription |
| `src/delivery.blood`, `native/crimson_motion.m`, `native/crimson_render.m` | Output validation, layers, color conversion and rendering |
| `src/baku.blood`, `src/blender.blood`, `src/resolve.blood`, `src/opencode.blood` | The other apps |
| `src/mcp.blood`, `src/server.blood` | MCP over stdio, and the optional local automation API on `127.0.0.1` |
| `src/update.blood` | Keeps an installed app current |
| `src/platform.blood`, `native/port/` | What macOS, Linux and Windows do differently |
| `src/textbox.blood`, `src/menu.blood`, `src/secret.blood`, `src/recorder.blood`, `src/icons.blood` | Parts of the editor that the Mac brings along: the box for prompts, the menu, the field for API keys, the sheet for recordings, the icons |

## How a clip gets made

1. A clip stores what it should show. `shot_render_key` in `src/model.blood` hashes everything that changes its picture, and the clip keeps the key of what was last made. A different key means it is out of date.
2. Local clips can refresh in the background. Model choices apply to their own tasks. Existing generated assets can be reused across camera moves and export sizes. Provider rates vary.
3. The editor prepares missing media before export. The native compositor applies framing and [layers](docs/motion.md) at delivery size. FFmpeg handles audio and muxing. The silent Motion preview uses the same scene in SDR. SDR keeps its numbers from end to end: the compositor reads video with sRGB's curve, like photos and type, and writes it the same way. See [export settings](docs/exports.md).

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

## Linux and Windows

The editor, the command line and the agents' tools are the same program on all three. What `native/*.m` does with Apple's frameworks, `native/port/*.c` does on Linux and Windows, behind the same functions: `media.c`, `player.c`, `sound.c` and `strip.c` play and show the footage, `render.c`, `motion.c`, `type.c` and `color.c` put pictures together with the numbers of Core Image, `card.c` draws title cards. Footage is read and written by the `ffmpeg` program, type is set by HarfBuzz and FreeType. `desk.c` has the dialogs: the desktop portal or zenity on Linux, the system's own on Windows. `ask.c` keeps API keys in the desktop's keyring, or in a file that only its owner can read where there is none, and in the Credential Manager on Windows.

All desktop sheets, including Motion, Export, Canvas, AI providers, Compare takes and the 1.5 Workshop, are native Blood UI. `panel.c` is only the capture bridge for Linux and Windows; there is no browser UI or WebKit view in the desktop app. `capture.c` records the screen through the desktop portal and PipeWire under Wayland, else with ffmpeg. `src/realtime.blood` has OpenAI speak.

`.github/workflows/build.yml` builds and tests both. Linux is built on AlmaLinux 9, so the program runs wherever glibc is 2.34 or newer, and `tests/test_linux.sh` makes a video with the package on six systems. On Windows `tests/test_window.ps1` uses the window with the keyboard and the mouse, from a new project to closing it. `scripts/linux-build-deps.sh` and `scripts/windows-build-deps.ps1` get what a build needs, `scripts/package-linux.sh` makes the archive that `scripts/install.sh` installs, `scripts/package-windows.ps1` the one for `scripts/install.ps1`. `THIRD-PARTY-NOTICES.txt` lists the works of others in them. [docs/native-port.md](docs/native-port.md) explains how to build and test it all, and the rules by which its pictures equal the Mac's.

## Updates

An installed app asks GitHub for the newest release at start and once a day. The download is unpacked into `~/Library/Caches/com.designxdevelop.crimson/update` and kept only if `codesign` finds the identifier and team of Design X Develop and `spctl` finds Apple's notarization. It goes in when you restart from the message, or when the app closes, by two renames that are undone if the second fails. An app signed by anyone else never asks.

On Linux and Windows the archive has a file with an Ed25519 signature beside it, and nothing looks into an archive before that proves it to be ours. The public half of the key is in the program, but only in what GitHub builds for a release, so a Crimson you built yourself never asks. The new version waits in `.crimson-update` beside the app, once it has started there and said its version. On Linux it goes in by the same two renames. Windows does not always move a folder in which a program runs, so there the files change places one by one, and all go back if one of them cannot.

The editor, the `crimson` command and the MCP server are one program, so one update serves all three:

- At every start an app in an Applications folder sees to the `crimson` command in Terminal (`keep_command`). That is a link to the program inside the app. A `crimson` that is anything else stays.
- `crimson update` and the `crimson_update` tool download and check a release the same way, then put it in at once. A lock on `update.lock` in the cache folder keeps two updates from getting in each other's way.
- An open editor holds a shared lock on its own program file. An update from outside sees that, leaves the app alone and tells the editor with a distributed notification, or on Linux and Windows by touching `update.bell` in the cache folder. The editor then shows the message to restart.
- An MCP server looks at its program file whenever a request comes in. If an update has replaced it, it starts over as the new program, which answers that request. On Windows the new program is its child, and it only waits for that.
- Commands in a terminal window and answers to agents mention a new version. For that they ask GitHub at most once a day and keep the answer in `newest` in the cache folder. Output for scripts stays as it was: the mention goes to stderr, and for agents into a content block of its own.

To publish a version:

1. Change `VERSION` in `src/update.blood`, and the same number in `package.blood` and `macos/Info.plist`.
2. `./scripts/build-macos-app.sh` builds and signs `dist/Crimson.app`.
3. `./scripts/notarize.sh` sends it to Apple with the account signed in to Xcode, waits, and staples the ticket. A few minutes.
4. `ditto -c -k --norsrc --noextattr --noqtn --noacl --keepParent dist/Crimson.app Crimson-macOS-arm64.zip`, then attach that file to a GitHub release tagged `v<version>`. Its name must stay the same.
5. Follow [the platform signing steps](docs/platform-parity.md#before-publication) for Authenticode, update signatures, the Windows installer and the corresponding FFmpeg source archive. Use files from the same commit on every platform.

The release key is 32 random bytes as Base64 (`openssl rand -base64 32`), made once and kept with the other keys of the company, not in this repository. The script prints its public half. That goes into the repository variable `CRIMSON_PUBLIC_KEY` on GitHub, from where the build puts it into the program. Without that variable the builds do not update themselves. `python3 tests/test_update.py` tries all of this on Linux and Windows with a key and a server of its own.

## Where projects live

Finder projects are `.crimson` packages containing `project.json` and the folders below. The Mac app also opens earlier project folders and their JSON files. The installed workspace defaults to `~/Movies/Crimson`, or `Crimson` in the videos folder on Linux and Windows. Checkouts default to `.crimson`. Use `CRIMSON_HOME` or `--workspace` to override it. Workspace projects use this layout.

```
projects/<id>/
├── project.json    # The first timeline
├── timeline-2.json # Another one, with the id <id>~2
├── media.json      # What was imported, in a timeline or not
├── versions/       # Older saves, damaged files and deleted timelines
├── assets/         # AI pictures, voices, music, logos
├── renders/        # Every made clip, and the .blend files of 3D ones
├── exports/        # Movies, PNG sequences, SRT, FCPXML, EDL and contact sheets
└── logs/
```

## `project.json`

The store resolves project-managed paths when opening a package, including nested Motion layers and layout overrides. References outside the project stay linked until their file is copied in. Imports are copied by a background job that writes to a temporary name and compares the sizes before any timeline uses the copy. Missing optional fields take their defaults. `provider` contains model IDs and task choices. The workspace keeps model defaults and personal kits separately. Keys live in Keychain or the process environment.

```json
{
  "id": "launch",
  "name": "Launch reel",
  "brief": "A 20 second launch video for https://example.com",
  "style": "",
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
  "cast": [],
  "audio_clips": [
    { "id": "audio-01", "track": "voice", "prompt": "Watch this.", "voice": "Puck", "style": "deadpan", "start_ms": 0 },
    { "id": "audio-02", "track": "music", "prompt": "128 BPM. Festival EDM, instrumental.\n0:01.875 Drop: kick on every beat", "volume": 70 }
  ]
}
```

### `style`, how the video feels

`calm`, `upbeat`, `cinematic`, `hype`, or your own words. An empty one follows the brief, and when the brief does not say how the video should feel, one of the four is drawn at random. The planner gets the recipe of the style that was picked, otherwise all four, and it names the one it worked from. What the brief says goes before a style.

Calm is made sure of after the planner has answered, when it was picked and when the planner worked from it: no `punch`, no `flash`, only `title_card` and `soft` titles, pages that scroll or hold, at most 100 BPM, and no shot under two and a half seconds. A shorter one joins a neighbour, so the video keeps its length and the narrator's lines their places. The starter storyboard goes through the same check. Your own edits and the Director's do not.

The style, or else the tempo of the music, also says how hard pictures push. Pages scroll slower in a quiet video. Pictures pump on the beat in hype, and from 120 BPM on when no preset is picked.

### `kind`, what a clip is

- `website`: real pages with optional [selector targets and scroll timing](docs/website-motion.md). `prompt` is the address. `camera_motion` is `static`, `fly`, or `wall` with several addresses; anything else scrolls
- `title_card`: type. `template` is `title_card` (still), `soft`, `slam`, `stack`, `rows` or `quote`; `title_accent`, `slam_accent` and so on put the brand's color behind it. A logo in `image_path` makes it an end card. With `gold`, `molten` or `fog` it is a cinematic title: a scene in `bridges/baku/titles`, saved as `baku_3d`
- `baku_3d`: Baku, with `bridges/baku/<template>.js` or a script of your own in `script_path`. The template `world` has no file: every world is a program of its own, see [Worlds](#worlds)
- `blender_3d`: Blender, with `bridges/blender/render_scene.py` or your own `blend_path`
- `gemini_image`: a generated still from the selected provider with a camera move (`zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`)
- `gemini_veo`: generated video from the selected video provider, from `prompt` and an optional first frame in `image_path`
- `media`: a picture or video you imported

### `cast`, who comes back

A film keeps the people, places and things that have to look the same in every shot. A clip names them, and has what they say:

```json
{
  "cast": [
    { "name": "Ida", "kind": "person", "look": "About 70, small and wiry, a white braid, …", "voice": "low and dry", "picture": "assets/cast-….png", "key": "…" }
  ],
  "shots": [
    {
      "id": "shot-04",
      "kind": "gemini_veo",
      "prompt": "Close, on the steps. Ida pulls a rolled letter from the satchel and reads.",
      "cast": ["Ida"],
      "dialogue": "Ida: Is anybody there?"
    }
  ]
}
```

- `picture` shows a member alone, on a plain ground, or a place without people. It is made the first time a clip needs it, and `key` says which `kind` and `look` it was made from. A picture without a `key` is the user's own and is never made again.
- A `gemini_image` is made with the pictures of everybody in it attached. A `gemini_veo` gets a first frame made the same way, and the film starts from it. The frame is in `image_path` with its own `image_key`. One without a key was picked by hand and is used as it is.
- Only Gemini's picture models, directly or through Zen, are shown pictures. For the others the looks go in as words, and no pictures of the cast are made.
- `shot_render_key` includes the looks and pictures of the members in the clip, so a changed look makes exactly their clips out of date. It leaves out what the making itself adds, and names, so neither a first picture nor another name does. A clip without a cast has the key it had before there was one.
- `dialogue` has a line for each speaker, `Name: words`. The film model gets it with the speakers' voices, and is asked for no music, subtitles or lettering. The music gets out of its way in the player and the export, as it does for a voice line.

The price of a clip counts the first frame and the cast's pictures that are still missing, each picture once. `making_costs` is the sum for the video. `crimson render` and `crimson_make_clip` make nothing when it is above $2 and no budget was given.

A plan says how many seconds the video should have. `measured` in `src/storyboard.blood` stretches or shrinks its shots by whole beats until it has them, up to 300, and never below the time its lines take. An answer that was cut off is an error, and the project stays as it was.

### `after`, the picture a clip is made after

When somebody changes a clip but wants to keep its look, `after` holds a picture of what it was, and `prompt` still describes the whole clip. The picture is part of the key, and goes to the model with the words. Typing a new prompt by hand empties it.

### `track`, what a sound is

`voice`, `music` or `effect`. Music gets out of the way of voices, an effect does not: it starts within 10 ms and stands at its own `volume`. An effect with a `prompt` is made from it, `ask_ms` long. A file without `prompt` was brought along: an editor, an agent or a shell copied it into `assets/`. One more than 6 dB below the rest is copied louder, to -18 LUFS with its peak at most at -3 dBFS.

### `transition`, how a clip comes in

`cut`, `punch` (lands too large and snaps to size), `flash`, `fade`, `through` or `flow`. Punch and flash are part of the clip's own media. Moving pages and moving type land by themselves, and footage takes neither.

A `fade` works for every clip, footage too. The player and the export draw it over the picture of the clip before, in linear light, so changing it makes no clip again. It takes `transition_ms`, or half a second when that is 0, and never more than half of the clip. The clip before runs on past its cut while its media lasts, then holds its last frame. The first clip fades in from the background. Layers stay above a fade, and the sound cuts. The player and export play a cut there and export the fade.

`through` belongs to the clip right after a world. The film of that clip is seen through an opening of the world before its cut, and the camera ends inside it, so the last frame of the world is the picture before the first frame of the clip. `flow` belongs to generated film after a world or after other film: its first frame is the last picture of the clip before. Anywhere else both are a plain cut (`can_enter` in `src/model.blood`).

## The local automation API (`crimson studio`, `127.0.0.1:4310`)

All editing UI is native Blood in the desktop app; there is no web UI and no WebKit view. The optional loopback API remains for automated clients and tests. It checks `Host` and `Origin`, takes only JSON for changes, serves media sandboxed, and runs one render at a time. `POST /api/models` requests available IDs for linked accounts. `POST /api/projects/:id/preview` and `POST /api/projects/:id/motion-image` handle a composited preview and a local layer asset respectively.

JSON API:
- `GET /api/health` ->
  ```json
  {
    "ok": true,
    "name": "dxd-crimson",
    "version": "0.6.0",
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
- `POST /api/projects/:id/plan` -> body `{ "brief"?: string, "style"?: string, "via"?: "gemini"|"opencode"|"template", "shot_count"?: number }` (without `style` the project keeps the one it has, 0 lets the planner decide) -> `200 { "ok": true, "project": Project, "timeline": TimelineSummary, "log": "..." }`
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

JSON-RPC 2.0 over stdio. `tools/list` reports 27 tools. What an agent has to know before the first of them stands in `HOW_TO` in `src/mcp.blood`: above all that voice, music and models are set up, so it decides and does not ask. In addition to timeline editing and rendering, `crimson_selected` says what is open and selected in the editor, `crimson_add_sound` makes a sound effect or puts a sound file on the timeline, `crimson_cast` changes who is in a film, `crimson_models` lists account models, `crimson_provider` saves task choices, `crimson_canvas` and `crimson_motion` edit layout, `crimson_export_srt` writes local captions, and `crimson_assemble_video` accepts a batch of deliveries.

The [Director](docs/providers.md) supports built-in model routes and an external OpenCode agent configured in `.opencode/agents/director.md`. Local SRT export never submits a transcription request.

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
- `bridges/baku/product_turntable.js` — Legacy studio template (studio cyclorama, glossy obsidian/metallic product hero monolith + glowing accent ring + orbital 3D camera animation). Use it only when the brief literally matches a Bloodshot studio template; other custom 3D objects use Baku or an imported mesh.
- `bridges/baku/title_monolith.js` — Extruded 3D typography (`headline` + `subheadline`) with dramatic crimson/brand rim lighting, reflective dark floor, and cinematic push-in camera move.
- `bridges/baku/device_showcase.js` — Sleek chamfered 3D display slab framed in dark anodized aluminum; loads `PARAMS.image_path` (if provided) onto the emissive screen material (without one, an interface in the brand's colors), with smooth hero tilt & dolly.

#### Worlds

A world is a short program on `bridges/baku/stage.js`, a film set for enormous places: sky and sun, dunes, mountains, the sea, hewn stone, letters, liquid metal, screens, birds, and a camera that flies through them. `bridges/baku/worlds/GUIDE.md` explains it, and the worlds beside it are finished ones. Baku runs the program in a closed JavaScript without files or network, so a program a model wrote can be run safely.

- **Who writes it.** `write_scene` in `src/world.blood` has the storyboard model write the program, builds it, shows the model four pictures and lets it correct them, up to five requests in all. Errors go back to it, too. Agents and the Director do the same themselves through the `crimson_world` tool, and `crimson world` does it from a shell. The program is kept as `assets/world-<shot>-<time>.js` and written again only when the words of the shot change.
- **What is seen through the opening.** The clip behind it is made first (`making_order`), generated film two seconds longer than its shot (`film_lead`). It goes to Blender as one lossless file. The opening shows it exactly as a flat screen would, untouched by the light and the lens of the world, so the crossing is the same picture on both sides of the cut. Its sound comes up while the camera flies in.
- **How it is rendered.** Cycles with 40 samples (16 for a title in light), noise removed, motion blur, on the graphics chip where Blender finds one. A draft has 12 samples, 640 pixels and 8 frames a second. In a video beyond Full HD or 30 frames a second a world is made at that size, with every second or third frame, and the cut scales it up, unless the clip says `"full_size": true` (`render_size` in `src/baku.blood`).
- **What may go wrong.** Baku shares a limited number of Blender workers across programs on the same computer. A worker can stop in the middle of a render. So `src/baku.blood` renders four frames at a time, waits for a place as long as it takes, asks again after an error, and carries on in a new Blender when one dies. Baku itself would start an empty Blender in the place of a dead one and render that: every command but `session.reset` therefore says `--no-start`. The frames wait in `renders/<shot>-<hash>-frames` until all of them are there. The hash covers all that can be seen in them, so the next render makes only the missing ones.

### 2. Blender 5.1+ Python Bridge (`bridges/blender/render_scene.py`)
Invoked as:
```sh
blender -b --factory-startup --python bridges/blender/render_scene.py -- \
  --config /path/to/config.json \
  --out /path/to/output.mp4 \
  --template product_hero \
  --save-blend /path/to/scene.blend
```
`product_hero` is a legacy studio template. Route to it only when the brief literally matches a Bloodshot studio template; other custom 3D objects use Baku or an imported mesh.

Or with an existing `.blend` file:
```sh
blender -b /path/to/existing.blend --python bridges/blender/render_scene.py -- \
  --config /path/to/config.json \
  --out /path/to/output.mp4 \
  --mode render_blend
```
Prints one final machine-readable JSON line prefixed with `CRIMSON_JSON:` containing `{ "ok": true, "out": "...", "blend": "...", "frames": N, "width": W, "height": H, "engine": "..." }`.

### 3. DaVinci Resolve Python Bridge (`bridges/resolve/resolve_bridge.py`)
Crimson looks for ResolvePython in Resolve's installation folder on each desktop. Set `RESOLVE_PYTHON` to point to another installation.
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
