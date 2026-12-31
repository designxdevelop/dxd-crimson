# Shaders from prompts

**In Crimson 1.2**, you can ask for a different surface on an editable local shot. The writer proposes settings that the renderer understands. You can also apply a prepared material directly. Crimson does not run shader source code written by a model.

## Try it in the editor

1. Select a local shot with an editable scene. Under **Request a change**, name the part you care about. If the shot still needs a setup, use **Build scene** first.
2. Write or dictate what the viewer should see as the light, object or camera moves. Name the parts that must stay put.
3. Choose **Cinemify this shot**. Check the writer and the estimate first. Sharing three frames with a compatible provider is optional. With sharing enabled, the action reads **Review this take**.
4. Review the proposal. For a one-shot change to a shared set, choose **Keep later shots unchanged** when offered. Select **Apply change**, then **Preview shot**. Watch the highlight travel through the cut.

The writing step may cost money. Previewing an already prepared local setup does not order AI video. If a shot needs another method, review the limitation before switching.

## A prompt you can reuse

> Change only **[part or surface]** in **[shot or shots]**. It should feel like **[material, process or invented rule]**. From far away I should see **[large shapes or color relationships]**. Up close I should see **[detail and size]**. When **[an action or viewing angle changes]**, **[describe the visible response]**. Keep **[camera, marks, motion, timing or other surfaces]** exactly as they are. Avoid **[one thing that would spoil the look]**. If the current renderer cannot do this, explain the gap and propose the closest editable version before changing anything.

Leave out anything that doesn't matter. A short note can be enough.

> Keep the jug glazed deep black. When it turns, I want a narrow fan of light to sweep across the brushed bands around its shoulder. Leave the white lettering matte. Don't move the camera.

The fan calls for a directional reflection. Painted bright stripes would stay bright when the jug turns. If the lettering and the glaze share a single material with no mask or separate geometry, the writer needs to flag that before promising independent control.

## Two treatments of the same coast

