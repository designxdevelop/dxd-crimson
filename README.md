# Crimson

**A free, open-source video editor for Mac that your agent can run, too.** Record a walkthrough, cut footage, animate graphics and export in 4K HDR. Or describe a video to Claude Code, Codex or OpenCode and get back a finished cut you can keep editing. Built by [Design X Develop](https://designxdevelop.com) and powered by [Blood](https://blood-lang.org/).

[Download for Apple silicon](https://github.com/designxdevelop/dxd-crimson/releases/latest/download/Crimson-macOS-arm64.zip) · [Product page](https://designxdevelop.com/tools/crimson/) · [Releases](https://github.com/designxdevelop/dxd-crimson/releases) · [MIT license](LICENSE)

![Crimson with a launch video open, a large preview, film strips, narration and music](docs/crimson.png)

## Ask your agent for a video

Crimson works without its window. [Install it](#your-first-edit), then connect your agent once:

```sh
# Claude Code
claude mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
# Codex
codex mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
```

Any other MCP client can start the same command. Then say what you want:

> Make a 30-second reel for example.com. High energy, EDM, a smug voiceover. Give me a vertical version too.

The agent plans the shots, builds 3D worlds and flies through them, films the pages, sets the titles, adds voice and music, and exports an MP4. Keep directing in the same chat: "hold the logo still", "less smug". What you get is a normal project, so you can open it in Crimson and change any clip by hand. If it is already open, the editor picks up what the agent changes.

The reel on [designxdevelop.com](https://designxdevelop.com/tools/crimson/) was made this way. [Its project](examples/dxd-buzz-reel-cut-2) is in this repository.

- **No AI key** is needed for filmed pages, titles, 3D scenes and the worlds your agent writes, your own footage, motion and exports.
- **With a key** in Settings, the agent can also use AI voices, music, pictures and video. It picks the voice and the music itself, with the models you chose in the app. Your [provider](docs/providers.md) may charge for them.
- **Sound effects** come from your agent's own sound tool, like OpenAI's Sound plugin. It puts the files on Crimson's effects track.
- **Change a clip by name.** "Make the wheat field night" or "turn the clip I have selected into film" works while the video is open in the app.
- **The [Crimson skill](.opencode/skills/crimson-video/SKILL.md)** teaches an agent every tool, shot type and motion option.
- **In the app**, ask the Director under **Ideas** for the same kind of changes.

No agent? Three commands take a brief to an MP4:

```sh
crimson init "Launch teaser" --id teaser --aspect 9:16
crimson plan teaser --brief "A 15-second teaser for example.com. Fast cuts, dry voice."
crimson render teaser
```

`plan` uses your storyboard model. Add `--template` to begin with a starter storyboard and no key.

The brief decides how the video feels, and if it does not say, Crimson picks a style at random. Or say it yourself: `--style calm`, `upbeat`, `cinematic`, `hype`, or your own words, like `--style "quiet nature documentary"`. The app has the same choice beside **Create storyboard**.

## Fly through worlds

The best shots are places nobody has been to. Crimson builds them in Blender and renders them like photographs: a stone gate in the open sea, letters as tall as houses in the dunes, a moon that fills the sky, your website on a screen the size of a building. Between them it films what lives, with AI video, and joins the two into one take:

- **Through.** A world ends at an opening, and the next clip is already running behind it. The camera flies in, and there is no cut to see.
- **Flow.** A film begins with the last picture of the clip before it, and goes on from there.

Your agent, or the Director under **Ideas**, writes each world as a short program, looks at pictures of it and corrects it until it is right. Without one, your storyboard model does the same for about 20 cents a world. Rendering is free and happens on your Mac: about ten seconds for each frame at 1920 × 1080 on an M2 Max, so a world of five seconds takes about 25 minutes. Drafts take one. You can stop a render, or quit: the next one goes on where it was.

In a 4K video, or one with 60 frames a second, worlds are made in Full HD with up to 30 frames a second and scaled up. If one has to be sharper, choose the full size on its clip. In 4K at 60 frames that takes eight times as long.

Worlds need [Baku](https://trybaku.com), a headless Blender. In the app, add a **3D** clip and describe the place.

## Make a short film

A video needs no website. Ask for a film, a story or a scene of up to five minutes, in the app or from your agent:

> A three-minute short film about an old lighthouse keeper who finds a message in a bottle and answers it.

Crimson writes the story, the lines and a cast. It makes one picture of every person, place and thing that comes back, and films each shot with those pictures, so they look the same throughout. Your dog, your product or a drawing can play a part, too, from a picture of your own. Change a look or a line, and only the clips it touches have to be made again.

Pictures and film come from a paid model. With Google, a film costs about 7 cents a second, so three minutes come to about $13. In the app, **Make all** next to **Export** makes everything that is missing in one go and shows the total. `crimson render` and your agent say it first, and above $2 they make nothing until you name a budget:

```sh
crimson init "The keeper" --id keeper
crimson plan keeper --brief "A one-minute short film about an old lighthouse keeper who finds a message in a bottle and answers it."
crimson cast keeper                # who is in it, and what they look like
crimson render keeper --budget 5
```

## Your first edit

1. On **macOS 15 or later**, unzip Crimson and move it to Applications. Install FFmpeg and ffprobe with `brew install ffmpeg` using [Homebrew](https://brew.sh/).
2. Choose **New Project** and save a `.crimson` file. Use **Open Project** or the recents list to pick up where you left off. Keep externally linked footage available when moving a project.
3. Import a clip or choose **Record Screen**. Pick a window or display, then stop the recording from the menu bar. Mac audio and microphone are optional.
4. Select the clip and open **Motion**. Try **Inset screen**, then **Camera → Focus on a point…**. Drag the ends of the camera move on the timeline to change its timing.
5. Open **Export**. Pick a format, set the size and frame rate, and add any other versions you need. **Copy to folder…** saves a copy outside the project.

Editing, recording, graphics, local captions and exporting work without an AI key. Crimson checks GitHub for updates about once a day and accepts only builds signed by Design X Develop and notarized by Apple.

## What you can make

- **[3D worlds](#fly-through-worlds)** the size of a landscape, rendered like photographs, that open into film.
- **[Screen demos](docs/recording.md)** with cursor and click highlights. Trim, split, reorder and snap clips. Mix narration and music with automatic ducking.
- **[Motion graphics](docs/motion-editor.md)** with text, images, shapes, masks, camera moves, pointers and custom easing. Adjust a portrait layout independently of your widescreen cut. Import simple Lottie artwork or turn SRT and WebVTT cues into editable titles.
- **[Website videos](docs/website-motion.md)** from a URL. Film a page, follow a selector, choreograph scrolls and animate type in Chrome. For 3D scenes, use [Baku](https://trybaku.com) or [Blender](https://www.blender.org/).
- **[Video masters and overlays](docs/exports.md)** in H.264, 10-bit HEVC, ProRes 422 HQ, ProRes 4444 or PNG sequences. Export SRT, FCPXML and EDL for finishing in [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve). Live Resolve control requires Studio with scripting enabled.

The cut has one main video track, tracks for voice, music and sound effects, and layers that can span cuts. Screen recordings and the silent Motion preview are SDR. PQ and HLG delivery retain HDR from supported source footage. Exporting an SDR clip in HDR cannot recover clipped highlights.

## Optional models

Add keys in **Settings**. Use **Default models** on the home screen for new projects or **Models** to customize a project. Try **Quick Draft**, **Product Demo**, **Social Reel** or **Cinematic**. Every task can be changed separately, and you can save a kit of your own.

**Use Zen for all supported tasks** routes planning, the Director, images, text-to-video, image-to-video, narration and transcription through one OpenCode Zen key. Import music locally or use a Google Gemini key for Lyria. Direct OpenAI, Anthropic and Gemini keys work for their supported tasks. The optional OpenCode CLI uses its own login.

Crimson stores app keys in macOS Keychain. A model refresh asks the provider for available IDs. Generating content sends the relevant prompt, text or media to the selected service and may incur charges. Transcribing an export sends its audio to Zen. Import captions locally to keep the audio on your Mac. See the [provider guide](docs/providers.md) for supported models, voice choices, billing and limits.

## Sample projects

From a checkout, run the following to make a six-second [Motion Study](examples/motion-study/create.py) with editable layers and three export presets. It requires Python 3 and FFmpeg and leaves an existing study untouched.

```sh
python3 examples/motion-study/create.py "$HOME/Movies/Crimson"
```

Open the study from the home screen. For website demos, copy one of these folders into `~/Movies/Crimson/projects/`:

- [DXD Buzz Reel, cut 2](examples/dxd-buzz-reel-cut-2), the reel on [designxdevelop.com](https://designxdevelop.com/tools/crimson/). It needs Crimson 0.3 or later.
- [DXD Buzz Reel](examples/dxd-buzz-reel), an earlier cut.
- [DXD Intro](examples/dxd-intro).

Chrome films the pages in an empty profile. Both buzz reels also use Baku.

## Command line

The app in your Applications folder keeps a `crimson` command for Terminal. It is a link into the app, so the app, the command and the MCP server are always the same version. Update from the app, with `crimson update`, or by asking your agent, which has a `crimson_update` tool. All three change together. If the app is open, it asks you there when to restart.

```sh
crimson doctor
crimson assemble motion-study --size 4k --codec hevc --color-space pq
crimson assemble motion-study --batch
crimson studio --open
crimson update
```

The link goes into the first of `/opt/homebrew/bin`, `/usr/local/bin` and `~/.local/bin` that the app can write to. A `crimson` of your own, such as a source build, stays as it is and does not follow the app. If Terminal cannot find the command, make the link yourself:

```sh
sudo mkdir -p /usr/local/bin
sudo ln -s /Applications/Crimson.app/Contents/MacOS/Crimson /usr/local/bin/crimson
```

The installed app uses `~/Movies/Crimson` for its workspace. A source build uses `.crimson` by default. Set `CRIMSON_HOME` or pass `--workspace DIR` to change it. See `crimson --help` for the full command list.

`crimson mcp` is the local stdio server that [your agent](#ask-your-agent-for-a-video) starts. It can also apply [motion data](docs/motion.md), change model choices, export a batch and hand the timeline to DaVinci Resolve. `crimson studio --open` runs a small web editor on this Mac only.

## Build on Mac

Install [Blood](https://blood-lang.org/) 0.0.19 and Xcode's command line tools.

```sh
./scripts/build.sh                      # checks, tests, lints and builds bin/crimson
./bin/crimson app
./scripts/build-macos-app.sh            # bundles dist/Crimson.app
python3 tests/test_color.py             # HDR, alpha, playback and framing
python3 tests/test_studio.py            # CLI and loopback web editor
python3 tests/test_films.py             # Short films, with a stand-in for the paid models
./tests/test_panels.sh                  # Mac editor sheets
```

[Architecture](ARCHITECTURE.md) describes the project format, native components, bridges and API.

## License

[MIT](LICENSE). Crimson is independent of Google, OpenAI, Anthropic, Blackmagic Design, the Blender Foundation, Baku and OpenCode.
