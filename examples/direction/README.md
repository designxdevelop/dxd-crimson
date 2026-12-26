# Local storyboard tests

## Tideline

Replay one text-to-storyboard response through the development build without calling a writing provider or downloading a web page. The [brief](tideline/brief.txt) asks for a 12-second location ad. The [website excerpt](tideline/source.txt) contains the product notes. The [writer’s reply](tideline/reply.json) builds two views of a shared coast followed by a Bloodshot product shot. The brief requests silence. All 288 frames are local. This particular project requires Baku, Apple silicon with the Bloodshot build, FFmpeg, Node and `jq` for the commands below.

Run from the repository root with a new project ID. The exported writing request contains the actual prompt and a revision identifier. The identifier must match the current project when importing the answer.

```sh
folder="$PWD/examples/direction/tideline"
crimson init Tideline --id tideline --fps 24 --empty --brief "$(cat "$folder/brief.txt")"
crimson direction tideline --local --review 2
key=$(crimson plan tideline --local --site-text "$folder/source.txt" --target 12 --request | jq -er .source)
crimson plan tideline --local --site-text "$folder/source.txt" --target 12 \
  --response "$folder/reply.json" --source "$key"
crimson render tideline --dry-run --budget 0
crimson preview-film tideline
```

Check the coast, the wind moving the fennel and the edges of the bottle throughout its move. The local preview is meant for timing. Fine stone relief, highlights and focus need a higher sample count. To render the full-size edit and copy the document to an unused destination, run the following commands. The printed render estimate concerns media purchases. It does not include local time or electricity.

```sh
crimson render tideline --budget 0
crimson copy tideline --document "$PWD/Tideline.crimson"
```

The [validation notes](../../docs/local-render-validation.md) distinguish measured motion and framing checks from subjective image review.

### Review one moving shot

The first version's flower tips looked like dark beads against the water. A [request for more natural flowers and wind](tideline/revision.txt) and three actual take frames went to an offline writer. The [saved revision](tideline/review.json) changes the flower geometry, material response and secondary motion while keeping the world, camera, timing and main gust. The following replay uses the same edit as above. It needs no keys.

```sh
folder="$PWD/examples/direction/tideline"
crimson cinemify tideline --shot shot-02 --change "$(cat "$folder/revision.txt")" \
  --request --review-frames > request.json
crimson cinemify tideline --shot shot-02 --response "$folder/review.json" \
  --source "$(jq -er .source request.json)" > changes.json
# Read changes.json before accepting.
crimson cinemify tideline --apply changes.json --only-here
crimson render tideline --dry-run --preview --budget 0
crimson preview-film tideline
```

The request file now contains images. Keep it private. The revision is specific to the original scene. On your own projects, have your writer review the images and generate a matching reply. For a full-quality movie, choose Final and render after previewing the change.

### Refine just the rocks

The [shore note](tideline/shore.txt) requests detail on two rocks in the wide shot. The [review reply](tideline/shore.json) was written from three frames and the set supplied by Crimson. It reuses the geometry, varies roughness in crevices and combines distinct salt and waterline finishes. This test works after the flower edit or on the original plan.

```sh
crimson cinemify tideline --shot shot-01 --change "$(cat "$folder/shore.txt")" \
  --request --review-frames > shore-request.json
crimson cinemify tideline --shot shot-01 --response "$folder/shore.json" \
  --source "$(jq -er .source shore-request.json)" > shore-changes.json
# Check the proposed materials, then isolate the change to the wide shot.
crimson cinemify tideline --apply shore-changes.json --only-here
crimson render tideline --preview --dry-run --budget 0
crimson preview-film tideline
```

The two requests with `--review-frames` need already-rendered clips. To test just the proposals on a fresh plan, omit that flag. An offline replay is still local, and no new writer will see the pictures.

## Earlier test projects

The four projects below use explicit scene files. All start at **1920 × 1080, 24 fps** with local rendering enabled. Some exercise the legacy standalone Blender adapter. Creating them makes no model request.

| Film | Timeline | What to watch |
| --- | --- | --- |
| **Afterlight** | 10 shots · 552 frames · 23 s | Light passes through ink, paper, sunlight and glass. The pendulum carries its swing through a cut between two cameras. |
| **Murmuration** | 2 shots · 92 frames | A flock of folded copper leaves rises from an ink floor. The cut moves closer to the one leaf that stays behind. |
| **Glasswing** | 3 shots · 138 frames · 5.75 s | A stained-glass moth opens like a rose window. The hinge, wing lighting and heartbeat cross two edits. |
| **Autumn** | 2 shots · 96 frames · 4 s | A thread ball bounces across a lake. Cut from 54 mm to 73 mm in the middle of the arc. |

