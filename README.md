![One woman in a crimson coat runs from a wave five times: on film, in clay, as anime, as a woodblock print and in felt](docs/images/crimson.png)

# Crimson

**What will you make?** Type a line. Crimson builds the world, films the scene, speaks the words and writes the music. Then cut it by hand, or tell your agent what to change. Free and open source for Mac, Windows and Linux.

**[Watch the reel](https://designxdevelop.com/tools/crimson/)** · **[Mac](https://cdn.designxdevelop.com/crimson/Crimson-macOS-arm64.zip)** · **[Windows](https://cdn.designxdevelop.com/crimson/Crimson-Windows-x86_64-Setup.exe)** · **[Linux](#make-your-first-video)** · [Releases](https://github.com/designxdevelop/dxd-crimson/releases)

| | | |
| --- | --- | --- |
| ![Black metal letters as tall as towers with crimson pouring off them into the sea](docs/images/title.jpg) | ![A woman in a crimson coat works on a laptop in a dark jungle](docs/images/film.jpg) | ![A drop-shaped perfume bottle in deep red light](docs/images/product.jpg) |
| *make a movie trailer* | *a nature documentary* | *now a perfume ad* |
| ![A crimson soda can covered in cold drops](docs/images/can.jpg) | ![A stone gate in the open sea at sunset with a red drop hanging inside it](docs/images/world.jpg) | ![A woman looks into her phone camera, in a vertical frame](docs/images/vertical.jpg) |
| *a can, ice cold* | *a whole world* | *make it vertical* |

Every picture is a frame of the 90-second reel. It was made in Crimson, voices and music included, for about $6.50.

## New in 2.0

**[Make a character film](docs/character-film.md)** on Apple silicon. Try the three-shot demo in an empty project or choose **Film** to start your own. Reuse characters and sets, keyframe gestures and expressions, follow an actor with the camera and add animated water, fire, sparks or snow. Bloodshot renders the shots locally.

Use `crimson film` or the `crimson_film` MCP tool for editable sequences. Developers can also [build a trusted Bloodshot source file](docs/film-code.md) with `crimson film-code` and bring the rendered clip into the timeline.

## New in 1.5

Crimson is now a fully native Blood desktop app with a **Workshop** for 1.5: a story workspace (acts, scenes, beats, cast, dialogue, Fountain import/export and offline animatics), typed edit plans with dry-run, preview and undo, a persistent background job ledger, a motion-graphics template and preset library, text-based cuts, transitions and audio tools, continuity checks and shot lists, reusable shorts and verticals, named checkpoints with compare/restore, content-hash relinking, checksum export manifests, local publish staging and a render cache. Everything is also on the command line and MCP. See the [1.5 scope](docs/1.5.md) and [story workspace](docs/1.5-story.md).

The old Web Studio and WebKit views are gone. The Windows, Mac and Linux desktop UI is native Blood only. Older project folders migrate automatically to `.crimson` packages when Home opens; `crimson migrate` does the same from the terminal.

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

The guided `/crimson` flow is now a portable skill, [skills/crimson/SKILL.md](skills/crimson/SKILL.md). `crimson setup` writes it to `~/.agents/skills/crimson/SKILL.md`, links it into every detected OpenCode, Claude Code, Codex, Cursor and other local harness, refreshes the OpenCode `/crimson` command, and prints every link. T3 Code already scans `~/.agents/skills`; use `--skill-dir PATH` for another location. MCP setup stays separate: register Crimson's server or keep the `crimson` CLI available.

## New in 1.1

The Apple silicon app includes [Bloodshot](bridges/bloodshot/README.md) for local 3D shots. Set a running time before planning, compare two takes side by side, and jump to moments flagged during export. See [storyboard and rendering controls](#storyboard-and-rendering-controls).

## New in 1.0

Crimson runs on Windows and Linux, too. The tools now run down the whole left side of the editor, beside the preview and the timeline. On a narrow screen, use **Inspect** to open the clip settings. See [what works on each system](docs/platform-parity.md) for requirements and differences.

## Editing in Crimson

![Motion, open on a perfume ad. A glass drop fills the canvas beside the words Eau de Render, with keyframes for opacity and tracking on the timeline below.](docs/images/motion.png)

- **Motion works like After Effects.** Native layers, property rows with keyframes and easing, text animations, parents, mattes and motion blur.
- **A timeline with room.** Move several clips at once, lay films over films, drag fades, and fold a pile of layers into one bar.
- **Cut by the words.** Crimson writes down what is said. Delete a sentence and it is gone from the video.
- **Several timelines in one project,** and Media to collect footage before you need it.
- **Two to four takes at once.** Set it for the whole video and pick the best. The price shows first.
- **One download.** Crimson includes FFmpeg. It fetches Baku with its headless runtime for local sets, and Chrome for web shots.

All of it is in the [release notes](https://github.com/designxdevelop/dxd-crimson/releases).

## What you can make

- **Film scenes** with people who look the same in every shot, and speak. Plan a [film](docs/films.md) up to an hour long by setting a storyboard target.
- **[3D worlds](docs/worlds.md)** built from your shot description and rendered locally for free.
- **Any look.** Clay, anime, a 1930s cartoon, a woodblock print. Keep the moment and change the word.
- **Voices, music and sound effects.** Type a line and pick a voice. Describe a track, or a thunderclap. The music dips when someone speaks.
- **[Movie titles](docs/titles.md)** in gold, molten metal or light, and whole title sequences with credits. Rendered locally for free.
- **[Motion graphics](docs/motion-editor.md)** like in After Effects: keyframes, a graph editor, text animations, mattes, motion blur and your own fonts.
- **[Interviews and podcasts](docs/editing.md#cut-the-words)**, cut like a text. Delete a sentence and it is gone from the video. Ums and captions take one click.
- **[Screen recordings](docs/recording.md)** and [live web pages](docs/website-motion.md), filmed in up to 4K.
- **Every size at once.** Wide, square and tall, [in 4K and HDR](docs/exports.md), or as a timeline for DaVinci Resolve.

## Make your first video

1. Install Crimson:
   - **Mac**, Apple silicon with macOS 15 or later: [download it](https://cdn.designxdevelop.com/crimson/Crimson-macOS-arm64.zip) and move it to Applications.
   - **Windows** 10 or 11, x64: run the [installer](https://cdn.designxdevelop.com/crimson/Crimson-Windows-x86_64-Setup.exe).
   - **Linux**, x86-64 or ARM64: `curl -fsSL https://github.com/designxdevelop/dxd-crimson/releases/latest/download/install.sh | sh`
2. Open Crimson. The progress bar shows which tools it still needs. You can import and edit footage while they download.
3. Open **Settings** and add a key. A Google Gemini key covers pictures, film, voices and music. To use another provider, add its key and select it for each task in **Models**.
4. Choose **New Project**, describe the video and get a storyboard with shots, titles, lines and music.
5. Press **Make all**. It shows the total before it spends anything.

No key? Record, edit, animate, caption and export without one.

![Crimson with the demo reel open. A woman by a misty lake fills the preview, a note on the right asks for night and stars, and layers, film, voices, music and effects run along the timeline.](docs/images/editor.png)

Everything you make lands on [one timeline](docs/editing.md). Trim it, split it, move it onto the beat, lay one film over another.

**Don't like a clip? Tell it.** Select it and type what should be different: "make it night", "slower", "turn this into film". Crimson changes the clip, says what making it again costs, and keeps every take, so you can go back to the first one. Or press **Claude Code** next to the box, and it opens knowing which clip you mean.

## Storyboard and rendering controls

Leave **From the brief** selected to let the planner develop a direction for your video. Review the direction in **Ideas** and the shots on the timeline before **Make all**. See the [latest changes and roadmap](docs/roadmap.md).

Open **Ideas**, describe the film in **Creative direction** and choose **Cinemify Storyboard**. Review the proposed creative bible, individual shots and local setups. Keep a shot as it is by clearing **Apply to this shot**. The original prompt stays editable. [Direct a whole film](docs/storyboard-direction.md) or [open the example projects](examples/direction/README.md).

Select **Local 3D** on desktop. **Preview film** plays a moving cut from local scenes without buying generated media. Use **Convert shot** to change a clip’s type and restore its earlier version later. Crimson flags clips that still need a setup before media generation. **Keep method** on a shot allows that shot to use its existing provider. Writing a plan or a revision still uses the selected text model and may incur fees. Local scene checks, manual lens controls and rendering prepared 3D scenes need no model request.

You can [import a textured GLB](docs/mesh-import.md), use a real lighting panorama or bring your own material maps. Name the model in your brief to reuse it through the film. **Media → +** beside a model adds a moving local shot without contacting a provider.

**Cinemify my prompt** remains available below the brief. Edit its suggestion, then choose **Add to brief** or **Discard**. See [how to write a shot](docs/cinematography.md).

In **Ideas**, pick a target of **1:30**, **3:00**, **5:00** or **30:00**, or type any duration up to one hour in **Minimum**, **Target** or **Maximum**. Leave a field empty to give the planner room. **Auto** clears the three fields. **Timed outline** makes an editable timeline locally at no charge. With automatic shot count, a two-minute storyboard uses four provider writing requests for [Local 3D or Mixed](docs/storyboard-direction.md#local-rendering-and-provider-costs) or one for AI video. Check the request count before you start.

On Apple silicon builds with [Bloodshot](bridges/bloodshot/README.md), **3D** opens a local Product shot. Lettering and Screen also use Bloodshot. Set the camera orbit, light, material roughness and samples, then choose **Preview shot**. [Baku](docs/baku-scenes.md) handles custom geometry, materials, animated lighting and environments through its own headless runtime. [Existing standalone scenes](docs/blender-scenes.md) retain their renderer.

Choose **Compare takes** on a clip with two renders. Drag the divider or watch side by side, reveal the names and keep your favorite. After export, [review the checks](docs/exports.md#check-the-export) and jump to any moment you want to inspect.

## Ask your agent for a video

Crimson works without its window, too. To connect an agent on Windows or Linux, run one of these commands after installation in a new terminal with `crimson` on the PATH.

```sh
claude mcp add crimson -- crimson mcp
codex mcp add crimson -- crimson mcp
```

On a Mac, you can point straight at the application.

```sh
# Claude Code
claude mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
# Codex
codex mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
```

Any other MCP client can start the same command. In OpenCode, type `/crimson` to riff on any kind of video: it asks what you want to make, suggests directions, then builds a storyboard with whatever Crimson tools fit. You can also start with an idea, such as `/crimson a 20-second film about a lighthouse in a storm`. Or just say what you want, and give notes in the same chat:

> A 30-second trailer for my podcast. Cinematic, deep voice, big ending.

> Turn the clip I have selected into a 3D world.

> Less smug. And make me a vertical one.

The agent plans the shots, makes them, picks the voice and the music and exports an MP4. What you get is a normal project. If it is open in the app, you watch the changes arrive.

Your agent asks before a video costs more than $2. The [Crimson skill](skills/crimson/SKILL.md) teaches it the guided `/crimson` flow and every tool. `crimson setup` writes it to `~/.agents/skills/crimson/SKILL.md`, links it into detected OpenCode, Claude Code, Codex, Cursor and other local harness skill folders, and updates the OpenCode `/crimson` command; T3 Code reads `~/.agents/skills` directly. Use `crimson setup --skill-dir PATH` for another harness. Keep the [MCP server](#ask-your-agent-for-a-video) or the `crimson` CLI available beside the skill so it can make the video. No agent? The [command line](docs/command-line.md) turns a brief into an MP4 with three commands.

## What it costs

Crimson is free. For AI pictures, film, voices and music you pay your own provider, and each clip shows its price before you make it.

| | With a Google Gemini key, December 2026 |
| --- | --- |
| 3D worlds, titles, recording, editing, export | Free |
| Sound effects | Part of your ChatGPT plan, through [Codex](docs/providers.md#sound-effects) |
| A note to a clip | About 3¢ |
| AI film | About 7¢ a second |
| A picture | About 3¢ |
| A line of voiceover | About 1¢ |
| A music track | About 10¢ |

An agent or model that writes a 3D world for you can cost extra. Zen, OpenAI and Anthropic keys work, too. The [provider guide](docs/providers.md) lists models, voices and limits.

**Your data.** Crimson stores keys in the macOS Keychain, Windows Credential Manager or Linux desktop keyring. Without a Linux keyring, it uses a file readable only by your account. A model receives your prompt and the text, image or sound needed for your request. An agent sends what it reads to its provider. **Words** runs locally. Release builds check GitHub for updates and verify the signature before installing. The Mac also checks Apple notarization.

## Build it yourself

Crimson is written in [Blood](https://blood-lang.org/). For [Windows and Linux](docs/native-port.md), use the platform build instructions. On Mac, install the version of Blood pinned in `package.blood`, Xcode's command line tools, CMake and Python 3. The first build compiles FFmpeg and the local speech listener.

```sh
./scripts/build.sh                      # checks, tests, lints and builds bin/crimson
./bin/crimson app
./scripts/build-macos-app.sh            # bundles dist/Crimson.app with Bloodshot on Apple silicon
./scripts/build-macos-app.sh --preview  # separate Studio Preview app and workspace
python3 tests/test_color.py             # HDR, alpha, playback and framing
python3 tests/test_studio.py            # command line and local automation API
python3 tests/test_story_length.py --with-mock  # timing and section continuity
python3 tests/test_bloodshot.py          # GPU smoke test on Apple silicon
python3 tests/test_films.py             # short films, with a stand-in for the paid models
```

[Architecture](ARCHITECTURE.md) describes the project format, the native parts, the bridges and the API. To look inside finished projects, copy a folder from [examples](examples) into `~/Movies/Crimson/projects/`, or make a small one with editable layers: `python3 examples/motion-study/create.py "$HOME/Movies/Crimson"`.

## License

[MIT](LICENSE). The app ships separate [GPL-licensed FFmpeg programs](bridges/ffmpeg/README.md) built with x264 and, on Windows and Linux, x265. See [third-party notices](THIRD-PARTY-NOTICES.txt). Built by [Design X Develop](https://designxdevelop.com). Crimson is independent of Google, OpenAI, Anthropic, Blackmagic Design, the Blender Foundation, Baku and OpenCode.
