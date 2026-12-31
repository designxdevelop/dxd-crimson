# Existing standalone Blender scenes

New storyboards use [Baku](baku-scenes.md) with its headless Blender runtime or [Bloodshot](../bridges/bloodshot/README.md) for supported studio work. The separate adapter documented here preserves earlier projects, explicit file imports and advanced command-line workflows.

This adapter uses a local installation of Blender 5.1+ and Cycles. Crimson no longer downloads it during setup. For a saved scene, keep that installation available to render it again. Use **Convert shot** to redesign a clip for another method, retaining its previous take. The [scene format](../bridges/blender/SCENE.md) below is specific to this adapter. These files cannot be loaded as Baku setups.

## Try the sets

The full scenes below use a 16∶9 camera. Their durations describe the example renders. The same plan can run at a different frame rate.

| Set | What to inspect | Try changing |
| --- | --- | --- |
| [Ceramicist’s bench](../examples/direction/blender/studio.json) · 2.5 s | Focus travels from the drawing and cup to the vessel. Look for sunlight through leaves on the cast wall, the glaze and the cloth over the bench. | Change the sun angle for softer shadows, the colour of the glaze, or the timing of the focus pull. |
| [The crossing](../examples/direction/blender/crossing.json) · 2 s | The balloon’s linked fabric panels, suspended clouds and folded mountain silhouettes sit at different depths. | Move the `flight` pivot or change the ribs of one material. |
| [Sky tide](../examples/direction/blender/sky-tide.json) · 2 s | An orthographic, unlit moving print uses articulated geometry, engraved waves, paint, ink and grain. | Remove `paint` to see the geometry beneath the finishing pass. Keep zero bounces for this emissive composition. |
| [Autumn’s last game](../examples/direction/blender/kinetic.json) · 4 s | A lacquer ball rebounds as folded ginkgo leaves drift through the same frame. A [second camera](../examples/direction/blender/kinetic-close.json) picks up the movement at 1.5 s. | Lower the ball’s restitution, raise the leaves’ drag or stagger their release. |
| [Furnace of a small sun](../examples/direction/blender/kinetic-furnace.json) · 4 s | A brass censer releases 256 flecks of gold into an updraft. A single mesh carries all 256 trajectories. | Reverse the X component of the wind or change the scatter of the flecks. |
| [Observatory](../examples/direction/blender/atrium.json) | Two angles see the same pendulum, graduated plinth and western light. | Use the two shot changes below to carry the angle and light through the cut. |

## Keep a room across shots

Put the contents of [atrium.json](../examples/direction/blender/atrium.json) in a shared set with ID `observatory` and renderer `blender_3d`. On both shots use kind `blender_3d`, template `directed`, and world `observatory`. Use [swing.json](../examples/direction/blender/swing.json) for the first shot’s scene and [return.json](../examples/direction/blender/return.json) for the second. These two files are **changes to the shared set**. They need the base geometry and materials.

The first shot animates the pendulum pivot to 13 degrees and the sun to 24 W/m². The second starts at those exact values, changes the lens and camera position, and sends the pendulum back to −11.8 degrees. Crimson resolves the set and its prior changes before each render, even when the second shot renders first. A reset starts from the untouched set.

Objects, lights and materials merge by ID. Other arrays replace their predecessors. A null clears an optional property. This change keeps the scene intact while setting a longer lens and a shallower depth of field.

```json
{"camera":{"lens":78,"aperture":2.0}}
```

Tracks contain sparse, absolute properties and run from normalized time 0 to 1. A key on one channel leaves the others alone. Position, rotation and scale are local to the parent. Aiming and focus can follow different points. Texture flow and camera shake use the elapsed time spent on that set. Repeats and relief draw variation from the seed and object ID, so adding an unrelated object keeps their placement stable.

Each generated `.blend` contains editable meshes, linked copies, aim targets, animation curves, lights, shader graphs and compositor nodes. The scene’s `crimson_scene` custom property holds the resolved source data. `crimson_elapsed_ms` records the start of the shot. `crimson_review` records checks when enabled. Keep the project data for future directed edits. To continue manually in Blender, save a separate copy and use it as a custom scene. External Blender edits do not update the JSON.

## Give a prop weight

