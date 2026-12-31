# Direct a whole storyboard

The shortest path to a moving cut starts on the empty canvas.

1. **Write or dictate the idea.** Give the subject, an action or change, and the feeling you want. Select **Local 3D** to render on this computer, **AI video** for generated footage, or **Mixed** for both.
2. **Check the writer and request count.** Gemini is the default. **Settings → Choose providers & models** lets you save another writer. Choose **Create storyboard** for Mixed or AI video, or **Storyboard only** for Local 3D. Planning can incur writing fees. You decide when to make the AI clips.
3. **Preview film** renders local motion and plays the edit. The button reads **Preview** in a narrow window. This action never orders new text, pictures, sound or video from a model.
4. **Refine the cut.** In **Ideas → Direction**, change the overall vision and choose **Cinemify Storyboard**. Review the shared direction and accept or skip individual changes. To change one clip, select it and request a revision or choose **Convert shot**.
5. **Export** finishes the movie. With Auto or Final quality, export replaces local drafts that still need full rendering. To render everything first, use **Make all** above the timeline. Review any price and exceptions before proceeding. **Ideas → Direction → More options → Local quality** sets a specific resolution or sample count.

With one shot selected, **Preview shot** checks that clip and **Render shot** uses the selected quality. The larger **Preview film** action covers the timeline. If Crimson needs instructions, **Review shot** opens the first unresolved shot. **Build scene** asks the writer for an editable proposal. Check the writing fee before sending it.

**Watch a render on the Mac.** Pause on the shot being made. As Baku finishes groups of frames, the player shows a small copy of the latest picture. Longer Bloodshot glass shots can show the start of each completed section. Single-pass studio jobs hand back the clip at the end. The frame number on the picture follows the render. Press Play or scrub to another shot to see the edit again. These temporary pictures stay on this computer and never enter your take list.

