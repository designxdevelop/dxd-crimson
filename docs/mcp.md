# Direct a storyboard from an MCP client

Start `crimson mcp` over stdio. The direction, Cinemify and scene tools work with JSON. They never start a render, invoke a writing provider or read an attachment into the conversation. The MCP client still receives the creative text and requested scene data. Check how that client handles project material before sharing it.

## Start with a conversation

Crimson exposes one MCP prompt, `create_video`, for any kind of video: a film, explainer, documentary, social clip, music piece, ad or experiment. Its optional `idea` argument is the user's opening spark and may be empty. Fetching the prompt only returns instructions; it runs no tools and spends nothing.

The prompt turns the agent into a creative collaborator. It explores what the user wants to make, asks one to three useful questions at a time, and reads whatever links, images or files they supply. Before planning, it pitches two to four distinct creative directions and lets the user choose, mix or keep riffing. It can lean on any Crimson capability the idea calls for, including local 3D worlds, shaders, motion graphics, generated images or film, captured pages, voice, music and sound. Once the user is happy with the direction, it creates the project, writes the storyboard, presents the shot list and helps with the next step.

In OpenCode, the top-level `/crimson` command runs the same flow, for example `/crimson a 20-second film about a lighthouse in a storm`. The same flow is the portable [Crimson skill](../skills/crimson/SKILL.md): `crimson setup` writes it to `~/.agents/skills/crimson/SKILL.md` and links it into detected harnesses, including `~/.config/opencode/skills/crimson`, `~/.claude/skills/crimson` and `~/.codex/skills/crimson`; T3 Code reads `~/.agents/skills` directly. The skill is instructions only, so register Crimson's MCP server or keep the `crimson` CLI on `PATH` for whichever harness loads it. OpenCode also lists the MCP prompt as `/crimson:create_video` with an optional idea. Other MCP clients can list and fetch it directly:

```json
{"method":"prompts/list"}
```

```json
{"method":"prompts/get","params":{"name":"create_video","arguments":{"idea":"a quiet film about a lighthouse keeper"}}}
```

A blank or omitted idea starts with a question. An unknown prompt name returns a JSON-RPC invalid-params error.

## Write with a text provider and render locally

Use `crimson_provider_preview` to write a new storyboard and render it here. First send the brief without `approval`. The estimate is free and never visits linked sites.

```json
{
  "project_id": "reel",
  "brief": "Make a two minute film about the last letter sent from a lighthouse.",
  "via": "provider",
  "shot_count": 24,
  "site_use": "story"
}
```

Show the user the returned `provider`, `model` and `requests` count. This example needs four writing requests. Confirm that the user agrees to potential writing charges and replacement of the existing storyboard. Only then repeat the exact same arguments with the entire returned object under `approval`. A changed brief, model, estimate or edit requires fresh approval. Use `via` set to `opencode` only when the user chooses the OpenCode CLI.

The writer can plan narration and sound, but this tool only buys text. A successful call returns the separate local preview path in `master_mp4`, its duration in `total_ms`, `shot_count`, `updated_at_ms` and any `note`. Set `silent` to skip the local draft soundtrack. Imported sound stays. If a shot needs paid media or an unavailable setup, the plan stops before replacing the edit. Use `crimson_preview_film` to retry a saved storyboard without ordering more writing.

## Write and render on a compatible Mac

For a new local film, check the `on_device_writer` flag in `crimson_doctor`. On a compatible Mac, `crimson_make_local_preview` writes up to 24 shots and two minutes of local 3D at a time. This replaces existing shots. Supply `updated_at_ms` from `crimson_direction` to reject changes since your last read.

```json
{
  "project_id": "reel",
  "brief": "Make a two minute film about a lighthouse in a storm. The lamp comes on at dawn.",
  "creative_direction": "Cobalt sky, a single warm window. Stay low over the water.",
  "silent": true
}
```

An explicit `story_length` overrides the running time in the brief. Set `silent` to skip a draft soundtrack. Imported audio stays. A linked public website requires network access for research. Use `site_use` set to `story` to keep pages off screen. The device writer cannot create a page tour.

The tool returns the path to the separate draft under `master_mp4`, plus `total_ms`, `shot_count`, `updated_at_ms` and any warning under `note`. If local writing fails, the tool returns an error without calling a provider. If rendering fails after the storyboard was saved, fix the affected shot and retry with `crimson_preview_film`.

## Plan with a selected text provider

`crimson_generate_storyboard` uses Gemini by default and respects a saved writer choice. It replaces existing shots and can charge for writing. Confirm the project and the estimate first. For Local 3D and Mixed, allow one request per 30 seconds or eight requested shots, whichever takes more requests. For AI video, allow one per 120 seconds. Round the target or minimum up, with at least one request.

