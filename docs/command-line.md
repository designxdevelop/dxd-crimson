# Command line

Three commands take a brief to an MP4:

```sh
crimson init "Launch teaser" --id teaser --aspect 9:16
crimson plan teaser --brief "A 15-second teaser for my podcast. Fast cuts, dry voice."
crimson render teaser
```

`plan` uses your saved storyboard model. The default is Gemini. Add `--template` to begin with a starter storyboard and no key.

With no saved style, the planner develops a direction from the brief. Choose a preset with `--style calm`, `upbeat`, `cinematic` or `hype`, or give your own direction with `--style "quiet nature documentary"`. Use `--style ""` to clear a saved style. The app has the same choice beside **Create storyboard**.

## Direct the whole film

Use [Cinemify Storyboard](storyboard-direction.md#command-line) to save a brief, preview a board-wide proposal and choose which shots to update. For a local-only check of a saved production, use `crimson render teaser --dry-run`. Check the listed methods, then use `--budget 0` to disallow paid media in the render.

### Start with local motion

```sh
crimson init "First light" --empty --id light --fps 24
crimson direction light --local --review 2
crimson plan light --local --site story --target 12 --brief "A film about the things a harbor leaves on the shore. Dawn, one tide, no narration."
crimson render light --dry-run --preview --budget 0
crimson preview-film light
crimson render light --dry-run --budget 0
crimson render light --budget 0
```

`plan` can charge for writing. A brief containing a URL uses page content for context by default. Use `--site show` to allow a page walkthrough, or `--site-text FILE` to supply the text without reading a site. Use `--no-local` when you want the normal provider workflow. `preview-film` builds a separate MP4 from local pictures and existing media. It cannot start paid generation. The [offline example](../examples/direction/README.md#tideline) includes a complete response for trying the workflow without a provider.

### Combine local 3D and AI video

Use `crimson plan light --mixed --brief "Open on a 3D harbour crane, cut to AI video of its operator, then return to the same crane."` to replace a storyboard. To keep the existing shots and change the mode, use `crimson direction light --mixed`.

Check `crimson render light --dry-run` for the methods and media estimate. `crimson preview-film light` saves eligible local renders and reports `needs_setup` if missing clips prevent assembly. `render --preview` changes quality and can still order AI clips.

### Bring in a model or a light

```sh
crimson prop light crate --file crate.glb
crimson panorama light courtyard --file courtyard.hdr
crimson prop light --json
crimson panorama light --json
```

The local writer can refer to the names `crate` and `courtyard`. Use `crimson prop light crate --add` for an independent moving test of the model without a writing request. The panorama is available to the set through `environment.panorama.source`. It is never forced onto an existing shot. See [model placement](mesh-import.md) and [lighting](baku-scenes.md#light-a-set-from-a-location).

## One command for everything

The app, the `crimson` command and the MCP server use the same program. On Windows, open a new terminal after installation. On Linux, put `~/.local/bin` on your PATH. Update from the app, with `crimson update`, or by asking your agent, which has a `crimson_update` tool. All three change together. If the app is open, it asks you there when to restart.

```sh
crimson doctor
crimson assemble motion-study --size 4k --codec hevc --color-space pq
crimson assemble motion-study --batch
crimson setup
crimson update
crimson migrate
```

`crimson migrate` moves older project folders in the workspace into combined `.crimson` packages beside them. The desktop app does the same when Home opens. Each package keeps every timeline, take, asset, render, export and saved version.

`setup` gets missing copies of Python, Chrome and Baku on supported systems. Baku supplies its own headless runtime. Only standalone legacy scenes need a separate Blender installation. Windows and Linux also download the Words speech model. Automatic setup at launch defers Chrome until a page capture or web title needs it. Reading website text for a story uses Python and the system curl. The app keeps its own tools in `~/Library/Application Support/Crimson/tools` on Mac, `%LOCALAPPDATA%\Crimson\tools` on Windows and `$XDG_DATA_HOME/crimson/tools` (normally `~/.local/share/crimson/tools`) on Linux. See [Linux ARM64 and other platform differences](platform-parity.md).

`setup` also installs the portable [Crimson skill](../skills/crimson/SKILL.md) and links it into every detected agent harness. The canonical copy is `~/.agents/skills/crimson/SKILL.md`; OpenCode (`~/.config/opencode/skills/crimson`), Claude Code (`~/.claude/skills/crimson`), Codex (`~/.codex/skills/crimson`), Cursor and other detected harness folders link to it. T3 Code reads `~/.agents/skills` directly. The OpenCode `/crimson` command is refreshed at `~/.config/opencode/commands/crimson.md`. Run `crimson setup --skills-only` to refresh only the skill and links, repeat `--skill-dir PATH` to link another harness skill folder, or `--no-skills` for tools only. The skill is instructions; each harness still needs Crimson's MCP server or the `crimson` command available.

For `audio voice` and `audio import --track voice`, an omitted `--at` finds the first gap long enough for the line around existing voices and dialogue. Give a time in milliseconds, including `--at 0`, to place it exactly. The agent tools use `start_ms` for the same choice.

`words` writes down what is said and [cuts the video by its text](editing.md#cut-the-words):

```sh
crimson words interview
crimson words interview --cut "sorry, let me start again" --no-ums --no-pauses --captions
crimson words interview --edit 4-6="the new wording" --relisten
```

`--edit FROM-TO="new wording"` replaces a word passage, counted from zero as in the printed text, without cutting picture or sound. Captions made by Words update; a voiceover's prompt takes the new line so `crimson make` can speak it again. Repeat `--edit` for more passages. `--relisten` forgets hand-edited wording and cached transcription before listening again.

## Offline sound effects

Blood Sound and Bloodsynth run locally on Mac, Windows and Linux. Use a new filename for each preview. No provider account or open project is needed.

The [effects library](editing.md#sound-effects) includes 177 Blood Sound presets and the original 48 Bloodsynth presets. `crimson audio presets --json` lists each ID and engine. The original IDs still work. Use `air_whoosh`, `cloth_zipper` and `camera_shutter` to select the newer sounds with similar names.

```sh
crimson audio presets --json
crimson audio preview --preset wood_heavy --seed 4 --out keyboard.wav
crimson audio preview --preset wood --pitch 60 --force 85 --seed 7 --out knock.wav
crimson audio effect film --preset wood --pitch 60 --force 85 --seed 7 --anchor shot-02@625 --name Knock
crimson show film --json
crimson audio rerun film audio-01 --preset glass --pitch 40
```

Use the clip ID from `show` in place of `audio-01`. An anchor like `shot-02@625` follows the shot, 625 ms after it starts. Use `--at 2625` instead for a fixed time. Without either option the effect starts at zero. Add `--volume 0` through `--volume 100` to set the mix level.

Pitch and force run from 0 to 100. Both default to 50. The variation seed runs from 0 to 2147483647 and defaults to 0. Rerunning keeps the clip ID, timing, compatible trims, mix settings and any controls you omit. The 48 kHz, 24-bit stereo WAV and its settings travel with the project.

In MCP, call `crimson_bloodsynth` with `action` set to `list`, `preview`, `add` or `update`. Preview returns a local WAV path in the workspace. Add takes a `project_id`, `preset` and optional `anchor` or `start_ms`. Update takes a `project_id`, `clip_id` and the controls to change.

## Offline instruments and loops

List all 136 pitched instruments and 12 kits, or preview a part without opening a project. Each JSON row gives the engine and a `hits` list for kits. Existing IDs, including `reese`, keep their Bloodsynth sound. Use `reese_bass` for the Blood Sound version. The three `audio music` commands below layer eight seconds of bass, chords and drums at the start of `film`.

```sh
crimson audio instruments --json
crimson audio preview --instrument jazz_grand --notes "C4+E4+G4 ~ . D4" --velocities "95+70+80 . . 62" --out keys.wav
crimson audio preview --instrument kit_studio_tight --notes "kick+closed-hat . snare open-hat" --velocities "110+55 . 102 68" --division 16 --out beat.wav
crimson audio music film --instrument sub --notes "D2 . A1 ~" --bpm 120 --repeats 4 --at 0 --volume 65
crimson audio music film --instrument pad --notes "D4:min7" --division 1 --repeats 4 --at 0 --volume 40
crimson audio music film --instrument kit --notes "kick+closed-hat closed-hat snare+closed-hat open-hat" --repeats 4 --at 0 --volume 55
crimson show film --json
crimson audio rerun film audio-01 --instrument pluck-bass --force 65 --seed 7
```

Use the bass clip ID from `show` in place of `audio-01`. Rerun changes only the settings you supply. The clip keeps its position, mix and compatible trims. To replace the whole phrase, supply a new `--notes` string.

- **Notes.** Quote 1–16 space-separated steps. Use C1–B6, including common sharps and flats (`F#3`, `Bb4`). Add `:maj`, `:min`, `:5`, `:sus2`, `:sus4`, `:7`, `:maj7` or `:min7` for a chord, or join up to four pitches with `+` to name the exact voicing. A dot (`.`) rests for one step. Each `~` holds the preceding note or chord for one more step.
- **Velocity.** Optional `--velocities` takes one space-separated entry per step. Use `1`–`127` for each played note or hit, joining simultaneous velocities in the same order with `+`. Use `.` for a rest, a hold or the default intensity. Supplying new `--notes` clears previous velocities unless you send replacements.
- **Drums.** Choose hit IDs from the instrument’s `hits` list. The ten style kits offer 41 hits each and `analog_drum_kit` offers 12. With `kit`, choose `kick`, `snare`, `clap`, `tom`, `closed-hat`, `open-hat`, `ride` or `crash`. Join simultaneous hits with `+`. Use `.` for a rest. Drum tails ring across steps without ties.
- **Timing.** `--bpm` takes 60–240 (default 120). `--division` sets the step length to a quarter (4, default), eighth (8) or sixteenth (16) note. A single step also accepts a whole (1) or half (2) note. `--repeats` counts total plays, 1–8 (default 1). The full clip can last up to 60 seconds.
- **Mix.** `--force` controls playing intensity (0–100, default 50). `--seed` selects a repeatable variation (0–2147483647, default 0). When adding a part, use `--name` to label it and `--volume` for its mix level (0–100, default 70). Music gets quieter under speech. Set `--at` in milliseconds (default 0) or use `--anchor shot-02@625` to follow a shot.

CLI and MCP previews write the full WAV without changing the project. The editor plays as many complete cycles as fit in 16 seconds. Adding a clip saves the full part and its editable settings.

In MCP, call `crimson_instrument` with `{"action":"list"}` or `{"action":"preview","instrument":"electric","notes":"D4:min7"}`. Preview returns the workspace WAV path. Use `add` with `project_id`, `instrument`, `notes` and optional `velocities` to save a music clip. Only `add` accepts `name`, `volume` and either `start_ms` or `anchor`. Use `update` with `project_id`, `clip_id` and the settings to change.

### MIDI input

```sh
crimson audio midi --json
crimson audio midi record --input 1 --instrument kit_studio_tight --steps 16 --bpm 120 --division 16 --layout saved
```

Select the one-based `input` from a fresh list. Recording waits four beats, then captures one pass. Terminal and MCP capture are silent. For a click, live sound or pad learning, use [Music → MIDI](editing.md#midi-keyboards-and-drum-pads). Choose 2–16 steps, 60–240 BPM and division 4, 8 or 16. `saved` uses the controller’s saved layout in this workspace. `pads` starts the bank at note 36. `gm` uses General MIDI percussion assignments.

In MCP, call `crimson_midi` with `{"action":"list"}`, then `{"action":"record","input":1,"instrument":"kit_studio_tight"}` when the player is ready. Both interfaces return `instrument`, `notes`, `velocities`, `bpm` and `division` without modifying the project. Pass these fields to `crimson_instrument` with `action` set to `preview` or `add`.

## Music and described effects

For music from a description, use `crimson audio music` with `--prompt` and an optional genre. Use `crimson audio effect film --prompt "A door closing in a stone hall"` for an effect made through ChatGPT. Use `crimson audio rerun` with feedback to revise a prompted sound. In MCP, start with `crimson_add_music` or `crimson_add_sound`. Revise the prompt with `crimson_edit_clip` followed by `crimson_make_clip`.

```sh
crimson audio music film --prompt "Warm strings and soft drums" --genre Cinematic
crimson audio rerun film audio-01 --feedback "More low strings and a slower ending"
crimson audio rerun film audio-02 --feedback "Closer and a longer tail"
```

## Command access and workspace

On macOS, the command links to the app. The link goes into the first of `/opt/homebrew/bin`, `/usr/local/bin` and `~/.local/bin` that the app can write to. A `crimson` of your own, such as a source build, stays as it is and does not follow the app. If Terminal cannot find the command, make the link yourself:

```sh
sudo mkdir -p /usr/local/bin
sudo ln -s /Applications/Crimson.app/Contents/MacOS/Crimson /usr/local/bin/crimson
```

The installed app keeps its workspace in `Crimson` inside Movies on Mac and Videos on Windows and Linux. Linux follows the desktop's configured videos folder. A source build uses `.crimson` by default. Set `CRIMSON_HOME` or pass `--workspace DIR` to change it. See `crimson --help` for the full command list.

`crimson mcp` is the local stdio server that [your agent](../README.md#ask-your-agent-for-a-video) starts. It can also apply [motion data](motion.md), change model choices, export a batch and hand the timeline to DaVinci Resolve.


## Story, plans, graphics and delivery

The 1.5 workflow is available from the CLI and MCP as well as the native Workshop in the desktop app:

```sh
crimson story light import beats.md --url https://example.com/lamp --assets logo.png
crimson story light plan --local --review > board.json
crimson story light apply board.json
crimson story light animatic --voices temp --score draft
crimson edit light plan "Give beat four a close-up and cut the second line" > edit.json
crimson edit light apply edit.json --dry-run
crimson edit light apply edit.json --key beat4-cut
crimson render light --aspect 9:16 --out harbor-short.mp4 --background
crimson jobs light --follow
```

Commands that take a project can run with `--background`. They return a job ID immediately, write output to `logs/job-<id>.log` in the project folder, and record progress in the job ledger. `crimson jobs <project> --follow` waits for active jobs and prints the final state. `crimson render` also accepts `--aspect` and `--out` for a delivery copy.

Story commands edit beats and lines (`story <project> beat <id>` / `story <project> line <id|add>`), regenerate only changed unapproved beats and export Fountain, plain text or JSON. `crimson edit <project> ripple|roll|slip|cut-text|replace-line|jl|marker|crossfade|auto-level ...` covers text-based edits, and `crimson transitions` manages saved fades and transitions.

```sh
crimson graphics templates
crimson graphics preview lower-third --data '{"title":"Harbor Light"}'
crimson graphics apply light lower-third --data '{"title":"Harbor Light"}'
crimson continuity light check --json
crimson continuity light shotlist
crimson shorts light highlights --count 3
crimson shorts light make --from 0 --aspect 9:16 --captions
crimson checkpoint light save "Rough cut"
crimson checkpoint light compare "Rough cut" "current"
crimson manifest light
crimson verify light
crimson relink light --from /old/media --to /new/media --apply
crimson publish light --target /Volumes/Publish
crimson cache light stats
```

Every command prints human text by default and structured JSON with `--json`. `crimson jobs <project>` lists the persistent job ledger, while `--follow` waits for jobs to finish. Export writes `exports/<project>-manifest.json` with SHA-256 checksums, which `crimson verify <project>` checks again (`crimson verify <project> --media` verifies source media hashes instead). Record media hashes with `crimson hash <project>` before moving files so relinking can verify replacements.

## Budget, shared rules and anchored cues

The project keeps one ledger shared by the desktop editor, the CLI and MCP. Reserve known cost before a provider request, record the submission job ID, and reconcile unresolved work before retrying. Cancellation alone never refunds a reservation.

```sh
crimson budget film set_limit --limit 2
crimson budget film reserve --kind batch --target shot-01 --amount 1.40 --key batch-a
crimson budget film submit --order order-1 --job job-a
crimson budget film unresolved --order order-1 --note "restart during submission"
crimson budget film reserve --kind image --target shot-02 --amount 0.70 --key img-b
crimson budget film reconcile --order order-1 --outcome confirmed_unbilled --note "provider confirms"
crimson budget film retry --order order-2
crimson budget film local_start --shot shot-01 --key render-key --frames 48
```

`crimson budget film --json` lists the limit, committed and remaining cents, orders, waiting orders, receipts and local progress. Unknown prices are refused without creating an order. Local work continues when the paid limit is full.

Pin creative rules and keep website/brand evidence:

```sh
crimson rule film add "Keep the accent on the opening only" --pinned --scope shot-01,shot-02 --except shot-02
crimson rule film evidence brand_color "#ff2e4c" --source https://example.com --quote "theme accent"
crimson rule film propose changes.json          # preview rule changes, affected shots and exceptions
crimson rule film propose changes.json --apply  # save; pinned changes need approved IDs and a reason
```

`changes.json` is a `RuleProposal`: a full `rules` list, optional `approved` rule IDs and a `reason`. Pinned rules cannot be changed or dropped without explicit approval. Planning prompts include the pinned rules, scope, exceptions and source evidence.

Anchor sound cues to shot edges or contacts. Trimming or moving earlier picture carries the cue with it; a manual move detaches it. Pronunciation rules change only the generated voice, never printed captions, and earlier voice takes stay available.

```sh
crimson audio import film hit --file hit.wav --track effect --anchor end:shot-02+150
crimson audio voice film --text "The tide turns." --anchor shot-02@1200 --pronounce "tide=tyde"
crimson audio anchor film audio-01 cut:shot-02
crimson audio pronounce film audio-02 "Blood=blud,crimson=Krim-sun"
crimson audio take film audio-02
crimson audio take film audio-02 1
```


## Preview and apply beat cuts

`crimson beats` reads one local sound and prints a JSON preview. Use a project and audio clip ID, a project path, or `open selected` for the sound selected in the editor.

```sh
crimson beats film audio-01 --every 4 --first 2 --offset-frames -1 --skip 6,14
```

Review the `cuts` array. Each entry names the one-based beat, zero-based timeline frame and original shot. `beats_ms` and `beat_frames` are absolute timeline positions before the offset. `source` is `audio` for measured hits or `score` for an editable local music part. An empty list of cuts can still have useful beat positions.

Repeat the same command with the returned `preview_id` to apply. Use the returned `undo_key` to reverse that batch. Replace the placeholders below with those values.

```sh
crimson beats film audio-01 --every 4 --first 2 --offset-frames -1 --skip 6,14 --apply PREVIEW_ID
crimson edit film undo UNDO_KEY
```

The default is every fourth beat starting with beat 1. `--every` accepts 1, 2, 4 or 8. `--first` ranges from 1 through that interval. `--offset-frames` allows a shift of up to one second in either direction (keeping Beat 1 when video precedes the audio start). `--tempo` accepts `0.5x`, `1x`, or `2x`. `--skip` takes unique beat numbers from the preview. If the project, file or choices change, preview again. Undo refuses to overwrite later edits. See [Cut video on beats](editing.md#cut-video-on-beats) for detection limits.

## Creative editing and finishing (2.4 & 2.5)

All mutating commands below commit via `save_edit_group` and return an `undo_key` reversible with `crimson edit <project_id> undo <undo_key>`.

```sh
crimson speed film shot-01 --preset ramp_in [--reverse on|off] [--fit] [--reset] [--preview]
crimson effects list | apply film shot-01 film-punch | save film shot-01 "My Look" | clear film shot-01 | delete ID
crimson reframe film shot-01|all --aspect 9:16 --smooth 0.6 [--preview] [--clear]
crimson arrange film section add Intro --start-ms 0 --duration-ms 8000 | move ID --start-ms 1000 | remove ID | list
crimson arrange film loop repeat audio-01 --count 2 | link audio-01,audio-02 | detach audio-02 | sync audio-01
crimson track film shot-01 --x 0.5 --y 0.5 --w 0.14 --h 0.14 | attach LAYER TRACK | callout TRACK "LABEL"
crimson mask film shot-01 set --type chroma --color "#00ff00" --tolerance 0.35 | remove-bg | behind-subject --headline "HERO" | clear
crimson color list-luts | film shot-01 grade --exposure 0.2 --contrast 115 | lut import look.cube | match shot-02 | reset
crimson mixer film show | bus voice --eq 0,2,1 --comp on --hpf 80 | sidechain --enabled on --threshold -24 --ratio 4 | loudness --target -14 | measure | stems --out DIR --format wav
crimson graphics save-selection film "My Title" --layers l1,l2 --category Custom
```

## Edit the timeline from the command line

Timeline edits use the same typed operations as the desktop editor and MCP. Anchored cues follow cuts, manual sound moves detach, captions and overlays are cut with `cut`, and unanchored music keeps its own start clock.

```sh
crimson edit trim film shot-02 --duration-ms 2500
crimson edit split film shot-01 --at-ms 1000
crimson edit cut film --from-ms 500 --to-ms 1000
crimson edit transition film shot-01 fade --ms 400
crimson edit fade film audio-01 --in 120 --out 300
crimson edit volume film shot-01 --value 80
```

`edit transition` accepts `cut`, `fade`, `punch`, `flash`, `through` and `flow`. `edit fade` clears a value with `none`. Splitting audio gives the head the existing anchor and fade-in, and the tail a fresh fade-in of zero and no anchor. The matching MCP tool is `crimson_edit_timeline`.
