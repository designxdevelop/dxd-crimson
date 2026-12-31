# Crimson roadmap

## 2.4 & 2.5 · Creative video editing, motion & finishing (local build)

All 2.4 and 2.5 capabilities are implemented locally on `t3/crimson-2-4-creative-editing` (nothing published). Every feature shares one cohesive model, one undo contract (`save_edit_group`), the native 4-tab shot inspector (**Clip | Timing | Look | Frame**), the timeline **Mixer** sheet, and unified **Workshop → Graphics** templates — with CLI and MCP parity and 2.3.0 backwards compatibility (`omit_empty` optional fields).

### 2.4 · Creative video editing

- **[Cut video on beats](editing.md#cut-video-on-beats).** Offline onset detection and Bloodsynth score beats, phase-aware musical stride across missed hits and breakdowns, `0.5× / 1× / 2×` tempo multipliers, negative-offset Beat-1 retention, skipped-cut ghost ticks, safe `playback_runs` coalescing for rendered non-footage shots, optional beat snapping (off by default), and one-step undo.
- **Speed ramps & slow motion.** Multi-point speed curves with 9 presets (`normal`, `slow_50`, `slow_25`, `fast_200`, `ramp_in`, `ramp_out`, `speed_bump`, `hero_slow`, `freeze_end`), reverse playback, duration fit, and exact integral timing in both macOS and C port renderers.
- **Real transitions & copy-on-apply effect presets.** Native compositor transitions (`fade`, `dip`, `wipe`/`mask_wipe`, `slide`, `zoom`, `blur`, `custom` with easing) while keeping legacy `"fade"` strictly linear, cut-loop playback preview, and reusable `.effect-presets.json` presets copied onto shots without affecting framing or speed ramps.
- **Smart reframing.** Offline saliency and skin-prior analysis with internal scene-cut snapping and edge-safe `overrides[aspect]` keyframes (`9:16`, `1:1`, `4:5`, `16:9`).
- **Music arrangement & linked loops.** Named song sections on the timeline ruler and linked audio loop groups (`repeat`, `link`, `detach`, `sync`) that propagate edits across repetitions while leaving deliberately off-grid effects untouched.

### 2.5 · Motion & finishing

- **Object tracking & attached callouts.** Offline 2D NCC tracker (with thin-edge-safe small-window search and occlusion coasting) emitting `null` track rig layers plus `attach` and `callout` actions using Crimson's existing `parent` rigging.
- **Background removal & masking.** Chroma key (with despill), luma key, linear, polygon, and `alpha_file` masks; macOS Vision matte bridge (`bridges/matte/matte`) with FFmpeg fallback; and **Title behind subject** sandwich compositing.
- **Color grading, 3D `.cube` LUTs & shot matching.** Primary grade controls (`exposure`, `contrast`, `saturation`, `temperature`, `tint`, `shadows`, `highlights`, CDL `lift`/`gamma`/`gain`), 6 procedural starter LUTs plus `.cube` import (relocated portably inside `.crimson` bundles), and 3-frame statistical shot color matching.
- **Animated title & motion-graphics templates.** Expanded `graphics.blood` library (18 built-in templates including 9 new 2.5 titles/callouts/social/behind-subject templates) plus `save-selection` to turn any project layer selection into a reusable template.
- **Audio mixer, FX, sidechain & stems.** 5-bus mixer (`video`, `voice`, `music`, `effects`, `master`) with equal-power pan, mute/solo, HPF, 3-band EQ, compressor, reverb, Voice→Music sidechain ducking, LUFS loudness normalization/measurement, and frame-exact sample-aligned WAV/FLAC stem exports. Legacy projects without `mixer` or `pan` keep the exact 2.3.0 `mix_args` path.

Remaining open choices before any public release: whether to add an explicit **"Save beat grid"** bundle sidecar (preview stays strictly read-only) and whether to build a separate Montage / Auto-Arrange tool for alternate footage. Windows x64 linking and runtime verification remain pending (see [platform parity](platform-parity.md#creative-editing-and-finishing-in-24-and-25)).

## 1.5 · Implemented

Read the [1.5 scope](1.5.md) for the AI-native storytelling, video, editing and motion-graphics studio and the [story workspace](1.5-story.md). The native Workshop brings story, edit plans and jobs, graphics, checkpoints, shorts and delivery together in the desktop app, with the same commands and MCP tools.

- **Story workspace.** Import and export Fountain, plain text and JSON, edit acts, scenes, beats and dialogue lines, plan locally and build an offline captioned animatic.
- **Edit plans and jobs.** Typed plans with dry-run, stale-revision guards, idempotency keys and one-step undo; a persistent job ledger with pause, resume, cancel, retry, events and structured errors.
- **Text editing and transitions.** Ripple, roll, slip, cut by text or quoted words, J/L cuts, crossfades, markers, beat snapping, auto-level and a reusable transitions library.
- **Graphics studio.** Built-in title, lower third, callout, chart, stat card, social frame, caption, quote and audio-pulse templates with saved presets that never feed new storyboards.
- **Continuity and shorts.** Asset registry and continuity reports, shot-list export, scene search, offline highlights, shared-media vertical shorts, caption translation and safe-area checks.
- **Checkpoints, delivery and cache.** Compare and restore named checkpoints, content-hash media verification and relinking, checksum manifests, local publish staging and a verified render cache.
- **Native desktop.** Fully native Blood UI without Web Studio or WebKit.

## 1.3 · Implemented foundation

Read the [1.3 scope and acceptance checks](1.3.md) and [Shaders from prompts](shaders-from-prompts.md). Surface rule graphs, pinned creative rules, the shared budget ledger, warm set reuse and anchored cues are available through the desktop app, CLI, local automation API and MCP.

## 1.2.0 · Cinemify Storyboard and local films

- **Direction.** Describe the whole film once. Review the creative bible and each proposed change before applying it. Exclude an individual shot or keep its original method.
- **Local 3D.** Choose a local plan, review motion with a draft soundtrack, and refine the shots you want to change. A shot that needs a paid generator waits for your decision. You can still choose AI video.
- **Continuity.** Reuse one set, imported models, surface maps and light across camera angles. Keep earlier takes when trying another treatment.
- **On this Mac.** Compatible Apple silicon Macs with Apple Intelligence ready can also plan a local film on the device. Other writing options use the selected provider.

See [how to direct a whole film](storyboard-direction.md), [Mac requirements](mac-director.md) and [render tests and limitations](local-render-validation.md).

## 1.1.2 · Storyboard controls

- **Cinemify my prompt** suggests a way to photograph your idea and explains one choice. Edit, accept or discard the suggestion before planning. Your original words stay in the brief.
- **Prefer local 3D** asks the planner to use local rendering where it suits the subject. You can use it with or without Cinemify. Review the proposed shots and cost before making media.

See [how to write a shot](cinematography.md) for examples.

## 1.1.1 · Editing fixes

- **Storyboards.** With **From the brief**, the planner develops a direction for this video and carries it across sections. Only a world with a **Through** transition gets instructions for building an opening. Review the direction in **Ideas** and the shots on the timeline before choosing **Make all**. A new storyboard starts fresh.
- **Voice timing.** The planner leaves space for narration and checks the actual recording lengths as they arrive. It fits the lines around dialogue and manually placed voices. Audio files imported together or added consecutively from Media start one after another, even across tracks.
- **Timeline nudging.** Use **⌘←** or **⌘→** to move selected sounds and overlays one frame. Add Shift for ten frames. Use Ctrl on Windows and Linux. Clips on the main video row stay connected.
- **Captions.** Cutting a word updates generated text, highlighting and the next SRT. Separate subtitle imports survive regeneration. Motion accepts up to 10,000 cues at once in groups of 1,000.
- **Exports.** A missing linked sound stops a final movie export before the batch writes any files. Restore the file, relink it or mute the track. The previous master stays on disk.

See [editing](editing.md), [worlds](worlds.md) and [export](exports.md) for the controls.

## Further proposals

The goal is to turn a long recording into several editable shorts, keep the original cut intact and give each edit its own look.

1. **Suggest three highlights.** Start with a podcast or interview. Review three suggested passages with timecodes, duration and a short reason for each. Adjust the boundaries, then turn the picks into captioned timelines. Show what transcript data would leave the computer and the estimated cost before calling a model.
2. **Search Words and make a clip from a selection.** Jump between matches, select a passage and preview its boundaries. Create a named timeline that reuses the source media and keeps speech, picture and captions together. This path should work locally without a provider key.
3. **Resume interrupted generation.** Save completed storyboard sections and outstanding provider job IDs. After a restart, recover completed work and check the status of submitted jobs before offering a retry. Flag uncertain charges before resubmitting a paid job.
4. **Set a project budget.** Keep a spending limit across sessions, takes and retries. Show what has been spent, what is pending and the estimate for the next action. Pause before exceeding the limit and ask for a decision when a price is unknown.
5. **Preview media and mark In and Out.** Scrub a recording or listen to a sound in Media, set the range and insert just that part. Keep the original file available for later trims.
6. **[Browse and build fades and transitions](#fades-and-transitions).** Preview a transition on the two clips at the cut, adjust it and save it to a personal library for reuse across projects.
7. **[Expand the 3D scene presets](#3d-scene-presets).** Pick a scene type, preview different looks with the current shot and customize the one you like.

**First milestone for shorts.** Start with the local selection workflow in item 2. Verify that a quote starts and ends on the intended words, captions follow the cut and the source timeline stays untouched. Highlight suggestions can then use the same editing operation.

### Fades and transitions

- **Library.** Search by name or browse fades, dissolves, dips to color, wipes, slides, zooms, blurs, masks and audio crossfades. Loop the cut with the actual clips. Mark favorites and keep recent choices close at hand.
- **Controls.** Set duration in frames or seconds, align the effect before, across or after the cut and adjust easing, direction and color where relevant. Edit picture and sound fades independently or link them. Show how much footage is available on either side of the cut.
- **Custom transitions.** Start from scratch or duplicate a preset. Keyframe the incoming and outgoing clips in Motion, combine transforms, opacity, masks and effects, then name and save the result. Support importing and exporting presets.
- **Acceptance check.** Build a custom wipe with an audio crossfade. Apply it in a second project at a different frame rate, then edit the library preset. Both saved projects should retain their original timing and appearance. Verify preview, export and undo on Mac, Windows and Linux.

### 3D scene presets

Keep the four **Scene** tiles. Selecting a tile opens a gallery for that type. Aim for at least four new looks per type, with previews that show how the composition and motion change.

| Scene | Proposed starting looks | Controls to add |
| --- | --- | --- |
| **World** | Tidal flats at low tide, a miniature hillside town, a sunlit greenhouse, an overhead view of ice breaking up | Terrain scale, time of day, weather, atmosphere, lens and camera path, including a locked camera |
| **Lettering** | Folded paper, frosted glass, brushed metal, illuminated tubing | Extrusion depth, bevel, letter spacing, material, light direction and reveal timing |
| **Product** | Seamless catalog shot, tabletop still life, floating assembly, macro detail | New shapes (can, jar, box and tube), label artwork, finish, backdrop and independent object and camera motion |
| **Screen** | Handheld phone, open laptop, paired desktop and phone, floating app windows | Device frame, orientation, bezel, reflections, content fit, scroll timing and a source for each display |

**Keep the brief in charge.** Start World with **From the brief**. Show the current shot or a range of examples in its thumbnail. Apply a look only to the selected shot, and keep **Through** a separate transition choice. Browsing, favoriting or saving a look must never feed it into a new storyboard.

**Try a look safely.** Keep the shot's text, media, duration and existing takes while previewing. Show which looks the current renderer supports and flag any cost before generating a preview. Let people reset a setting, undo a change or save a variation for another project.

**Acceptance check.** Try two looks in each category on the same shot, undo, then save and reopen. Check the chosen look and controls survive, the prior take still plays and the export matches the preview. Start a fresh storyboard and verify it receives no preset from the last one.