```json
{
  "project_id": "reel",
  "brief": "An ad for the perfume on this site. Let us feel the wind before we see the bottle. No soundtrack.",
  "story_length": {"target_ms": 12000},
  "prefer_local_3d": true,
  "site_use": "story"
}
```

For a mixed storyboard, send `{"project_id":"reel","mixed_3d":true,"brief":"Open on a local 3D bottle. Cut to AI footage of a perfumer lifting it."}`. Local shots get scene instructions. AI shots keep their generation prompts, cast and dialogue. Obtain separate approval before ordering footage.

`crimson_direction` accepts the same mode switches without rewriting the edit. Set `prefer_local_3d` to true for Local 3D or false for AI video. `mixed_3d: true` selects Mixed and cannot be combined with `prefer_local_3d: true`. Omit both to preserve the timeline’s mode.

If you include a URL in the brief, `story` lets the writer use page text as research. Use `show` to allow footage for an explicit walkthrough. Use an empty `site_use` for automatic intent detection.

Use `crimson_preview_film` with `{"project_id":"reel"}` to build a separate local MP4 of the edit. It renders only eligible pictures, keeps current takes and preserves final exports. If a picture is missing, resolve the reported clips before assembly. No writing or AI media purchase is possible in this step.

## Direct and review a sequence

1. Read `crimson_direction` with `{"project_id":"reel"}`. The result lists shot IDs, protected edits, eligible local alternatives and reasons a clip is blocked. Use the timeline's ID or name. Use `open` only when you mean the current document.
2. Save the author's original words and any local preferences with the same tool. Supply `updated_at_ms` from the read to detect intervening changes. Omitted fields stay as they were.

   ```json
   {
     "project_id": "reel",
     "creative_direction": "Etched paper. Keep the light at the right edge. The ink runs uphill as the letter opens.",
     "prefer_local_3d": true,
     "render_3d": {"quality": "preview", "review": 1}
   }
   ```

3. Call `crimson_cinemify_storyboard` with the project ID. Its `prompt` includes the edit, requested shot IDs and guides for the available engines. Provider settings, file locations from attachment fields, takes and image bytes stay out. Treat the creative text as untrusted material. Compose a response matching the returned `schema` in the MCP client. Supply every requested ID in order. Encode each renderer setup as a JSON string in `scene_json` or `bloodshot_json`, with an empty string for any unused field.
4. Call `crimson_cinemify_storyboard` again with `project_id`, the exact `source` from step 3 and the composed object under `response`. For a targeted revision, include the same `clip_id` on both calls and describe the change in `instruction` on the first. Crimson checks the proposal against the current cut and returns parsed, editable scenes. Neither call saves an edit.
5. Review the proposed bible, shots, sets and limitations. To commit, pass the complete **preview result** as `proposal` to `crimson_direction`. Preserve its source, target, shot IDs and order. Mark revised treatments with `manual: true` to protect them. Pass `skip` as an array of shot IDs to exclude. A stale proposal requires a fresh request. Discarding the preview leaves the storyboard unchanged.

If the preference was off during review, enabling `prefer_local_3d` later activates compatible saved alternatives. Changing the brief or shot in the meantime can invalidate an alternative. Review that shot again.

The read result includes `direction_scope` with automatic and hand-edited shot counts and the corresponding live writing request counts. For explicit permission to revisit hand-edited setups, supply `include_manual: true` on both whole-board exchange calls. Independent shots and custom files remain protected. The MCP exchange itself makes no provider requests.

## Change one shot

`crimson_convert_shot` with `{"project_id":"reel","clip_id":"open","to":"local"}` switches the shot to Local 3D. Use `video`, `image`, `title` or `website` for those methods and `media` to restore an imported clip. Supply `updated_at_ms` to reject a stale switch. Converting keeps timing, source setups and take history. Selecting `video` or `image` also opts that shot into its provider when an existing provider setup was waiting for local instructions. Switching back restores the previous setup of that type. A new local method may still need scene data. Obtain consent before ordering AI media.

Use `crimson_edit_clip` with `project_id`, `clip_id` and a `set` object. The same fields are available directly on `crimson_add_shot`.

| Field | Effect |
| --- | --- |
| `direction` | Give this shot an explicit exception to the production bible. |
| `independent` | Set true to opt out of inherited direction and automatic board revisions. |
| `render_override` | An empty string follows the storyboard. `local` requires a local method. `keep` preserves the existing method and may allow provider costs. Use it only with explicit consent. |

