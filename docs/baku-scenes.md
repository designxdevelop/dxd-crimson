# Direct a Baku scene

Use **Cinemify Storyboard** to describe a set, the changes that happen on it, and what each camera should reveal. Turn on **Prefer Local 3D** for a local render. For example, ask for a tide gauge that lights as a flock crosses its marker. In a second shot, ask for a close view of the same mechanism from the waterline, after the flock has passed.

Baku uses Blender and Cycles locally. The storyboard planning step can still require a model. A saved scene needs no model call to render again. Keep the scene data to revise components by ID and the saved `.blend` to inspect the mesh data, curves, lights and node trees.

## Three examples

The following files are complete scene data. Try them in a Baku shot, or use one as the starting set and supply small changes on later shots. Their timing was designed for a three-second, 16∶9 shot at 24 fps.

| Example | What to look for | A targeted change |
| --- | --- | --- |
| [Tide clock](../examples/direction/baku/tide.json) | An animated practical lights the rocks while the hand turns. Watch the reflection under the clock. | Change the time of the `wake` light's power keys. Set `environment.sea.foam` to 0.05 for shoreline foam. |
| [Midnight woodcut](../examples/direction/baku/ink.json) | Ribbed shells pulse, tapered strands bend, and a school of fish crosses the seal. All illumination comes from the painted materials. | Change the bands, direction and colour of one layer on `ink`. All linked bells inherit the change. |
| [First bloom](../examples/direction/baku/bloom.json) | A flower opens in a field of linked plants. Each root meets the terrain and the petals share the same mesh. | Adjust the foreground `lily` movement or change `scattered.repeat.seed` to redistribute the other plants. |

These are examples of the [Baku scene vocabulary](../bridges/baku/SCENE.md). Choose the medium separately for each surface. A landscape or a moving sea can carry an unlit, banded material, a procedural reflection or a textured physical surface. A volume is a bounded scattering medium inside a closed primitive. Rhythm, camera movement, focus, lighting and finishing are independent.

## Keep a set through the cut

A shared set supplies the base scene. Shot changes merge by ID for objects, materials and lights. Give each component a different name. Other arrays, including an animation track or a stack of layers, replace the existing array. Null clears an optional field. For example, the following change on a second shot of the tide clock keeps the hand, lights and flock in the same world, moves the camera and removes the subject check for an intentional close crop.

```json
{
  "camera": {
    "position": [-2.1, 24.4, 3.5],
    "target": [0, 32, 5.2],
    "lens": 60,
    "aperture": 2.8,
    "subject": null
  }
}
```

A key changes only its named properties. Values are absolute in the parent frame. The last authored value on each channel carries into the next shot. Use a new parent group to move an entire arrangement, or place an `instance` of that group at a different position. Linked groups share the child actions and mesh data. A shot rebuilds its scene deterministically from the set and preceding changes, so it can render out of order. Separate shots have separate Blender files.

Ambient waves, ripples, particles, clouds, liquid shapes and texture flow use the set's elapsed seconds. For example, a flock with `"cue":[0,3]` moves between its two marks over the first three seconds and keeps flying beyond the second mark. A flash or a lunar break can use the same clock. Without a cue, these events play relative to each shot. Use a reset to start the set again. `environment.time` explicitly sets the starting time for a take. Clear it with null to resume elapsed time on a later shot. For an abrupt change of geography use a separate set.

## Label a prop

Give each `letters` object its own `text` for a marker, a sign or raised type. The text stays with the prop across cuts. Use a parent group to turn the label and the prop together. For example, add this object to a panel whose top face sits at `z = 0`.

```json
{
  "id": "scale-12", "type": "letters", "text": "12",
  "height": 0.06, "depth": 0.002, "bevel": 0.0002, "spacing": 1.1,
  "position": [0, 0, 0.0012], "rotation": [-90, 0, 0]
}
```

Position sets the centre of the baseline. The text faces −Y by default. Rotating it −90° around X points it up. The example lifts the text by half the depth plus the bevel so its back meets the panel. Use `material` to choose a named surface on the set.