Add `physics` to an object to throw it, drop it, or carry it on the wind. In **Autumn’s last game**, the decorated ball is one moving group. Its gilded threads and lacquer shell follow the group. The two showers of leaves share one folded mesh. Each copy has its own launch time, velocity and flutter phase.

Use [kinetic.json](../examples/direction/blender/kinetic.json) as a shared Blender set. The first 1,500 ms shot needs no changes. Give the next 2,500 ms shot the same set and [kinetic-close.json](../examples/direction/blender/kinetic-close.json) as its change. Either camera can render first. A visit to another set pauses this clock, and a reset restarts it. For a single view, use the entire set as a four-second scene.

To try both cameras from the repository root, create an editable Draft project with the Crimson CLI and jq. These steps create no media.

```sh
work="$(mktemp -d)"
folder=examples/direction/blender
jq '{creative_direction:"Follow the red lacquer ball through the fall of ginkgo leaves.",
     prefer_local_3d:true, render_3d:{quality:"draft",review:0},
     worlds:[{id:"stage",renderer:"blender_3d",scene:.}]}' "$folder/kinetic.json" > "$work/direction.json"
./bin/crimson init "Autumn's last game" --id kinetic --workspace "$work" --empty --size 1920x1080 --fps 24
./bin/crimson direction kinetic --workspace "$work" --file "$work/direction.json" > "$work/settings.json"
./bin/crimson shot add kinetic --workspace "$work" --kind blender_3d --id wide --name Release \
  --duration-ms 1500 --world stage
./bin/crimson shot add kinetic --workspace "$work" --kind blender_3d --id close --name Contact \
  --duration-ms 2500 --world stage --scene "$folder/kinetic-close.json"
```

Render both shots locally with `./bin/crimson render kinetic --workspace "$work" --budget 0`. To see the smaller bounces at 24 fps, first run `./bin/crimson direction kinetic --workspace "$work" --quality custom --long-edge 640 --fps 24 --samples 12 --review 1`. For a standalone close-up with the Blender bridge, use the resolved scene from `./bin/crimson scene kinetic close --workspace "$work"` and set `elapsed_ms` to 1500 in the render configuration.

For a simple bounce, add this object to a lit scene with a visible floor at Z = 0.

```json
{
  "id": "bead", "type": "sphere", "size": [0.3, 0.3, 0.3],
  "position": [-1, 0, 1.4],
  "physics": {
    "velocity": [1.4, 0, 0], "gravity": 9.81, "ground": 0,
    "restitution": 0.58, "friction": 0.32, "slide": 0.2
  }
}
```

| Control | Effect |
| --- | --- |
| `start`, `duration` | Release at a time in set seconds. Use negative time to enter mid-flight. Each body holds its launch pose before release and its final pose after the duration. The default is 4 seconds, adjustable from 0.05 to 60. Give long flights time to finish. |
| `velocity`, `gravity` | Initial XYZ velocity in m/s and downward acceleration in m/s². Gravity defaults to 9.81. Zero and negative gravity work in free flight. |
| `mass`, `drag`, `wind` | Mass in kg, linear air resistance in kg/s, and wind velocity in m/s. Positive drag pulls the body toward the air velocity. A heavier body responds more slowly to the same drag. Without air resistance all masses fall alike. |
| `ground`, `radius` | Optional contact with an infinite horizontal plane at world Z. Build the visible surface separately. Meshes rest on their lowest transformed vertex. A round sphere uses its radius. A group or a non-sphere tumbling about X or Y needs an explicit sphere radius in local metres, multiplied by its largest scale. |
| `restitution`, `friction`, `slide` | Bounce retains 0–90% of vertical impact speed. Friction removes 0–100% of horizontal speed and spin at each impact. On the last contact these slow to rest over 0–5 seconds. Defaults are 0.25, 0.25 and 0.15 s. |
| `spin`, `flutter`, `sway`, `frequency` | XYZ angular speed in degrees/s, oscillation amplitudes in XYZ degrees and XY metres, and their base frequency in Hz. Sway and flutter ease out before first contact. Use Z spin for a drifting leaf that should land flat. |
| `stagger`, `scatter` | With `repeat`, delay each successive release by this many seconds and vary copies’ launch velocities by up to the given XYZ amounts in m/s. The original uses the authored velocity. Use the same object ID, copy order and seed to reproduce the variation. |