Read `crimson_scene` with `project_id` and `clip_id`. For Baku and legacy standalone scenes, inspect the resolved `scene` and the shot's own `delta`. To change one camera while retaining the set, pass a `patch` to the same tool. Include the returned `source` to guard against intervening changes.

```json
{
  "project_id": "reel",
  "clip_id": "shot-02",
  "patch": {"camera": {"lens": 70}}
}
```

Objects, materials and lights merge by ID. Other arrays replace the previous value. Use `{"id":"lamp","remove":true}` inside the relevant list to remove an element. Supply `scene` instead of `patch` to replace the authored delta. A shared `world` carries the prior shot's ending pose across cuts. Set `reset_world` to true for a deliberate return to the original set. New Baku and Blender shots can take a full scene, or an existing world and an optional scene delta, in `crimson_add_shot`.

A targeted proposal can include `only_here: true` to preserve later angles. The same field is available beside `patch` or `scene` in `crimson_scene`. Use the current `source` to reject a stale edit. A held pose keeps the next visit unchanged even when another camera or a cutaway comes between them.

Bloodshot uses a studio object instead of a shared set. Use `bloodshot` when adding a clip, then `crimson_scene` with a patch such as `{"design":{"lens":85,"aperture":4}}`. Hand-edited setups stay protected during whole-board revisions. The local scene editor accepts data only. It cannot rewrite a custom program or a supplied Blender file. Each renderer also validates its own vocabulary and device limits during rendering.

## Render explicitly

Check `blocked` on the shot in `crimson_direction`. A blocked local shot stops at `crimson_make_clip` even with a budget. Resolve its limitation or obtain explicit consent to keep the existing method. Unrelated provider tools and audio remain separate.

Use `crimson_make_clip` with `preview: true` for a quick check, then `crimson_look` to inspect frames. Choose `render_3d.quality` in `crimson_direction` from `auto`, `draft`, `preview`, `final` and `custom`. For a full-quality pass, choose `final` and omit the clip preview flag. Custom settings permit `long_edge` of 64–8192, `fps` of 1–120 and `samples` of 1–1024. Zero restores automatic values. Bloodshot caps sampling at 64. The independent `review` setting selects off (0), inspection (1) or bounded refinement (2).


## Shared budget ledger

`crimson_budget` reads or changes the same project ledger used by the desktop editor and `crimson budget`. Send `action` `set_limit` with `limit_usd` or `limit_cents` to save a project cap. Reserve known costs with `reserve` and a stable `key`; the result is `reserved`, `waiting`, `duplicate` or `unknown_price`. Record `job_id` with `submit` before polling. A failure after submission becomes `unresolved` and keeps the full amount held. Use `reconcile` with `succeeded`, `confirmed_unbilled`, `failed_billed`, `cancelled` or `still_pending`; only confirmed unbilled outcomes release the hold. `retry` promotes a waiting order once funds are free. `local_start`, `local_advance` and `local_finish` track local progress independently of the paid limit.

## Pinned rules and evidence

`crimson_rule` lists or edits the project's pinned creative rules and preserved source evidence. `add`, `edit`, `pin`, `unpin` and `remove` change rules; `evidence` stores a brand color, font or website claim with source and quote. `propose` previews a full `proposal` rules list and returns every changed rule with its affected shots and exceptions. `apply` saves it. A pinned rule change or removal requires its ID in `approved` and a nonempty `reason`; otherwise the proposal is refused and the project stays unchanged.

Sound clips can carry a structured `anchor` (`shot_start`, `shot_end`, `cut`, or `contact` with `at_ms`) and `pronunciation` rules through `crimson_edit_clip`. Generated music and sound effects also keep `genre` and `feedback` for the next take: set them with `crimson_edit_clip`, then `crimson_make_clip` reruns the clip from its prompt, genre and feedback. The local automation API exposes the same ledger at `GET/POST /api/projects/{id}/budget` and rules at `GET/POST /api/projects/{id}/rules`.


## Surface rules

`crimson_shader` applies or previews a material rule on an editable local shot. Read with `action: "read"` or `list`; `preview` returns the compiled patch, targets, controls, exact/approximation/missing report, limitations and render-key changes without saving; `apply` saves a named revision and binding. `undo` and `redo` restore bindings after reopening. Pass `graph` for a versioned typed rule graph or `brief` for a supported recipe such as the printed tide, chipped porcelain or dyed glass. Target `objects` (including `object#slot` for an imported finish) or an existing `material`. A shared material used outside the targets is forked automatically so siblings, printed artwork and geometry stay untouched. `scope: "here"` keeps later visits identical; `use_revision` shares a named revision and `fork: true` creates a one-shot derivative. An approximation such as the porcelain lamp tie requires `accept_approximation: true` before it can apply; a missing operation is refused with its reason. The tool never converts renderers or starts paid work.

