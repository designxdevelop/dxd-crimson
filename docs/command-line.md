# Command line

Three commands take a brief to an MP4:

```sh
crimson init "Launch teaser" --id teaser --aspect 9:16
crimson plan teaser --brief "A 15-second teaser for my podcast. Fast cuts, dry voice."
crimson render teaser
```

`plan` uses your storyboard model. Add `--template` to begin with a starter storyboard and no key.

The brief decides how the video feels, and if it does not say, Crimson picks a style at random. Or say it yourself: `--style calm`, `upbeat`, `cinematic`, `hype`, or your own words, like `--style "quiet nature documentary"`. The app has the same choice beside **Create storyboard**.

## One command for everything

The app in your Applications folder keeps a `crimson` command for Terminal. It is a link into the app, so the app, the command and the MCP server are always the same version. Update from the app, with `crimson update`, or by asking your agent, which has a `crimson_update` tool. All three change together. If the app is open, it asks you there when to restart.

```sh
crimson doctor
crimson assemble motion-study --size 4k --codec hevc --color-space pq
crimson assemble motion-study --batch
crimson studio --open
crimson setup
crimson update
```

`setup` gets Python, Chrome and Baku if they are not on this Mac. The app does that by itself, and Blender comes with the first clip that is made in it. They go into `~/Library/Application Support/Crimson/tools` and leave your own installations alone.

`words` writes down what is said and [cuts the video by its text](editing.md#cut-the-words):

```sh
crimson words interview
crimson words interview --cut "sorry, let me start again" --no-ums --no-pauses --captions
```

The link goes into the first of `/opt/homebrew/bin`, `/usr/local/bin` and `~/.local/bin` that the app can write to. A `crimson` of your own, such as a source build, stays as it is and does not follow the app. If Terminal cannot find the command, make the link yourself:

```sh
sudo mkdir -p /usr/local/bin
sudo ln -s /Applications/Crimson.app/Contents/MacOS/Crimson /usr/local/bin/crimson
```

The installed app uses `~/Movies/Crimson` for its workspace. A source build uses `.crimson` by default. Set `CRIMSON_HOME` or pass `--workspace DIR` to change it. See `crimson --help` for the full command list.

`crimson mcp` is the local stdio server that [your agent](../README.md#ask-your-agent-for-a-video) starts. It can also apply [motion data](motion.md), change model choices, export a batch and hand the timeline to DaVinci Resolve. `crimson studio --open` runs a small web editor on this Mac only.