Keep the launch pose and motion settings unchanged through a cut. Changing them recalculates that event from release. For a deliberately different action, choose a new pose and `start` time. A physics body must have no parent, `keys` or `ease`. Its children can animate normally. Put text and curves under a moving group. Leave terrain fixed.

The bridge solves each flight under gravity and linear drag, finds the impact times, then bakes ordinary editable Blender curves at 120 Hz plus subframe contacts. It limits keys to the shot and its shutter interval and stops adding keys once the object rests. No frame history, scripts or simulation cache are required. The limits are 256 bodies, 64 contacts per body and 150,000 reserved motion samples including repeats. Each body reserves 68 plus its duration times 120, rounded up. Use a simpler mesh or explicit radius if estimating ground contact exceeds the geometry budget.

Only the specified plane collides. Keep paths clear of other props and each other. A proxy radius approximates an irregular shape and may leave a gap. Check hovering or clipping at floor level, especially with animated children. Wind stops driving the body once it settles. Use a prepared simulation for rolling constraints, cloth or collisions between bodies.

## Build a look

- **Geometry** uses metres with Z up. Use a group for an articulated pivot, a lathe for a vessel, a tapered tube for a branch, a curved UV patch for fabric or leaves, or indexed faces for a bespoke surface. A patch interpolates a grid of XYZ points. A mesh, tube, text label or instance can follow curved offsets in `repeat.along`.
- **Surfaces** can use a lit physical shader, toon shading, diffuse transmission or an unlit colour. Stack procedural masks, colour ramps, metallic and roughness ranges, or bump detail. Real vertex displacement changes the silhouette and needs enough geometry. Choose world space to span adjacent pieces of wall, object space for details that move with a prop, and UV space for a pattern that follows a fold. An attached shot image can provide colour or a tangent-space normal map. Copies share the packed image for each role.
- **Light and lens** support sun, area, spot and point sources, an atmospheric sky, bounded volumetric scattering, indirect bounces, aperture, focus, anamorphic bokeh, sensor shift, roll, orthographic projection and keyed camera movement. The world defaults to black. Light a physical surface or choose emission explicitly.
- **Finishing** is optional. A 180° shutter exposes for half a frame. Contrast changes log slope around 18% grey. Ink attenuates luminance edges. A palette remaps luminance to colour bands. Bloom, grain, painterly smoothing, dispersion, distortion, gain and saturation are independent. For deliberately graphic colour, try Standard and disable denoising if it removes fine marks.

### Repeat a shape or link a prop

Use `repeat` for a row of identical parts. The count includes the original. All copies share editable geometry, the same parent, material and animation. Here, nine drooping rope spans share one Bézier curve. Each starts 0.83 metres farther along the platform.

```json
{
  "id": "rope", "type": "tube", "radius": 0.0075,
  "points": [[0,0,0.42], [0.415,0,0.35], [0.83,0,0.42]],
  "repeat": {"count": 9, "offset": [0.83,0,0]}
}
```

For a separately directed copy, add `{"id":"loose","type":"instance","source":"rope","position":[0,3,0]}`. It uses one span from the source. It has its own transform, parent and animation, and can override the material or start a different row. The source must be a mesh, tube or text object. Repeated labels stay upright and share the same editable text. Give different words separate text objects.

Use a group to move several pieces together. Repetition copies one shape and leaves child objects in place. Put matching repeats under the same group to move the whole assembly. For physics, attach a curve or label to a moving group and specify the group’s contact radius when using `ground`.

### Put attached artwork on an imported mesh

Use the [local OBJ converter](../scripts/import_mesh.py) with `--blender-uv` to keep texture coordinates. For example, run `python3 scripts/import_mesh.py prop.obj --blender-uv --standalone -o prop.json`. The converter supplies an inspection camera and splits vertices at seams. It does not open referenced texture files.

For Blender, a mesh can include `uv` with one pair per vertex, each component between −10,000 and 10,000. Coordinates start at the bottom left. Split a vertex when it needs different coordinates on either side of a seam. An instance uses its source mesh’s UVs. Attach the image on the shot and point the material at that attachment.

