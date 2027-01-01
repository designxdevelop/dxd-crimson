---
name: crimson
description: Make any kind of video with Crimson — /crimson, "make a video with Crimson", "start a video", or any rough idea or brief. Riff, choose a direction, then build a storyboard and carry it through local 3D worlds, shaders, motion graphics, generated images or film, website capture, titles, editing, voiceover, music, sound, 4K HDR delivery and DaVinci Resolve handoff using the crimson_* MCP tools or the crimson CLI.
---

# Crimson

Crimson keeps each video as a project: a `project.json` plus `assets/`, `renders/`, `exports/` and `logs/` under `.crimson/projects/<project_id>/` (or `$CRIMSON_HOME/projects/<project_id>/`). The native desktop app, the MCP tools, the CLI and the local automation API all work on those same files. The installed app keeps its projects in `~/Movies/Crimson/projects/`, on Linux and Windows in `Crimson/projects/` in the videos folder.

## Guided start with `/crimson`

We're making a video with Crimson, and every tool in it is on the table: local 3D worlds, shaders and materials, motion graphics, text and titles, generated images and film, web and captured footage, editing, voice, music and sound. This is not a launch-reel or ad template. It can be a film, a music piece, an explainer, a documentary, a social clip, an experiment — whatever fits the user's idea.

You are the creative collaborator for this session. Find out what they want to make, help shape a direction they're excited about, then turn that into a storyboard and carry it forward. Keep the tone natural, curious and collaborative — a creative partner riffing on ideas, not an intake form. Let's vibe and make a cool video.

The person's opening message is anything they wrote after `/crimson` (or equivalent); it may be empty or just the command itself. If a harness does not expose literal slash commands, use this flow whenever they ask to make a video with Crimson or have only a rough idea.

## How to explore

- If the opening message is empty or just `/crimson`, kick off lightly: "Let's make something. What's the spark — a story, a feeling, something you saw, a thing you want to show off?" Then follow their lead.
- Read anything they supply — links, images, files, scripts, rough notes, references. Use what's there; don't ask for things already given. A link can inform the story; only film the page itself if they ask for that. If they have their own footage, photos, logo or recordings, note the paths so you can bring them into the project.
- Ask a few easy, specific questions, not a fixed questionnaire. Ask one to three at a time, adapt to what they said, and stop as soon as you have enough to riff. When relevant, discover: what kind of video this is in their head, what it's for and who it's for, how long it should be and where it will live, the feeling or look they want, what must be in it, and whether they have material (footage, pictures, logo, words, music) or want it made from scratch. Never ask about models, providers, renderers, codecs or settings — choose those yourself.
- When an answer is vague, offer a few concrete options or examples to react to. Use the `question` tool for choices when it is available, with room for a free-text answer; otherwise ask in chat. Leave room to keep riffing. "Not sure" is fine — propose something.
- Don't make them fill out a long form. One or two short rounds is usually plenty; a clear idea may need none.

## Shape the creative direction

Once you have the gist, give them something to react to before building anything:

- Show you understood: reflect their idea back in a fresh sentence or two, including the feeling and any constraints.
- Propose two to four genuinely different directions or concepts (or one strong direction with two or three ways into it if the idea is already specific). Ground every concept, object, set and visual motif in what the user actually asked for — never default to stock showcase objects or built-in 3D preset shapes. Give each a short name, a one-sentence premise, a visual or audio hook, a rough shape or length, and the Crimson ingredients you'd lean on — a local 3D world, custom shaders and materials, motion graphics, generated images or film, voiceover, a score, filmed pages, footage they provide. Include one bolder or unexpected option. No three shades of the same ad.
- Say which one you'd pick and why, briefly. Keep the pitch punchy and easy to scan — no walls of text.
- Invite them to pick one, mix parts, push back, or keep riffing. When they choose or refine a direction, summarize what you agreed in a few lines: working title, format and shape, approximate runtime, look and feel, sound, must-haves, anything to avoid. If they'd rather keep exploring, keep exploring — don't rush them into production.
- Build the storyboard only once they're happy with the direction and say to go ahead. If they arrive with a fully formed idea, a short confirmation is all that's needed.

## Build the storyboard with Crimson

Use the Crimson MCP tools when they are available; if they are not loaded, use the `crimson` CLI (`crimson init`, `crimson plan`, `crimson show`). Don't ask the user which to use.