Use a fresh copy of the [Tideline exercise](../examples/direction/README.md#tideline) for each. The first two shots share a set. The objects named `lip` and `tooth` are the foreground rocks.

**Weathered stone**

> Let salt collect on the exposed faces. Leave the cracks cool and rough. Near the wash, break the reflection into little pools. Keep the morning light and the camera move. Only change the two nearest rocks in the wide shot.

See the [original request](../examples/direction/tideline/shore.txt), [saved writer reply](../examples/direction/tideline/shore.json) and [replay instructions](../examples/direction/README.md#refine-just-the-rocks). The reply uses measured coastal texture, a cavity mask, a directional mask for salt and a height mask for the wet finish. It keeps the other rocks on their original material.

**A printed tide**

> In the wide shot, make just those two rocks look screen-printed. Three broad tones of charcoal and warm paper. A little broken ink in the paper. Below the high-water mark, the print turns persimmon. The mark stays level across both rocks while the camera rises. Keep the sea photographic.

The [prepared Baku patch](examples/tideline-ink.json) assigns a new material to the two objects. It explicitly retains the boulder shape. An unlit base and three bands give the faces a graphic value pattern. The fine noise lives on each object. A world-space height mask places the orange below 18 cm and fades it out by 24 cm. The height is fixed in the set, independent of the wave animation.

To check it without a writing provider, run the commands below from the repository root after importing Tideline into a new project. The patch edits the project. Use a copy for experiments.

```sh
crimson scene tideline shot-02 > next-before.json
crimson scene tideline shot-01 --patch docs/examples/tideline-ink.json --only-here
crimson scene tideline shot-02 > next-after.json
crimson render tideline --dry-run --preview --budget 0
```

Compare the two JSON files as JSON. The second camera should resolve to the same scene. The dry run lists the work and the expected media cost. To see motion, use **Preview shot** or run `crimson preview-film tideline` on a machine with the required local renderers. The patch was checked against the 1.2.0 Mac app for scope, accepted fields and a zero-cost queue. Those checks do not judge its appearance.

## Tell the writer what matters

| If you want… | Describe the behavior | Where to start |
| --- | --- | --- |
| A satin metal surface | Which way the brushing runs and how a reflection stretches across it | Bloodshot studio controls only when the brief literally matches a Bloodshot studio template. Otherwise Baku grain and anisotropy for a local axis or concentric marks. |
| Dyed glass | How the thin lip and thick foot differ when backlit | Baku transmission and absorption through a closed solid. State the tint and thickness in metres. |
| A wet wall | Where the wet edge sits and whether the wall moves through it | World coordinates for a shared water height. Object coordinates for marks stuck to the wall. |
| A flat illustration | Which faces get ink, how many tones and whether the contour responds to the viewer | Unlit color, directional bands and a facing mask. Leave out physically based highlights if the brief rules them out. |
| A moving pattern | Which marks stay attached, which travel and how far in one second | A stationary object mask plus a second mask with flow. Check the phase at the next cut. |

**For a writing agent**, give it the resolved scene and the applicable [Baku](../bridges/baku/SCENE.md) or [Bloodshot](../bridges/bloodshot/SCENE.md) guide. The request below is for preparing a direct CLI patch. The built-in Cinemify workflow supplies its own reply format.

> Return the smallest valid JSON patch for this scene. Use existing IDs. If a material is shared with an object outside the request, create a new material and reassign only the named object or slot. Retain untouched entries in any array you replace. Keep unrelated lights, transforms, camera, keys, seed and framing. Use only supported controls and supplied assets. If a required operation is missing, stop and explain the specific loss and proposed approximation. Do not invent fields, include file paths or return executable code.

For a Baku patch, named objects, lights and materials merge by ID. A new `layers` or `keys` array replaces its predecessor. Bloodshot uses studio settings with a nested `design` object. Use the [scene editing commands](storyboard-direction.md#change-the-scene-directly) for direct patches and the [offline request and review flow](storyboard-direction.md#offline-writing) for model proposals.

## Proposed for 1.3

The goal is to build new, reusable shaders by describing rules in ordinary language. The artist sees the affected objects, a moving comparison and a few useful controls such as **ink spread**, **tide height** or **glaze thickness**. These are examples. The brief should determine which controls appear.

1. **Select the target.** Resolve object IDs, mesh slots, shared users, shot range and protected properties. Save the current scene revision and the original words.
2. **Describe the effect.** Store a versioned graph of typed operations for coordinates, masks, surface responses, time and compositing. Give controls units, ranges and defaults. Keep the descriptive intent alongside the graph.
3. **Check the renderer.** Compile supported operations to native studio controls or Baku shader nodes. Distinguish exact support, a visible approximation and a missing operation. Never convert the shot or start a paid order without an explicit choice.
4. **Preview in context.** Reuse the actual mesh, lens, lighting and animation. Compare a short loop at the affected cut. Reject invalid links, cycles, unsupported resources and excessive work before running the renderer. Add new operations through reviewed renderer adapters.
5. **Keep the result editable.** Save a named material revision and its dependencies. Reuse it by reference or fork it for one shot. Undo restores the previous bindings and take. Changing one control invalidates only the affected previews.

**First acceptance check.** Ask for the printed tide, then say “Raise the orange line by ten centimetres and leave the ink alone.” Both ends of the gradient move by 0.10 m. The ink pattern, geometry, timing, camera and next shot stay identical. Reopen the project, undo once and check the original height.


## Using the 1.3 rule compiler

The proposed workflow is available as one typed operation on Baku and Bloodshot shots. It stores a versioned graph of typed operations and controls, compiles to native material controls, reports exact support, a visible approximation or a missing operation, and never runs code or starts a paid order.

```sh
# Apply the printed tide to the two foreground rocks in the wide shot only.
crimson shader tideline shot-01 \
  --brief "In the wide shot, make just those two rocks look screen-printed. Three broad tones of charcoal and warm paper. Below the high-water mark, print turns persimmon. Keep the sea photographic." \
  --objects lip,tooth --only-here

# Change one control in ordinary language. Both gradient ends move 0.10 m; ink, geometry, camera, timing and shot-02 stay identical.
crimson shader tideline shot-01 \
  --brief "Raise the orange line by ten centimetres and leave the ink alone."

# Reopen a project, undo or redo, and inspect saved revisions and bindings.
crimson shader tideline undo
crimson shader tideline redo
crimson shader tideline list shot-01
```

Use `--preview` to compile and inspect the patch, affected shots, controls, capability report and render-key changes without saving. Use `--graph FILE` for a direct rule graph, `--use REVISION` to reuse a named material on another shot, and `--fork` to make a one-shot derivative that keeps the shared revision intact. Use `--set ink_breakup=0.3` to change controls numerically. On an imported model, target one finish slot as `lantern#2`; the other slots keep their materials.

A request that needs a lamp-driven mask is reported as an approximation with its exact limitation before anything is applied. Add `--accept-approximation` only after reviewing it. A missing operation is refused. Geometry, camera, timing, lights, sibling users of a shared material and later visits stay untouched; the next shot keeps its resolved scene. Every change is one undo step, persists across reopening, and invalidates only the affected shot previews.

The local automation API exposes `GET/POST /api/projects/{id}/shots/{shot_id}/shader`, with `POST /api/projects/{id}/shader` for undo, redo and listing. MCP exposes the same operations as `crimson_shader`.
