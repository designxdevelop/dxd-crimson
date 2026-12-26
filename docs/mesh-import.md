# Bring a 3D model into a film

## Use a textured GLB in Crimson

1. Open **Media → Import** and choose a self-contained `.glb`. The model appears under **3D models**. Reimporting changed geometry gives it a new name so earlier shots keep their original model.
2. For a film, mention the name in **Ideas**, for example “Follow the copper kettle from the kitchen to the terrace. Keep the hammered finish and change only the light.” The writer sees the asset ID, geometry statistics and available material slot numbers. It receives no model, texture bytes or disk paths. Describe important features and the useful angle in the brief.
3. For a direct check, click **+** beside the model and **Preview shot**. Crimson places a one-metre copy on a curved backdrop, sets up a short camera move and frames the full object across the move. The **+** action is local and makes no model call. Keep the shot, edit its camera or undo it.

The command line uses the same project assets.

```sh
crimson prop film kettle --file kettle.glb
crimson prop film --json
crimson prop film kettle --add
crimson render film --dry-run --budget 0
```

In a directed Baku scene, add a model to `objects`. Reusing its ID as `asset` links its mesh and embedded materials. Give each placement a distinct object `id`. A scene can store several linked instances and carry different transforms past a cut.

```json
{
  "id": "kettle-on-stove",
  "type": "model",
  "asset": "kettle",
  "position": [0.3, 0.4, 0.91],
  "origin": "base",
  "span": 0.24
}
```

- Omit `span` to use the source scale. Otherwise the longest dimension fits that distance in metres before applying `scale`. `origin` is `base`, `center` or `source`. Transforms, parenting and animation apply to the complete prop. Its embedded mesh and textures remain editable in the saved Baku scene.
- `"subject":"kettle-on-stove","fit":0.73` inside `camera` fits the swept subject and its children to 73% of the limiting dimension. A fixed gate and shift preserve the camera path, perspective changes and lens animation. Up to 96 frames are checked individually. Longer moves use samples and key times. The report flags camera limits. An explicit focal-length edit releases this framing. Leave `fit` out for a cropped composition.
- Supply static glTF 2.0 binary files with one scene and embedded PNG or JPEG images. The importer bounds the file at 64 MiB, 300,000 triangles and 64 million texture pixels. Animated rigs, external resources, compressed geometry and unsupported extensions need conversion first. Importing a GLB does not rig it or replace its embedded materials with a Crimson material.
- Copies travel in the project’s `assets` directory. Crimson verifies the stored copy before rendering or copying a document. A missing or altered model needs its original file. The other shots remain editable. No path in an AI scene can import a file.

## Change one finish on an imported model

Choose **Materials** on the shot and pick a part from the list. Two parts may have the same name, so check the object and slot number beneath it. Choose a scan or imported map, or set a tint or roughness. **Apply materials** replaces the selected finish with a new surface. Other parts keep their embedded shading and textures. **Keep later shots unchanged** scopes the edit to this visit. Undo restores the old version.

Changing a finish affects that placement and its linked repeats or instances. For a second copy with its own paint, give it a new object ID and the same `asset`. Both copies share geometry. If you only see **Entire model** on an older project, reimport the identical GLB to discover its material slots. A mesh without assigned materials keeps the whole-model option.

Use `crimson prop film --json` to see numeric `slots` and matching local `slotNames`. The writer gets just the slot numbers. For example, “On kettle-on-stove, replace slot 2 with worn brass. Leave the handle and the next angle alone.” For a direct edit, put the following in a scene patch after checking slot 2 exists on this particular model.

```json
{
  "materials": [{"id":"brass","color":"#b88749","metallic":0.9,"roughness":0.36}],
  "objects": [{"id":"kettle-on-stove","finishes":[{"slot":2,"material":"brass"}]}]
}
```

The `finishes` list replaces the previous list. Keep all overrides you want to retain. Set `finishes` to `null` in a patch to restore the original assignments. To replace **all** the finishes on one placement, clear the list and use `"material":"brass"` instead. A new surface or unlit shader can use triplanar projection. The original GLB keeps its own indexed meshes, UVs and maps. Replacement maps do not reuse those UVs.

## Bring an OBJ prop into a local set

Run [the importer](../scripts/import_mesh.py) from the repository with Python 3.9 or newer. It turns a static Wavefront OBJ into editable Crimson geometry for **Baku** and existing Blender scenes. Conversion runs offline using the Python standard library. The project stores the triangles and materials, so the source files can move after import.

## Place a prop in an existing shot

This example imports a Y-up lantern measured in centimetres. It assumes a Baku or Blender shot named `door` with an existing directed scene or shared set.

```sh
python3 scripts/import_mesh.py lantern.obj --mtl lantern.mtl --id lantern --unit cm --up Y -o lantern.json
bin/crimson scene reel door --patch lantern.json
```

The default output contains only objects and materials. It leaves the camera, lights and environment alone. The root group uses the supplied ID. Each child mesh keeps the source object, face group and material in its name, shortened to fit the renderer and disambiguated with a stable suffix.

Move the entire prop with a second patch. Save this as `carry.json` and run `bin/crimson scene reel door --patch carry.json`.

```json
{
  "objects": [{
    "id": "lantern",
    "position": [0.2, -0.7, 0.9],
    "keys": [{"t": 1, "position": [0.2, -0.7, 1.2], "rotation": [0, 0, 12]}]
  }]
}
```