1. Check readiness with `crimson_doctor` when using MCP.
2. Create the project with `crimson_create_project` (or `crimson init`): working title as the name; a unique kebab-case id; the full agreed brief in clear words; the agreed shape and fps (30 by default, 24 for a deliberately filmic piece); `brand_name` = the real brand or product if there is one, otherwise the working title — never leave the placeholder "Crimson by DXD"; primary_color only if given or unmistakable.
3. Write the storyboard with `crimson_generate_storyboard` (or `crimson plan`). Pass the agreed brief, `style`, `story_length` (in milliseconds when a runtime is agreed) and `site_use: "story"` for research. Choose `mixed_3d: true` (`--mixed`) to combine local 3D and AI video, or `prefer_local_3d: true` (`--local`) for local rendering. Keep the saved writer; Gemini is the default. Before sending the brief, explain the [writing estimate](#short-films) and wait for approval. Import supplied files with `crimson_media` and use them as media shots or cast pictures. If writing fails, report the error and offer an available local or CLI path.
4. Read the saved plan back. Present a scannable board summary: logline and visual approach; runtime, shape and fps; a table of shots (# | time | shot | what happens or its purpose | method and ingredients); sound plan; anything still to decide. Don't dump raw JSON.

## Keep going

Ask what's next: preview it, change the direction or shots, start making, or leave it as a board.

- Preview: use `crimson_preview_film` (or Crimson's local preview CLI) for what exists; share the path and note any missing shots.
- Change: revise style, pacing, shots or direction with Crimson's tools, show what changed, and keep what still works.
- Make: explain any estimated cost before spending and ask once; follow Crimson's rules for local renders, voices, music, pictures and footage. Never invent claims, quotes, customers or facts.
- Close with the project name and id, what exists now, and one clear next step.

## Usual order

1. `crimson_doctor`: check engines and key availability for the selected providers.
2. `crimson_create_project`, or `crimson_list_projects` then `crimson_get_project`.
3. For a new video, check `crimson_direction`. Use `crimson_generate_storyboard` with the agreed medium and `site_use`. Use site content to tell a story by default, even for a website ad. Only `show` permits a requested page tour. Keep the original brief and explicit exclusions.
4. For an existing edit, [direct the shots together](#worlds-and-film). Preview the moving cut with `crimson_preview_film`. Inspect the action and cuts with `crimson_look`. Make only requested clips within the agreed budget.
5. Use `crimson_canvas` and `crimson_motion` for sizing, framing, animation and graphics. Use `crimson_beats`, `crimson_speed`, `crimson_effects`, `crimson_reframe`, `crimson_arrange`, `crimson_track`, `crimson_mask`, `crimson_color` and `crimson_mixer` for 2.4/2.5 creative editing and finishing (every edit returns an `undo_key` for `crimson_edit_plan` undo; `crimson_graphics` also supports `save-selection`). For delivery, call `crimson_assemble_video` with the requested formats.
6. `crimson_resolve_export`: FCPXML and EDL, with an optional live sync.

## Decide, don't ask

Once a creative brief is agreed, use the editor's current provider and media choices. Distinguish writing requests, locally rendered pictures, paid image or video generation and audio. Explain the estimate before a charge. Never assume that asking for a local preview authorizes a paid request. If a shot exceeds local capabilities, explain the limitation and keep the existing clip until the user chooses a different method.

## MCP tools

OpenCode adds the server name in front of each tool, so `crimson_doctor` is listed as `crimson_crimson_doctor`. Required arguments are in bold.

| Tool | Arguments | Result |
| --- | --- | --- |
| `crimson_doctor` | none | Tool versions, paths and provider status |
| `crimson_provider` | **project_id**, active, model, director, director_model, images, image_model, voices, voice_model, videos, video_model, image_video, image_video_model, caption_model, music_model | The services and models in use, or another one when the person asks for it by name. Never send credentials |
| `crimson_selected` | none | The video that is open in the app and the clip that is selected in it: what somebody means by "this clip" |
| `crimson_list_projects` | none | Every video, those saved as `.crimson` files too |
| `crimson_create_project` | **name**, id, brief, aspect (`16:9`, `9:16`, `1:1`, `4:5`, `3:2`, `21:9`, `4k`), fps, brand_name, primary_color | A new, empty video. Without `brand_name` the brand is a placeholder, "Crimson by DXD", which belongs in no video |
| `crimson_get_project` | **project_id** | The project, with exact frames and timecodes |
| `crimson_film` | **project_id**, **action** (read, demo, add, apply), sequence | Reusable 3D cast and sets, camera keys, choreography and effects. Demo requires an empty project. |
| `crimson_add_shot` | **project_id**, **name**, **kind**, duration_ms, prompt, headline, subheadline, template, bloodshot, camera_motion, transition, image_path, video_path, blend_path, cast, dialogue | One shot added at the end |
| `crimson_cast` | **project_id**, name, kind, look, voice, picture, rename, make, remove | The cast of a film read, or one member added, changed, pictured or removed |
| `crimson_edit_clip` | **project_id**, **clip_id**, set, keep, position, delete | One shot or sound changed, moved or deleted |
| `crimson_words` | **project_id**, cut, edit, relisten, remove_ums, shorten_pauses, captions, language | What is said in the video, with times. `cut` takes quotes and cuts the video there. `edit` rewords word passages and updates Word captions and a voiceover prompt; `relisten` redoes voice-to-text. Free, on this Mac |
| `crimson_direction` | **project_id**, creative_direction, creative_bible, prefer_local_3d, mixed_3d, render_3d, proposal, skip | Read or update direction, quality and local blockers |
| `crimson_cinemify_storyboard` | **project_id**, clip_id, instruction, source, response, include_manual | Read the edit and renderer guides or validate a proposed revision without a second provider |
| `crimson_convert_shot` | **project_id**, **clip_id**, **to**, updated_at_ms | Reversible change to local, video, image, website or title. Use media to restore an existing import |
| `crimson_scene` | **project_id**, **clip_id**, source, patch, scene, world, reset_world, only_here | Resolve a set, change specific fields, or keep a change on one shot |
| `crimson_preview_film` | **project_id** | Make a local review MP4 or list missing shots without purchasing footage or replacing a master |
| `crimson_world` | **project_id**, **clip_id**, frames | Legacy script API. Use the data tools above for new scenes |
| `crimson_make_clip` | **project_id**, **clip_id**, preview, budget_usd | That clip filmed, rendered or generated |
| `crimson_look` | **project_id**, clip_id, at_ms | Pictures of a finished clip, or one of every clip |
| `crimson_generate_storyboard` | **project_id**, brief, style, story_length, shot_count, site_use, prefer_local_3d, mixed_3d | Replaces the storyboard. Local 3D and Mixed request executable scene data for local shots |
| `crimson_generate_image` | **project_id**, **prompt**, filename, model, aspect | A generated still in `assets/` |
| `crimson_generate_video` | **project_id**, **prompt**, filename, image_path, model, aspect, duration_ms | 3 to 15 seconds of AI video. `image_path` becomes its first frame |
| `crimson_add_voiceover` | **project_id**, **text**, voice, style, start_ms, volume | A spoken line on the voice track |
| `crimson_add_music` | **project_id**, **prompt**, genre, start_ms, volume | An instrumental from a description |
| `crimson_beats` | **project_id**, **clip_id**, action, every, first, offset_frames, skip, preview_id | Preview and apply reversible video splits on the beats of a local sound |
| `crimson_instrument` | **action**, project_id, clip_id, instrument, notes, velocities, bpm, division, repeats, force, seed, start_ms or anchor, name, volume | List, preview, add or update editable notes, chords and drum loops offline |
| `crimson_midi` | **action**, input, instrument, steps, bpm, division, layout | List local MIDI controllers or record one pass into editable instrument fields |
| `crimson_bloodsynth` | **action**, project_id, clip_id, preset, pitch, force, seed, start_ms or anchor, name, volume | List, preview, add or update built-in effects offline |
| `crimson_add_sound` | **project_id**, prompt, feedback, seconds or path, track (`effect`, `music`, `voice`), name, start_ms, volume | A sound effect made from words, or a sound file copied into the project, on the timeline. One that is much too quiet is made louder |
| `crimson_render_baku` | **project_id**, **shot_id**, preview | A Baku render and a reusable `.blend` |
| `crimson_render_blender` | **project_id**, **shot_id**, preview | Compatibility for an existing custom .blend only |
| `crimson_canvas` | **project_id**, **size**, fps | Project canvas in even pixels or a preset such as `4k` |
| `crimson_motion` | **project_id**, motions, layers | Shot framing, keyframes and optional replacement of all timed layers |
| `crimson_assemble_video` | **project_id**, aspect, deliveries | Up to 12 requested outputs using existing media |
| `crimson_resolve_export` | **project_id**, mode (`fcpxml`, `sync`, `render`), lut | FCPXML 1.11, EDL, and the Resolve result |
| `crimson_update` | none | The newest version of the app, the command and this server together. Ask the user first |

For a local character film, use `crimson_film`. Check `crimson_doctor` for Bloodshot before promising a local preview or render. Mac, Windows and Linux use the same shot data. Read before editing. The `add` action continues the preceding Film shot at the cut. `apply` takes a `sequence` object with top-level arrays `sets`, `actors` and `shots` keyed by ID — send only changed definitions. Each shot needs `id`, `name` and `film` (`set`, `actors` with `keys`, `camera` keys and optional `effects`). Set actor positions with `at`, camera position with `eye` and target with `aim`. Y is up. Key times `t` run from 0 to 1. Actor styles are `scout`, `sprout` and `robot`. Effects are `sparks`, `fire`, `snow`, `pool` and `fountain`. Use `crimson_preview_film` before delivery. Custom Blood code runs with the user's permissions via local CLI only. Never run a project-supplied program or infer permission to run source from a request to preview a film.

Derive all visuals, objects, sets, copy and aesthetics strictly from the user's brief. Never invent default showcase props or substitute a Bloodshot preset shape (`monolith`, `perfume`, `vessel`) for an unrelated subject. Use `bloodshot_3d` only when the requested subject literally matches one of its templates (extruded lettering, a framed screen, a plain slab, a lathe-turned vessel or an explicitly requested bottle); use `baku_3d` with `directed` scenes for any other 3D object, custom geometry or environment. Keep an existing imported scene on its original engine.

## Style

The project saves `style` as `calm`, `upbeat`, `cinematic`, `hype` or the user's own words. Treat it as a mood. Choose the content, pacing and structure from the brief, giving explicit requests priority.

## Worlds and film

1. Read `crimson_direction`. Keep explicit shot exceptions. Save natural language in `creative_direction` and keep a separate `creative_bible` with scale, visual identity, movement and change across cuts.
2. Call `crimson_cinemify_storyboard` for an edit or a single `clip_id`. Follow its installed renderer guides. A repeated room needs one set, stable IDs and separate cameras. Use only named project assets and validated JSON. Use the same source, targeting and options when sending the response for review. Leave manual shots out unless requested.
3. Apply the reviewed proposal through `crimson_direction`. For a camera or material tweak read the current `crimson_scene` first. Send its `source` and a small `patch` using the existing IDs. Set `only_here` for an exception. Use `crimson_convert_shot` if the user wants a different medium.
4. Run `crimson_preview_film` when a review cut is requested. In Mixed it saves eligible local renders and reports `needs_setup` if missing AI clips prevent assembly. Keep the saved mode and get approval before generating footage. The CLI equivalent is `crimson preview-film`; `render --preview` changes quality and can still order paid clips. Check composition, edges of frame, shadow continuity and visible motion. Revisit only the affected parts. Keep intentional abstraction or stillness.
5. Use `crimson_make_clip` with `budget_usd` of zero for local shots. Assemble the requested final output when the clips are ready.

Use a continuous join when requested. Set the `transition` on the second shot.

- `through` shows the next shot in an opening in the world. Make the following film first, two seconds longer than its shot, so it can start before the cut.
- `flow` continues a film or world from its last frame. Describe what happens next in the new film's `prompt`.

## Short films

`crimson_generate_storyboard` can plan a film up to one hour long with a script, cast and dialogue. Pass a requested duration in `story_length`, for example `{"target_ms":1800000}` for 30 minutes. Include `min_ms` or `max_ms` for bounds. Omit the object to keep saved settings or pass `{}` to clear them. Estimate at least one writing request. Round the target or minimum up in 120-second units for AI video. For Local 3D or Mixed use 30-second units or groups of eight requested shots, whichever gives the higher count. A maximum alone adds no requests.

For explicitly requested AI footage, use the actual quote in the project. Confirm the total before purchase. Keep local scenes and user media in place.

**The cast** is everybody and everything that comes back: a person, a place or a thing with a `name`, a `look` in 25 to 50 words and, for whoever speaks, a `voice`. An animal that acts is a person. Crimson makes one picture of each when a shot first needs it, and makes every shot they are in with those pictures. `crimson_cast` changes them:

- another `look` or `picture` marks exactly the shots they are in as out of date, a new name (`rename`) marks none
- `picture` is a local image file on this computer to use as the cast reference. `none` drops it again
- `make` makes the picture now, or another take of it

**Every shot is one camera setup.** The `prompt` says how near we are, who does what, the light, and what is heard. Name the cast in it and in `cast`, but do not describe them again.

- For explicit AI video, `gemini_veo` runs 3 to 10 seconds. `dialogue` has one line per speaker in `Speaker: Line` format. Allow 0.4 seconds a word and one second more. Its first frame is made with the cast, unless `image_path` has one
- Other options include [worlds](#worlds-and-film), `gemini_image` for stills and `title_card` for [cinematic titles](#cinematic-titles).

Music goes on the music track and gets quieter by itself when somebody speaks. Ask for none in a prompt. Only Gemini's picture models, directly or through Zen, are shown the cast's pictures. The others read the looks as words, and faces drift.

## Cinematic titles

Three optional `title_card` templates render in 3D. They are free and take a few minutes. Use `gold` for gold lettering, `molten` for molten metal or `fog` for backlit mist. Allow 4 to 6 seconds, one to four words in `headline` and an optional short `subheadline`.

For credits, use text layers in `crimson_motion` and only the names provided. For a filmed title, generate a still with `gemini_image`, check its spelling with `crimson_look`, then use `crimson_edit_clip` with `kind` `gemini_veo` and `keep` `start` to animate it. Specify what moves and what stays fixed.

## Changing a clip that exists

People name videos and clips the way they think of them. `project_id` takes the id, the name, the path of a `.crimson` file or `open` for the video that is open in the app. `clip_id` takes the id, the name or `selected`.

`crimson_edit_clip` changes one shot (`shot-03`) or sound (`audio-02`). `set` holds only the fields that change, under the names `crimson_get_project` shows. After changing words, a prompt or a voice, call `crimson_make_clip`. For prompted music and effects, set `feedback` or music `genre` before remaking the clip. For local music or effects, use `update` on `crimson_instrument` or `crimson_bloodsynth` respectively. Changing length, position or volume alone takes no new render.

- A `prompt` always describes the whole clip, never only the change.
- Another `kind` in `set` turns the clip into that, in the same place and with the same length: a photo into film, a title into a world. Its media goes, so send the new `prompt` or `headline` along.
- `keep` says what stays of the picture the clip is now. `look`: the new one is made after it, and only what the prompt says differently changes, like the light. `start`: the film begins with exactly this picture. `nothing`: made from the words alone.

Every film, picture and world that was made stays on its clip as a take. The person switches between them in the app, for free, so making another one loses nothing.

For footage of people talking, read `crimson_words` first and cut by quotes: false starts, repetitions, whatever the short version does not need. To fix wording, pass `edit` word passages; a voiceover's prompt follows the edit, so make its clip again to hear the new take. Use `relisten` to forget edits and transcribe the audio again. Then `remove_ums` and `shorten_pauses`, and `captions` last.

Look at the clip first with `crimson_look`, say what making it again costs, make it, look again, and go on until they like it.

Use Crimson tools to update projects. Do not write `project.json` directly while the editor or a render can save it.

### Values

- `kind`: `website`, `title_card`, `bloodshot_3d`, `baku_3d`, `blender_3d`, `gemini_image`, `gemini_veo`, `media`
- Use `bloodshot_3d` only when the brief literally calls for extruded lettering (`title_monolith`), a framed screen (`device_showcase`), or a standalone slab (`monolith`), lathe-turned vessel (`vessel`) or stoppered bottle (`perfume`). Never substitute a Bloodshot preset shape for an unrelated subject; use `baku_3d` with `directed` scenes for any other 3D object, connected set or local geometry. Verify availability with `crimson_doctor`.
- When writing custom Bloodshot `.blood` scenes for `crimson film-code`, avoid blotchy shadows by using `bounces: 6`, `min_spp: min(samples, 16)`, and `Temporal3D` on non-glass motion shots (leave `candidates: 0` unless a scene has many tiny lights, since ReSTIR adds heavy per-frame overhead). On Apple silicon Macs, Crimson automatically enables Metal GPU OIDN (`BLOODSHOT_DENOISE=oidn`) whenever Metal OIDN is bundled or installed.
- `prompt` of a `website`: the address. Several addresses with spaces between them make a wall. With one address a wall shows that site's own pages
- `camera_motion` of a `website`: `static` holds the top of the page, `fly` swings it in, `wall` is a tilted wall of pages, anything else scrolls
- `camera_motion` of an AI picture: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`
- `template` of a `title_card`: `title_card` stands still, `soft` brings up one line after the other and lets them rest, `slam` throws one word after the other, `stack` builds a sentence line by line, `rows` runs words past each other, `quote` lights up word by word. `title_accent`, `slam_accent` and so on put the brand color behind them. `gold`, `molten` and `fog` are [cinematic titles](#cinematic-titles). Crimson saves those as `baku_3d`
- Use `crimson_scene` for directed scenes. Legacy stock templates and saved .blend scenes stay usable on their original clips.
- `transition`, how a shot comes in: `cut`, `fade` (over the shot before it, footage too, in `transition_ms` or half a second), `punch` (lands too large and snaps to size), `flash`, `through` (out of an opening in the world before it) and `flow` (film that goes on from the last picture before it)

### Voice, music and effects

- Use only spoken words in the voice clip's `prompt` or the `text` argument of `crimson_add_voiceover`. Put delivery notes in `style`. Gemini through Zen skips delivery notes.
- For music from a description, give `crimson_add_music` a prompt with the tempo in BPM. For timed changes, start each cue on a new line with its time in the video in `m:ss.sss` format. Pictures pulse on the beat in a hype video, and from 120 BPM when no preset is picked.
- For offline effects from either Blood Sound or Bloodsynth, call `crimson_bloodsynth` with `action: "list"`. Use a returned preset ID. Use `preview` with a preset for a WAV, or `add` with a project and preset. Set `anchor` (in `shot_id@ms`, `end:shot_id`, or `shot_id+ms` format) to follow a shot or use `start_ms` for a fixed time. Use `update` with project and clip IDs to change the preset, pitch or force (0–100, default 50), or seed (0–2147483647, default 0). Omitted controls carry forward.
- For custom prompts through Codex, describe one effect per `crimson_add_sound` call. Use `start_ms` for its position and `seconds` for its length, from 1 to 30.
- Prompted music can take a `genre` matching the brief. For a prompted track or effect, write `feedback` for the next take and rerun it with `crimson_make_clip` or `crimson audio rerun`.

### Cut video on beats

When `crimson_beats` is available, start with a preview on the chosen audio clip. Review `cuts` and adjust the interval (1, 2, 4 or 8 beats), the first beat in that interval, the signed frame offset or the list of one-based beats to skip. Apply the approved settings with the returned `preview_id`. This splits existing footage in place. Keep the `undo_key` for `crimson_edit_plan` with action `undo`. Preserve intentional off-grid timing.

### Offline instruments and loops

Call `crimson_instrument` with one object per call for both Blood Sound and Bloodsynth. Use the actual project and clip IDs.

1. List available instruments with `action: "list"`, then audition a pattern with `action: "preview"`, `instrument`, `notes` and optional `velocities`, `bpm`, `division`, `repeats`, `force`, `seed`. MCP and CLI previews write a full WAV without changing the project. The editor auditions whole cycles up to 16 seconds.
2. Save an editable part with `action: "add"`, `project_id`, `instrument`, `notes` and optional `start_ms` (default 0) or `anchor`, `name` and `volume` (0–100, default 70). Layer multiple parts at the same timing as needed.
3. Edit a part in place with `action: "update"`, `project_id` and `clip_id`. Omitted settings carry forward. Supply the whole phrase when replacing `notes`.

Send `notes` as one string of 1–16 space-separated steps. Use C1–B6 with optional `#` or `b` and optional `:maj`, `:min`, `:5`, `:sus2`, `:sus4`, `:7`, `:maj7` or `:min7`. A dot rests. Each `~` extends the preceding pitched note or chord. Join up to four pitches with `+` for a played voicing. For drums, use the kit’s `hits` list and join simultaneous hits with `+`.

For a performance, keep the `velocities` string with `notes`. Supply one entry per step, e.g. `"108+50 . 76 ."` for `"kick+closed-hat . snare ."`. Levels run from 1 to 127. A dot is a rest, hold or default level. Replacing notes without levels clears the old dynamics.

For MIDI controllers, use `crimson_midi` with `action` set to `list`. When the player is ready, `record` with an explicit listed `input`, `instrument` and optional `steps`, `bpm`, `division` and `layout` (`saved`, `pads`, `gm`). This waits four beats in silence and records one pass. Use the returned fields with `crimson_instrument` to preview or add the part. The Music panel provides monitoring, clicks and pad learning.

Keep the full clip within 60 seconds. Set `bpm` to 60–240 (default 120), `division` to 4, 8 or 16 (default 4, also 1 or 2 for a single step), and `repeats` to 1–8 total plays (default 1). Use `force` for playing intensity (0–100, default 50) and `seed` for repeatable variation (0–2147483647, default 0).

## Framing and delivery

1. Read `crimson_get_project`. Keep the canvas unchanged for alternate export sizes. Use `crimson_canvas` to resize the working composition only when requested.
2. Use `crimson_motion`. Its `motions` keys are existing shot IDs. A supplied `layers` array replaces the whole stack, so merge it with the current layers first. Omit `layers` to preserve the stack. Keep image sources inside the project assets folder.
3. Position and scale use percentages. Rotation uses clockwise degrees. Key times are local milliseconds. Text, captions, shapes, callouts, images, cursors, adjustments, groups, nulls and cameras can span cuts. See `docs/motion.md`.
4. Titles: a text layer can have an `animator` (`by`: `character` | `word` | `line`, optional `clip: true`, `in`/`out` objects with `x`, `y`, `scale`, `rotation`, `opacity`, `blur`, `duration`, `stagger`, `easing` and `curve`). Move things that belong together with one `null` as their `parent`. Set `motionBlur` on fast movement. A picture inside letters is a `matte`.
5. Use `crimson_assemble_video` with `deliveries` (array of `{width, height, codec, color, rate, quality, alpha, graphics_only}`) for alternate sizes. H.264 and PNG require SDR. PQ and HLG require HEVC or ProRes. Transparency and graphics-only output require ProRes 4444 or PNG. An HDR output does not recover clipped highlights from an SDR recording.

## CLI

Run it as `./bin/crimson` from the repository. `crimson --help` is the authority if this list and the binary disagree, and `crimson audio --help` shows one command.

```sh
crimson doctor [--json]
crimson app
crimson mcp
crimson update
crimson providers
crimson models [--provider zen]
crimson captions <project_id> [--import FILE.srt | --transcribe] [--layers]
crimson provider <project_id> [--active gemini|openai|anthropic|zen] [--model ID] [--director ID] [--director-model ID] [--images openai|gemini|zen] [--voices openai|gemini|zen] [--videos zen|gemini] [--image-video zen|gemini|auto]

crimson init NAME [--id ID] [--brief TEXT] [--provider ID] [--aspect 16:9|9:16|1:1|4:5|3:2|21:9] [--size 4k|WxH] [--fps 30] [--brand NAME] [--color "#RRGGBB"]
crimson list [--json]
crimson show <project_id> [--json]
crimson plan <project_id> [--brief TEXT] [--style calm|upbeat|cinematic|hype|"OWN WORDS"] [--shots N] [--local|--mixed|--no-local] [--template]
crimson shot add <project_id> --name NAME --kind KIND [--duration-ms MS] [--prompt TEXT] [--headline TEXT] [--template NAME] [--transition cut|fade|punch|flash|through|flow] [--cast "NAME1, NAME2"] [--dialogue "SPEAKER: LINE"]
crimson cast <project_id> [--json]
crimson cast <project_id> NAME [--kind person|place|thing] [--look TEXT] [--voice TEXT] [--picture FILE|none] [--rename NAME] [--make] [--remove]

crimson world <project_id> <shot_id> [--scene FILE.js] [--frames N,N,N]
crimson direction <project_id> [--local|--mixed|--no-local] [--vision TEXT] [--quality draft|preview|final|custom] [--review 0|1|2]
crimson convert <project_id> <shot_id> local|video|image|website|title|media
crimson cinemify <project_id> [--request] [--shot ID --change TEXT]
crimson preview-film <project_id>
crimson render <project_id> [--shot ID] [--preview] [--budget DOLLARS]
crimson gemini image --prompt TEXT --out FILE [--model MODEL] [--aspect ASPECT]
crimson gemini video --prompt TEXT --out FILE [--image FILE] [--seconds N] [--model MODEL] [--aspect ASPECT]
crimson audio voice <project_id> --text TEXT [--voice VOICE] [--style TEXT] [--at MS] [--volume 100]
crimson audio instruments [--json]
crimson audio midi [--json]
crimson audio midi record --input N --instrument ID [--steps 16] [--bpm 120] [--division 16] [--layout saved|pads|gm]
crimson audio preview --instrument ID --notes STEPS [--velocities LEVELS] [--bpm N] [--repeats N] --out FILE.wav
crimson audio music <project_id> --instrument ID --notes STEPS [--velocities LEVELS] [--division N] [--repeats N] [--at MS | --anchor ANCHOR] [--name NAME] [--volume 70]
crimson audio rerun <project_id> <audio_id> [--instrument ID] [--notes STEPS] [--bpm N] [--division N] [--repeats N] [--force N] [--seed N]
crimson audio music <project_id> --prompt TEXT [--genre NAME] [--at MS] [--volume 70]
crimson audio effect <project_id> --prompt TEXT [--seconds N] [--at MS] [--volume 100]
crimson audio rerun <project_id> <audio_id> [--feedback TEXT] [--genre NAME]
crimson audio import <project_id> --file FILE [--track effect|music|voice] [--at MS] [--name NAME] [--volume 100]
crimson audio remove <project_id> <audio_id>
crimson audio voices
crimson baku run <project_id> <shot_id> [--preview]
crimson blender render <project_id> <shot_id> [--preview]
crimson blender open <blend_file>
crimson canvas <project_id> --size WxH [--fps N]
crimson motion <project_id> --file motion.json
crimson assemble <project_id> [--size 4k|WxH] [--rate 23.976|29.97|59.94|FPS]
    [--codec h264|hevc|prores422hq|prores4444|png] [--color-space sdr|pq|hlg]
    [--alpha|--graphics-only] [--quality draft|standard|high|maximum] [--mbps N] [--preset NAME|--batch]
crimson resolve export <project_id>
crimson resolve sync <project_id> [--mode sync|render|fcpxml] [--lut FILE]
crimson opencode direct <project_id> --prompt TEXT [--model MODEL]
```

`crimson plan <project_id> --template` writes the starter storyboard offline without a key.

## Local renders

Baku manages a headless Blender runtime. Use the scene tools above. Crimson builds geometry and shaders, checks the scene and saves an editable take. For a missing setup, preserve the project's current media, explain the blocker and offer a suitable local alternative. Legacy script tools exist for projects already using them.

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

- For a missing provider, have the user save the appropriate API key in Settings or set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENCODE_API_KEY` or `GEMINI_API_KEY` in the process starting Crimson. Never inspect credentials or paste keys into project data, chat or tool arguments. For an incorrect workspace, check `CRIMSON_HOME` and launch OpenCode with `--standalone`.
- Respect each task's selected provider and model. OpenAI, Anthropic, Gemini and Zen support built-in Director edits and storyboards. The automatic Director follows the planner except on Gemini projects, which keep the external CLI where it is installed unless Gemini is explicitly chosen for Director. A qualified command-line model override uses OpenCode and its existing authentication. See `docs/providers.md`.
- A Zen key covers its own text, image, video, speech and timed transcription routes, including Gemini and Nano Banana models. Inspect accessible IDs using `crimson models --provider zen`. The project kind names `gemini_image` and `gemini_veo` also apply when another provider generates the media.
- Import a local SRT with `crimson captions ID --import FILE.srt`. Only use `crimson captions ID --transcribe` when the user authorizes paid transcription of the exported audio through Zen.
- **Something is missing**. Read the device report and follow the setup instructions for the affected tool. Respect offline and spending constraints.
- **A shot has `status: "error"`**: read its `last_error`, fix the cause, and render that shot again.
- **Titles**: still ones are set with macOS CoreText (`bridges/title_card/render_card.js`) or by Crimson on Windows and Linux (`native/port/card.c`), moving ones are filmed in Chrome (`bridges/web/scene.html`). For the name of a film, use a [cinematic title](#cinematic-titles). For a brand in 3D, use `baku_3d` (`title_monolith`) or `blender_3d` (`title_card`).
- **A Baku error**: it returns `code`, `message` and `fix_hint`. Apply the hint before you change anything else.
