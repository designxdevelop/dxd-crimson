# Crimson

**A video editor for your Mac that turns a web address into a finished video.** Give it a site and a sentence. It writes the storyboard, films the pages, sets the titles, records the voice, makes the music and cuts everything to the beat. Then you change whatever you like on the timeline.

![Crimson with a launch video open: a large preview, the timeline with film strips, a voice track and a music track](docs/crimson.png)

[Download for Mac](https://github.com/designxdevelop/dxd-crimson/releases/latest/download/Crimson-macOS-arm64.zip) · [designxdevelop.com/tools/crimson](https://designxdevelop.com/tools/crimson/) · MIT license

By [Design X Develop](https://designxdevelop.com). Powered by [Blood](https://blood-lang.org/) 🩸

## What it does

- **Films real websites.** A page can scroll, hold still, fly in, or join a tilted wall of pages. Cookie banners and chat bubbles stay out of the shot.
- **Moves type.** Words slam in one by one, stack up line by line, run past each other, or light up like a quote. In your brand's colors and typeface.
- **Writes the storyboard.** One sentence with a web address in it is enough for shots, voice lines and a music brief. It works from what the page says.
- **Makes the voice and the music.** Pick a voice and direct it like an actor. Ask for a tempo and a drop, and the track is cut so the drop lands on your cut. Music steps back while someone speaks.
- **Edits like an editor.** Trim, split, reorder and snap. Scroll to scrub. J, K, L and Space do what you expect. Undo works for everything.
- **Renders 3D.** Lettering, products and screens that show your page or picture, through Baku or Blender.
- **Makes more of them.** Duplicate a finished video, change the words, or switch it to 9:16 and every clip is framed again.
- **Hands off.** Export 16:9, 9:16 and 1:1, or send the timeline to DaVinci Resolve.
- **Takes direction.** Tell the Director what to change in your own words, or let any MCP agent work on the same project.

## Get started

1. [Download Crimson](https://github.com/designxdevelop/dxd-crimson/releases/latest/download/Crimson-macOS-arm64.zip), unzip it and move it to Applications. It needs a Mac with Apple silicon and macOS 15 or later.
2. Install FFmpeg, which makes and exports the clips. With [Homebrew](https://brew.sh): `brew install ffmpeg`
3. Open Crimson. Websites and titles work right away, if you have Google Chrome.
4. For storyboards, voices, music, pictures and video, paste a [Gemini API key](https://aistudio.google.com/apikey) under Settings.

Crimson updates itself. It asks GitHub once a day, downloads a new version in the background, and offers to restart. It installs only builds that are signed by Design X Develop and notarized by Apple.

### What it works with

| | For | |
| --- | --- | --- |
| [FFmpeg](https://formulae.brew.sh/formula/ffmpeg) | Every clip and export | Required |
| [Google Chrome](https://www.google.com/chrome/) | Websites and moving titles. Chromium, Brave and Edge work too | Recommended |
| [Gemini API key](https://aistudio.google.com/apikey) | Storyboards, voices, music, pictures, video | Optional |
| [Baku](https://trybaku.com) | Quick 3D scenes | Optional |
| [Blender](https://www.blender.org/download/) 5.1 or later | Cinematic 3D scenes | Optional |
| [DaVinci Resolve](https://www.blackmagicdesign.com/products/davinciresolve) 21 | Finishing. Live sync needs Studio; the timeline file works in both | Optional |
| [OpenCode](https://opencode.ai) | The Director | Optional |

### What it costs

Crimson is free. Google bills your own key for what its models make. Prices at the time of writing, in US dollars:

| | Model | About |
| --- | --- | --- |
| A storyboard | `gemini-4-neon` | $0.10 |
| A voice line | `gemini-3.8-flash-tts` | under $0.01 |
| A piece of music | `lyria-4` | $0.10 |
| A picture | `gemini-3.1-flash-lite-image` | $0.03 |
| A second of video | `gemini-omni-1.2-flash` | $0.07 |

Websites, titles, 3D and exports are made on your Mac and cost nothing. The app shows the price before it makes something that costs money.

### What leaves your Mac

- Your key stays in the macOS Keychain.
- What you ask Gemini for goes to Google: prompts, voice lines, and for a storyboard the text of the page you name.
- Pages are filmed in a Chrome of their own, with an empty profile.
- The update check asks GitHub for the newest version. A build of your own never checks.

Your videos live in `~/Movies/Crimson`.

## See a finished project

[examples/dxd-buzz-reel](examples/dxd-buzz-reel) is a 30-second reel for a real studio: 24 clips on 64 beats, three voice lines and a drop. [examples/dxd-intro](examples/dxd-intro) is its 9-second cousin. Copy a folder into `~/Movies/Crimson/projects`, pick it from the list of videos in Crimson and press **Make clips**. They are filmed on your Mac, for free. One clip of the reel is a Baku scene, and both use the typeface [Geist](https://vercel.com/font) if you have it.

## Without the window

The app is also a command line tool and an MCP server.

```sh
alias crimson=/Applications/Crimson.app/Contents/MacOS/Crimson

crimson init "Launch reel" --id launch --brief "A 20 second launch video for https://example.com. Hype, EDM."
crimson plan launch                                        # storyboard, voice lines, music brief
crimson render launch                                      # makes what is missing, then exports
crimson assemble launch --aspect 9:16                      # the same cut, cropped upright
crimson copy launch --aspect 9:16                          # a second video, framed upright
crimson opencode direct launch --prompt "Open on the logo"  # the Director
crimson doctor                                             # what is installed
```

`crimson --help` lists everything. Installed, the command works in `~/Movies/Crimson` like the app; from a checkout it works in `.crimson`. `--workspace DIR` picks another folder.

To let an agent make videos, start `crimson mcp` as a local MCP server. For Claude Code:

```sh
claude mcp add crimson -- /Applications/Crimson.app/Contents/MacOS/Crimson mcp
```

It has 16 tools, from `crimson_generate_storyboard` to `crimson_assemble_video`. [The skill](.opencode/skills/crimson-video/SKILL.md) explains them all.

## Build it yourself

You need [Blood](https://blood-lang.org/) 0.0.19 and Xcode's command line tools.

```sh
./scripts/build.sh                      # checks, tests, lints, builds bin/crimson
./bin/crimson app                       # the editor
./scripts/build-macos-app.sh --install  # Crimson.app in /Applications, signed with your own identity
```

```sh
blood check && blood test               # the program
python3 tests/test_bridges.py           # Chrome, Blender, Baku and Resolve
./tests/test_e2e.sh                     # everything together
```

[ARCHITECTURE.md](ARCHITECTURE.md) describes the project file, the parts and how they talk to each other.

## Good to know

- Cuts are hard cuts. A clip can punch or flash in; for dissolves, finish in Resolve.
- There is one video track, one for voices and one for music.
- The browser version (`crimson studio`) is an older, plainer way into the same projects and has no timeline editing.
- The Director works with Anthropic and Google models.

## License

[MIT](LICENSE). Crimson is not affiliated with Google, Blackmagic Design, the Blender Foundation, Baku or OpenCode.