Shots that return to the same set inherit the final pose unless they reset the set. Inspect the resolved geometry with `bin/crimson scene reel door`. Add `--delta` to see only that shot's changes.

Reuse the same ID and source names to refresh geometry while keeping the root transform and animation. Use a different ID for a second copy. A patch merges by ID. If the export drops or renames pieces, remove the old IDs explicitly with `{"id":"old-part","remove":true}` in the appropriate list. Review material overrides before reimporting colours.

## Start a new shot

`--standalone` adds a fitted 50 mm camera, a neutral environment and two directional lights. The camera fits the eight corners of the prop's bounds at the supplied aspect ratio. Choose the same ratio as the timeline.

```sh
python3 scripts/import_mesh.py lantern.obj --mtl lantern.mtl --unit cm --standalone --aspect 16:9 -o study.json
bin/crimson init "Prop study" --empty --id study --size 1280x720 --fps 24
bin/crimson shot add study --id detail --kind baku_3d --scene study.json
bin/crimson render study --shot detail --preview --budget 0
```

To replace an existing shot's complete scene, use `crimson scene … --file study.json` on a standalone shot. The [MCP scene tool](mcp.md) accepts the parsed JSON object as `patch` or `scene`.

## Match the source

| Option | Effect |
| --- | --- |
| `--unit m` | Input units can be `m`, `cm`, `mm`, `in` or `ft`. `--scale` multiplies the conversion by a positive factor. |
| `--up Y` | Rotate Y-up, Z-up or X-up input to Z-up without mirroring it. `--flip` reverses face winding for an inside-out model. |
| `--origin base` | Centre the horizontal bounds and put the lowest point at Z = 0. Choose `center` for the bounding-box centre or `source` to preserve the original pivot. |
| `--id lantern` | Use 1–24 ASCII letters, digits, hyphens or underscores, beginning with a letter or digit. The default derives from the OBJ filename. |
| `--shading auto` | Recompute normals using smoothing groups and split normal boundaries. `flat` and `smooth` override this choice. |

The optional `--mtl` reads a single selected file. RGB `Kd` values default to linear input and convert to display sRGB. Use `--mtl-color srgb` for display-encoded input. The importer reads roughness `Pr`, metalness `Pm`, opacity `d` or `Tr` and index of refraction `Ni`. It approximates roughness from `Ns` when needed. Missing colours use neutral grey.

### Keep the artist's texture layout

Use `--uv` for a label, printed design or sculpt with a matching set of maps. Every face corner must reference a texture coordinate. The importer splits vertices at seams and keeps mirrored islands. Coordinates use a bottom-left origin, repeat outside 0–1 and stay within ±10,000. The older `--blender-uv` flag is an alias. MTL texture paths never select an attachment.

For example, import the lantern into the existing `door` shot and register the printed paper as a reusable local surface. Omit any map you do not have.

```sh
python3 scripts/import_mesh.py lantern.obj --uv --id lantern --unit cm -o lantern-uv.json
bin/crimson scene reel door --patch lantern-uv.json
bin/crimson surface reel paper --color print.png --normal paper_nor_gl.png --roughness paper_rough.png
```

In `lantern-uv.json`, find the material ID for the shade. Use it in place of the example ID below. Save this as `print.json` and run `bin/crimson scene reel door --patch print.json`.

```json
{
  "materials": [{
    "id": "lantern-mat-Paper-c137370353",
    "color": "#ffffff",
    "texture": {"source": "paper", "projection": "uv"}
  }]
}
```

White preserves the printed colours. For an image attached to the shot, use `"source":"artwork"`. Baku uses one transform for all channels, including OpenGL tangent-space normals. It multiplies the UVs by `scale` and `stretch` (a pair), then adds `offset` (a pair). A material with UV projection can only be used by meshes with a valid layout on every face. Instances and later visits to a shared set inherit the layout.

Baku uses triplanar projection by default, including on meshes with UVs. To return to that mode after a UV edit, patch the material with `"texture":{"projection":"triplanar","stretch":null,"offset":null}`. Use `"texture":null` to clear the image and keep the geometry for later.

For an existing Blender scene, attach the image to the shot with `--image` at creation or in the editor. Set the material's `layers` to `[{"pattern":"image","wrap":"repeat"}]`. For a tangent normal map use `{"pattern":"normal","strength":1}` as the first layer on a lit material. See the [Blender scene guide](../bridges/blender/SCENE.md).

## Limits and diagnostics

- Only the explicitly selected local OBJ and optional MTL are read. The importer ignores library, script and texture references. Use regular UTF-8 files without parent-directory traversal or symlink filenames. `-o` requires a new JSON file. Omit it for stdout. Warnings go to stderr.
- Export polygon meshes with 3–64 corners per face. The importer triangulates simple concave faces and accepts positive and relative negative indices. Bake curves, rigs and deformation before export. Fix crossing edges, repeated vertices or zero-area faces in the model.
- Each input file can have up to 8 MiB, 200,000 lines and 8,192 bytes per line. The converter accepts up to 32,768 source positions, 65,536 texture coordinates and 20,000 triangles.
- The common output allows 127 mesh parts plus the root, 48 materials and coordinates within ±30,000 metres. Parts split at 4,096 vertices or faces. Check smooth seams across split parts. The final scene must also fit Crimson's 100,000-value and 1 MB budgets, including the rest of the set.
