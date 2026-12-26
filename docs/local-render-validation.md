# Local rendering checks

These are development results from an Apple M2 Max with Metal, Baku 0.6.1, Bloodshot 0.1.0 and FFmpeg. The 1.2.0 work started from Crimson 1.1.2. All listed pictures were rendered locally. No paid image, sound or video generation was used. Timings describe this machine, scene and build. They are unsuitable for estimating a different computer's throughput.

## Text to motion on a Mac

Two 96-frame Bloodshot exports used the same brief for a slowly rotating, lathe-turned copper vessel, a charcoal sweep, a softbox and one steady close shot. The identical generated profile originally occupied roughly a third of the frame height. Projecting the profile through the requested lens puts the lip and the foot inside the frame with the vessel occupying about 85% of the height. The second shot uses a 64 mm lens, directional reflections, tool marks and a raking key. Both 960 × 540, 24 fps exports decoded with audio. They took 66 and 79 seconds with another movie rendering, so the difference is not a throughput benchmark.

On a ten-frame test of scanned rock and moving water at 384 × 216 with five samples, the fast denoising prefilter introduced moving speckles. Lowering denoiser quality softened the fine ripples and rock detail. Both changes were rejected. Drafts retain the normal filter and use a lower resolution and fewer samples.

The on-device planner also wrote a two-minute, 24-shot plan with four reusable sets in 88 seconds. A short brief can still lead to repeated compositions, approximate colors and symbolic objects. These tests demonstrate motion, framing and editing. They do not establish photorealism for arbitrary prose.

## From an actual brief to a cut