```json
{
  "version": 1,
  "objects": [{
    "id": "label", "type": "mesh", "material": "paper",
    "vertices": [[-1,0,0],[1,0,0],[1,0,1],[-1,0,1]],
    "faces": [[0,1,2],[0,2,3]],
    "uv": [[0,0],[1,0],[1,1],[0,1]]
  }],
  "materials": [{"id":"paper","shader":"unlit","layers":[{"pattern":"image","wrap":"extend"}]}],
  "camera": {"position":[0,-3,0.5],"target":[0,0,0.5],"lens":45},
  "finish": {"tone":"standard"}
}
```

The texture may extend the edge, repeat, mirror or clip outside 0–1. For tangent normals, use `{"pattern":"normal","strength":1}` as the first layer of a lit material. It reads the shot attachment as non-colour data. Each shot currently supplies a single attached picture.

The JSON route accepts only validated data. It builds known Blender nodes and geometry using the bridge. It cannot select files, run generated code or load arbitrary shader source. Use a trusted, separately prepared `.blend` for a specific rig, simulation, asset library or custom pass. A curved sheet can represent a folded towel. Dynamic cloth, collisions between objects and general character motion require additional authoring.

## Inspect before committing time

**Off** still checks names, references, material inputs, dimensions, animation keys, track ranges, graph depth and geometry budgets. The bridge allows up to 512 source objects, 4,096 after repetitions, 64 lights, 128 materials and 128 keys per item. The geometry estimates cap unique work at 2 million and instanced work at 20 million face equivalents. Invalid data reports the offending component.

**Inspect** renders up to three representative frames at the start, middle and end. The longest side is at most 288 pixels, with at most four samples per frame. The report gives display luma percentiles and the fraction at or near black after finishing. A high black fraction invites inspection, including when the darkness was intentional.

Set `review.subject` to an object or group ID for projected bounds and a 5×5 visibility probe. The check resolves actual curve surfaces and tests geometry near frame edges up to a bounded vertex budget. Very complex shots can return an approximate result. Thin elements may fall between rays, glass can mask a subject, and finishing effects can change the image after projection.

**Refine** permits one adjustment and a second verification pass. Give explicit permission in the scene for each kind of adjustment.

```json
{"review":{"subject":"<object-id>","frame_subject":true,"exposure":false}}
```

A common shift of up to 0.35 sensor widths per axis can protect a cropped subject when the sampled boxes fit. Exposure changes by at most one stop if every sample meets the same dark or bright condition. The verification pass rolls back an ineffective exposure change or a shift that still leaves the subject hidden or cropped. The checks never relight the scene. Leave the flags off for intentional crops, silhouettes, unlit worlds and unconventional exposures. Review the actual clip for composition between samples, motion, interactions and artistic intent.

## Control quality and recovery

| Profile | Storyboard defaults | Bridge behaviour |
| --- | --- | --- |
| Draft | Up to 640 px, 8 fps, 4 samples | Coarser curved surfaces, bevels and tubes. Four bounces. |
| Preview | Up to 1280 px, 24 fps, 16 samples | Authored geometry and optics, seven bounces. |
| Final | Project size and frame rate, 96 samples | Tighter adaptive sampling, 14 bounces, 16-bit intermediate PNGs. |
| Custom | Chosen size limit, rate and samples | Full geometry, 12 bounces by default. |

The bridge honours explicit bounce and denoising choices. It reuses acceleration structures and shaders across the animation. Cycles probes installed Metal, OptiX, CUDA, HIP and oneAPI devices and can retry local GPU errors on the CPU. Set `CRIMSON_BLENDER_DEVICE=CPU` to force a CPU check. Output MP4s are 8-bit H.264, 4∶2∶0, with BT.709 metadata. Allow disk space for intermediate PNGs until encoding finishes.

On systems with POSIX directory locking, directed MP4 jobs can recover interrupted frames from a private `.crimson-cycles` folder under the render output directory. A retry verifies the configuration, bridge sources, Blender build, active device, review settings, attached bytes and checksums of the completed PNGs. Recovery stops at the first missing, altered or partial frame. It never reuses an active job. Successful encoding removes that run’s checkpoints.

The next eligible job prunes abandoned work, reserving a budget of eight runs, 8 GiB and seven days per output directory. Concurrent jobs can briefly increase disk use. Shots above 8,192 frames or the estimated storage budget, and platforms without directory locking, use temporary frames without recovery. Still images, stock templates and custom Blender files skip this cache.

### Recover a completed take

