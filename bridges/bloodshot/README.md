# Local 3D with Bloodshot

Crimson bundles a film compiled against a [pinned revision](release.json) of [Anomaly’s Bloodshot](https://github.com/anomalyco/bloodshot). The editor sends settings and local artwork to the film and gets a clip back on the timeline. Editing and rendering these shots require no account or provider key. See [desktop support](../../docs/platform-parity.md#local-film-rendering) for GPU drivers and differences between releases.

The film includes [BloodGrip](https://github.com/IchoTolotos/bloodgrip), vendored under `bloodgrip/` at upstream commit `11d4df0433af5e434c621bf3ec02e1b52d9391e2`. The clothing example in `bloodshot/person.blood` uses the `DynamicShutterSpec` argument required by Bloodshot 0.1.2. Directed studio moves use BloodGrip for camera weight. `design.support` chooses the mount (`dolly` by default) and `design.shake` from 0 to 4 scales the visible body. The build copies the vendored library into the disposable Bloodshot tree, so offline and clean builds use the same reviewed source.

## Choose a scene

With the film installed, **3D** offers **Product**, **Lettering**, **Screen** and **Film**. New storyboards choose Bloodshot only when the brief literally matches one of its studio templates; custom 3D subjects, products and environments use Baku (`directed`). Existing shots retain their renderer.

| Scene | Inputs | Renderer |
| --- | --- | --- |
| [Film](../../docs/character-film.md) | Shared characters and sets, acting tracks, camera keys and effects | Bloodshot |
| Product | Only when the brief literally asks for a slab (`monolith`), a lathe-turned symmetric object (`vessel`), or a stoppered bottle (`perfume`) | Bloodshot |
| Lettering | The headline in your brand font, extruded as a 3D object | Bloodshot |
| Screen | A picture, a website capture or a title on a physical display | Bloodshot |
| World, Gold, Molten, Light | Authored set, custom 3D product/object, atmosphere, cinematic title or custom scene script | Baku |

A website capture loads the requested page in Chrome. Local text, pictures and products render offline. Set **Orbit** from −180° to 180° to turn the subject. In a directed shot, use `arc` for camera travel. **Light** adjusts brightness from 10% to 300%. **Roughness** ranges from 5% to 95%. **Samples** ranges from 1 to 64. Higher values generally reduce noise and take more time.

**Preview film** on a local Auto storyboard uses up to 640 pixels, 24 fps and six samples. Explicit Draft uses up to eight frames per second and two samples. At export, Auto caps an unchanged writer-designed studio shot at 24 samples. Final uses the project format and your sample count. **Compare takes** can play two saved takes side by side or with a draggable split. **Blind** hides their names and randomizes the sides until you reveal them.

## Build on Windows and Linux

Follow the [native build instructions](../../docs/native-port.md). Run `scripts/build-port-ffmpeg.sh` first. Then run `scripts/build-windows-bloodshot.ps1` in PowerShell or `scripts/build-linux-bloodshot.sh` on Linux. Both validate the release archive, build in a private directory with the compiler pinned by Bloodshot, and check the program with `--params --json`. A packaged Film project needs no compiler or SDK. Building new [custom source](../../docs/film-code.md) does.

The Windows package includes wgpu-native, the DirectX Shader Compiler and the FFmpeg shared libraries. The Linux package shares wgpu-native with the editor and keeps the Film libraries beside the renderer. The external FFmpeg and FFprobe tools handle H.264 export and inspection.

The pinned portable host accepts a single small sampled mesh. The [pose helper](../../scripts/portable-bloodshot-pose.blood) applies validated vertex records to a private geometry buffer before submitting the frame. This keeps all 4,609 vertices in each pool. Droplets use moving instances of a shared mesh with the same start and end times as the Metal version. The [Linux shader helper](../../scripts/linux-bloodshot-half.wgsl) preserves the half-float layout on drivers that return black frames for native packing operations.

Use `BLOODSHOT_GPU_INFO=1` for adapter details in the render notes. To require GPU tracing without CPU fallback, set `BLOODSHOT_TRACE=wgpu`. On Windows, `BLOODSHOT_WGPU_BACKEND=vulkan` or `d3d12` selects a backend. A software adapter can still run wgpu. Use the [hardware check](../../docs/platform-parity.md#local-film-rendering) to verify a real GPU.

## Build on Apple silicon

Signed builds download the pinned source, verify its SHA-256 and rebuild the film before signing. Ad hoc builds and previews reuse an up-to-date film, build from prepared local source when available, or fetch the verified archive on a clean machine.

```sh
# Main app
./scripts/build-macos-app.sh
open dist/Crimson.app

# Optional isolated preview
./scripts/build-macos-app.sh --preview
open "dist/Crimson Studio Preview.app"
```

The default prepared source is `~/.local/share/bloodshot/<version>`. Set `CRIMSON_BLOODSHOT_SOURCE` to choose another prepared checkout of the approved revision, or run `./scripts/build-bloodshot.sh --fetch` to rebuild from the pinned archive. The build copies sources and dependencies into a temporary directory, keeping Bloodshot's compiler separate from Crimson's. The app includes the executable and license notices. No compiler, sample assets or developer checkout is needed at runtime. Projects store ordinary clip data and rendered media. They cannot select an executable or supply film code.

The preview uses its own bundle identifier and a home in `~/Movies/Crimson Studio Preview`. Use **Open Project** to open an existing document in the preview. Work on copies if you also use an older release, which cannot recreate Bloodshot shots. A Mac without the renderer can play the saved footage. Choose another compatible renderer before making a new take. A request that explicitly selects an unavailable renderer reports the missing dependency.

## Try a future Bloodshot revision

Point this command at a **trusted, prepared checkout**. The example uses the currently tested source. The checkout must already contain its packages and pinned compiler. The comparison runs its build scripts, so only use sources you trust.

```sh
./scripts/build-bloodshot.sh --candidate "$HOME/.local/share/bloodshot/0.1.2"
```

The command reads the checkout's `workspace.blood` and `scripts/BLOOD_SHA`, builds Crimson's film in a disposable copy and prints the location of a separate candidate directory. It does not run setup, fetch a new release, install the app, or replace the working film. The default comparison uses the film inside `/Applications/Crimson.app`. To use another local baseline, add `--baseline "$PWD/bridges/bloodshot/crimson_studio"`. Python 3 and FFmpeg are needed for the report. The script can use Crimson's bundled FFmpeg.

- Inspect `stock.png` and `glass.png`. Columns are frames 0, 12 and 23. Rows show the baseline, the candidate and the absolute RGB difference amplified four times. A black difference means the decoded pixels match. If the baseline predates directed glass, that sheet shows the candidate alone.
- Read `report.json` for binary fingerprints, compiler, control changes, geometry counts, render timings and RGB differences. The one-second turn uses 320×180, 24 fps and two samples. Wall time includes startup. Mean warm time uses the last two frame reads including evaluation, tracing and readback. Repeat on an idle GPU before judging speed. A visual difference calls for review. Nothing promotes automatically.
- To try the candidate in a project, point `CRIMSON_BLOODSHOT_BIN` at the candidate's absolute `crimson_studio` path for a single command. Keep the printed directory until review is complete. It lives under the system temporary directory.

### Update the approved version

1. Check the upstream revision and review scheduler changes. The default build refuses a changed Metal header. If upstream has addressed the issue, try the **candidate only** with `--no-metal-patch`. Repeat full-resolution glass and long motion tests before retiring the guard.
2. Update [release.json](release.json) in one edit. Set `version`, the full Git `revision`, and the `compiler` directory from the report. Set `archive_sha256` from the verified GitHub codeload tarball for that exact revision, using `shasum -a 256`. A local source directory without Git metadata is reported as unverified. The pinned archive is the reproducible source for a clean build. Review `bloodgrip/` against the newer Bloodshot API; the build always copies that bundled library into its disposable source tree.
3. For a retained patch, review [metal-budget.patch](metal-budget.patch) against the new source and set `metal_header_sha256` to the digest of the original `src/mac/pathtrace_strips.h`. To explicitly approve upstream scheduling, set the value to `""`. A missing key is an error. Rerun the candidate without overrides to exercise the approved configuration.
4. Check whether the portable renderer can now submit the full mesh poses directly. If the adapter is still needed, review the pose layout and update `history3d_sha256` from the unmodified `src/host/ffi/history3d.blood` in the pinned tarball. Review the Linux shader replacements against the same version.
5. Run `python3 tests/test_bloodshot_upgrade.py --report /path/to/report.json`. Rebuild the Mac film with `./scripts/build-bloodshot.sh --fetch` and the Windows and Linux films with their [platform scripts](#build-on-windows-and-linux). Run the [desktop checks](../../docs/platform-parity.md#local-film-rendering) and test a trusted custom source on each system.

### Measured upgrade check

On an M2 Max, a prepared v0.1.0 rebuild matched the working film's SHA-256 and all three decoded stock frames from the installed release. With a concurrent Blender job, baseline and candidate wall times were 287 ms and 3,199 ms for three frames. Mean warm reads were 10.4 and 31.0 ms. A separate unpatched trial against the working film matched all three stock and three glass frames. These small checks verify interchange and comparison behavior. They do not establish a speed trend, full-resolution scheduling safety or compatibility with a future upstream release.

## Use the command line

```sh
bin/crimson init "<title>" --id study --size 1280x720 --fps 24
bin/crimson shot add study --id title --name Title --kind bloodshot_3d \
  --template title_monolith --headline "<headline>" --orbit -24 --light 115 \
  --roughness 22 --samples 16 --duration-ms 3000
bin/crimson render study --shot title --preview --budget 0
bin/crimson render study --shot title --budget 0
```

For a display use `--template device_showcase --image "/absolute/path/to/screen.png"`. For `--template product_turntable`, pass `--shape monolith|vessel|perfume` only when the brief literally asks for that form (use Baku `directed` scenes for any other 3D object). In project JSON and the API, put `shape`, `orbit`, `light`, `roughness` and `samples` inside the shot's `bloodshot` object. Developers can set `CRIMSON_BLOODSHOT_BIN` to the absolute path of a locally built Crimson Studio film.

## Direct a studio shot

The optional `bloodshot.design` object turns on the directed studio. Older takes keep their original camera, glowing ring, geometry, lights and render keys. A new design starts with a stationary camera. Set `orbit` to zero for a stationary subject, too.

Optional fixture files exist under `examples/direction/bloodshot/` (`amber.json`, `prism.json`) for testing `perfume` and `vessel` controls. Each file holds a complete `bloodshot` object; a patch changes only the fields it names.

```sh
bin/crimson direction study --local --quality preview --review 2
bin/crimson scene study <shot_id> --file <studio-config.json>
bin/crimson render study --shot <shot_id> --budget 0
printf '%s\n' '{"design":{"lens":72,"aim":0.52,"distance":1.4}}' > adjust.json
bin/crimson scene study <shot_id> --patch adjust.json
bin/crimson direction study --quality final
bin/crimson render study --shot <shot_id> --budget 0
```

The [studio control reference](SCENE.md) also supplies the model with supported fields and limits. Use the same profile, body, trim, label and physical dimensions across angles. Copy the setup to the next shot and change the lens, starting yaw or lighting. A shot can photograph one supported studio subject, title or screen. Use a shared Baku set for other 3D subjects, multiple objects, imported meshes or environments.

Shape-specific controls: for a lathe-turned `vessel`, trace the outline in radius and height and return along the inside wall for a hollow piece (flutes deform both surfaces). For `perfume` (only when a stoppered bottle is explicitly requested), `level` and `liquid` add an interior liquid body behind transmissive glass, `lift` raises the stopper, and `label` adds a tracked foil mark (`label` also works on `monolith`). An identical headline with different tracking or capitalization is suppressed in the lower third. The film builds geometry once per render process and reuses it over the shot.

The key can travel through the shot. Subject-linked reflection cards put strips of light on the silhouette without reflecting on the floor. A colored `glow` adds a luminous gradient to the cove. A physical lens uses a 24 mm sensor height and 10 cm scene units. Grain, bloom, print response and vignette are opt-in.

### Matching movement at a cut

Directed shots land on the exact starting and ending poses. A one-frame shot holds its start. Interior frames center the shutter on the eased move and evaluate the key light at the center. Exposure spans at most 4% of the move to avoid distorting a very short turn. A trimmed section uses the original shot clock. Stock shots without a `design` retain their original timing.

For example, a subject starting at `yaw: 34` with `orbit: -36` finishes at −2°. Set the next shot's yaw to −2° to hold that pose while changing the lens. For natural motion, try a small turn against a broad source, with a steady camera while a part moves or focus pulls. A luminous backdrop helps define clear transmissive geometry at modest sample counts.

### Review and render cost

- Review 1 projects the subject bounds through each frame of the moving camera and reports the closest edge. Review 2 with `frame_safe: true` can widen the gate once, then checks again. It preserves the lens, camera position, focus and saved settings. Leave it off for an intentional close-up. This geometric check cannot judge artistic quality, detect occlusion or assess exposure.
- Draft uses up to two paths per pixel. Preview fits within 1280 pixels at up to 24 fps and eight paths. On a glowing set with glass, an eight-path preview can use four paths on opaque surfaces. Final keeps the shot budget. At 16 or more samples, adaptive error thresholds help spend the extra work where needed. Dispersion can be noisy at low sample counts.
- Opaque motion at 3–12 samples uses short temporal history and spatial filtering. Refractive shots use a fixed sampling key with spatial filtering, eight bounces for solid glass and twelve for glass plus liquid. Expensive moving glass shots run in sections on the same source clock. FFmpeg copies the packets into a single clip with one continuous decoder clock.
- For glass and fluted vessels, the tracer softens the two brightest isolated path outliers when at least four samples are available. Repeated reflections raise the threshold. The reconstruction follows surface normals, depth and object boundaries. Every flute gets the same number of samples around its crest, shoulders and valleys.
- The build checks the pinned Metal header and applies [a small scheduling patch](metal-budget.patch) inside the temporary build copy. It bounds hardware ray-tracing dispatch size. On software ray tracing a narrow exception lets two complete rows share a dispatch when they fit within 12.5% of the usual ray budget. This avoids a mostly empty dispatch on the tested 1080p glass shots. Changing the pixel group can change adaptive sampling and fine noise. The prepared source stays untouched.

### Studio geometry and lighting

**Turned metal.** For an opaque `vessel` with `metallic` above 0.5, a low side card draws out the flutes and a tilted rear card reflects across the top. Set `rim_power` to zero to remove the cards. At shallow bevels, the broader face has more influence on the surface normal so a thin fillet does not bend the reflection across a flat dial.

With `texture` set to `standard`, raise `relief` for fine concentric machining marks. Try `metallic` 0.95, `roughness` 27, `anisotropy` 0.7 and `relief` 0.6. The marks follow the profile through the turn. `texture_scale` adjusts their density. A single 1×1024 linear map varies roughness around the chosen finish without adding geometry. Zero relief leaves the finish uniform.

**Clear glass.** With transmission, roughness 5–10 and zero dispersion, the tracer keeps the front reflection separate while it filters the light passing through the glass. This preserves narrow strip reflections over the liquid. It can take more time at the same sample count. Frosted and dispersive glass retain their usual tracing path.

A sweep of light over a stationary bottle can leave the bottle, label and camera static. The studio submits motion endpoints only for a moving camera or part. For foil on a curved product, it can turn the actual ink coverage into narrow runs of opaque triangles. Rays then skip the clear spaces between letters. The film retains the dense alpha-mask path if the contour budget would be exceeded. A screen or a full-color graphic still uses its original artwork.

The [development checks](../../docs/local-render-validation.md) compare the two paths on the same lens, exposure and frame. Retest both the face-on label and a turn when upgrading Bloodshot. A faster label path does not eliminate the cost of tracing a hollow bottle and the liquid inside it.

### Resume an interrupted glass shot

**Render the same shot again at the same settings.** A transient Metal interactivity error retries the affected section up to twice. If rendering stops, Crimson keeps completed sections locally and checks them on the next attempt. Progress identifies the frame ranges recovered and the clip's render notes give the total. A finished clip releases its checkpoints, so requesting another take after success starts a new render.

Crimson hashes the studio executable and the effective render arguments, including the adjusted camera gate, source timing, sample count and actual rasterized foil artwork. New temporary filenames are ignored. A new project location, timeline, shot, film build or rendered input starts a different job. Lower thirds are drawn separately and can be updated without invalidating the underlying glass. Every saved section has a SHA-256 seal bound to its job and frame range. Crimson decodes the section locally and checks the codec, dimensions, exact frame count and presentation times before saving or reusing it. Partial output, damaged sections and unsealed files are rendered again.

The Mac app uses `~/Library/Caches/com.designxdevelop.crimson/bloodshot-sections`. Sixteen lock-protected slots each retain up to 128 MiB of checkpoints, divided among the shot's sections. Large sections can finish without being cached. Temporary working media requires additional space. Another job may evict an inactive slot. If a slot is busy or the cache is unavailable, Crimson renders independently. A hard stop can leave temporary files until the slot is used again. With no renders in progress, you can remove that cache directory. For a fresh CLI attempt, run `CRIMSON_BLOODSHOT_FRESH=1 bin/crimson render study --shot bottle --budget 0`.

Drafts at two samples or fewer, locked holds and opaque shots stay in a single process. This preserves frame reuse and temporal denoising history. These render from the beginning after interruption.

### Checks and observations

Run `python3 tests/test_directed_bloodshot.py` for settings, targeted edits and rejection tests. Add `--metal` to render both examples through Crimson, including reframing. Add `--sections` for the full multi-section frame count and presentation clock check. The existing `tests/test_bloodshot.py` covers all three stock subjects.

A small motion check on an M2 Max compared frames 12–15 at 480×270 and 20 fps. Warm reads exclude the first frame of each run.

- Amber at eight samples and a zero-degree shutter. A two-second original and a 2.05-second revised shot align the moving poses. At the bottle heel (115×44 pixels from x=161, y=186), the mean absolute second difference in 8-bit luma fell from 10.7 to 8.3 levels. Peak luma went from 200 to 199. Warm reads averaged 348 and 350 ms per frame.
- Prism at 12 samples and a 180° shutter. Holding the revised geometry and timing fixed, the filter reduced isolated bright pixels on the moving flutes from 146 to 129. The count covers a 109×87 region from x=192, y=102 and includes pixels more than ten luma levels above all eight neighbors. Both variants averaged about 123 ms per warm frame.

These measurements cover four frames per variant. Motion contributes to the luma differences. Small sparkles remain around glass and in polished grooves.

On Apple silicon, `python3 tests/test_bloodshot_recovery.py` interrupts a real 640×360, 40-sample perfume turn after ten frames. It checks lock contention, fresh attempts, invalid files and changed inputs, then verifies that only the last two frames run on retry. It compares the decoded pixels of the recovered section with the first ten frames of the delivered clip and checks every presentation timestamp.

On the M2 Max, one interrupted attempt took 54.44 seconds to reach the second section. Retrying took 9.39 seconds for the two remaining frames and assembly. The ten recovered frames matched their original decoded pixels exactly and all twelve frames landed on the 24 fps clock. Two independently rendered takes varied slightly, by up to 0.54 mean luma levels per frame on a 0–255 scale. Timings depend on scene complexity and GPU load.

On an M2 Max, a two-second 24 fps perfume turn at 960×540 and eight samples took 12.66 seconds in the released studio and 61.15 seconds with the hollow glass, refractive liquid, tracked foil and new lighting. The same directed turn at 1920×1080 took 213.2 seconds in eight sections with the GPU available. All 48 decoded frames matched their source sections and landed at 24 fps. A locked 12-frame test reused 11 frames. These are local observations, and concurrent GPU jobs caused interruptions. The Apple9 hardware tracing path still needs measurement on a compatible machine.

## Plan a longer edit

```sh
bin/crimson init "<title>" --id <project_id> --fps 24 --brief "<your brief>"
bin/crimson plan <project_id> --template --min 3m --target 5:00 --max 6m
bin/crimson show <project_id>
bin/crimson plan <project_id> --template --target 30:00 --max 35m
```

The offline template creates a timed outline. It replaces the current storyboard. Omit `--template` to use the configured planner, which can incur provider costs. Lengths are in seconds, clock notation or units such as `3m` or `1h`. Omitted fields keep saved settings. Use `--auto-length` to clear the range, or `--max auto` to clear a single field. Projects save integer milliseconds in `story_length.min_ms`, `target_ms` and `max_ms`.

Targets are rounded to the nearest available frame inside the bounds. A maximum alone only caps the plan. If a section needs more shots or less dialogue to fit, the planner reports that before replacing the edit. For long plans, Crimson requests sections of up to two minutes, carries forward the cast and previous shot, and joins them on one frame clock. A 30-minute target normally uses 15 planning requests. The time settings guide storyboard creation. You can trim or extend the timeline afterward.
