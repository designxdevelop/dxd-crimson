---
name: crimson-video
description: Create, edit, render and deliver marketing videos and short films with Crimson. Use for storyboards, stories with a cast and dialogue, enormous 3D worlds, AI video, filmed web pages, moving titles, AI pictures, voiceovers, music, sound effects, keyframes, timed graphics, 4K HDR delivery, and DaVinci Resolve handoff through the crimson_* MCP tools or the crimson CLI.
---

# Crimson video

Crimson keeps each video as a project: a `project.json` plus `assets/`, `renders/`, `exports/` and `logs/` under `.crimson/projects/<project_id>/` (or `$CRIMSON_HOME/projects/<project_id>/`). The app, the MCP tools, the CLI and the Web Studio all work on those same files. The installed app keeps its projects in `~/Movies/Crimson/projects/`, on Linux and Windows in `Crimson/projects/` in the videos folder.

## Usual order

1. `crimson_doctor`: check engines and key availability for the selected providers.
2. `crimson_create_project`, or `crimson_list_projects` then `crimson_get_project`.
3. `crimson_generate_storyboard`: one sentence with a web address in it is enough for a whole plan with shots, voice and music, in the `style` you name. A [short film](#short-films) needs no address. Or `crimson_add_shot` once per shot.
4. `crimson_world` for each [world](#worlds-and-film), until it is as good as a film still. Then `crimson_make_clip` for each clip, and `crimson_look` to see what became of it. `crimson render <project_id>` makes everything that is missing or out of date, sound included, and exports. It says the price first and stops above $2 without `--budget`.
5. Use `crimson_canvas` and `crimson_motion` for sizing, framing, animation and graphics. For delivery, call `crimson_assemble_video` with the requested formats.
6. `crimson_resolve_export`: FCPXML and EDL, with an optional live sync.

## Decide, don't ask

Everything Crimson makes is built in and set up in the app. That includes voice and music: they need no plugin, no other service and no choice of a model. So never ask the person for the name of a model, a provider or a voice, and leave `model` out of your calls. Pick the voice, its delivery, the music and the style that suit the video, say in a sentence what you picked, and change it when they do not like it. `crimson_provider` and `crimson_models` are for the day they ask for another model by name.

- **Voice and music** belong to a video. A line costs about a cent and a track 10 cents: make them without asking.
- **Pictures and film** cost more. Say once what the whole video comes to, and ask once, not again for every clip.
- **Sound effects** cost nothing extra: `crimson_add_sound` with a `prompt` makes one in about ten seconds, with the ChatGPT plan of the person and through Codex. When it says that Codex is missing, leave them out, go on, and mention it at the end.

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
| `crimson_add_shot` | **project_id**, **name**, **kind**, duration_ms, prompt, headline, subheadline, template, camera_motion, transition, image_path, video_path, blend_path, cast, dialogue | One shot added at the end |
| `crimson_cast` | **project_id**, name, kind, look, voice, picture, rename, make, remove | The cast of a film read, or one member added, changed, pictured or removed |
| `crimson_edit_clip` | **project_id**, **clip_id**, set, keep, position, delete | One shot or sound changed, moved or deleted |
| `crimson_words` | **project_id**, cut, remove_ums, shorten_pauses, captions, language | What is said in the video, with times. `cut` takes quotes and cuts the video there. Free, on this Mac |
| `crimson_world` | **project_id**, **clip_id**, scene, frames | A world built, kept on its clip and shown in pictures. Without `scene` and `frames`: how to write one |
| `crimson_make_clip` | **project_id**, **clip_id**, preview, budget_usd | That clip filmed, rendered or generated |
| `crimson_look` | **project_id**, clip_id, at_ms | Pictures of a finished clip, or one of every clip |
| `crimson_generate_storyboard` | **project_id**, brief, style, shot_count | Shots, voice lines and a music brief. They replace the current ones |
| `crimson_generate_image` | **project_id**, **prompt**, filename, model, aspect | A generated still in `assets/` |
| `crimson_generate_video` | **project_id**, **prompt**, filename, image_path, model, aspect, duration_ms | 3 to 15 seconds of AI video. `image_path` becomes its first frame |
| `crimson_add_voiceover` | **project_id**, **text**, voice, style, start_ms, volume | A spoken line on the voice track |
| `crimson_add_music` | **project_id**, **prompt**, start_ms, volume | An instrumental on the music track |
| `crimson_add_sound` | **project_id**, prompt, seconds or path, track (`effect`, `music`, `voice`), name, start_ms, volume | A sound effect made from words, or a sound file copied into the project, on the timeline. One that is much too quiet is made louder |
| `crimson_render_baku` | **project_id**, **shot_id**, preview | A Baku render and a reusable `.blend` |
| `crimson_render_blender` | **project_id**, **shot_id**, preview | A render from stock Blender |
| `crimson_canvas` | **project_id**, **size**, fps | Project canvas in even pixels or a preset such as `4k` |
| `crimson_motion` | **project_id**, motions, layers | Shot framing, keyframes and optional replacement of all timed layers |
| `crimson_assemble_video` | **project_id**, aspect, deliveries | Up to 12 requested outputs using existing media |
| `crimson_resolve_export` | **project_id**, mode (`fcpxml`, `sync`, `render`), lut | FCPXML 1.11, EDL, and the Resolve result |
| `crimson_update` | none | The newest version of the app, the command and this server together. Ask the user first |

`crimson_render_baku` and `crimson_render_blender` set the shot's `kind` to their own engine first.

## Style

`style` is `calm`, `upbeat`, `cinematic`, `hype`, or how the video should feel in the user's own words, and it stays with the project. Without one the brief decides, and when it does not say how the video should feel, one of the four is drawn at random. What the brief says goes before a style. Nothing is hype unless somebody asks for it outright or it was drawn. The planner knows all of this. When you plan shots yourself, start from here:

| Style | Tempo | A shot lasts | Titles | Comes in | Music |
| --- | --- | --- | --- | --- | --- |
| `calm` | 70 to 92 BPM | 4 to 8 seconds | `soft` | `fade`, `cut` within one subject | One level: guitar, piano, soft pads |
| `upbeat` | 104 to 118 BPM | 1.5 to 4 seconds | `stack`, `soft`, one `quote` | `cut`, a `punch` now and then | A groove with small lifts: indie pop, funk, light house |
| `cinematic` | 60 to 90 BPM | 3 to 8 seconds | `soft`, few words | Long `fade`, a hard `cut` on the peak | Piano, strings, one swell |
| `hype` | 128 BPM | 1 or 2 beats | `slam`, `stack`, `rows` | `punch`, `flash` on a drop | Build-up, drop, break, second drop |

In every style a video without a website is made of [worlds and film](#worlds-and-film), about half each, and one with a website has them where it counts. A calm video has no `punch`, `flash`, `slam`, `stack`, `rows`, `quote`, `fly` or `wall`, and no shot under two and a half seconds.

## Worlds and film

A slow zoom over a photograph is not a shot. A **world** is: an enormous place, built in 3D and lit like a photograph, that the camera travels through in one take. It is a shot of `kind` `baku_3d` with the `template` `world`. Its `prompt` says in two to four sentences the place, the hour and the light, the one impossible thing in it and how large that is, and the way of the camera. There are deserts, snow, mountains with or without a lake and the open sea; hewn stones, gates, columns, stairs, slabs; letters as tall as houses (the `headline`), liquid metal, a moon of any size, birds, snow, sand and embers; and a screen as large as a house, with the page whose address is in the `prompt` or the picture in `image_path`. There are no people, animals, forests or rooms: those are **film**, `gemini_veo`.

1. `crimson_add_shot` with the kind, the template and the prompt.
2. `crimson_world` with only `project_id` and `clip_id`. It explains the film set, shows six finished worlds and says what this one is for.
3. Write the program and send it as `scene`. It is built in a few seconds, kept on the clip, and shown in four pictures. `frames` picks others. When it does not work the answer says why.
4. Look: the subject whole and large, something near, something in the middle, a horizon, nothing burnt out, and one thing that cannot be. Correct it and send it again. Three rounds are normal.
5. `crimson_make_clip` with `preview` for a quick draft. In full a world takes about ten seconds a frame at 1920 × 1080, four minutes for every second of it, so leave that to `crimson render` or the Export button at the end.

When nobody writes a scene, `crimson_make_clip` and `crimson render` have the storyboard model write it, look at it and correct it, for about 20 cents.

Two ways join worlds and film into one take. They are the `transition` of the second shot:

- `through`: the world ends at an opening, a gate, a gap between columns, a ring of stones, behind which the next shot is already running, and the camera flies into it. The film behind it is made first and two seconds longer than its shot, because it is seen before its cut.
- `flow`: film begins with the last picture of the world or film before it and goes on from there. Its `prompt` says what happens next, not what is in that picture.

Begin with something we believe and end somewhere that cannot be, or the other way round, in one light and one direction of travel.

## Short films

"A three-minute short film about an old lighthouse keeper who finds a message in a bottle and answers it" is a whole brief. `crimson_generate_storyboard` turns it into a script of up to five minutes, a cast and dialogue. It needs no website, no logo and no brand.

**Ask first.** A film costs about 7 cents a second with Google, so three minutes come to about $13. The answer of `crimson_generate_storyboard` ends with the price of this one. Tell the person, and pass what they agree to as `budget_usd`. Without it nothing is made when the video still needs more than $2. `crimson render` has `--budget` for the same. Never choose the amount yourself.

**The cast** is everybody and everything that comes back: a person, a place or a thing with a `name`, a `look` in 25 to 50 words and, for whoever speaks, a `voice`. An animal that acts is a person. Crimson makes one picture of each when a shot first needs it, and makes every shot they are in with those pictures. `crimson_cast` changes them:

- another `look` or `picture` marks exactly the shots they are in as out of date, a new name (`rename`) marks none
- `picture` is an image on this computer, such as the person's own dog, product or drawing. `none` drops it again
- `make` makes the picture now, or another take of it

**Every shot is one camera setup.** The `prompt` says how near we are, who does what, the light, and what is heard. Name the cast in it and in `cast`, but do not describe them again.

- `gemini_veo`, 3 to 10 seconds, wherever somebody acts or speaks. `dialogue` has one line for each speaker, like `Tom: I thought nobody would ever write.` Allow 0.4 seconds a word and one second more. Its first frame is made with the cast, unless `image_path` has one
- a [world](#worlds-and-film), 4 to 8 seconds, for the wide shot that shows how small everybody is, and for dreams, memories and the moment in which the story leaves the ground
- `gemini_image`, 2 to 4 seconds with a slow move, only for a thing that lies still, and one shot in eight at most
- one `title_card` for the name of the film, near the start, as a [cinematic title](#cinematic-titles): `gold`, `molten` or `fog`

Music goes on the music track and gets quieter by itself when somebody speaks. Ask for none in a prompt. Only Gemini's picture models, directly or through Zen, are shown the cast's pictures. The others read the looks as words, and faces drift.

## Cinematic titles

The name of a film should not be plain type. Three templates of a `title_card` are built and lit in 3D. They are free and take a few minutes:

- `gold`: letters of gold laid into black rock, and a light that passes over them. Legends, history, drama
- `molten`: white-hot metal runs into the letters, embers rise. Action, revenge, sport
- `fog`: letters cut out of a dark wall, with light and mist behind them. Thrillers, mysteries, science

Give one 4 to 6 seconds, one to four words in `headline` and at most a short line in `subheadline`. Let it stand alone: no other text on it, a quiet moment before it and a hit in the music under its light.

**A title sequence** is the opening of a film, 20 to 40 seconds: five to eight shots without a story, all of one material and one light (macro film of ink, dust, metal or skin, and worlds), credits set small into the quiet part of the pictures, cut on the music, and the name of the film at the end. Ask `crimson_generate_storyboard` for "a title sequence for …" with the names of the people. When you plan it yourself, put each credit on the shot as text with `crimson_motion`: what they did in small type, the name below it, off the middle, 3 seconds at least. Never invent names.

**A filmed title** is letters in the real world, like a rusty sign in the desert at dawn or letters of ice that crack. It costs what film costs, about 40 cents:

1. A picture first (`gemini_image`, 3 cents): `The word "ASH" as five-meter letters of raw concrete, standing on a salt flat at dawn, seen from low down, long shadows. Exactly these three letters, spelled A S H, no other writing.` Look at it with `crimson_look` and check every letter.
2. Then turn it into film with `crimson_edit_clip`: `kind` `gemini_veo` and `keep` `start`, and in the prompt what moves: the light, dust, the camera. End it with `The letters stay exactly as they are.`

## Changing a clip that exists

People name videos and clips the way they think of them. `project_id` takes the id, the name, the path of a `.crimson` file or `open` for the video that is open in the app. `clip_id` takes the id, the name or `selected`.

`crimson_edit_clip` changes one shot (`shot-03`) or sound (`audio-02`). `set` holds only the fields that change, under the names `crimson_get_project` shows. A clip whose words, prompt or voice changed has to be made again: `crimson_make_clip`. A new length, place or volume needs nothing.

- A `prompt` always describes the whole clip, never only the change.
- Another `kind` in `set` turns the clip into that, in the same place and with the same length: a photo into film, a title into a world. Its media goes, so send the new `prompt` or `headline` along.
- `keep` says what stays of the picture the clip is now. `look`: the new one is made after it, and only what the prompt says differently changes, like the light. `start`: the film begins with exactly this picture. `nothing`: made from the words alone.

Every film, picture and world that was made stays on its clip as a take. The person switches between them in the app, for free, so making another one loses nothing.

For footage of people talking, read `crimson_words` first and cut by quotes: false starts, repetitions, whatever the short version does not need. Then `remove_ums` and `shorten_pauses`, and `captions` last.

Look at the clip first with `crimson_look`, say what making it again costs, make it, look again, and go on until they like it.

Use Crimson tools to update projects. Do not write `project.json` directly while the editor or a render can save it.

### Values

- `kind`: `website`, `title_card`, `baku_3d`, `blender_3d`, `gemini_image`, `gemini_veo`, `media`
- `prompt` of a `website`: the address. Several addresses with spaces between them make a wall. With one address a wall shows that site's own pages
- `camera_motion` of a `website`: `static` holds the top of the page, `fly` swings it in, `wall` is a tilted wall of pages, anything else scrolls
- `camera_motion` of an AI picture: `zoom_in`, `zoom_out`, `pan_left`, `pan_right`, `static`
- `template` of a `title_card`: `title_card` stands still, `soft` brings up one line after the other and lets them rest, `slam` throws one word after the other, `stack` builds a sentence line by line, `rows` runs words past each other, `quote` lights up word by word. `title_accent`, `slam_accent` and so on put the brand color behind them. `gold`, `molten` and `fog` are [cinematic titles](#cinematic-titles). Crimson saves those as `baku_3d`
- `template` of a `baku_3d`: `world` (see [worlds and film](#worlds-and-film)), `product_turntable`, `title_monolith`, `device_showcase`. The screen of `device_showcase` shows the picture in `image_path`, or the page whose address is in `prompt`
- `template` of a `blender_3d`: `product_hero`, `title_card`, `image_card_3d`
- `transition`, how a shot comes in: `cut`, `fade` (over the shot before it, footage too, in `transition_ms` or half a second), `punch` (lands too large and snaps to size), `flash`, `through` (out of an opening in the world before it) and `flow` (film that goes on from the last picture before it)

### Voice, music and effects

- `prompt` of a voice is spoken word for word. `style` directs it like an actor: who this is, attitude, pace, one habit. A key makes ten lines a minute; Crimson waits when there are more.
- The brief of a piece of music names the tempo ("128 BPM"), and changes get lines of their own that begin with their time in the video: `0:03.750 Drop: kick on every beat`, `0:26.250 Final hit: one impact, then echo`. The track is cut so that its drop and its last hit land there. Pictures pump on its beat in a hype video, and from 120 BPM on when no preset is picked.
- An effect has a moment: a door that falls shut on the cut, a whoosh into the title, wind under a silent world. Put it where it belongs with `start_ms`; the hit is what has to land on the cut, not the beginning of the file. Few and exact is better than many. The prompt says what makes the sound, how big and how near it is and how it ends: `One enormous low drum hit with a metallic edge, then a long dark tail`. One sound in each. `seconds` is 1 to 30, and hits need 3 to 5 for their tail.

## Framing and delivery

1. Read `crimson_get_project`. Keep the canvas unchanged for alternate export sizes. Use `crimson_canvas` to resize the working composition only when requested.
2. Use `crimson_motion`. Its `motions` keys are existing shot IDs. A supplied `layers` array replaces the whole stack, so merge it with the current layers first. Omit `layers` to preserve the stack. Keep image sources inside the project assets folder.
3. Position and scale use percentages. Rotation uses clockwise degrees. Key times are local milliseconds. Text, captions, shapes, callouts, images, cursors, adjustments, groups, nulls and cameras can span cuts. See `docs/motion.md`.
4. Titles: give a text layer an `animator` instead of fading the whole block. By `word` with `clip` and a `y` of 115 it rises out of its line; by `character` with a small `y` and `opacity` 0 it cascades. Keep one kind of movement through the film, 500 to 900 ms for each part and 25 to 90 ms between them. Move things that belong together with one `null` as their `parent`. Set `motionBlur` on what moves fast. A picture inside letters is a `matte`.
5. Use `crimson_assemble_video` with `deliveries` for alternate sizes. H.264 and PNG require SDR. PQ and HLG require HEVC or ProRes. Transparency and graphics-only output require ProRes 4444 or PNG. An HDR output does not recover clipped highlights from an SDR recording.

A 600 ms push into a shot can use this motion request.

```json
{"project_id":"reel","motions":{"shot-02":{"fit":"fill","keyframes":[{"property":"scale","time":0,"value":100,"easing":"easeInOut"},{"property":"scale","time":600,"value":135}]}}}
```

A title that rises word by word is one layer.

```json
{"project_id":"reel","layers":[{"id":"title","type":"text","text":"Made for autumn","fontSize":9,"width":80,"height":22,"start_ms":300,"duration_ms":3000,"animator":{"by":"word","clip":true,"in":{"y":115,"duration":800,"stagger":70,"easing":"bezier","curve":[0.16,1,0.3,1]},"out":{"opacity":0,"duration":300,"stagger":20}}}]}
```

An HDR master and a portrait SDR cut can share one export request.

```json
{"project_id":"reel","deliveries":[{"width":3840,"height":2160,"codec":"hevc","color":"pq","rate":"29.97","quality":"high"},{"width":1080,"height":1920,"codec":"h264","color":"sdr","rate":"29.97"}]}
```

## CLI

Run it as `./bin/crimson` from the repository. `crimson --help` is the authority if this list and the binary disagree, and `crimson audio --help` shows one command.

```sh
crimson doctor [--json]
crimson app
crimson studio [--port 4310] [--open]
crimson mcp
crimson update
crimson providers
crimson models [--provider zen]
crimson captions <project_id> [--import FILE.srt | --transcribe] [--layers]
crimson provider <project_id> [--active gemini|openai|anthropic|zen] [--model ID] [--director ID] [--director-model ID] [--images openai|gemini|zen] [--voices openai|gemini|zen] [--videos zen|gemini] [--image-video zen|gemini|auto]

crimson init "Launch Reel" [--id ID] [--brief TEXT] [--provider ID] [--aspect 16:9|9:16|1:1|4:5|3:2|21:9] [--size 4k|WxH] [--fps 30] [--brand NAME] [--color "#ff2e4c"]
crimson list [--json]
crimson show <project_id> [--json]
crimson plan <project_id> [--brief TEXT] [--style calm|upbeat|cinematic|hype|"OWN WORDS"] [--shots 12] [--template]
crimson shot add <project_id> --name NAME --kind KIND [--duration-ms 3000] [--prompt TEXT] [--headline TEXT] [--template NAME] [--transition cut|fade|punch|flash|through|flow] [--cast "Rosa, Tom"] [--dialogue "Tom: I thought so."]
crimson cast <project_id> [--json]
crimson cast <project_id> NAME [--kind person|place|thing] [--look TEXT] [--voice TEXT] [--picture FILE|none] [--rename NAME] [--make] [--remove]

crimson world <project_id> <shot_id> [--scene FILE.js] [--frames 1,48,96]
crimson render <project_id> [--shot ID] [--preview] [--budget DOLLARS]
crimson gemini image --prompt TEXT --out FILE [--model MODEL] [--aspect 16:9]
crimson gemini video --prompt TEXT --out FILE [--image FILE] [--seconds 5] [--model MODEL] [--aspect 16:9]
crimson audio voice <project_id> --text TEXT [--voice Kore] [--style "warm, unhurried"] [--at MS] [--volume 100]
crimson audio music <project_id> --prompt TEXT [--at MS] [--volume 70]
crimson audio effect <project_id> --prompt TEXT [--seconds 2] [--at MS] [--volume 100]
crimson audio import <project_id> --file FILE [--track effect|music|voice] [--at MS] [--name NAME] [--volume 100]
crimson audio remove <project_id> <audio_id>
crimson audio voices
crimson baku run <project_id> <shot_id> [--preview]
crimson blender render <project_id> <shot_id> [--preview]
crimson blender open <blend_file>
crimson canvas <project_id> --size 3840x2160 [--fps 30]
crimson motion <project_id> --file motion.json
crimson assemble <project_id> [--size 4k|WxH] [--rate 23.976|29.97|59.94|FPS]
    [--codec h264|hevc|prores422hq|prores4444|png] [--color-space sdr|pq|hlg]
    [--alpha|--graphics-only] [--quality draft|standard|high|maximum] [--mbps N] [--preset NAME|--batch]
crimson resolve export <project_id>
crimson resolve sync <project_id> [--mode sync|render|fcpxml] [--lut FILE]
crimson opencode direct <project_id> --prompt TEXT [--model MODEL]
```

`crimson plan <project_id> --template` writes the starter storyboard offline without a key.

## Baku and Psychoscript

Baku (`ba`) runs a warm, headless Blender 5.3 that you drive with JavaScript. For places, landscapes and large things write a [world](#worlds-and-film) with `crimson_world`: its film set has the light, the ground and the camera ready. For a product or a device try a built-in template first, and write a script from nothing only when neither gives the shot you want.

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

- For a missing provider, have the user save the appropriate API key in Settings or set `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENCODE_API_KEY` or `GEMINI_API_KEY` in the process starting Crimson. Never inspect credentials or paste keys into project data, chat or tool arguments. For an incorrect workspace, check `CRIMSON_HOME` and launch OpenCode with `--standalone`.
- Respect each task's selected provider and model. OpenAI, Anthropic, Gemini and Zen support built-in Director edits and storyboards. The automatic Director follows the planner except on Gemini projects, which keep the external CLI where it is installed unless Gemini is explicitly chosen for Director. A qualified command-line model override uses OpenCode and its existing authentication. See `docs/providers.md`.
- A Zen key covers its own text, image, video, speech and timed transcription routes, including Gemini and Nano Banana models. Inspect accessible IDs using `crimson models --provider zen`. The project kind names `gemini_image` and `gemini_veo` also apply when another provider generates the media.
- Import a local SRT with `crimson captions ID --import FILE.srt`. Only use `crimson captions ID --transcribe` when the user authorizes paid transcription of the exported audio through Zen.
- **Something is missing**: `crimson setup` gets Python, Chrome, Baku and Blender. The installed app does it by itself. Without a connection moving titles become still cards.
- **A shot has `status: "error"`**: read its `last_error`, fix the cause, and render that shot again.
- **Titles**: still ones are set with macOS CoreText (`bridges/title_card/render_card.js`) or by Crimson on Windows and Linux (`native/port/card.c`), moving ones are filmed in Chrome (`bridges/web/scene.html`). For the name of a film, use a [cinematic title](#cinematic-titles). For a brand in 3D, use `baku_3d` (`title_monolith`) or `blender_3d` (`title_card`).
- **A Baku error**: it returns `code`, `message` and `fix_hint`. Apply the hint before you change anything else.