If Blender finishes an entire movie after the editor closes, the shot can still point at the previous take. Wait for Blender to finish. Keep the MP4, its input JSON and its saved Blender scene together in that project’s renders folder. Pass only the movie’s base name.

```sh
crimson scene glasswing stir --recover stir-r1798274814715-47506.mp4
crimson render glasswing --dry-run
```

Use your own file name. This command compares the current resolved scene, clock, quality and other input settings with the saved config. It decodes the movie to verify resolution, H.264 stream, frame count, duration and presentation times, then rechecks the project revision. It never executes the saved Blender scene. Incomplete, stale or unrelated files leave the project alone. Recovery is limited to directed Blender shots without a baked entrance. It assumes files from the same trusted render, and cannot prove the content of a manually replaced movie or asset.

## Reproduce a render

From the repository root with Blender, jq and FFmpeg installed, render a still and keep an editable scene.

```sh
folder="$(mktemp -d)"
jq '{width:960,height:540,fps:24,frames:60,frame:42,samples:16,quality:"preview",review:1,scene:.}' \
  examples/direction/blender/studio.json > "$folder/shot.json"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python bridges/blender/render_scene.py -- --config "$folder/shot.json" \
  --out "$folder/studio.png" --save-blend "$folder/studio.blend"
```

Use `--out "$folder/studio.mp4"` for the whole shot. PNG `frame` numbers start at 1. The storyboard supplies width, height, fps, frames and samples separately from quality. For a command-line retry, add a stable, short, path-free `cache_id` to the configuration. The `CRIMSON_JSON:` line reports device, timings, resumed frames, review results and output paths.

Validate a batch without loading Blender. Each entry contains a shot ID, a resolved scene and an optional `has_image` boolean. Validation reads only the supplied JSON. Missing artwork, unknown fields and unsupported geometry return a shot-specific error on stderr.

```sh
jq '[{id:"studio",scene:.}]' examples/direction/blender/studio.json > "$folder/batch.json"
python3 -I -S bridges/blender/scene_spec.py "$folder/batch.json"
python3 -m unittest -v tests.test_directed_blender tests.test_bridges.BlenderBridgeTest
```

## Local validation

With Blender 5.1.2 on an M2 Max, the legacy six-frame product template at 960×540 and 16 samples took 44.56 seconds using CPU defaults. The same template with a warm Metal device took 5.92 seconds. Decoded clip SSIM was 0.9974. The 1920×1080 studio still took 35.55 seconds at 96 samples while another local Blender job was running. Its 60-frame preview at 1280×720, 24 fps and 24 samples took 276.77 seconds on the shared GPU. These measurements depend on hardware, competing jobs, scene complexity and warm-up.

The development renders included the studio, both observatory angles, the balloon and the unlit print. All 240 frames across five motion tests decoded without a blank or duplicate frame. Inspection led to a smoother vessel profile, corrected fabric contact and plant placement, and a curved-surface check that avoids treating invisible Bézier handles as a crop. A dark architectural test exposed crushed shadows under the first linear contrast operator. The revised grade retained dark blue surface detail at the same exposure. The tests also decode moving pixels, inspect linked data after reopening a saved scene and verify recovery after a failed encode with a deliberately truncated frame.

Two more four-second tests used four CPU threads at 24 fps. All 192 frames decoded and were distinct. These are preview sizes. The times below exclude scene setup.

| Test | Render | Checks after reopening the Blender files |
| --- | --- | --- |
| Autumn’s last game | 640×360, 12 samples. Close-up first in 206.26 s, then the wide shot in 117.76 s. | Across the cut, all 38 moving objects matched within 0.000001 per transform matrix entry. An early test caught Blender merging a late contact with a nearby sample. The revised bake kept all ten contacts within 0.000001 m of the intended radius. |
| Furnace of a small sun | 512×288, 4 samples. Scene setup took 1.14 s and the render took 46.49 s. | 256 separate actions shared one mesh. Returning to the last frame after several out-of-order seeks reproduced all 256 positions exactly. |

The two-camera Draft recipe also ran through `crimson render` with a zero budget. Its 12-frame and 20-frame sources rendered at 640×360 and 8 fps with set clocks of 0 and 1,500 ms. Crimson assembled the four-second timeline at 1920×1080 and 24 fps, holding the Draft frames. Set a higher render rate to judge fast motion and shutter blur.