You can start at step 4 with an existing storyboard. The desktop **Ideas** panel also has **Cinemify Storyboard**. To try an actual storyboard response without sending a writing request, [open the Tideline instructions](../examples/direction/README.md#tideline).

## Mix local 3D and AI video

Select **Mixed** and describe the cuts. Try “Track a letter through a 3D printing press. Cut to AI video of the printer saying ‘Look closely.’ Return to the same press as the letter settles.” The writer can reuse the set and its last pose, and keep the cast and dialogue on the video shot.

On an existing timeline, **Ideas → Direction → Mixed** keeps your shots and takes. Use **Convert shot** to switch an individual clip. **Preview film** skips unmade AI footage and any local shot that needs that footage first. Review the price for the missing clips and sounds before **Make all**. Switching to **Local 3D** blocks new AI footage unless you explicitly kept that shot’s method.

## Make a local preview

Enter a brief and select **Local 3D**. With duration on **Auto**, “make a two minute brand film” suggests **2:00**. You can edit the time or select a preset.

- **Make local preview** uses the selected writer and renders the shots on this computer. A two-minute film with 24 shots uses four provider writing requests. Writing may cost money.
- **Storyboard only** lets you review and edit the shots before rendering. The selected writer's text charges can still apply.
- On Macs with Apple Intelligence available, select **This Mac** under **Writer** to write on device. This writer handles up to 24 shots and two minutes at a time. Allow two to eight seconds per shot. If writing fails, Crimson stops without switching providers. Changing modes or opening another project returns to the saved provider.

**Make local preview** replaces the storyboard and plays the draft on the timeline. It never buys footage, stills or sound. A blocked shot stops the new plan before it replaces your existing edit. Once a plan is saved, you can retry a failed render with **Preview film** without paying to rewrite it. Imported sound stays. Voice and sound suggestions remain editable until you choose to make them.

### Local automation API

Set `X-Crimson-Revision` to the project's `updated_at_ms` on preview requests. To use the selected text provider, send the following body to `POST /api/projects/{id}/provider-preview`.

```json
{"brief":"A two minute film about rain hitting a marble floor.","via":"provider","prefer_local_3d":true,"shot_count":24}
```

The first request returns a free estimate with `provider`, `model`, `requests`, `updated_at_ms` and `source`. It never contacts the provider or visits a linked site. After the user approves the writing cost, repeat the request with the entire estimate under `approval`. A changed plan, provider or request count requires a fresh estimate. Use `via: "opencode"` for an explicitly selected OpenCode CLI.

For on-device writing, check `on_device_writer` in `GET /api/health`. When available, send the following body to `POST /api/projects/{id}/make-local-preview`. This route uses the device writer only.

```json
{"brief":"A twelve second film about rain hitting a marble floor.","via":"device","prefer_local_3d":true,"silent":true}
```

Both routes return the updated project, timeline and draft `master_mp4` path after rendering. Retry a saved plan with `POST /api/projects/{id}/preview-film`.

For a board alone, `POST /api/plan-info` accepts the same planning choices as `POST /api/projects/{id}/plan`. It reads no project, so include the current duration controls and rendering preference. It returns `story_length` and the estimated number of external writing requests in `writer_parts`. It never contacts a writer or a linked site. Send that count in the `X-Crimson-Writing-Requests` header on the planning request to stop if the estimate changes.

## When a brief contains a website

**Tell the story** treats a link as research. “Make an ad for this website” can become a scene about the product, who it helps or the feeling it creates. Crimson reads public text without opening Chrome, running page scripts or downloading images. It can read up to two linked pages on the same site when you supply a homepage. A link to a specific page keeps research focused on that page. The planner excludes page footage, device screens showing the site and captured logos. You can still supply your own artwork.

For brand films, the reader can identify an accent, background, text color and display typeface from styles embedded in the page. It labels section accents, dark variants and browser theme colors separately. The writer uses these declarations as references for materials, sets and titles. Your brief, project settings and chosen artwork take precedence. Crimson does not fetch stylesheets or fonts and cannot confirm the computed appearance of a page. Include any essential values in your creative direction.

Website research requires network access. The selected writer receives the excerpt as untrusted source material. For a private or script-only site, replace the address with a short description. For offline planning use `plan --request --site-text FILE` with a reviewed local excerpt and supply the same file when importing the response.

**Show the website** allows the pages themselves in the film. Use this for a portfolio tour or a walkthrough. Crimson infers the choice from explicit wording. The control that appears when you add a URL takes precedence. The command-line equivalents are `plan --site story` and `plan --site show`.

To change an existing clip, choose **Convert shot** in its inspector. Switch between Local 3D, AI video, AI image, Website or Title. An imported clip can also return to its original media. Crimson keeps the timing and stores the previous version. Switch back to restore it. Conversion itself makes no provider request. A new local shot may need **Build scene** or a board pass before previewing. An AI shot you deliberately enable can incur charges when you make it.

## What to write

> A shuttered observatory just before dawn. The only warm light comes from the instrument. Shoot low enough that its brass legs feel architectural. No floating dust or camera shake. By the last shot we should want to go outside.

Give each shot an action. For example, **the aperture opens**, **the projection crosses the desk**, then **the wall goes pale**. A precise exception on the last shot could be “Leave the observatory. Hold a perfectly flat silhouette while the rest of the sky goes white.”

The planner considers the ordered edit, joins, timings, dialogue, text, previous treatments, cast descriptions, available artwork and scene state. It can plan negative space and a locked camera as readily as a travelling shot. There is no required style name. The planner sees the installed engines’ capabilities and returns data that the application checks before rendering. A new style can combine existing techniques. A new engine feature may still require code.

| Place | What belongs there |
| --- | --- |
| Creative direction | Your original words. A sentence or a longer treatment works. Cinemify leaves this field intact. |
| Creative bible | The shared visual rules, geography, reference points, progression and intentional breaks. Edit it directly or ask Cinemify to revise it. |
| Shot prompt | The action the shot must communicate. The generated treatment is stored separately. |
| Direction & local 3D | Specific exceptions, method and independence. An explicit exception takes precedence. Direct independently excludes this shot from board-wide revisions and inherited notes. |
| Request a change | A targeted rewrite. For example, “Keep this camera path and replace the desk lamp with a soft fluorescent tube.” Review it before accepting. |

Saving direction supplies context to new planning and supported generation requests. Run **Cinemify Storyboard** again to turn a changed vision into new 3D setups. A saved scene has its own geometry, lights and camera. A change to prose alone cannot move that camera. Earlier paid footage stays until you explicitly ask to make another take.

### What stays protected

Hand-edited scenes and treatments are left out of the default pass. On desktop, **Develop direction only** updates the shared notes when every shot is protected. Choose **Include 1 hand edit** (or the corresponding count) to invite revisions for one pass. The proposal still needs review. Approved revisions to hand edits remain protected next time. Independent shots and custom source files stay out of this wider pass.

Uncheck **Apply to this shot** to keep a setup. When an earlier change would affect a protected shot on a shared set, Crimson can preserve the incoming state at that cut. Review stale proposals again if you changed the underlying edit in another window. The provider cannot apply an edit, choose a paid replacement or launch a renderer.

## Local rendering and provider costs

**Local 3D** and **Mixed** divide provider writing into sections. Count one request per 30 seconds of target time, rounding up. If the target is blank, use the minimum. A maximum alone adds no requests. When you specify a shot count, also count one request per eight shots, rounding up. Crimson uses the larger count, with at least one request. A two-minute film with 24 shots uses four requests with six shots each. **AI video** uses one request per 120 seconds, rounded up.

Each section carries forward the creative bible, cast, sets and last poses. Crimson checks the new setups before asking for more. If a section fails, the existing edit stays intact. Planning again starts from the beginning and may incur new writing charges. For your own writer, `plan --request` and `plan --response` still exchange a single complete answer for up to two minutes without contacting a provider.

**Local 3D** sets the project’s local rendering preference. The writing model you choose for Plan, Cinemify or an optional visual review can be remote and can charge for requests. Whole-board Cinemify uses one writing pass per eight eligible shots, rounded up, with at least one pass for the bible. Later passes inherit the bible, established sets and prior state. Repeating a request can incur another charge. Closing the dialog cannot undo a request already received by a provider.

- By default the writing request contains text and scene data. Attachment paths, key values and the take archive are excluded. Text you put in the brief, shot data and visible titles is part of the request.
- **Share pictures** or **Share reference images** opts in to up to six reference images per pass, with a 24 MB aggregate limit. **Share 3 frames** is separate and applies to one selected take. These controls send pictures to the named provider.
- Inherited local shots with no usable setup stop with a reason. Use Cinemify, attach a supported scene or choose **Keep method** on that specific shot. Keeping an existing provider method permits its usual costs. Turning off the board preference does not replace approved local scenes with cloud shots.
- Existing footage, titles, website captures and supplied assets retain their workflows. The local preference suppresses automatic paid audio generation. If an audio track still needs production, deal with it separately before exporting.
- Use the [offline exchange](#offline-writing) for a fully local authoring path with your own tools. Review the plan with `render --dry-run`. Use `--budget 0` as an additional guard for local film examples.

### Keep a prepared music mix intact

Music normally drops in level under recorded speech. If your stem already has those changes, select it in the Mac editor and use **During speech → Keep level**. The clip still follows volume and fades. CLI imports accept `crimson audio import film --file score.wav --track music --volume 100 --no-duck`. The project stores `auto_duck` on each sound. Existing projects default to lowering the music during speech.

## Choosing a local renderer

| Engine | What it can photograph | Editable source |
| --- | --- | --- |
| [Bloodshot](../bridges/bloodshot/README.md) | Studio shots when the brief literally matches one of its templates (extruded lettering, a framed screen, a slab, a lathe-turned vessel, or an explicitly requested stoppered bottle) and the Film renderer is available | Studio geometry, materials, camera and lights |
| [Baku](baku-scenes.md) | Default for custom 3D subjects, products, shared locations, custom geometry and materials, characters built from parts, weather, moving lights, landscapes and camera choreography | Named scene components, curves, clock and saved `.blend` |

Baku includes a headless Blender runtime. Normal setup downloads Baku once and needs no separate Blender application. On supported systems you can start planning a scene while Baku downloads. The first render needs the local runtime. If setup failed, finish setup and retry the same scene. You can keep the approved writing pass. Existing [standalone scenes](blender-scenes.md) keep their original adapter and need the matching installation to render again. Convert a legacy clip if you want it redesigned for the current workflow. A conversion preserves the old setup separately. It cannot translate arbitrary Python or a full scene graph between engines.

Reference images help the writer and can be used in supported texture slots. See [importing a model](mesh-import.md) for mesh and material limits. An image alone doesn’t contain a rig or guarantee an identical reconstruction.

For another view of a Bloodshot subject, ask the writer to keep the subject and rig from an earlier shot and change the camera. It can use `{"from":"shot-01","patch":{"design":{"lens":80}}}` in `bloodshot_json`. The reviewed proposal contains the complete new setup. Changes to the first shot later leave this version alone. A copied move replays, so describe the new opening angle or pose to continue a turn.

### Use an existing object or location light

Choose **Media → Import**. Import a textured `.glb` model, a 2:1 `.hdr` lighting panorama, or both. The Media panel shows names to use in Ideas. For example, “Keep the lamp model at its original size. Use the loft lighting across all three angles. Let the room show only in the glass.” The names and model sizes are available to the writer. The files stay on the computer.

To skip the writer, click **+** next to a model. This adds a three-second Baku camera move. **Preview shot** makes the clip. In **Materials**, select a part by its local name and slot to [change one finish](mesh-import.md#change-one-finish-on-an-imported-model). Reimport the same GLB if a model from an earlier version has no slot list. See [models and framing](mesh-import.md) and [panorama lighting](baku-scenes.md#light-a-set-from-a-location).

### Surface detail

Open **Materials** on a Baku shot. Click the material name to see which objects use each surface, including layers on another material. Select one to change its tint or roughness. Changes on different surfaces stay together until you apply them. **Texture** lists the existing surface, the clip image when available, imported maps and [bundled physical surfaces](baku-scenes.md#use-the-correct-physical-scale). The eight small samples use the same side light so you can compare the grain. A new scan on a tinted surface starts with **Match material tint**. Clear it and use a white tint to see the original colors. Changes to one finish in a [layered material](baku-scenes.md#blend-two-real-finishes) leave the other finishes in place. Check **Keep later shots unchanged** to isolate a change to this angle. **Apply materials** records one undoable edit. Preview the shot to see it. No writing request is needed.

On desktop, choose **Texture → Import texture maps…**. Select a single image or matching files together. For example, select `ash_color.jpg`, `ash_normal.png`, `ash_roughness.jpg` and `ash_height.png`. Import copies the maps into the project in the background. Apply assigns them to a surface. The same maps can be used on other sets and in later shots. See [texture and displacement controls](baku-scenes.md#textures-and-real-relief) for limits.

For a Baku set, import a material once and reference its ID in several shots. Each map is optional. Supply at least one. Use PNG or JPEG images, with OpenGL tangent-space normals. The writer sees names and channel availability. The image files stay with the project.

```sh
crimson surface film ash --color ash.jpg --normal normal.png --roughness roughness.png --height height.png
crimson surface film --json
```

On a material, `"texture":{"source":"ash","scale":1.6,"relief":0.7,"height":0.008}` places those maps on the geometry. `relief` requires a normal map. `height` controls the bump distance and requires a height map. Use a new ID to try a different set of images. Color, metallic and ambient occlusion can be supplied independently. For an existing shot picture, use `"source":"artwork"`. The [Baku guide](baku-scenes.md) covers scanned rock, projection and procedural materials.

### Continuity across a cut

Define a room once in the storyboard's **Shared worlds**. Give objects, lights and materials stable IDs. Set a world ID on each visit. A shot can change just the camera or an individual object. Arrays of named components merge by ID. Other arrays, including key tracks, replace the earlier value. A named item with `"remove":true` removes that component. A null field clears an inherited value when the schema permits it.

The next camera inherits the previous visit’s held state, including appropriate keyed transforms, without replaying its animation. A per-set clock advances through visits, pausing during cutaways to other worlds. Rendering a close-up first produces the same intended starting state. Each renderer can still instantiate the resolved set for an independent job. Stable IDs, seeds, saved geometry and deterministic tracks provide continuity.

- **Keep later shots unchanged** on a targeted revision, lens or scene edit preserves the incoming pose and clock on the next affected visit. Use **Rejoin the current set** to resume inheritance.
- **Start the world fresh** begins at the original set and clock. Use this for an intentional temporal break. To make a different location, use a new world ID.
- **Camera** or **Lens & exposure** reads the resolved camera. In Baku, focus is the distance in metres from the camera. In a directed Bloodshot shot, focus is an offset from the subject's front face in centimetres. A positive offset moves the mark deeper into the subject and keeps any authored focus pull. Change only the controls you want. If you need a full animated focus pull or several camera marks, edit the keys in the scene or request a targeted revision.
- Splitting footage preserves the source action. Reusable segments can share the same take. The held pose at a trimmed cut follows the authored tracks. A procedural simulation has its own clock. Imported video does not supply recoverable 3D transforms.

## Quality and review

On the Mac, **4/24** means the fourth of 24 queued clips. Once Crimson has timed enough frames for each remaining local renderer and quality setting, the toolbar estimates the time to render those clips. That estimate excludes final assembly. Pause on the active shot to see its own frame and time remaining when available.

| Mode | Long edge and source rate | Baku and legacy Cycles | Bloodshot |
| --- | --- | --- | --- |
| Draft | Up to 640 px and 8 fps | 4 samples | Up to 2 |
| Preview | Up to 1280 px and 24 fps | 16 samples | Up to 8 |
| Final | Project canvas and rate | 96 samples | Shot samples, up to 64 |
| Custom | Choose a limit of 64–8192 px and 1–120 fps | 1–1024 samples | Capped at 64 |
| Preview film or shot with Local 3D and Auto, Final or Custom | Up to 640 px and 24 fps | 5 samples | Up to 6 |
| Auto at export | Project canvas and rate for directed shots | 48 samples with full geometry | Up to 24 for an unchanged writer design, otherwise the shot setting |

Auto applies its Bloodshot limit to unmodified generated studio designs. Editing a setup explicitly leaves the saved sample choice in control. **Final** uses the full shot budget on both new and old designs. Legacy non-directed scenes retain their existing sizing rules.

Switching back to an earlier quality, lens or material can reuse an exact finished take. Crimson matches the current scene and its position in the film, then decodes the saved movie and checks every timestamp, dimension and frame count. Missing or damaged media renders again. Reuse leaves current edits intact. A deliberate remake of the take already playing still makes a new one. This shortcut covers directed Baku and Bloodshot setups without live screens, external artwork or baked entrance effects.

Custom zeroes select automatic values. The size cap never enlarges the project. The final timeline retains the project frame rate, so an eight-frame-per-second draft on a 24 fps timeline holds pictures. Higher source rates, extra light paths and expensive materials can add considerable time. Start with a short cut on your own hardware.

**Off** skips optional visual checks. Schema and safety checks still run. **Inspect** reports supported issues such as a subject leaving the frame. **Refine** permits a bounded local correction only where the scene author and engine have allowed it. An intentionally cropped, unlit or chaotic composition can opt out. Check the shot’s render notes. The individual engine guides list the parameters, preview frames and limitations.

A Baku scene can opt in to an exposure check with `"finish":{"meter":{"at":0.5,"range":[0.25,0.35],"limit":1}}`. Inspect measures the average brightness of one small rendered frame. Refine can try one change of up to the given number of stops and measure a second frame. Crimson keeps the closer exposure for the entire take and records both readings in the render notes. Omit the meter for an intentionally dark or bright frame, or lock a common exposure across a cut. No model request is involved.

For visual judgment, use **Review this take** with the explicit three-frame option. Crimson reads representative frames near 10%, 50% and 90% of the selected edit, caps the long edge at 960 pixels and asks the writing provider for a proposed fix. Very short takes can repeat a picture. This is one request. It cannot establish temporal accuracy between the three pictures. You decide whether to apply it and render another take.

See [visual verification and limitations](local-render-validation.md) for the actual scenes, comparisons and recovery checks.

## Command line

These examples use `film` as a project ID and `reverse` as a shot ID. An existing editable `.crimson` document path also works in place of the project ID. Set `CRIMSON_HOME` to a workspace or pass `--workspace`. Keep paths containing spaces quoted.

```sh
crimson direction film --vision-file my-treatment.txt --local --quality draft --review 1
crimson direction film --json
crimson render film --dry-run
```

Use `crimson direction film --mixed` to switch an existing timeline without rewriting it. `crimson plan film --mixed --brief "..."` replaces the storyboard and may charge for writing. Both commands accept one of `--local`, `--mixed` or `--no-local`. Omit the flag to keep the saved mode. Use `crimson preview-film film` for a local preview. It saves the ready shots and reports any missing clips before assembly. `render --preview` selects render quality and can still order media.

`--vision` and `--bible` take inline text. `--bible-file` loads the expanded direction. `direction --file` accepts a JSON object with `creative_direction`, `creative_bible`, `prefer_local_3d`, `mixed_3d`, `render_3d` and `worlds`. Omit fields to keep them. The direction and planning APIs accept `"mixed_3d": true` for Mixed or `"prefer_local_3d": true` for Local 3D. Setting both to true is invalid. A complete example lives in [Glasswing’s direction file](../examples/direction/glasswing/direction.json).

### Writing with a configured provider

The first and third commands below send writing requests. The other two apply reviewed files. Inspect the JSON between commands. A proposal contains its original source identifier. Keep it intact.

```sh
crimson cinemify film > board.json
crimson cinemify film --apply board.json --skip reverse
crimson cinemify film --shot reverse --change "Keep the room. Give this angle a 65 mm lens." > lens.json
crimson cinemify film --apply lens.json --only-here
```

Use `--include-manual` on the board request to invite changes to hand-edited setups. Use `--references` to include pictures or `--review-frames` with `--shot` for a take review. Both require a configured provider with the corresponding capabilities. `--only-here` on apply is for single-shot proposals. Omit it to let changes continue into following visits. If an edit only works in isolation, review the proposed scope before accepting.

### Offline writing

```sh
crimson cinemify film --request > request.json
# Have your own writing tool read prompt and schema and save its reply as answer.json.
crimson cinemify film --response answer.json --source "$(jq -r .source request.json)" > review.json
# Inspect review.json, then apply.
crimson cinemify film --apply review.json
```

The default offline exchange uses text only and makes no provider calls. Inspect the exported prompt before sharing it. It can contain the entire creative brief, cast descriptions and detailed geometry. A single offline reply must account for all requested shot IDs. Use the same `--shot` or `--include-manual` selection on request and response. The [MCP equivalents](mcp.md) let a connected assistant write the proposal and make named changes.

To review a take locally, add `--shot` and `--review-frames` to `--request`. The CLI includes three labelled JPEGs in `frames` with `mime` and base64 `data`. The document must already contain a rendered clip. Check where you save the request, since it contains the pictures as well as the prompt. No image is included in an ordinary request or an MCP export. Import the reply with `--shot`, `--response` and `--source`. See [the worked example](../examples/direction/README.md#review-one-moving-shot).

### Change the scene directly

```sh
crimson scene film reverse
crimson scene film reverse --delta
printf '%s\n' '{"camera":{"lens":65}}' > lens-change.json
crimson scene film reverse --patch lens-change.json --only-here
crimson render film --dry-run
crimson render film --budget 0
crimson copy film --document "$PWD/Second cut.crimson"
```

`--delta` shows just this shot’s own changes. `--patch` merges named fields. For a complete object, material or light swap, include its existing ID and `"replace":true` in the entry with the full new definition. Copy any transforms and motion you want to keep. A replacement strips the old geometry fields and keeps references to the same ID. `--file` replaces the shot data. `--world ID` assigns a set. `--reset` restarts it. `--continue` clears a held pose or restart on that visit. For a run with custom settings, use `direction film --quality custom --long-edge 1920 --fps 24 --samples 48 --review 2`. Review values 0, 1 and 2 mean Off, Inspect and Refine. Use `--no-local` to clear the board preference.

The copy command creates an editable document at an unused destination. It includes the project’s referenced media, takes and scene sources. Exported masters are separate deliverables. Keep a copy before changing direction on a large production.

### When a render stops

Retry the same job after addressing the problem. The [Baku guide](baku-scenes.md), [Cycles guide](blender-scenes.md#control-quality-and-recovery) and [Bloodshot guide](../bridges/bloodshot/README.md#resume-an-interrupted-glass-shot) explain which intermediate work can be reused. A new camera, asset, quality profile or renderer build may require new frames. If a directed Blender child finished the video after its parent had closed, use `scene film reverse --recover <filename.mp4>` with just the file name inside the project’s renders folder. Crimson checks the matching settings and entire video before updating the shot.

## Extend the system

The closed writing envelope carries text plus renderer-specific scene data. A local capability guide defines fields the planner can use. Each bridge has a data validator, an interpreter and a render path. Extend all three and update the guide, example, limits and visual tests together. New techniques belong in reviewed bridge code. The directed scene path does not run provider-supplied shell commands, arbitrary shader code or Python programs. Supplied legacy scene files and custom scripts are separate, trusted workflows.

Scene and planner inputs have size, depth, object and work limits. A rejected instruction should be narrowed, split across shots or implemented as an explicit renderer feature. Read the validation message before trying again. A model can still miss a creative intention. Review the proposed look, the actual footage and the cuts.