The primary test is [Tideline](../examples/direction/README.md#tideline). It runs a single brief and a short fictional website excerpt through Crimson’s local planning contract. An offline writer produced the [saved response](../examples/direction/tideline/reply.json) from the exported request. The test imports that exact response with a fresh source identifier. Neither a live writing provider nor a live site is required for replay. The writer received the same renderer guides and source facts the application sends. The scene definitions in the response were used without manual geometry changes.

The edit contains 96 frames looking across a rocky inlet, 96 at a moving fennel head against the same sea, then 96 of a bottle under a travelling light. The first two Baku shots refer to the same named world. The second camera starts at 4,000 ms on the set clock. The third shot uses a Bloodshot Metal studio design, including the label, fill level and light path. There is no browser capture. The website copy supplies the narrative ingredients.

- The first product framing cut into the silhouette by about 49 pixels in scouting. With permission from the shot, one gate adjustment brought all 96 positions inside with a minimum reported margin of about 18 pixels. This leaves the saved lens and motion unchanged.
- An early local job made the three moving draft clips in about 52, 54 and 41 seconds. Assembly took about 1.3 seconds. This was the initial surface version, at 640 × 360 and 24 fps. A CPU comparison of the revised stone scene took about 235 and 273 seconds for the two Baku shots during another GPU export. These are different workloads.
- The updated stone preview had 288 decoded frames in 12 seconds. The local check found no uniform or identical adjacent thumbnails. The camera clears the foreground, the opposing light holds through the cut to the stem, and the final sweep passes across the cap. Noise in the heel and loss of fine stem detail are visible at draft sampling.
- The native job, local automation API, CLI and MCP paths were also tested against offline doubles. A real Chrome session read a loopback site. The ad and walkthrough cases followed different routes. Making local pictures never authorized a missing AI take. A blocked shot remained available for a deliberate conversion.

### Full motion, quality and time

These measurements include assembly. Every run is a 12-second, three-shot movie at 24 fps. Sample figures are ceilings. Cycles can finish a pixel early. The first two stages have one shared location, the third uses the local Metal studio. The creative and software revisions differ, so the complete runs are examples of real iteration times rather than a controlled speed comparison.

| Run | Dimensions | Baku / Bloodshot samples | Wall time | Observations |
| --- | --- | --- | --- | --- |
| First high-sample pass with the scanned rocks | 1920 × 1080 | 96 / 48 | 2 h 10 min 29 s | The rocks held up across the move. The side branch read as wire and beads. |
| Auto, before revising the plant | 1920 × 1080 | 48 / 24 | 50 min 46 s | 16 min 16 s for the wide, 21 min 49 s for the macro. The glass took most of the remaining time. |
| Preview film, after revising the fennel | 640 × 360 | 5 / 6 | 2 min 29 s | Different parts of the plant bend and return at different times. Bright edges lose fine detail against the sun. |
| Final, after revising the fennel | 1920 × 1080 | 96 / 48 | 1 h 27 min 27 s | 22 min 38 s for the wide, 38 min 16 s for the macro and roughly 26½ minutes for the glass and assembly. The outer petals read separately through most of the move. Some disappear in the brightest reflection. |

A final [shoreline revision](../examples/direction/tideline/shore.json) applied the new stone treatment to the first shot only. Crimson queued 96 Baku frames at 1920 × 1080, 24 fps and 96 samples. The Mac preview app finished the shot and reassembled the movie in 33 min 25 s on Metal. Both other clip files matched the prior export byte for byte. A second dry run showed an empty queue and zero media cost. The full 288-frame movie had no uniform or identical adjacent thumbnails. In the Mac editor, playback ran from the opening through the 12-second mark. The two cuts were at 4 and 8 seconds.

At the same frame and crop, the rocky face catches a narrower highlight. Finer grains and patches break up the rock in shadow. The difference is easiest to see in the original 1080p file around frame 48. Backlight still hides some detail and the additional layers cost time. For an A/B comparison use **Cold water → Compare takes**. Switching the last shot to AI video and back on a separate copy restored its original Bloodshot recipe, timing and clip with no generation request.

Auto's full-resolution camera check found the bottle outside its safety gate at all 96 samples. One framing correction changed the closest margin from −147 to +54 pixels and kept the silhouette inside for 96 of 96 samples. The project reopened with a zero-dollar, empty render queue. An empty queue means the saved takes already match. It does not mean an arbitrary new prompt will be free to write.

The revision used [this note](../examples/direction/tideline/revision.txt) and three pictures from the Auto macro. Crimson exported a single-shot writing request with the real scene and review frames. An offline writing agent returned [this patch](../examples/direction/tideline/review.json). The first response passed validation. The patch uses folded petals, tapered forks, turned buds, light transmission and seven staggered wind groups. The approved one-shot change retained the cameras, cut, shared set and other shots. This exercise tested the frame handoff, the writer's proposed edit and the revised movie. It did not test a live commercial writing API.

A second hardware check used a 58 mm Bloodshot view and a 72 mm copy with the original profile, liquid, label and lighting. Both 12-frame Metal drafts decoded at 640 × 360. The second bottle occupied more of the frame and kept the same details during the turn. Changing the first bottle’s color then left only the first angle in the preview queue. This copy preserves a design and restarts its motion. Set the next shot’s yaw to the previous end angle for a continuous turn.

### Where the time went

- **Cycles.** Matched 1080p probes of the original wide took about 16.36, 10.52 and 6.92 seconds per frame at 96, 48 and 24 samples. The 48- and 24-sample results had structural similarity (SSIM) of 0.972 and 0.965 against the 96-sample reference. In the macro, the corresponding times were 27.47, 14.65 and 8.68 seconds, with SSIM of 0.987 and 0.985. Auto uses 48 to keep more surface detail. Final still uses 96.
- **Bloodshot.** At 1080p and 48 samples on this M2 Max, a matched refractive frame took 38.73 seconds before the foil change and 26.09 seconds after it (SSIM 0.9991). A separate scheduling test on the same frame took 28.10 seconds with one row per dispatch and 14.92 seconds with two (SSIM 0.9981). A late frame took 27.13 and 15.85 seconds respectively. These are separate runs. Do not multiply the ratios or extrapolate to hardware ray tracing. The [build guide](../bridges/bloodshot/README.md) describes testing another release.
- **Water.** Rejecting distant faces before evaluating contact reduced one build step from 272 to 84 ms on a 509,026-vertex surface. A nine-frame CPU comparison at 320 × 180 averaged 2.70 and 1.84 seconds per frame. The largest observed channel difference was one level out of 255.
- **Reusing a finished shot.** A copy of the first revised 1080p shot was pointed back at its draft, with the finished movie kept in Takes. With the renderer unavailable the CLI verified and restored the 96-frame movie in 1.64 seconds. The original render had taken 22 min 38 s. The new note survived, and the take count stayed at one. A separate test truncated an old take and confirmed a fresh render replaced it.

These pixel metrics catch unexpected changes. They cannot judge whether the image looks convincing in motion. Inspect contact, highlights, edge shimmer and movement at the cut as well.

## Surface tests

The original rocks read as smooth, similar blocks. At the same frame and close camera position, the [scanned shape](../bridges/baku/surfaces/NOTICE.md) broke up the outline, with crevices and roughness variations following the geometry. The first material pass turned blue slate brown. The revised shader keeps most variation in luminance so the intended cool tint survives. The sea affects surfaces near the waterline. It does not simulate water adhering to rock.

The packed geometry test checks 66,122 triangles, one UV layer and six linked users. A separate test walks the actual Cycles nodes to check that a normal-only map preserves pigment and roughness and zero strength bypasses the projection. An imported OBJ was rendered again after reopening the saved scene without its original image. Eight color probes, an animated instance and the response of tangent normals to a side light checked UV orientation and sharing. See [prop import](mesh-import.md) for the workflow.

A side-lit slab comparison separated bump from true displacement. At the same angle a bump-only version retained the straight contour. A subdivided mesh with a height map changed both silhouette and shadow. Adding a spatial mask moved the surface again. The stress test used a large 0.25 m displacement scale to expose failure. Use the scale of the subject for real material work.

We also compared a scaled plate and a raised block under moving light using the [bundled surface scans](../bridges/baku/surfaces/NOTICE.md). A wide landscape scan blurred at close range. A 2K tile covering about 1.5 m retained visible pits on the same geometry. The projection tests examine all six sides, linked geometry, rotation, nonuniform scale, reflected UVs and a sheared parent. Metric projection follows the object's pivot. Deforming or resizing a surface during a take can still slide the grain.

A second pass compared the same foreground rock with its native UV finish, two different coastal maps and a blue-gray tint. Simply multiplying the tint by the darkest scan suppressed the grain in shadow. Matching the scan's mean luminance restored the local variation. An unlit calibration target checks all three channels against the intended pigment, compares its surface variation to a uniform patch and verifies that switching the option off restores the previous picture. This cannot add light to an unlit side of an object.

### Material changes across a cut

A local test applied the [shore review](../examples/direction/tideline/shore.txt) to a copy of the Auto movie. With **Keep later shots unchanged** selected, Crimson scheduled only the 96 frames of the first shot. The resolved second camera scene compared equal before and after. The first scene changed only its two foreground material assignments and their definitions. A CPU run alongside the GPU export took 4 min 20 s for this moving draft. All 96 frames decoded at 640 × 360, 24 fps. The wide shot keeps most of the rock in shadow. The salt is easiest to see on the edges and upper faces.

Closer frames compared the same stone with no added finish, a directional lichen mask, a worn salt mask and two finishes defined by slope and water level. In a separate test, a shader boundary on linked panels matched a plain wood control on one side and a steel control on the other. Both sets of normals remained connected. Another test animated the boundary and the color of the second shader. These use existing image files and editable material IDs. No third-party code enters the scene.

The original wet, salt and dry treatments sampled the same maps separately. The projected material now shares sampling nodes when the image, scale, axes and placement agree, while leaving each finish’s tint, normal strength and reflections independent. The foreground material fell from 406 nodes to 200, including 36 image nodes down to 12. We rebuilt the same shot twice with each version in alternating order and rendered frames 1, 31 and 71 at 256 × 144 and 10 CPU samples. The average build took 3.25 s before and 2.93 s after. Per-frame time was essentially unchanged at 1.67 s and 1.66 s. The largest decoded RGB change was one step out of 255. Turning one layer separately still produced distinct grain on the affected side of a test panel.

### Optical materials and motion

The [optical tests](../tests/test_baku_optics.py) measure actual Cycles renders. A 10 cm slab transmitted more green and blue than a 50 cm slab using the same amber absorption. Both passed nearly identical red. The neutral backlight card disappeared from direct view. A second test translated and stretched a grained object while preserving the grain's position relative to its pivot and its physical scale. A save and reopen check also verified the coat, film, subsurface, sheen and light paths in the editable file. This last check establishes the node wiring, not the suitability of every effect for a finished shot.

A separate Bloodshot comparison held the camera, scene, seed and sample count fixed. The new reflection response kept the amber bottle shoulders distinct and softened the radial streaking on a metal dial. In two opposite-order runs at 320 × 180, warm frames at 16 samples went from 118 to 123 ms on the dial and 377 to 434 ms on the bottle. The machine shared the GPU with other work. Five consecutive 1080p crops at 40 samples showed no isolated hot pixels along the measured metal bevel. Some saturated pixels remained in the red channel of the orange finish.

## Imported models and lighting

- A GLB made from the same Boulder 01 mesh imported in about 33 ms, with 66,122 triangles and three embedded texture images. Its Media shot rendered 72 frames locally at 640 × 360, 24 fps in 46 seconds on CPU. At a requested fit of 73%, all 72 projected bounds stayed within the frame in landscape and portrait. A cold reopen after removing the test source retained the three maps. A separate foil and glass test checked transmission.
- The [slot test](../tests/test_model_finishes.py) placed two copies of a two-panel model with identical material names. The top panel of one copy turned green. All three other panels kept their red and blue print over four moving frames, including after reopening with all GLBs removed. The source file stayed byte-identical. Separately, the Materials editor changed the imported boulder to the ochre scan for a 24-frame, 512 × 288 CPU test. It produced warmer faces under the same moving camera. The lowest tip touched the floor and looked precarious. The generic Media shot frames a model as authored, without settling it into a natural resting orientation.
- The lighting test removed both area lights and used the imported loft capture for the entire move. It produced a dark but stable result. With a requested brightness of 35–46% and a two-stop allowance, the frame 37 meter tested 22% then 43% and kept the latter exposure for all 72 frames. Reviewing the moving output showed a warm highlight across the surface and a soft contact shadow. On CPU the shot took 54 seconds with the environment and 51 seconds with metering in a separate run. Those times vary with load.
- A second test rotated the window around matte, mirrored and glass subjects. Light moved between sides while the camera background stayed fixed. The last of nine moving frames and the first frame from a new held camera matched pixel for pixel. Deleting the imported map and reopening the packed scene also reproduced the image. A panoramic background still has no positional parallax.
- On the inlet’s same foreground mesh, correlated noise, local cavity and pigment masks darkened the fissures while keeping brighter rough ridges. A dry-to-glossy key test visibly changed grazing highlights without moving the mesh. Native continuity tests cover the handoff of roughness, coat and metallic weights and a simultaneous first-key tint and roughness edit.

## Live render and finish

The desktop test used a real 14-frame Baku job reading the inlet. It sent the editor completed pictures 1, 5, 9 and 13. Replaying the job stream through the native offscreen window verified the picture, progress, stop control and layout at wide and narrow sizes. A second test checks expiry when the shot changes, playback starts or the job ends. The image is a reduced, temporary view of a completed batch. The final movie still needs to finish rendering.

CPU comparisons in [test_baku_finish.py](../tests/test_baku_finish.py) exercise ordered grading, tonal remapping, edge extraction, grain, optical effects, exposure, repeatability and handoff. Through transitions left the destination image untinted. The tests include deliberately graphic imagery. The absence of a finish stack leaves those effects off.

## Other scenes inspected

Earlier [fixture projects](../examples/direction/README.md) exercise specific engine paths. They are validation inputs. The planner is free to build other worlds.

| Check | What was inspected | Caveat |
| --- | --- | --- |
| Afterlight, 552 frames at 1920 × 1080, 24 fps | Ink-like underwater illustration, a lit tidal mechanism, camera crossing, a blooming landscape, a moving pendulum across two views, a 201-object studio and two glass shots | A mixed-engine edit including older standalone scenes. At 20 samples the full pass took about 36 minutes. |
| Murmuration, 92 frames at 1920 × 1080 | Motion and repeated world geometry from two perspectives | Short legacy-engine motion test. |
| Glasswing, 138 timeline frames | An articulated stained-glass insect, shallow focus, and a three-frame feedback request that revised two surfaces and a reflection | Draft source cadence was 8 fps. Review used a supplied offline response. |
| Autumn, 96 frames at 640 × 360 | Leaf movement, particles and the change in scale at the cut | One pair of matching small thumbnails near the end. The checker flags these for inspection. |
| Exposure target | An intentionally low exposure gave about 29% mean display brightness. One allowed stop raised it to about 43%, inside the requested 43–58% range. | A camera meter can measure an authored target. It cannot decide what the audience should feel. |

A uniform image or a low-contrast look is meaningful only in context. The [motion checker](../examples/direction/check_motion.py) reports frame indices and changes in thumbnail brightness. Its findings are for review. They do not grade art direction or reject intentional holds.

## Limits

- The shared world stores one editable definition, per-shot changes and the clock. A Baku worker reconstructs the evaluated set for a new camera. It shares mesh data within that scene. A persistent GPU scene across camera jobs is future work.
- The bridges interpret bounded data. They support custom geometry and material combinations within their respective vocabularies. Arbitrary model-generated shaders, downloaded scripts and unattended new plug-ins are outside this path. Detailed anatomy, performance capture, deforming costumes and interaction between fluids and moving objects can require prepared assets or another technique.
- A human still judges the cut. Local probes test framing, selected exposure and renderer health. Only explicit reference or frame sharing sends images to a writer. A text writer may still charge. Reusing an accepted scene requires no new writing request.
- Finished takes can be preserved while a new version renders. Resume checkpoints are disposable and tied to the active scene and render settings. Keep the project and assets for editing. A byte-identical result across GPU drivers, engine versions or encoders is not guaranteed.
