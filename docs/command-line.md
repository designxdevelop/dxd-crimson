# Command line

Three commands take a brief to an MP4:

```sh
crimson init "Launch teaser" --id teaser --aspect 9:16
crimson plan teaser --brief "A 15-second teaser for my podcast. Fast cuts, dry voice."
crimson render teaser
```

`plan` uses your storyboard model. Add `--template` to begin with a starter storyboard and no key.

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

### Bring in a model or a light

```sh
crimson prop light flask --file flask.glb
crimson panorama light courtyard --file courtyard.hdr
crimson prop light --json
crimson panorama light --json
```

The local writer can refer to the names `flask` and `courtyard`. Use `crimson prop light flask --add` for an independent moving test of the model without a writing request. The panorama is available to the set through `environment.panorama.source`. It is never forced onto an existing shot. See [model placement](mesh-import.md) and [lighting](baku-scenes.md#light-a-set-from-a-location).

## One command for everything

The app, the `crimson` command and the MCP server use the same program. On Windows, open a new terminal after installation. On Linux, put `~/.local/bin` on your PATH. Update from the app, with `crimson update`, or by asking your agent, which has a `crimson_update` tool. All three change together. If the app is open, it asks you there when to restart.

```sh
crimson doctor
crimson assemble motion-study --size 4k --codec hevc --color-space pq
crimson assemble motion-study --batch
crimson studio --open
crimson setup
crimson update
```

`setup` gets missing copies of Python, Chrome and Baku on supported systems. Baku supplies its own headless runtime. Only standalone legacy scenes need a separate Blender installation. Windows and Linux also download the Words speech model. Automatic setup at launch defers Chrome until a page capture or web title needs it. Reading website text for a story uses Python and the system curl. The app keeps its own tools in `~/Library/Application Support/Crimson/tools` on Mac, `%LOCALAPPDATA%\Crimson\tools` on Windows and `$XDG_DATA_HOME/crimson/tools` (normally `~/.local/share/crimson/tools`) on Linux. See [Linux ARM64 and other platform differences](platform-parity.md).

For `audio voice` and `audio import --track voice`, an omitted `--at` finds the first gap long enough for the line around existing voices and dialogue. Give a time in milliseconds, including `--at 0`, to place it exactly. The agent tools use `start_ms` for the same choice.

`words` writes down what is said and [cuts the video by its text](editing.md#cut-the-words):

```sh
crimson words interview
crimson words interview --cut "sorry, let me start again" --no-ums --no-pauses --captions
```

On macOS, the command links to the app. The link goes into the first of `/opt/homebrew/bin`, `/usr/local/bin` and `~/.local/bin` that the app can write to. A `crimson` of your own, such as a source build, stays as it is and does not follow the app. If Terminal cannot find the command, make the link yourself:

```sh
sudo mkdir -p /usr/local/bin
sudo ln -s /Applications/Crimson.app/Contents/MacOS/Crimson /usr/local/bin/crimson
```

The installed app keeps its workspace in `Crimson` inside Movies on Mac and Videos on Windows and Linux. Linux follows the desktop's configured videos folder. A source build uses `.crimson` by default. Set `CRIMSON_HOME` or pass `--workspace DIR` to change it. See `crimson --help` for the full command list.

`crimson mcp` is the local stdio server that [your agent](../README.md#ask-your-agent-for-a-video) starts. It can also apply [motion data](motion.md), change model choices, export a batch and hand the timeline to DaVinci Resolve. `crimson studio --open` runs a local web editor.