## Create the projects

Run from the repository root with Python 3 and a current Crimson build. The script uses `CRIMSON_BIN` if set, otherwise the local `bin/crimson` build, then `crimson` on your PATH. It needs no Python packages.

```sh
work="$HOME/Movies/Crimson studies"
python3 examples/direction/make_film.py afterlight --workspace "$work"
python3 examples/direction/make_film.py murmuration --workspace "$work"
python3 examples/direction/make_film.py glasswing --workspace "$work"
python3 examples/direction/make_film.py autumn --workspace "$work"
./bin/crimson studio --workspace "$work" --open
```

Each project lives under `$work/projects/<film>`. The script uses `init --empty`, `direction --file` and `shot add --scene` in a temporary workspace. It moves the completed project into place after validation and refuses to overwrite an existing project. The new project owns its scene data. Edits leave the examples intact.

## Render locally with a zero budget

**Draft** starts with a 640-pixel long edge, 8 fps and review off. The project’s timeline retains its full frame rate. To render, install FFmpeg and [Blender with Cycles](../../docs/blender-scenes.md). Afterlight also uses [Baku](../../docs/baku-scenes.md) and the [Bloodshot Metal renderer](../../bridges/bloodshot/README.md) on Apple silicon. Murmuration, Autumn and Glasswing only need Blender and FFmpeg.

```sh
./bin/crimson render murmuration --workspace "$work" --budget 0
./bin/crimson render afterlight --workspace "$work" --budget 0
./bin/crimson render glasswing --workspace "$work" --budget 0
./bin/crimson render autumn --workspace "$work" --budget 0
```

For a single camera, add `--shot single` to the Murmuration command. Without `--shot`, Crimson renders missing or changed shots and assembles the film. All four films are silent.

### Original render settings

Afterlight uses 20 samples and one inspection pass. Autumn uses 32 samples with inspection. Murmuration and Glasswing use Final at 96 Cycles samples, with up to two review passes. Refinement depends on the scene’s opt-in controls.

To **keep edits to a draft**, switch the existing projects to these profiles, then repeat the zero-budget renders above.

```sh
./bin/crimson direction afterlight --workspace "$work" --quality custom --long-edge 1920 --fps 24 --samples 20 --review 1
./bin/crimson direction murmuration --workspace "$work" --quality final --review 2
./bin/crimson direction glasswing --workspace "$work" --quality final --review 2
./bin/crimson direction autumn --workspace "$work" --quality custom --long-edge 1920 --fps 24 --samples 32 --review 1
```

To **start fresh at full quality**, pass `--master` when creating the projects. It sets quality and review without rendering. Use `--workspace "$masters"` in the render commands for this second workspace.

```sh
masters="$HOME/Movies/Crimson masters"
python3 examples/direction/make_film.py afterlight --workspace "$masters" --master
python3 examples/direction/make_film.py murmuration --workspace "$masters" --master
python3 examples/direction/make_film.py glasswing --workspace "$masters" --master
python3 examples/direction/make_film.py autumn --workspace "$masters" --master
```

## Inspect a cut

Afterlight shares the [atrium](blender/atrium.json) between [swing](blender/swing.json) and [return](blender/return.json). The second camera starts with the pivot already rotated 13 degrees. Compare the short list of authored changes with the resolved scene.

```sh
./bin/crimson scene afterlight return --workspace "$work" --delta
./bin/crimson scene afterlight return --workspace "$work"
```

Murmuration’s [direction and press room](copper/direction.json) supply the base for [the wide shot](copper/flock.json) and [the close-up](copper/single.json). Both keep the original prompts and carry the two shot treatments as editable direction notes. Each visible leaf has a stable ID so the second shot can start from its last pose, even if rendered first.

Glasswing started with a text brief and three actions. The writing model returned the [conservatory](glasswing/direction.json) and three views. A review of the [first shot](glasswing/stir.json) changed the poured glass and added a cool reflection. A separate narrow light catches the eye. These adjustments carry through [the opening wings](glasswing/open.json) and [the takeoff](glasswing/rise.json). The camera deliberately crops the first wing. Its inspection warning is useful and automatic reframing stays off.

Autumn’s [paper landscape](blender/kinetic.json) stores the ball, the leaves and their motion. The [second shot](blender/kinetic-close.json) contains just the camera. Render it first to see the set pick up at 1.5 seconds. The same velocities, spin and wind determine the entire trajectory.

Run `python3 tests/test_direction_examples.py` to check the profiles, continuity across the cuts and overwrite protection. These tests build projects without rendering footage. The [storyboard guide](../../docs/storyboard-direction.md) explains how to plan or revise your own film.
