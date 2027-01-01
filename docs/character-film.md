# Direct a character film

Start an empty project and choose **Try the 3-shot Bloodshot demo**. Select **First splash**, then **Preview shot**. The scout jumps when the fountain starts. Choose **Acting**, move to the second key, change **Jump** to **Bow** and preview again.

Use **Film** on the left to add a shot. The first one comes with a character, set and camera. Subsequent shots start from the previous Film shot at the cut, even after a cutaway. The new keys belong to the new shot. Editing the earlier action later leaves those keys alone.

- **Acting** lets you cast a new or existing character and direct its pose, face, position and turn. Changes to a character’s design apply across shots. Each actor gets a separate track.
- **Camera** offers wide, medium and close framing. **Follow actor** replaces the camera path with editable keys based on the selected actor’s positions. Adjust a key to change the angle, lens, focus or aperture.
- **Effects** places water, sparks, fire and snow in the set. Give a splash a delayed start or a different seed. Active effects carry their elapsed time into the next shot.
- **Set** changes the light, floor, sky and props wherever the set appears. Use **Copy set for this shot** to make a local variation.

The bundled renderer runs locally. You can preview and render these shots without a provider account, model download or compiler. Run `crimson doctor` and look for Bloodshot if the preview is unavailable. See [desktop support and drivers](platform-parity.md#local-film-rendering) for differences between builds. To author geometry and motion in Blood, see [custom film source](film-code.md).

## From a terminal

```sh
crimson init Courtyard --id courtyard --empty --fps 24 --size 1280x720
crimson film courtyard --demo
crimson preview-film courtyard
crimson film courtyard > courtyard.json
```

Edit the JSON and apply it with `crimson film courtyard --apply courtyard.json`. Use `crimson film courtyard --add` to continue from the last Film shot. Run `crimson render courtyard --budget 0` for a finished silent movie in this example. Add sound, titles and other clips on the normal timeline.

The matching MCP tool is `crimson_film`. Supply `project_id` and an `action` of `read`, `demo`, `add`, `apply`, `motion_presets`, `motion_apply`, `motion_bake`, `motion_check`, `motion_export`, or `motion_import`. Use `--motion-list`, `--motion-apply`, `--motion-bake`, `--motion-check`, `--motion-export` (`.bvh` or 51-joint Ajian `.json`), and `--motion-import` from the CLI. Reading returns the sequence including defaults. Use `crimson_scene` with a `patch` under `film` for a single track edit. Render with `crimson_make_clip` or `crimson_preview_film`.

## A small sequence

```json
{
  "sets": [{"id":"stage","sky":"#143246","floor":"#314759","key":"#FFDB9D"}],
  "actors": [{"id":"Sol","style":"robot","color":"#68C6CD","accent":"#DE833E"}],
  "shots": [{
    "id":"greeting","name":"A wave","duration_ms":2500,"samples":8,
    "film": {
      "set":"stage",
      "actors":[{"id":"Sol","keys":[
        {"t":0,"at":[-0.7,0,0],"pose":"walk","yaw":65},
        {"t":0.6,"at":[0,0,0],"pose":"wave","face":"happy"},
        {"t":1,"at":[0,0,0],"pose":"idle","face":"happy"}
      ]}],
      "camera":[{"t":0,"eye":[1,1.4,6]},{"t":1,"eye":[0,1.1,4.5]}],
      "effects":[{"kind":"snow","at":[0,3,0],"size":2.5,"color":"#D9F4FF","count":64}]
    }
  }]
}
```

Apply adds new IDs and replaces the supplied definitions for matching IDs. Omit unrelated definitions. Omitted fields in a supplied definition use their defaults. Existing shots keep their timeline positions, attached takes and trims. A film sequence transfers direction, not project media or timeline edits. Use a Crimson document for the full project. A rejected sequence leaves the saved project unchanged.

## Controls and limits

Positions are XYZ triples within ±100, with Y up. At zero yaw a character faces +Z and stands about 1.6 units tall. An actor’s origin is between its feet. Props are centered. Angles are degrees. Colors use six-digit hex. IDs are unique within each library and can use up to 64 UTF-8 bytes.

| Part | Fields |
| --- | --- |
| Set | `id`, `sky`, `floor`, `key`, `power` (0.1–10), `props` (up to 64) |
| Prop | `shape` (box, sphere, cylinder or arch), `at`, `size` (full XYZ dimensions 0.01–100), `color`, `metal` (0–1), `yaw` (±720) |
| Character | `id`, `style` (human, scout, sprout or robot), `color`, `accent`, `scale` (0.1–5) |
| Shot | `id`, `name`, `duration_ms` (up to 60,000 including trims), `samples` (1–64), `film` |
| Film | `set` ID, `actors` (up to 8 tracks with an `id`, `keys`, and optional `motion` controller), `camera`, `effects` (up to 8), `offset` (actor clock in seconds, 0–3600) |
| Starting motion | `preset` (`walk_cycle`, `coordinated_run`, `sprint_turn`, `turn_and_wave`, `dialogue_explain`, `lift_and_hold`, `stair_climb`, `stair_descent`, `vault_leap`, `sit_and_look`, `duck_walk`, `hero_celebrate`), `speed` (0.2–6 m/s), `turn` (±360°), `seed` (0–65535), `intensity` (0.1–2), `events` (up to 24 timed beats) |
| Acting key | `t`, `at`, `yaw`, `pose` (idle, walk, run, jump, crouch, sit, wave, point, reach, lift, bow or cheer), `weight` (0–1), `face` (calm, happy, surprised or blink) |
| Camera key | `t`, `eye`, `aim`, `lens` (12–180 mm), `focus` (0 for automatic or up to 200 units), `aperture` (0 for pinhole or f/1–32) |
| Effect | `kind` (sparks, fire, snow, fountain or pool), `at`, `color`, `size` (0.05–10), `speed` (0.1–4), `start`, `end`, `age` (elapsed seconds, 0–3600), `count` (1–128), `seed` (0–65535) |

Time runs from 0 to 1 over the original shot. The editor shows percentages. Start each track at 0 and use up to 64 keys in increasing order. Positions ease between keys and hold after the last. Place a jump key at the apex. For a walking character, change its position across keys. A single walk pose animates in place. Keep the camera away from its aim and avoid looking vertically down or up. A cut during a gesture samples the position and uses the nearest named pose and expression.

Each project has room for 128 actors and 128 sets. Each shot allows 384 particles in total and up to 48 KiB of resolved data. The pool animates a wave surface, and fountain drops follow ballistic arcs. These controls do not model arbitrary fluid volumes or collisions with unrelated props. For a custom simulation use [film-code](film-code.md).
