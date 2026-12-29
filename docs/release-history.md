# Crimson 1.x release notes

These notes describe earlier releases. For the current controls and downloads, see the [Crimson README](../README.md) and [all releases](https://github.com/designxdevelop/dxd-crimson/releases).

## New in 1.6.2

**What’s new after updates.** Crimson now displays release notes right after you restart into a new version, and you can reopen them anytime from **Settings → What’s new**.

**Reliable 3D + AI storyboards.** Combined storyboards (now labeled **3D + AI**) support per-key Baku easing and low-poly geometry (`segments` 3–128) so model-authored 3D scenes no longer abort planning during preflight. Single-section planning reports live status updates, includes a **Stop** button on Welcome, and keeps any planning error visible inline until you retry or change your brief.

**Editorial website capture styles without beat-pulsing.** Website captures no longer scale-pulse to fast music. Choose from eight website presentations in the inspector or storyboard planner: **Scroll**, **Stay**, **Browser** (framed browser window on a studio backdrop), **Showcase** (angled 3D sweep), **Focus** (close-up hero reveal), **Drift** (diagonal editorial pan), **Fly in**, and **Wall**.

## New in 1.6.0

**BloodGrip camera weight in Bloodshot.** Directed studio shots now put a BloodGrip body on the camera move. Set `support` in the Bloodshot `design` object to choose what carries it (`dolly` by default, or `slider`, `crane`, `shoulder`, `hip`, `gimbal`, `drone` and the other BloodGrip mounts), and `shake` from 0 to 4 for how much of that body shows. Camera paths, timing, focus and framing stay the same at the endpoints; BloodGrip adds weight, breath and small give in between.

**Latest engines.** Crimson now builds with Blood 0.0.26 and ships Bloodshot 0.1.2 on Apple silicon, with [BloodGrip](https://github.com/IchoTolotos/bloodgrip) bundled in the painted studio. The Metal scheduler patch is retained for the updated host.

## New in 1.5.5

**Words edits wording, not just cuts.** Select words, choose **Edit words**, and type new wording. The transcript and captions update while the video stays the same length. For a voiceover, the new line becomes its prompt, and **Rerun audio** makes a fresh take. **Listen again** forgets hand edits and transcribes the audio again. The command line and MCP share `--edit` and `--relisten`.

**Music and sound effects rerun with feedback.** Generated clips keep **Feedback for the next take** and a music **Genre** chosen from suggestions as you type. **Rerun music** or **Rerun effect** makes a new take from the prompt, genre and feedback. The CLI adds `crimson audio rerun` and `--genre`; MCP exposes `genre` and `feedback` through `crimson_edit_clip` and `crimson_make_clip`.

## New in 1.5.4

Choose **Mixed** below the brief to put local 3D and AI video on the same storyboard. For example, open on a 3D vase, cut to the potter speaking, then return to the same 3D set. **Preview film** renders the local shots and skips unmade AI clips. Review the price before using **Make all**.

**Gemini** is the default storyboard writer. Crimson keeps your saved provider choice. On Macs with Apple Intelligence available, select **Local 3D → This Mac** to write on device.

## New in 1.5.3

In **Settings → Choose providers & models**, click a model to browse the list or search by name. Use **↑** and **↓** to move through matches, **Enter** to choose, and **Esc** to go back. Search works offline. **Refresh models** checks your linked providers. Choose **Save** to apply your changes.

## New in 1.5.2

Crimson uses Baku 0.7.5 for local sets and ships Bloodshot 0.1.1 on Apple silicon. Small 3D previews keep their original size and frame rate when below the preview limits. Interrupted Baku renders start fresh after a renderer upgrade. Finished takes stay available. The native editor now uses Blood 0.0.24, including its mouse handling on Windows, X11 and Wayland.

## New in 1.5.1

The guided `/crimson` flow is now a portable skill, [skills/crimson/SKILL.md](../skills/crimson/SKILL.md). `crimson setup` writes it to `~/.agents/skills/crimson/SKILL.md`, links it into every detected OpenCode, Claude Code, Codex, Cursor and other local harness, refreshes the OpenCode `/crimson` command, and prints every link. T3 Code already scans `~/.agents/skills`; use `--skill-dir PATH` for another location. MCP setup stays separate: register Crimson's server or keep the `crimson` CLI available.

## New in 1.5

Crimson is now a fully native Blood desktop app with a **Workshop** for 1.5: a story workspace (acts, scenes, beats, cast, dialogue, Fountain import/export and offline animatics), typed edit plans with dry-run, preview and undo, a persistent background job ledger, a motion-graphics template and preset library, text-based cuts, transitions and audio tools, continuity checks and shot lists, reusable shorts and verticals, named checkpoints with compare/restore, content-hash relinking, checksum export manifests, local publish staging and a render cache. Everything is also on the command line and MCP. See the [1.5 scope](1.5.md) and [story workspace](1.5-story.md).

The old Web Studio and WebKit views are gone. The Windows, Mac and Linux desktop UI is native Blood only. Older project folders migrate automatically to `.crimson` packages when Home opens; `crimson migrate` does the same from the terminal.

## New in 1.1

The Apple silicon app includes [Bloodshot](../bridges/bloodshot/README.md) for local 3D shots. Set a running time before planning, compare two takes side by side, and jump to moments flagged during export. See [storyboard and rendering controls](../README.md#storyboard-and-rendering-controls).

## New in 1.0

Crimson runs on Windows and Linux, too. The tools now run down the whole left side of the editor, beside the preview and the timeline. On a narrow screen, use **Inspect** to open the clip settings. See [what works on each system](platform-parity.md) for requirements and differences.