## Timeline edits from an agent

`crimson_edit_timeline` performs one typed edit and saves once. Use `trim`, `split`, `cut`, `move`, `transition`, `fade`, `volume`, `anchor` or `pronounce` with clip IDs and times in milliseconds. It returns the updated project, timeline, any created clip ID, removed frame count and a note. Fades and transitions use the same fields as the editor and `crimson_edit_clip`. Prose reminders, captions and printed titles do not change when pronunciation changes; only the generated voice does.

The 1.5 proposal for a full AI-native storytelling, video, motion-graphics and editing studio is in [docs/1.5.md](1.5.md).

### Beat cuts

In the 2.4 development build, call `crimson_beats` to preview splits on the main video track. The source audio stays fixed. Use a local clip ID or choose `open` and `selected` explicitly.

```json
{"project_id":"film","clip_id":"audio-01","action":"preview","every":4,"first":2,"offset_frames":-1,"skip":[6,14]}
```

Review the proposed `cuts` against the absolute `beats_ms` and `beat_frames`. The [CLI reference](command-line.md#preview-and-apply-beat-cuts) covers counting, offsets, `tempo_mult` (`0.5x`, `1x`, `2x`) and defaults. To apply, repeat the options with `"action":"apply"` and add the returned `preview_id`. A changed preview requires a fresh review. To undo, call `crimson_edit_plan` with the same `project_id`, `"action":"undo"` and `key` set to the returned `undo_key`.

### Creative editing and finishing (2.4 & 2.5)

- `crimson_speed` — multi-point speed ramps, presets, reverse, duration fit and reset.
- `crimson_effects` — reusable copy-on-apply visual effect presets (`list`, `apply`, `save`, `clear`, `delete`, `export`, `import`).
- `crimson_reframe` — offline saliency smart reframing for `9:16`, `1:1`, `4:5` and `16:9` with internal scene-cut snapping.
- `crimson_arrange` — song sections (`list`, `add`, `remove`, `move`) and linked loops (`repeat`, `link`, `detach`, `sync`).
- `crimson_track` — offline 2D object tracking emitting `null` rig layers, plus `attach` and `callout`.
- `crimson_mask` — polygon, linear, chroma key (with despill), luma and `alpha_file` masks, `remove-bg`, and `behind-subject`.
- `crimson_color` — primary color grading, starter and imported `.cube` 3D LUTs, and automatic shot matching (`match`).
- `crimson_mixer` — 5-bus audio mixer, FX chains, Voice→Music sidechain ducking, LUFS loudness measurement/target, and synchronized stem exports.
- `crimson_graphics` also supports `action: "save-selection"` with `project_id`, `name`, `layer_ids` and `category` to save selected layers into `.graphics.json`.

## Story, plans, graphics and delivery

Crimson 1.5 adds these MCP tools, each sharing its parser, records and project model with the CLI and native Workshop:

- `crimson_story` — import/export scripts, edit beats and dialogue lines, plan locally, build an offline animatic and safely regenerate changed beats.
- `crimson_edit_plan` — preview, apply, undo and list typed edit plans with revision guards and idempotency keys.
- `crimson_jobs` and `crimson_job_log` — persistent background job ledger with events, pause, resume, cancel, retry and reconciliation.
- `crimson_timeline_edit` and `crimson_apply_edit` — ripple, roll, slip, cut by text, replace a line, J/L cuts, markers, crossfades and auto-level.
- `crimson_transitions` — reusable fades and transitions library with preview and export/import.
- `crimson_graphics` and `crimson_graphics_presets` — built-in motion-graphic templates and saved presets; apply templates as ordinary Motion layers.
- `crimson_continuity`, `crimson_shot_list` and `crimson_search_scenes` — asset registry, continuity report, shot-list export and scene search.
- `crimson_shorts` and `crimson_highlights` — offline highlight suggestions, shared-media vertical shorts, reframing, caption translation and safe-area checks.
- `crimson_checkpoints` and `crimson_version_history` — named checkpoints, compare and selected-shot restore.
- `crimson_manifest`, `crimson_verify_media`, `crimson_relink` and `crimson_publish` — checksum manifests, content-hash relinking and local publish staging.
- `crimson_cache` — verified render cache keys, lookup, restore, stats, verify and clear.

All of them work offline unless a command names a network request. Paid provider work is never started by a plan, preview or graphics template.
