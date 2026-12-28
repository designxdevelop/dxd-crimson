# BloodGrip

**Camera moves with weight, for [Bloodshot](https://github.com/anomalyco/bloodshot).** Written in Blood, made for agents.

![The same run three times: nobody holds the camera, Bloodshot's handheld drift, BloodGrip](docs/run.gif)

*The same run three times. Left: nobody holds the camera. Middle: Bloodshot's handheld drift. Right: BloodGrip.*

You say where the camera stands, what it looks at and when. BloodGrip works out the move, puts a body on it and tells you in plain words what is wrong with it.

```blood
let shot = bloodgrip.Shot.on(.Shoulder)
shot.mark(-0.8, bloodgrip.v3(0.0, 1.55, 7.0), bloodgrip.v3(0.0, 1.4, 0.0))
shot.mark(3.4, bloodgrip.v3(0.9, 1.50, 2.2), bloodgrip.v3(0.0, 1.4, 0.0))
let take = shot.take(0.0, 6.0)?
```

- **Real hands.** Every step, breath and tremor is a recording of a real camera. The steps follow the ground the camera covers, so when it stops, so do they.
- **Fifteen supports**, from a shoulder to a crane to a racing drone, and each gives in its own way.
- **Six lens sets and a zoom**, with the focal lengths and the blur of real cinema lenses.
- **The camera can change hands** in the middle of a shot without a cut.
- **You can show the gear:** the operator, car, crane, drone or dolly, moving as the take says.
- **A checker reads the move for you.** An agent cannot see a jerk in a still. BloodGrip says where it is, what caused it and what fixes it.

## Get it

You need a [Bloodshot](https://github.com/anomalyco/bloodshot) source checkout after its `./scripts/bloodshot setup`, on a Mac or Linux. Films live inside that checkout, and so does BloodGrip. From its root:

```sh
git clone https://github.com/IchoTolotos/bloodgrip src/examples/studies/bloodgrip
```

That is all. Every film in the checkout can now call `bloodgrip.`, without an import.

**With an agent,** open it in your Bloodshot checkout and say:

```text
Clone https://github.com/IchoTolotos/bloodgrip into src/examples/studies/bloodgrip and read its README.
Then use it for the camera in my film: a shoulder camera follows her down the stairs and stops when she does.
```

**To see it work,** render one of its rehearsals. The first build takes a minute or two.

```sh
./scripts/bloodshot build bloodgrip
./target/bloodgrip --set take=shoulder --size 960x540 --scale 1 --backend ffmpeg -o target/shoulder.mp4
```

**To update,** run `git -C src/examples/studies/bloodgrip pull`, then `./scripts/bloodshot build <film>` for every film that uses it. Bloodshot does not notice by itself. **To remove it,** delete the folder.

If you work on Bloodshot itself, move the folder out before you run `./scripts/bloodshot check`: it counts public functions no film calls, and BloodGrip brings some.

Made for Blood 0.0.23. Tested with Bloodshot `b5452c9` (28 December 2026) on a Mac.

## Your first shot

[examples/first_shot.blood](examples/first_shot.blood) is a whole film to start from: a shoulder camera trails somebody round a corner, then a crane watches them leave. Copy it under your own name:

```sh
sed 's/first_shot/my_shot/g' src/examples/studies/bloodgrip/examples/first_shot.blood > src/examples/studies/my_shot.blood
./scripts/bloodshot build my_shot
./target/my_shot --size 960x540 --scale 1 --backend ffmpeg -o target/my_shot.mp4
```

In a film of your own there are three steps.

**1. Write the shot.** A mark says when, where the camera stands and what it looks at.

```blood
priv fn walk_in() -> bloodgrip.Take fails { bloodgrip.Error } {
    let face = bloodgrip.v3(0.0, 1.5, 0.0)
    let shot = bloodgrip.Shot.on(.Shoulder)
    shot.mark(-0.8, bloodgrip.v3(0.0, 1.55, 7.0), face)
    shot.mark(3.4, bloodgrip.v3(0.9, 1.50, 2.2), face)
    shot.pull(4.2, 5.0, bloodgrip.v3(-1.2, 1.4, -3.0))       // focus, on its own time
    shot.take(0.0, 6.0)?                                     // the part the film shows
}
```

**2. Make the take once, in `main`,** print its report and keep it in the painter. You cannot see motion in a still, so read the report before you render. Catch `bloodgrip.Error { detail }` next to `bloodshot.Error`.

```blood
let take = walk_in()?
std.sys.Stdio.eprintln(take.check(60.0).text())
```

**3. Use its camera in `draw`.**

```blood
let t = bloodshot.secs(sample.t_ns)
let aspect = stage.canvas.w / stage.canvas.h
stage.scene3d.begin_shutter(take.camera(t, aspect), take.camera(t + stage.shutter_s, aspect), trace)
```

**Units:** metres, seconds and degrees, all `f64`. The calls that return a Bloodshot camera take `f32` seconds. Y is up, the camera looks along -Z at pan 0. Positive pan turns right, so 90 looks along +X, and positive tilt looks up. Points carry straight over from a Bloodshot scene counted in metres (`bloodgrip.from_scene(p)`).

**Several shots:** write every shot's marks in film time, `shot.take(9.0, 15.0)`, keep a list of takes, pick the one on screen by `t` in `draw`, and list the cuts in `Scene.cuts`. Outside its own time a take stands still.

## How it works

1. **The path.** Your marks become one curve through space and time that starts, cruises and lands like something with mass.
2. **The head.** Aim, focus and lens run on their own times, so the head can lag the feet and focus can arrive late.
3. **The body.** The support answers the move. A shoulder leans into a stop, a crane bounces as it settles, a car dives on the brakes. Steps, breath and street are real recordings, played at the pace of the move.
4. **The report.** The finished take is measured 60 times a second against what that support can do. For its own takes, BloodGrip tries a fix and names it only if it works.

All of it happens once, in `shot.take`. After that a take only looks up the time, so scrubbing backwards and shutter samples always find the same camera.

## Choose what holds it

| Support | For | It gives by | Usual kg |
|---|---|---|---|
| `.Shoulder` | Following people, tension, being there | Breathing, footfalls, leaning into stops and turns | 9 |
| `.Hip` | Low, close, fast | The same with more sway | 9 |
| `.Stabilizer` | A Steadicam: long gliding follows and orbits | A slow float, hardly any step | 16 |
| `.Gimbal` | The same, light and modern | Level and quiet, only the walker's sway | 4 |
| `.Dolly` `.Slider` | A deliberate push or slide | A small nod on braking, faint track | 20, 6 |
| `.Crane` `.Jib` | Rising, revealing | Swinging on its arm, then bouncing as it settles | 20 |
| `.Head` | Pans from one spot | Drag, then a small catch | 20 |
| `.Drone` | Distance and height | A level lens, sliding on after braking, drifting 5 cm in a hover | 4 |
| `.Fpv` | Racing through gaps | Banks hard into every turn | 1 |
| `.Vehicle` | Car mounts | The street, nose down on the brakes | 20 |
| `.Pedestal` | Straight up or down | Almost nothing | 20 |
| `.Lock` `.Virtual` | Nothing should show | Nothing | |

## Choose the lens

A new shot has a 35 mm lens on 36 mm film at f/4: `shot.mm`, `shot.gate_mm`, `shot.stop` (0 keeps everything sharp). Any focal length works. On this film 18 is very wide, 24 wide, 35 natural and good for following people, 50 neutral, 85 a close-up, 135 distant and compressed.

A film looks like one film when it keeps to a few lenses. Take a set, and use it for every shot:

```blood
shot.lens(.Classic, 32.0)
```

| Set | For | Focal lengths | Film | Opens to | Lengths of the |
|---|---|---|---|---|---|
| `.Classic` | Drama, the all-round choice | 18, 25, 32, 40, 50, 75, 100 | Super 35 | 2 | [Cooke S4/i](https://cookeoptics.com/lens/s4-i-prime/) |
| `.Fast` | Night, very shallow focus | 18, 25, 35, 50, 65, 85 | Super 35 | 1.3 | [Zeiss Super Speed MK III](https://aimimage.com/product/rental/lenses/prime-lens/zeiss-superspeeds-lens-set/) |
| `.Vintage` | Shallow focus with a wide view | 18, 24, 35, 55, 85 | Full frame | 1.3, below 30 mm 1.5 | [Canon K35](https://no-drama.co.uk/product/canon-k35s-extended-set-tls-2/) |
| `.Large` | Big modern pictures, landscapes | 18, 25, 35, 47, 75, 125 | Large format | 1.8 | [ARRI Signature Primes](https://www.keslowcamera.com/gear/arri-signature-primes/) |
| `.Scope` | Widescreen with oval blur | 32, 40, 50, 75, 100, 135 | Super 35, squeezed 2x | 2.3 | [Cooke Anamorphic/i](https://www.keslowcamera.com/gear/cooke-anamorphic-primes/) |
| `.Sixteen` | Documentary, raw handheld | 9.5, 12, 16, 25, 50 | Super 16 | 1.3 | [Zeiss Super 16 Super Speeds](https://thecinelens.com/2026/11/12/tls-offers-zeiss-s16-rehousing/) |
| `.Zoom` | Zooming | 24 to 290 | Super 35 | 2.8 | [Angenieux Optimo](https://www.abelcine.com/rent/lenses-accessories/cine-lenses/angenieux-optimo-zoom-lenses) |

- **The film comes with the set,** so the same number frames tighter on a smaller one. A 32 on `.Classic` frames like a 46 on full frame. `bloodgrip.Lenses.Classic.like(50.0)` names the lens that frames most like a full-frame 50.
- **Depth of field follows.** At the same framing and stop, `.Sixteen` keeps far more sharp than `.Large`. `shot.stop` stays at 4 until you open it.
- **The blur has the lens's shape:** seven corners on `.Fast`, nearly round on `.Vintage`, upright ovals on `.Scope`. Bloodshot draws the ovals only when it traces on a Mac. `.Scope` is meant for a wide picture, 2.39:1.
- **The report says** when the set has no such length, when it does not open that far and when a lens that cannot zoom is asked to.
- The makers built more lengths than these. The sets do not imitate colour, flares or softness, and none of the makers has anything to do with BloodGrip.

## Recipes

### Paths

- **Push in or walk up:** two marks. It builds, cruises and lands.
- **A path:** three or more marks make one curve through all of them without stopping. Put marks where the picture changes, not every second. Space them in time as they are spaced in distance, or it speeds up and slows down. If the camera starts or stops during the shot, give that stretch 1.5 times the time.
- **Back the way it came:** the camera stops at that mark by itself, then returns.
- **Moving when we cut in, still moving when we cut out:** give the first mark a time before the take, the last one a time after it. A move that starts and stops inside the shot looks like a machine; the report says `move.ends`.
- **Stop and go on:** `shot.hold(until)`, then the next mark. The last mark needs no hold.
- **Position and aim apart:** `shot.stand(t, eye)` moves only the camera, `shot.look(t, point)` only the head.
- **Orbit:** any travelling support, `shot.arm = .Some(subject)`, and a mark at least every 120° round it.
- **Crane or jib:** `shot.arm = .Some(pivot)`. Put the pivot where the crane stands, behind the camera, with every mark on the same side of it. A jib's marks must all be equally far from the pivot. `pivot.add(bloodgrip.heading(pan, tilt).scale(2.4))` places one. The slower the landing, the less they bounce.

### Following, driving and flying

- **Walk behind somebody:** `shot.trail(0.0, 8.0, bloodgrip.v3(0.5, 0.05, 2.6)) { t => face_at(t) }` stays 2.6 m behind and 0.5 m to their right, and comes round about a second after they turn. If they turn right back or step backwards, it goes right round them; `follow` stays put. `face_at` is your own function of time, in `f64`. A negative `z` leads them from in front.
- **Keep to one side of them:** `shot.follow(..)` takes the same, but its offset is in scene axes and never turns.
  Both soften a sudden start or stop. Add no marks or turns inside that stretch. If it ends before the take does, the camera rolls to a stop. In narrow places check with `touches`.
- **Car mount:** `.Vehicle` with `trail`, or with `follow` if the car goes straight. It stays bolted on through hard braking. The street is an ordinary one: `operator.tremor = 0.4` for a smooth road or a stabilised car rig, `4` for crawling over cobbles.
- **Racing drone:** `.Fpv` with marks left and right of the gaps, 2.5 s apart or more for an easy weave, 2 s for a hard one. Let it look far ahead. Leave `roll` alone, it banks by itself.
- **Steadicam float:** `operator.breath` sets it. `0.4` is nearly a gimbal, `1` a calm operator, `1.6` as much as a real five-minute take floats.

### Turns and whips

- **Turn from one person to another:** `shot.pan(2.0, 3.6, point)`. Two `look`s would drag the aim through the empty space between them, or through the camera.
- **Whip:** `shot.whip(2.6, 3.2, point, bloodgrip.Landing {})`. It swings a hair past and settles for 0.5 s. Allow about 0.55 s for 60°, 0.85 s for 120° and 1.1 s for 180°. It turns the shorter way. If titles move along with it, set the film's `Scene.whips` to `take.scene_whips()`.
- **Whip, then move on:** `mark(0.0, here, a)`, `whip(1.5, 2.2, b, ..)`, `hold(4.6)`, `mark(9.0, there, b)`.

### Changing hands

Write one shot with all its marks, start it on the first support and say who takes over when: `shot.pass(11.3, .Vehicle)`, `shot.pass(18.7, .Crane)`. The path runs on, the body changes within half a second, and the report judges each stretch by what carries it there. A new one brings its usual weight; `shot.pass_to(bloodgrip.Pass { at_s: 22.6, support: .Fpv, over_s: 0.7, operator: .. })` says otherwise. Go up and down on a crane with three or more marks, because a shot that changes hands has no `arm`. A `.Head` or `.Lock` may only take over once the camera stands. Slow down before a slow support takes over: a drone at 14 m/s cannot be given to a crane.

### Focus, lens and timing

- **Focus** stays on what the camera looks at until the first `pull`, then on that point. A whip or a pan takes focus along. `shot.focus_on_aim(from, to)` hands it back. Pull a beat after the camera settles.
- `shot.zoom(from, to, mm)`, on a set only with `.Zoom`. `shot.roll(t, degrees)`: the horizon rolls between two `roll`s; positive drops the right edge.
- `shot.ease` is how much of a two-mark move goes into building up, 0.05 to 0.5. `shot.head_late_s = .Some(0.0)` lands head and feet together.

## How much body

`shot.operator` holds `shake` for everything, then `breath`, `steps`, `response` and `tremor`. Each runs from 0 to 4, with 1 as tuned.

- `kg = .Some(30.0)` is a heavy camera: it swings further and slower and trembles less. From a sixth of the usual to six times, but only 14 to 30 on a vehicle, 2.7 to 6 on a drone and 0.7 to 1.5 on a racing one.
- `manner = .Rough` for documentary and panic, on `.Shoulder` and `.Hip`: a small camera in both hands, exactly as recorded. The default `.Carried` is a film operator, about half as shaky.
- **Pace decides the shake.** A walk is 1.2 to 1.5 m/s, a jog 2.5, a run 4 to 5. A "run" between marks at 2.5 m/s looks like slow motion with a shaky hand, so space the marks: 4 s of running need 16 to 18 m. Put something close to the path, because things rushing past are what make it look fast.
- `step_m` is one stride, 0.70 m.
- `seed` is another take of the same move.
- **A phone:** `.Shoulder`, `mm = 26.0`, `stop = 0.0`, `kg = .Some(2.0)`, `manner = .Rough`.
- **A hit or an explosion** is Bloodshot's own: `take.camera(t, aspect).moved(hit.at(t.to_f64()))` with a `CameraImpulse`.

## Show the gear

For a shot from behind the scenes, `gear.blood` draws what carries a take: the operator, the Steadicam, the car, the crane, the drone, the dolly or the tripod, and the camera with its red lamp. It is never in the picture unless you draw it. The operator walks, runs and takes stairs like a person, and each foot lands on a step you feel in the shake. The car's wheels turn with the way it drives.

```blood
let gear = bloodgrip.Gear.build(mut geometry)?
gear.draw(mut stage.scene3d, take, t, t + stage.shutter_s.to_f64()) { p => 0.0 }   // the height of the ground under a point
```

Film it with a second take. In a shot that changes hands, each one stands where it gave the camera away. Never draw a take's gear in its own picture: the camera is inside it. To step out of the lens in the middle of a shot, use `draw_some` and leave out whoever has the camera until the view is half a metre away: `gear.draw_some(mut stage.scene3d, take, t, t1, ground) { k => k != has }`, counting from 0 in the order they get it. Move aside first and back second, so the housing never crosses the picture.

- **The ground:** give the real height of every step of a staircase, not a slope. The feet look for the treads.
- **People:** one picture shows up to six.
- **Footsteps for the sound:** `take.footsteps()` lists every one, with `at_s`, `left` and `running`. Put the sound of a shoe there and it lands on the shake.
- **More cars:** `gear.draw_car(mut stage.scene3d, open, close, bloodgrip.Traffic { tint: bloodshot.V3 { x: 0.4, y: 0.4, z: 0.4 }, from_m: a, to_m: b })` draws one that is not the camera car. `open` and `close` are where it stands when the shutter opens and closes, `from_m` and `to_m` how far it has driven by then, which turns the wheels. `lit: false` is a parked one.

## Read the report

```text
dolly 0.00 to 5.00 s at 60 fps. Fastest 5.13 m/s, 0.0°/s. The support cannot make this move.
FAULT 0.21 s  travel.acceleration 22.80 m/s², limit 4.50. Starts or brakes too hard. Put 2.8 s between the marks at 0.00 and 1.20 s instead of 1.20. Also travel.jolt, travel.kick, travel.speed.
```

- `FAULT`: this support could not do it. BloodGrip has tried the time it suggests, so do what each line says and check again. Or shorten the distance, or choose another support. Never raise a limit to hide it.
- `shake.` in front of a rule: the move is fine, the body on it is too strong.
- `LOOK`: allowed, but watch that moment. `kink` and `lurch` are abrupt changes, `dip` is a stop nobody asked for, `takes_back` is a pan that corrects itself, `path.straight` is a curve turning ruler-straight, `lens.jump` and `focus.jump` happen in one frame, `lens.length`, `lens.stop` and `lens.zoom` ask a set for what it cannot do, `arm.swing` is a pivot in the wrong place, `whip.cut` is a whip you cut into.
- `report.is_clean()` belongs in a test. `report.json()` is for scripts.

Two more questions the report cannot answer alone. Add what they find with `report.insert(..)`:

```blood
report.insert(take.touches([bloodgrip.Solid { centre: bloodgrip.v3(1.3, 1.5, 3.9), half: bloodgrip.v3(0.2, 1.5, 0.2) }], 0.2))
report.insert(take.keeps(0.0, 6.0, 16.0 / 9.0, 0.9) { t => face_at(t) })
```

`touches` finds walls and pillars the camera goes through or passes closer than 0.2 m. Solids count from 1. `keeps(from, to, aspect, edge)` finds when a face leaves the picture or goes soft: an `edge` of 1 is the edge of the frame, 0.9 leaves some air. It can be meant, so it is a `LOOK`. `take.frame(t, point, aspect)` gives one point's place in the picture, -1 to 1.

## Check a camera BloodGrip did not make

```blood
let how = bloodgrip.Inspection { to_s: 4.0, fps: 60.0 }
let report = bloodgrip.inspect("orbit", how) { t => bloodgrip.pose_of(my_camera(t.to_f32()), 1.0) }?
```

The second argument of `pose_of` is how many metres one scene unit is. `take.camera_in(t, aspect, unit)` and `take.bare_camera_in(t, aspect, unit)` do the same the other way round. `Inspection` also takes `limits: bloodgrip.Support.Dolly.limits()` and `whips`, the stretches that are meant to be fast (`bloodgrip.Stretch { from_s: 1.0, to_s: 1.5 }`). Inspect one take at a time: a cut reads as a jump.

## Before you call it done

1. The report has no `FAULT`, and you can say why each `LOOK` is meant.
2. `keeps` agrees that faces stay in frame at the end of every move.
3. Render a short low-resolution clip and watch it moving. Compare with `take.bare_camera(t, aspect)`, the same move with nobody holding it.

## The rehearsal film

A hall and a street. Inside: `take=shoulder`, `run`, `steadicam`, `gimbal`, `dolly`, `crane`, `jib`, `drone`, `whip`. Outside: `car`, `hover`, `fpv`. Compare hands on the same move with `hand=bloodgrip`, `hand=none` and `hand=bloodshot`, Bloodshot's own drift. Try `take=shoulder kg=30`, `shake=2`, `lens=scope` or another `seed`, each with its own `--set`.

## Layout

| | |
|---|---|
| [src/shot.blood](src/shot.blood) | What you write |
| [src/course.blood](src/course.blood), [src/take.blood](src/take.blood) | The path, the head, focus and lens |
| [src/hand.blood](src/hand.blood), [src/support.blood](src/support.blood) | The body and the fifteen supports |
| [src/lenses.blood](src/lenses.blood) | The lens sets |
| [src/recordings.blood](src/recordings.blood), [src/rides.blood](src/rides.blood), [src/tape.blood](src/tape.blood) | Real cameras in real hands, a real street and a real hover, and how they are played back |
| [src/check.blood](src/check.blood), [src/joins.blood](src/joins.blood) | What can be wrong with a move |
| [src/advice.blood](src/advice.blood), [src/report.blood](src/report.blood) | The advice, tested before it is given |
| [bloodshot](bloodshot) | The bridge to `Camera3D`, the visible gear, and the sets of the rehearsals |
| [main.blood](main.blood) | The rehearsal film, with twelve more moves to copy from |

`src` needs nothing but Blood's `std`. To test all of it, from the root of the Bloodshot checkout:

```sh
./scripts/bloodshot test src/examples/studies/bloodgrip
```

## Issues and pull requests

Both are welcome. If a move looks wrong, [open an issue](https://github.com/IchoTolotos/bloodgrip/issues) with the shot's code, its report and, if you can, a short clip. For a pull request, run the tests above first.

We use BloodGrip for our own films, so it also gets better with whatever we run into there.

## Where the numbers come from

The checker and the give of the shoulder and the hip come from a Blender camera kit made for a film. They match it to eight decimals, and the reference numbers are checked in. The shake comes from [real recordings](docs/recordings.md), and the tests hold it to their size, speed and irregularity. Cars, drones, gimbals and the Steadicam are [measured against real ones](docs/recordings.md) too. The dolly, slider, pedestal, jib and crane are tuned by eye. The limits are rehearsal limits for believable moves, not manufacturers' figures.

MIT licensed. The walking and running recordings are CC BY 4.0, from the [TUM-VIE dataset](https://cvg.cit.tum.de/data/datasets/visual-inertial-event-dataset): keep the credit in `src/recordings.blood` when you copy it. So is the hover in `src/rides.blood`, and the street next to it is MIT from [comma2k19](https://github.com/commaai/comma2k19): keep the credits there as well.
