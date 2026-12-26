# Local 3D with Bloodshot

The Apple silicon app bundles one compiled film from [Bloodshot v0.1.0](https://github.com/anomalyco/bloodshot/tree/fcfc2446f558688f4ff8ae17f29515c391dec8b8). The editor sends settings and local artwork to that film. It renders with Metal and returns a clip to the normal Crimson timeline. Editing and rendering these shots require no account or provider key.

## Choose a scene

On Apple silicon with the film installed, **3D** starts with **Product**. New storyboards also choose Bloodshot when these stock scenes fit. Existing shots retain their renderer. Use **Renderer** to make a new take with Baku or Blender.

| Scene | Inputs | Renderer |
| --- | --- | --- |
| Product | Monolith, perfume bottle or vessel with an optional caption | Bloodshot |
| Lettering | The headline in your brand font, extruded as a 3D object | Bloodshot |
| Screen | A picture, a website capture or a title on a physical display | Bloodshot |
| World, Gold, Molten, Light | Authored set, atmosphere, cinematic title or custom scene script | Baku |
| Custom Blender scene | Your own `.blend` file | Blender |

A website capture loads the requested page in Chrome. Local text, pictures and products render offline. Set **Orbit** from −180° to 180° to control the camera move. **Light** adjusts brightness from 10% to 300%. **Roughness** ranges from 5% to 95%. **Samples** ranges from 1 to 64. Higher values generally reduce noise and take more time.

**Quick preview** uses an eight-frame-per-second draft, a 640-pixel long edge and up to two samples. The final render uses the project format and your sample count. **Compare takes** can play two saved takes side by side or with a draggable split. **Blind** hides their names and randomizes the sides until you reveal them.

## Build on Apple silicon

From the Crimson repository, run the normal app build. It reuses an up-to-date film, builds from the prepared local source when available, or downloads and verifies the pinned source on a clean machine.

```sh
# Main app
./scripts/build-macos-app.sh
open dist/Crimson.app

# Optional isolated preview
./scripts/build-macos-app.sh --preview
open "dist/Crimson Studio Preview.app"
```

The default prepared source is `~/.local/share/bloodshot/0.1.0`. Set `CRIMSON_BLOODSHOT_SOURCE` to choose another prepared checkout, or run `./scripts/build-bloodshot.sh --fetch` to rebuild from the pinned archive. The build copies sources and dependencies into a temporary directory, keeping Bloodshot's compiler separate from Crimson's. The app includes the executable and license notices. No compiler, sample assets or developer checkout is needed at runtime. Projects store ordinary clip data and rendered media. They cannot select an executable or supply film code.

The preview uses its own bundle identifier and a home in `~/Movies/Crimson Studio Preview`. Use **Open Project** to open an existing document in the preview. Work on copies if you also use an older release, which cannot recreate Bloodshot shots. A Mac without the renderer can play the saved footage. Choose another compatible renderer before making a new take. A request that explicitly selects an unavailable renderer reports the missing dependency.

## Use the command line

```sh
bin/crimson init "Product study" --id study --size 1280x720 --fps 24
bin/crimson shot add study --id bottle --name Bottle --kind bloodshot_3d \
  --template product_turntable --shape perfume --orbit -48 --light 125 \
  --roughness 18 --samples 8 --duration-ms 3000
bin/crimson render study --shot bottle --preview --budget 0
bin/crimson render study --shot bottle --budget 0
```

For lettering use `--template title_monolith --headline "Crimson"`. For a display use `--template device_showcase --image "/absolute/path/to/screen.png"`. In project JSON and the API, put `shape`, `orbit`, `light`, `roughness` and `samples` inside the shot's `bloodshot` object. Developers can set `CRIMSON_BLOODSHOT_BIN` to the absolute path of a locally built Crimson Studio film.

## Plan a longer edit

```sh
bin/crimson init "Lighthouse" --id lamp --fps 24 --brief "A keeper lights the lamp"
bin/crimson plan lamp --template --min 3m --target 5:00 --max 6m
bin/crimson show lamp
bin/crimson plan lamp --template --target 30:00 --max 35m
```

The offline template creates a timed outline. It replaces the current storyboard. Omit `--template` to use the configured planner, which can incur provider costs. Lengths are in seconds, clock notation or units such as `3m` or `1h`. Omitted fields keep saved settings. Use `--auto-length` to clear the range, or `--max auto` to clear a single field. Projects save integer milliseconds in `story_length.min_ms`, `target_ms` and `max_ms`.

Targets are rounded to the nearest available frame inside the bounds. A maximum alone only caps the plan. If a section needs more shots or less dialogue to fit, the planner reports that before replacing the edit. For long plans, Crimson requests sections of up to two minutes, carries forward the cast and previous shot, and joins them on one frame clock. A 30-minute target normally uses 15 planning requests. The time settings guide storyboard creation. You can trim or extend the timeline afterward.
