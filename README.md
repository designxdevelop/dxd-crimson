# Crimson

Crimson is a free, open-source video studio for Mac, Windows and Linux. Direct a 3D scene, cut footage and mix sound on one timeline. Work in the desktop editor or ask a coding agent to edit the same project.

## Current release

- **Current version:** **2.5.8 (build 3)** (macOS Apple silicon, Windows x64, Linux x86-64 / ARM64)
- **Highlights:** Pure-Blood **Procedural Character Motion** for Local 3D (`Human` articulated humanoid rig + 12 Ajian-inspired starting motions, floor/gravity sanity checks, bake-to-keys, and BVH / 51-joint Ajian JSON export & import), whole-UI clarity pass (plain-English AI 3D Scene Edit replacing “Cinemify”, inline 3D proposals with Apply & Preview, unmistakable unrendered/active-AI/mix-sync status callouts), cross-platform build-number in-place updates, pristine non-saving Explore Demo sandbox, Pro NLE Workspace Tabs (`Edit | Color | Audio | Motion | Story`, `⌘1–⌘5`), floating `CLI · MCP` HUD (`⌘K`), docked 5-bus Audio Mixer, Broadcast IRE Waveform + Vectorscope, timeline edit-tool strip, Baku/Blender repeat physics floor-clamp fix, direct viewer gizmos, Source Monitor, 720p proxies, WSOLA retime, Optical Flow slow-mo, Blood Sound & MIDI, and Metal GPU OIDN.
- See the [release notes and version history](#release-notes-and-history) at the bottom for full changelogs.

**[Watch The Trouble With One Drop · 1:26](https://designxdevelop.com/tools/crimson/#theater)** · [Download Crimson](#make-your-first-video) · [Open four starter projects](https://designxdevelop.com/tools/crimson/crimson-2-starter-scenes.zip) · [Docs and prompts](https://designxdevelop.com/tools/crimson/docs/)

[![Watch The Trouble With One Drop. Pip holds a paintbrush beside a red C on a brass sunburst.](docs/images/one-drop.jpg)](https://designxdevelop.com/tools/crimson/one-drop.mp4)

We made *The Trouble With One Drop* in Crimson. Pip sets out to paint the C and ends up painting an ocean. [At 1:02](https://designxdevelop.com/tools/crimson/one-drop.mp4#t=62), the film cuts to the editor so you can see how we made him wave.

## Offline music and sound effects

**Write music offline.** Open **Music** and click **Jazz Grand** to browse 136 pitched instruments and 12 drum kits. Search by name or family and preview a sound before choosing it. Play individual notes and chords, or build a loop with up to 16 steps. [Make your first loop](docs/editing.md#notes-chords-and-loops) or [use the CLI or MCP](docs/command-line.md#offline-instruments-and-loops).

**Play your controller.** Open **Music → MIDI**, choose a keyboard or drum pad controller and try a few notes. Use **Drums → Loop → Record** to tap in a beat. Crimson keeps the velocity of each hit and lets you edit the pattern before adding it to the timeline. [Connect a controller and learn pads](docs/editing.md#midi-keyboards-and-drum-pads).

**Built-in sound effects.** Open **Effect → All effects** to browse 225 sounds, including Foley, mechanical keyboards, weather, vehicles and percussion. Adjust pitch, force and variation, then choose **Add at playhead**. [Explore the effects](docs/editing.md#sound-effects).

[Blood Sound](https://github.com/anomalyco/blood-sound) and [Bloodsynth](https://github.com/LordEmonad/bloodsynth) run locally on Mac, Windows and Linux. Each clip saves its settings and a stereo WAV in the project. Existing Bloodsynth clips keep their original sound.

## Film on all three desktops

**Render Film shots locally on Mac, Windows and Linux.** Open the three-shot demo, change an expression and choose **Preview shot**. Crimson uses Metal on Mac, Vulkan or Direct3D 12 on Windows, and Vulkan on Linux.

Keep a cast and set across shots. Change a gesture on one key, have the camera follow an actor, or time a splash to the moment a hand reaches the water. The **Film** controls are also available through [the CLI and MCP](docs/character-film.md#from-a-terminal).

[![Crimson’s editor showing Pip beside the fountain, the Acting controls set to Wave and Happy, and the three shots on the timeline.](docs/images/film-editor.png)](https://designxdevelop.com/tools/crimson/docs/#first-edit)

## Make your first video

| System | Install |
| --- | --- |
| Apple silicon Mac, macOS 15 or later | [Download the Mac app](https://cdn.designxdevelop.com/crimson/Crimson-macOS-arm64.zip), unzip it and move Crimson to Applications. |
| Windows 10 or 11, x64 with AVX2 | [Run the Windows installer](https://cdn.designxdevelop.com/crimson/Crimson-Windows-x86_64-Setup.exe). |
| Linux, x86-64 with AVX2 or ARM64 | [Download a release](https://github.com/designxdevelop/dxd-crimson/releases/latest) or use the install command below. |

```sh
curl -fsSL https://github.com/designxdevelop/dxd-crimson/releases/latest/download/install.sh | sh
```

[Download the four starter projects](https://designxdevelop.com/tools/crimson/crimson-2-starter-scenes.zip), unzip the folder and choose **Open Project** in Crimson. Each project includes its finished clips, so you can play and edit the timeline on all three platforms without an API key.

1. Open `Pip's wave.crimson` and play the 4.5-second shot.
2. [Compare Pip’s wave and bow](https://designxdevelop.com/tools/crimson/docs/#first-edit). To try it in Crimson, select **A little hello**, open **Acting**, change **Wave** to **Bow** and choose **Preview shot**.
3. On any platform, try [trimming 12 frames](https://designxdevelop.com/tools/crimson/docs/#edit-footage) from the original shot. Choose **Export** and select H.264 MP4 to save a copy.

On Windows and Linux, run `crimson doctor` to check the local Film renderer. See [GPU requirements and driver checks](docs/platform-parity.md#local-film-rendering).

## What you can make

| Try this | Start here |
| --- | --- |
| **A character short.** Follow the same robot from a wide shot into a close-up while snow keeps falling. | [Watch Snow day](https://designxdevelop.com/tools/crimson/#example-snow) · [Direct the cast](docs/character-film.md) |
| **A 3D showcase.** Light your own imported GLB model or custom 3D set under a moving key light and leave room for titles. | [Import a GLB](docs/mesh-import.md) · [Build a 3D set](docs/baku-scenes.md) |
| **A timed effect.** Make an actor jump as a fountain starts, then turn and bow. | [Try the fountain](https://designxdevelop.com/tools/crimson/#example-fountain) · [Build a 3D set](docs/baku-scenes.md) |
| **A launch film.** Record an app or a web page, animate the title and cut a vertical version. | [Recording](docs/recording.md) · [Web shots](docs/website-motion.md) · [Motion](docs/motion-editor.md) |
| **An interview or podcast.** Cut a line from the transcript, add captions and export the finished cut or a Resolve timeline. | [Edit by text](docs/editing.md#cut-the-words) · [Export formats](docs/exports.md) |

## Storyboard and rendering controls

In a new project, paste a brief into **What are we making?** Give each shot a duration, a subject and a camera move. Say what stays the same across cuts.

> Make a 12-second silent film in three four-second shots. A white ceramic cup sits on a blue table in morning light. Start wide, cut close to the handle, then return to the first framing. Keep the cup, table and light the same.

Choose **Local 3D** and **Storyboard only** to review the plan first. A provider may charge for writing the storyboard. **Preview film** renders prepared local shots and skips missing AI footage. For a mix of local and generated shots, choose **3D + AI** and review the estimate before **Make all**.

[Write a brief](https://designxdevelop.com/tools/crimson/docs/#write-a-brief) · [Revise one shot](https://designxdevelop.com/tools/crimson/docs/#revise-a-shot) · [Direct the storyboard](docs/storyboard-direction.md) · [Frame a shot](docs/cinematography.md) · [Plan a longer film](docs/films.md)

## Editing in Crimson

Select a sound and choose **Detect beats** to [preview and apply video cuts](docs/editing.md#cut-video-on-beats). Skip individual beats, adjust the timing by frames or undo the whole batch. Beat snapping starts off.

Drag a clip edge to trim, press **S** to split at the playhead, or open **Words** to cut speech by its transcript. Use speed ramps, transitions, smart reframing, 2D tracking, masking & background removal, color grading & `.cube` LUTs, and the 5-bus audio mixer right on the timeline. In **Motion**, animate text and layers with keyframes. In **Workshop**, preview an edit plan before applying it.

**Keep effects in sync.** Leave **Pinned to shot** on when you add a sound so it follows the action as you trim earlier clips. Select it and choose **Edit sound** to change the take without moving it.

To try Film from a terminal, use a fresh project ID. On Mac, you can also run `/Applications/Crimson.app/Contents/MacOS/Crimson`.

```sh
crimson init Courtyard --id courtyard --empty --fps 24 --size 1280x720
crimson film courtyard --demo
crimson render courtyard --dry-run
crimson render courtyard --budget 0
```

The last command sets the media budget to zero. The [command-line guide](docs/command-line.md) covers adding your own assets and exporting other sizes.

## Ask your agent for a video

Connect your agent to Crimson’s local MCP server. Use the line for your client with `crimson` on your path.

```sh
claude mcp add crimson -- crimson mcp
codex mcp add crimson -- crimson mcp
```

On a Mac you can point directly at the app.

```sh
claude mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
codex mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
```

Select a clip, then try this in your agent’s chat.

> Read the selected clip in Crimson. Preview trimming 12 frames from its end. Show me the old and new lengths and tell me what else would move. Don’t apply the edit or render anything.

`crimson setup` installs the [Crimson skill](skills/crimson/SKILL.md) for supported agents and the `/crimson` command for OpenCode. The skill gives the agent instructions. It still needs access to the CLI or [MCP server](docs/mcp.md).

[Direct a two-shot sequence](https://designxdevelop.com/tools/crimson/docs/#direct-a-sequence) · [MCP tools](docs/mcp.md) · [More prompts](https://designxdevelop.com/tools/crimson/#prompts)

## How we made the demo

We edited 19 shots, mixed the sound and exported the 86-second film in Crimson. Some custom shots were rendered separately and imported.

- **48 seconds** came from [Bloodshot](https://github.com/anomalyco/bloodshot), including 36 seconds of custom scenes. Anomaly created Bloodshot. Design X Develop built the [Crimson integration](bridges/bloodshot/README.md).
- **30 seconds** came from other animation we wrote in code.
- **8 seconds** show the Crimson editor itself.

We used AI for help with code, narration, music and sound effects. The film contains no AI-generated video. [Watch with English captions](https://designxdevelop.com/tools/crimson/#theater) or [build a trusted custom scene](docs/film-code.md).

## Projects behind Crimson

- **Editor and Film.** Anomaly created [Blood](https://github.com/anomalyco/blood), the language and tools we use to build Crimson, and [Bloodshot](https://github.com/anomalyco/bloodshot), the renderer behind [Film](bridges/bloodshot/README.md). Pablo Thiermann’s [BloodGrip](https://github.com/IchoTolotos/bloodgrip) supplies camera motion.
- **Music and sound effects.** Anomaly’s [Blood Sound](https://github.com/anomalyco/blood-sound/tree/v0.2.0) supplies modeled instruments, kits and effects. [Its notices](src/blood_sound/NOTICE.md) include the original data credits. The first 48 effects, 12 pitched instruments and eight-pad kit use [Bloodsynth](https://github.com/LordEmonad/bloodsynth) by The Emonad Foundation and Crimson’s additions. See the [Bloodsynth credits](src/bloodsynth/NOTICE.md).
- **Media and speech.** [FFmpeg and ffprobe](https://ffmpeg.org/) read and encode media. [whisper.cpp](https://github.com/ggml-org/whisper.cpp) transcribes speech on your device for **Words**. On Mac, Crimson uses Apple Speech when available.
- **Sets and lighting.** [Baku](https://github.com/anomalyco/baku) renders 3D sets on demand. Crimson uses scans and lighting published by [Poly Haven](https://polyhaven.com/). See the [individual artist credits](bridges/baku/surfaces/NOTICE.md).

See the [third-party notices](THIRD-PARTY-NOTICES.txt) for additional libraries, artists and licenses.

## What it costs

Recording, editing, local rendering, offline instruments and effects, captions and export need no provider key. A model or agent can charge for writing a plan, even if every frame renders locally. AI footage, images, voiceovers, music and effects made with **Describe with ChatGPT** use the providers you connect. See [providers and costs](docs/providers.md).

**Your data.** Crimson stores keys in the macOS Keychain, Windows Credential Manager or Linux desktop keyring. Without a Linux keyring, it uses a file readable only by your account. A provider receives the prompt and media needed for your request. Connected agents may send what they read to their own providers. **Words** runs locally. Crimson verifies the signature of app updates before installing them.

## Build it yourself

Crimson is written in [Blood](https://blood-lang.org/). For [Windows and Linux](docs/native-port.md), use the platform build instructions. On Mac, install the version of Blood pinned in `package.blood`, Xcode's command line tools, CMake and Python 3. The first build compiles FFmpeg and the local speech listener.

```sh
./scripts/build.sh                      # checks, tests, lints and builds bin/crimson
./bin/crimson app
./scripts/build-macos-app.sh            # bundles dist/Crimson.app with the Film renderer
./scripts/build-macos-app.sh --preview  # separate Studio Preview app and workspace
python3 tests/test_color.py             # HDR, alpha, playback and framing
python3 tests/test_studio.py            # command line and local automation API
python3 tests/test_beats.py --render    # beat detection, editing, undo and mixed-rate export
python3 tests/test_story_length.py --with-mock  # timing and section continuity
python3 tests/test_bloodshot.py          # studio, lettering and screen renders
python3 tests/test_film_gpu.py --hardware  # verify the GPU and decode three moving shots
python3 tests/test_films.py             # short films, with a stand-in for the paid models
```

[Architecture](ARCHITECTURE.md) describes the project format, the native parts, the bridges and the API. To look inside finished projects, copy a folder from [examples](examples) into `~/Movies/Crimson/projects/`, or make a small one with editable layers: `python3 examples/motion-study/create.py "$HOME/Movies/Crimson"`.

## Release notes and history

- [GitHub Releases](https://github.com/designxdevelop/dxd-crimson/releases) (full changelogs and platform downloads)
- [Crimson 1.x archive](docs/release-history.md)
- [Roadmap](docs/roadmap.md)
- [Platform parity notes](docs/platform-parity.md)

## License

[MIT](LICENSE). The app ships separate [GPL-licensed FFmpeg programs](bridges/ffmpeg/README.md) built with x264 and, on Windows and Linux, x265. See [third-party notices](THIRD-PARTY-NOTICES.txt). Built by [Design X Develop](https://designxdevelop.com). Crimson is independent of Google, OpenAI, Anthropic, Blackmagic Design, the Blender Foundation, Baku and OpenCode.