Use one nonblank line of 1–160 printable Unicode characters. Crimson treats the string literally. Glyph coverage depends on the project typeface. Each object remains editable in the saved scene and shares the loaded font. Omit `text` to put the shot headline in the scene. Independent labels leave the headline free for a separate overlay.

## Textures and real relief

When a surface looks wrong, decide whether the missing detail belongs to the silhouette, to the response to light or to the pigment. A normal map can break up highlights at grazing angles. A height field can move the edge and cast a different shadow. A flat graphic may need only color.

- Give an irregular shore rock a size in metres, a seed, high wear (at least 0.75), modest rounding (up to 0.45) and positive relief. Ordinary opaque stone can then use the bundled scanned mesh. The color still comes from the scene. Its original UVs supply fractures and roughness, and sea level drives a wet edge. Bury the feet and vary the scale. Repeating one outline evenly will give away the construction.
- `"form":"block"` keeps a sculpted block. `"form":"boulder"` forces the scanned shape, retaining a custom finish if one is given. Copies share the mesh. The face budget allows at most 30 of these rocks in an otherwise empty shot.
- For your own maps, use [Materials or the surface command](storyboard-direction.md#surface-detail). Keep the same ID wherever this object reappears. Import color as sRGB and separate grayscale roughness, metallic, ambient occlusion and height maps as data. Supply an OpenGL normal map. A color-only photograph also works. Use the individual channels from packed maps and convert DirectX normals first.
- For a grazing close-up, pair `displace` with enough real geometry. `subdivide` splits faces without rounding the profile. Keep fine details in the normal or bump map. The highest setting on a box alone can exceed the budget. Across all objects the limits are 300,000 base and 2,000,000 evaluated face equivalents. Draft and Preview use fewer subdivision levels.

Here is a patch for an existing Baku set. The stone slab has raised grain and an independent layer of pitting. The texture is bundled. The coordinates follow the slab.

```json
{
  "materials": [{
    "id": "slate", "roughness": 0.42,
    "texture": {"source": "dark_rock", "scale": 1.2, "relief": 0.6, "displace": 0.034},
    "layers": [{"type": "noise", "scale": 32, "range": [0.32, 0.55], "bump": 0.002}]
  }],
  "objects": [{
    "id": "ledge", "type": "box", "size": [3, 1.5, 0.2], "position": [0, 0, -0.1],
    "subdivide": 6, "material": "slate"
  }]
}
```

Height and displacement are signed metre scales up to 0.25 in magnitude, centered at mid-grey for displacement. A layer can also displace geometry using a spatial mask. Displacement affects the Cycles render. Collision planes and the projected framing check see the base shape. See the [scan sources and license](../bridges/baku/surfaces/NOTICE.md).

### Use the correct physical scale

Choose **Materials → Texture** to pick a local scan. For example, “Use the same walnut on both desks. Cut the grain across the drawer fronts. Keep the veneer thin.” The planner can assign `{"source":"scan:walnut","turn":90}` to the drawer material. An imported scan can specify `{"source":"elm","tile":1.8,"turn":90}`. The artist’s own maps can replace any of these.

| Bundled source | Surface | Approximate width of one repeat |
| --- | --- | --- |
| `scan:walnut` | Walnut veneer | 1.8 m |
| `scan:jute` | Coarse woven fibre | 30 cm |
| `scan:plaster` | Worn white plaster | 1 m |
| `scan:steel` | Corroded steel plates, including metal coverage | 2 m |
| `scan:soil` | Forest floor with dry needles | 2 m |
| `scan:shore` | Pitted seaside rock | 1.5 m |
| `scan:ochre` | Warm stone with dark streaks | 1.5 m |

The [scans](../bridges/baku/surfaces/NOTICE.md) use the measured widths on triplanar surfaces. **Repeats** multiplies frequency. An explicit `tile` sets its own width in metres (0.001–10,000) and the inspector changes to **Tile width (m)**. Omit `scale` when using `tile`. The existing `dark_rock` and imported maps keep the original object-relative mapping unless given a tile size.

**Match material tint** keeps a chosen color when you add the grain of a bundled scan. For instance, start with a blue-gray cliff and choose **Pitted coast rock**. Crimson measures contrast relative to the scan's average linear brightness so its dark grooves won't multiply the whole cliff down to black. The setting starts on for a newly mapped, explicitly tinted surface other than white. Existing projects retain their mapping. Clear the setting and use a white tint to see the scan's own colors.

In a scene, use `{"id":"slate","color":"#344756","texture":{"source":"scan:shore","matchColor":true}}`. The color follows animated tint keys. Project maps and artwork use their own colors multiplied by the tint. They do not have a calibrated reference value.

All channels turn about the origin together, including the normal directions. Positive `turn` rotates the visible print counterclockwise. Stretch adjusts the frequency along each axis and offset shifts the result in repeat units. Metric mapping follows the moving pivot and compensates for nonuniform scale and shear. Changing object size or deforming the surface during a take may move grain relative to its vertices. Use authored UVs to pin a design to mesh vertices. UV layouts take `turn`, `scale` and two-component stretch/offset, with no `tile`.

### Transparent solids, fibers and metal

Separate a surface reflection from what happens inside the object. A clear glass body can have near-white reflections, a pale rim and a richly colored base. Use a profile that returns to the axis after tracing the outside, lip, inner wall and floor. That gives the material a closed volume while the opening stays open. The profile and flutes below are syntax only; author the shape for your own object.

```json
{
  "materials": [{
    "id": "amber", "color": "#FFFFFF", "transmission": 1, "ior": 1.505, "roughness": 0.032,
    "absorption": {"color": "#FFB641", "distance": 0.012}
  }],
  "objects": [{
    "id": "glass-01", "type": "lathe", "material": "amber",
    "profile": [[0,0],[0.043,0],[0.055,0.064],[0.032,0.125],[0.032,0.14],[0.028,0.14],[0.028,0.125],[0.051,0.064],[0.039,0.011],[0,0.011]],
    "flutes": {"count": 18, "depth": 0.039, "weights": [0,0,1,0.75,0,0,0.75,1,0,0]}
  }],
  "lights": [{
    "id": "strip", "type": "area", "position": [0.38,-0.2,0.21], "target": [0,0,0.08],
    "size": 0.035, "height": 0.38, "spread": 115, "power": 3.1
  }]
}
```

- **Colored glass.** `absorption.color` describes the light remaining after `distance` metres through the material. Crimson converts that sRGB value to a linear absorption coefficient and builds a volume inside the surface. Put this on the base. Use a box, closed lathe, cylinder, sphere, torus or closed mesh. Mesh validation checks opposing edge pairs. Check for self-intersections and outward normals when authoring complex shells.
- **Brush marks, pores and polish.** A surface can carry `"grain":{"size":0.0008,"height":0.000014,"roughness":0.11,"contrast":0.08,"axis":[1,0,0],"aspect":48}`. Size and signed height are metres. Roughness and contrast are amounts of variation. The local axis controls the grain and the tangent for anisotropy. Use `"rings":true` with the spindle axis for turned parts. Distance and grazing angle soften details smaller than a pixel. Broad variations stay visible. Keep graphic solids clean when that is the intent.
- **Surface treatments.** `coatTint`, `coatIor`, `sheenTint`, `sheenRoughness`, `subsurfaceScale` in metres and `subsurfaceRadius` in relative RGB distances refine the matching surface weights. `"thinFilm":{"nm":430,"ior":1.36}` sets optical interference thickness in nanometres and its refractive index.
- **Reflection cards.** Lamps can select diffuse, glossy, transmission and volume rays. A shaped card can also affect shadows and the camera separately. A thin box with an unlit gradient and `"rays":{"camera":false,"shadow":false,"diffuse":false,"glossy":false,"volume":false}` appears through the glass. All paths default to visible. These are art direction controls for cases where manipulating actual light alone cannot achieve the intended effect.

An area light accepts `height` separately from `size` (width), `round` for a disk or ellipse and `spread` in degrees. Keep a turned object still and animate the light's position and target for a traveling highlight. `flutes` on a lathe deform the actual silhouette. Depth is a fraction of the local radius. The optional weights list follows the profile rows. Phase and twist are in degrees. Crest adjusts the shape of the ridges.

An open curve can animate `draw` from 0 to 1. The endpoint moves along the actual curve, allowing a pen to leave a line or a signal to advance through an existing set. Like other keyed properties, the ending state carries into the next shot.

### Layered surfaces

Treat a material as a base plus up to six ordered masks. For instance, in this patch the same boundary reveals dark pigment, a smoother reflection and a thin clear coat. The cavities pick up dust. The surface gradually loses some polish. The next cut inherits the last keyed weights on this set.

```json
{
  "materials": [{
    "id": "slate", "color": "#798188", "roughness": 0.62, "coat": 0.25,
    "layers": [
      {"type": "noise", "space": "world", "scale": 4, "range": [0.43, 0.55],
       "color": "#847571", "blend": "multiply", "roughness": 0.18, "coat": 0.86, "coatRoughness": 0.06},
      {"type": "cavity", "distance": 0.03, "local": true, "color": "#886f5a",
       "roughness": 0.85, "coat": 0, "opacity": 0.6}
    ],
    "keys": [{"t": 1, "roughness": 0.88, "coat": 0.02}]
  }]
}
```

Weights cover metallic, roughness, transmission, coat, coat roughness, anisotropy, sheen, subsurface and alpha. Emissive strength can be masked or keyed on lit and unlit surfaces. Clear a field to restore its default. Changing a key at the start of a take from **Materials** leaves later keyframes intact. A replacement `layers` array replaces the entire ordered stack, including any older masks you omit.

Use `random` to break up identical finishes on linked copies, `cavity` to measure nearby occlusion, `light` for a drawn response to a direction and `facing` for a view-dependent contour. Cavity evaluates extra rays. Reserve it for visible recesses. Color blending supports mix, multiply, screen, add, overlay, difference, darken and lighten. Unlit shapes keep their own color and intensity. Nothing adds surface shading to them.

### Blend two real finishes

On an object that crosses a waterline, switch the whole finish. In this example the lower face picks up a dark wet layer. Only the rock above the water has the original dry response. Both finishes are editable in **Materials**.

```json
{
  "materials": [
    {
      "id": "cliff",
      "texture": {"source":"scan:shore", "tile":1.5},
      "layers": [
        {"type":"gradient", "axis":"Z", "space":"world", "range":[0.16,0.06], "material":"wet"}
      ]
    },
    {
      "id":"wet", "color":"#1b2725", "roughness":0.22, "coat":0.55,
      "texture":{"source":"scan:shore", "tile":1.5, "matchColor":true}
    }
  ]
}
```

A mask value of zero keeps the base. One reveals the entire second shader, including its grain, reflections, normals, transmission, emission and animation. The two finishes above share image data and projection nodes. A common tile size, origin and angle keep cracks aligned. Changing the texture or its placement on one layer gives it a separate projection automatically. Use different maps for exposed layers, for example a worn paint over wood. A moving gradient can also reveal a drawing over a lit object.

Place material masks after channel edits. There can be two in the six available slots and 24 across the scene. Each refers to another named surface or unlit finish. That finish may have its own ordinary layers but cannot mix another finish or displace geometry. Keep true displacement on the base. A UV map on either side needs a mesh with valid UVs. When the second surface has animated settings, its keyframes follow the shot like any other material.

## Refinish one part

An imported model starts with its own materials. The [material inspector](mesh-import.md#change-one-finish-on-an-imported-model) lists its active material slots. You can apply scene materials to a single placement without duplicating the mesh or changing its source file. Volumes, UV replacement projections and unknown slots are rejected before the final render. Use an unlit surface for flat artwork or a mapped surface for the response to light.

## Light a set from a location

An HDR panorama supplies light, reflections and refraction from beyond the constructed set. It can stay invisible to the camera. For example, add this patch to an existing scene.

```json
{
  "environment": {
    "sky": null,
    "color": "#20232a",
    "panorama": {"source": "studio_window", "turn": -60, "strength": 1}
  }
}
```

`studio_window` supplies warm window light. `coastal_dusk` supplies a sunset over water. Both are [local CC0 lighting captures](../bridges/baku/surfaces/NOTICE.md). The main light faces +Y at 0° and +X at 90°. For an imported capture, zero points its centre meridian along +Y. Adjust `strength` from 0 to 100 for incident light. Use `finish.exposure` for a camera change. A diffuse subject surrounded by a dark set may need more light than a mirrored subject. A meter is useful only when the brief gives an exposure target.

**Media → Import** or `crimson panorama film loft --file loft.hdr` registers a name. Use `loft` as `source`. A 2:1 Radiance RGBE panorama must be self-contained, at most 64 MiB and up to 8192 × 4096 pixels. The file travels with the project and is packed into the saved scene. A prompt cannot read an arbitrary path or remote address.

Set `visible` on the panorama to show it as the distant background. Clear inherited `color`, `zenith` and `strength` on the environment with `null` first. Keep nearby geometry in 3D for a travelling camera. The panorama sits at infinity and has no positional parallax. A procedural sky and a panorama are alternative light sources. Clear an inherited panorama with `"panorama":null` when returning to a sky. Use [a GLB model](mesh-import.md) for objects that need to cast shadows, pass close to camera or reappear in another shot.

## Finish the image

A shot can use a sequence of local compositor operations. Leave them out for a clean render. They run after the optional bloom, contrast and lens corrections in scene-linear light, before the display transform. They apply only to the foreground of a Through transition. For example, map low light into two pigments and trace a few edges with a partial mix.

```json
{
  "finish": {
    "view": "Standard",
    "passes": [
      {"type": "palette", "range": [0, 0.6], "stops": [[0, "#102032"], [0.55, "#837953"], [1, "#FFEDCB"]]},
      {"type": "ink", "range": [0.1, 0.4], "color": "#132840", "mix": 0.5}
    ]
  }
}
```

The order matters. With ink after the palette the edge detector sees the new colors. Reverse those passes for lines that become part of the palette. The [scene guide](../bridges/baku/SCENE.md) lists the exact arguments for the six operations, plus optical distortion. They compile to editable compositor nodes. `grade` supports RGB slope, offset and power, hue rotation and saturation. `posterize` reduces the number of levels. `vignette` adjusts the exposure with a soft radius from a chosen point. `grain` is procedural, seeded and tied to the world clock. Set `still` on the grain to hold the same pattern. Grain size is relative to output pixels, so inspect the chosen finish at delivery resolution.

## Check the shot

- **Off** still validates scene structure and renderer health. An unsupported field, missing material, impossible link, excessive mesh or invalid track stops the build with the offending field or component.
- **Inspect** projects the named `camera.subject` and its children into the actual camera at the start, midpoint and end. It reports crops and subjects behind the lens.
- **Refine** adds a low-resolution depth check. With `camera.protect` true, a crop can trigger one widening of up to 40% and one more projection pass. The move, light and subject positions stay intact. Skip protection on intentional crops. Depth checks can count glass as opaque.
- **Exposure** is opt-in. Set `"finish":{"meter":{"at":0.5,"range":[0.25,0.35],"limit":1}}` for a mid-shot sample and an acceptable range of mean display brightness. Inspect reports one small CPU render. Refine can try one change of up to one stop here and retain the closer reading. One exposure applies to the entire shot. Omit the meter to keep deliberate blackouts or whiteouts.
- **Through** needs one opening, a fixed perspective lens, the AgX view and a camera move that fills the frame with the next clip. A successful build returns its first fully covered frame as `arrival`. The shot supplies the next clip. Scene data cannot select a file.

These checks evaluate coverage and visibility at representative times. They cannot judge emotion, infer whether an intentional silhouette is too dark, detect every intersection, or verify continuity between samples. Inspect the actual motion before a long final.

## Choose the cost

| Mode | Baku defaults | Scene work |
| --- | --- | --- |
| Auto with Preview film and Local 3D | Up to 640 px on the long edge, 24 fps, 5 samples | Composition and timing at the normal cadence on a 24 fps project. |
| Draft | Up to 640 px on the long edge, 8 fps, 4 samples | Coarser curves and terrain, 20 dominant wave components. |
| Preview | Up to 1280 px, 24 fps, 16 samples | Full lens behaviour, refraction and material stacks, 36 wave components. |
| Auto at export | Project resolution and frame rate, up to 48 samples | Full geometry, adaptive threshold 0.026. |
| Final | Project resolution and frame rate, 96 samples | Finer terrain and all 56 wave components. |
| Custom | User resolution limit, frame rate and samples, up to the project dimensions | Same geometry detail as Final. |

The terrain grid covers the whole camera move and stays fixed during the shot. Lower modes select waves by amplitude with the same seed and phase. Small ripples fade when the terrain grid cannot resolve them. Grounded copies sample the evaluated landscape once when placed. Use a stationary root with animated children. There is no foot-contact solver for moving actors. At different quality levels small changes to the sampled ground height are possible.

Final uses an adaptive threshold of 0.012 in directed scenes. Sample counts are upper limits. Crimson reports the devices Baku actually used. At very low sample counts, denoising can soften fine structures. A strong practical or visible solar disc can intentionally reach display white.

### Resume a render

Make the same shot again with the same scene and settings. Crimson keeps a checkpoint in its frame directory. It advances after Baku confirms each group of up to four frames and any required checks finish. A cancelled group may run again. Completed groups survive an interruption, including a failure while assembling the video. A missing or empty frame moves the restart point back. Reusing a checkpoint still rebuilds the editable Blender scene.

Only one render owns a clip’s scratch files at a time. A second request for the same clip reports that the clip is busy. Desktop jobs have distinct session names so a delayed cancellation cannot stop their successors. After an abrupt exit, Crimson checks whether the previous Blender is still working before it lets another job use those frames. Wait for the worker to finish or stop before trying again. Changing the scene or quality starts a separate render.

If Metal interrupts a command buffer, Crimson can reopen the verified portable checkpoint once per shot and retry the unconfirmed range on the GPU. A second interruption can switch that shot to CPU. Cancellation, an occupied worker and out-of-memory errors never trigger the Metal retry. A different recovery path handles a render worker that cannot yet match a freshly saved scene. The take notes record devices and reloads.

### Diagnose an unexpected black frame

Baku 0.6.1 can exit successfully even when Cycles reports a failed Metal command buffer. The affected Mac logged `Impacting Interactivity` in the Baku session log. Check `stats.is_blank` for a single frame or `blank_frames` for a sequence. Compare the same frame of a saved scene on both devices. Set `SCENE` to the absolute path of the saved blend file and `FRAME` to the suspect frame.

```sh
session="crimson-device-check-$$"
out=$(mktemp -d)
ba --session "$session" session.open --path "$SCENE"
for device in GPU CPU; do
  ba --session "$session" render.frame --frame "$FRAME" --device "$device" --attach none --path "$out/$device.png"
done
ba --session "$session" session.shutdown
```

For a Cycles world, Crimson checks only the frames Baku flags as uniform, batching adjacent frames for a local CPU render. Good frames stay in place. A uniform CPU result on a directed shot is kept and reported. The GPU can continue on the next group. If the CPU recovers missing detail, the rest of the shot stays on CPU. A scripted legacy world can open or end on a uniform picture. It still reports an error if every frame is uniform, even when the render spans multiple sessions. This check detects zero variance. A dark frame with visible grain, dithering or partial corruption may pass it.

A `render base differs` error occurs before the graphics worker renders any pixels. Its view of the saved scene disagrees with the editor’s. In tests, attaching a compositor output could change the scene digest on reload. Crimson retries at most three checkpoint loads per render for that specific mismatch. If the checkpoint cannot open, it rebuilds the scene before a CPU retry. A persistent mismatch, GPU memory exhaustion or a failed graphics worker moves the Cycles world to CPU. No fallback changes the artistic settings, calls the planner again or chooses a paid provider.

## Validation notes

Tested with Baku 0.6.1 and Blender 5.3. Run `python3 tests/test_directed_baku.py -v`. For pixel tests use `python3 -m unittest tests.test_baku_projection tests.test_baku_panorama tests.test_baku_finish tests.test_baku_water`. The renderer tests use a private Baku session. They save and reopen a scene, check that spare palette colours survive a reload, render two CPU frames, compare shared animation samples at 24 and 30 fps, build every example, inspect projection and Through results, and reject invalid data and expanded workloads. The [offline validation tests](../bridges/baku/README.md) run without Baku on macOS using the system JavaScriptCore framework. On other platforms they require Node.js. With both hosts available, the tests compare their results and diagnostics. Each group skips when its runtime is unavailable. The [film tests](../tests/test_films.py) run two actual Crimson job processes against a local test double for busy workers, orphan recovery, selective retries and intentional blanks.

Across eight rebuilds of the 48-sample woodcut scene on an M2 Max, seven renders reached the graphics worker successfully after one reload. One needed a second reload, which cost about 0.11 seconds. Those setup tests rendered one frame at 192 × 108 and two samples each. In a separate full-size probe, a copied scene that had failed to load on the GPU produced a 1920 × 1080, 48-sample Metal frame in 4.57 seconds including startup. RGB structural similarity against frame 1 of the CPU run was 0.999765. The CPU run had reached frame 12 after 229 seconds. These are individual measurements under varying system load. A separate four-frame CPU test preserved a deliberate dark opening and the subject entering frame. With dithering off, Baku marked only frames 1 and 2 as uniform. With dithering on, those pixels retained small variations and the uniform-frame list was empty.

On an M2 Max, a fresh Metal worker correctly rendered the previously black frame 32 of the woodcut from the saved scene at 832 × 468 and 12 samples. The first GPU frame took 2.29 seconds including startup. The following three-frame sequence reported 425 ms per frame in steady state. The CPU took 2.26 seconds for frame 32. That frame's RGB structural similarity between the Metal sequence and CPU was 0.99977. At 320 × 180 and four samples, the same frame rendered correctly on fresh and warm workers both with and without a concurrent 1080p render. These checks show that this scene can run on Metal. They do not isolate the conditions that trigger a watchdog failure.

In an earlier 105-object tide test at 768 × 432 and 8 CPU samples, the camera-aware grid and wave changes reduced build time from 3.57 to 1.10 seconds. Frames 1 and 38 took 2.71 and 2.94 seconds compared with 3.25 and 3.61 seconds before the change. These are single-machine measurements on the same initial scene. The finished art added geometry and lighting.

The 72-frame development previews of the tide clock, woodcut and bloom took 592, 197 and 344 seconds respectively on CPU at 832 × 468, 12 samples, with concurrent work. All three files decoded at 24 fps with 72 frames, no consecutive repeats and no black dropouts. The tide shot was also inspected at 1664 × 936, 48 samples. The desert was compared with the existing dunes world and checked at the beginning, middle and end while adjusting the foreground silhouette, the focus pull and the grain of the sand. The legacy shot and the final bloom have different framing and art direction.

Procedural wear and wind are approximations. Waves use a spectrum and a contact-distance foam field. Liquid uses animated metaballs. There is no fluid or cloth solver, arbitrary generated shader code, general character rigging or mesh importer in the scene-data route. Use a prepared Blender scene for a simulation, custom pass or external rig that needs those capabilities.
