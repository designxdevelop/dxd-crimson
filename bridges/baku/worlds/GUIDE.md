# Worlds

A world is a place the camera moves through in one take. You write it as a short program with Crimson's film set, Blender renders it like a photograph: real sky light, stone, water, sand, snow, haze. It is the expansive shot of a film: a horizon, something enormous, and one thing that cannot be.

```js
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0 });
s.sky({ … });
await s.land({ … });
// things
s.fly([[…], […]], { look: […] });
s.lens({ … });
return s.done();
```

`PARAMS` has width, height, fps, frames, headline, subheadline, primary_color, accent_color, bg_color and image_path (a picture of the clip, or empty). The length is set outside: never change it.

The program runs in a small, closed JavaScript: no import but `./stage.js`, no `Math.random` (give things another `seed`), no files, no network. A loop step costs a thousand times what you are used to, so a few hundred steps are the most.

## The space

Metres. x goes to the right, y away from the camera, z up. The camera starts near [0, 0, 2]. The ground and the water lie around z = 0. `turn` of a thing is in radians, counterclockwise from above; `turn` of the sun and the moon is in degrees, 0 straight ahead, 90 to the right, 180 behind the camera.

## The parts, in the order to call them

`await` stands where it is needed. Everything has defaults: give only what you want different.

- `s.sky({ sun: 6, turn: 0, clouds: 0.5, seed: 0, haze: 0.0006, dust: 1.2 })` sun: degrees over the horizon. 3 to 9 is gold and long shadows, 15 to 25 is clear morning, over 30 looks flat. haze: how much the distance fades, 0.00005 for mountains 10 km away, 0.0003 desert, 0.0008 sea, 0.0015 mist. dust: 0.8 clean and blue to 2 warm.
- `await s.land({ kind: 'dunes', height: 15, scale: 95, seed: 3, turn: 0.5, color: '#c08a52' })` dunes to the horizon. White (`#e8edf2`) with height 5 to 8 they are snow, grey they are ash.
- `await s.land({ kind: 'peaks', seed: 1, snow: 0.5, lake: 95, along: 300 })` a valley between mountains almost 3 km high. seed 1 to 4 are four different views. lake: metres of water that fill its floor, 0 for none: with a lake also call `sea` with swell 0.03, wind 2, foam 0 and along 200. The valley winds: `s.valley(y)` is the x of its middle, so fly along it.
- `await s.stone(name, [w, d, h], [x, y, z], { color: '#4b4641', wear: 0.35, seed: 1, turn: 0, round: 0.16, step: 0.16 })` a hewn block, z is its middle. wear 1.5 and round 0.8 make a boulder. step 0.16 is fine enough to pass close by; take 0.3 for what stays far away.
- `await s.columns([[x, y, z], …], { height: 16, radius: 1, color, broken: [3] })` columns, broken lists those that fell short.
- `s.steps({ count: 24, width: 8, at: [0, 20, 0], turn: 0 })` stairs that go up and away.
- `s.slab(name, [w, d, h], [x, y, z], { look: 'black', turn: 0 })` a perfectly smooth block.
- `s.letters('WORDS', { height: 9, depth: 2, at: [0, 60, 0], look: 'stone' })` words as tall as houses, at is the middle of their foot. Only when the clip has a headline, and then `PARAMS.headline`.
- `s.liquid({ at: [0, 30, 6], size: 5, look: 'chrome', seed: 1 })` a body of liquid hanging in the air that never keeps its shape.
- `s.screen({ width: 16, at: [0, 40, 0], turn: 0 })` a huge screen with the clip's own picture. Only when `PARAMS.image_path` is there.
- `await s.sea({ swell: 0.9, wind: 9, foam: 0.12, color: '#04161c', crest: '#1d6a6a', along: 90 })` the sea to the horizon, after the stones. Calm as a mirror: swell 0.03 to 0.05, wind 2, foam 0. along: how far the camera travels over it. Land and sea together only as a mountain lake.
- `s.opening(name, { width, height, at: [x, y, z] })` see "Into the next clip".
- `s.moon({ size: 16, up: 14, turn: 8, color: '#e2dccf', broken: 0, glow: '#ffc84a', wakes: [0, 0.8] })` a moon or planet, size in degrees: the real one has 0.5, 10 to 25 is a dream. broken: 0.6 splits it from the top down, with rocks adrift around it; during the part of the shot in wakes, light the colour of glow comes up in the chasm and runs out through its cracks. It has to stand clear of the clouds for that: up 18 or more.
- `s.spark([[x, y, z], …], { size: 0.2, during: [0, 0.6], color: '#ffc267', tail: 0.25, rush: 3 })` a small light that flies through points, slowly at first, with a thread of light behind it. It starts ahead of the camera and has to stay ahead of it. For whatever is let go, sent, or arrives.
- `s.drift({ kind: 'snow', along: 60 })` 'snow', 'sand', 'embers' or 'seeds' in the air.
- `s.birds({ count: 24, from: [-30, 90, 26], to: [40, 120, 34], spread: 16 })` a flock from one place to another during the shot. They give the size of things.
- `s.fly([[x, y, z], …], { look: [[x, y, z], …], lens: 24, pace: [1, 1], above: false, shake: 0.4 })` the camera's way through two to four points, and what it looks at, spread over the flight. With `above: true` all heights count from the ground: always use it over dunes. pace: speed at the start against speed at the end, [1.6, 0] comes to rest. lens: 18 to 24 wide, 35 calm, 50 and more flat and far.
- `s.lens({ bloom: 0.25, threshold: 1.6 })` always, after `fly`.

Looks for slab, letters and liquid: 'chrome', 'gold', 'glass', 'black', 'stone', 'light', or a colour such as '#8d0f1c'. `s.level(x, y)` is the height of the ground, to stand things on dunes: sink them by a metre.

## What makes it look real, and large

- One idea. A place, one thing in it that does not belong there, and nothing else. An empty world with one slab in it is stronger than ten things.
- Three distances: something small close to the camera's way that passes by (a rock, a column, a crest of sand), the subject in the middle, the horizon behind. Without the first one nothing seems to move.
- Low sun from the side or from ahead. turn -70 to -30 or 30 to 70 models everything; 0 makes silhouettes and a path of light on water; near 180 everything is evenly lit and dull, which only snow and screens can use.
- Low camera: 1.5 to 4 metres. It travels 5 to 20 metres a second: 25 to 100 metres in a shot of five seconds. Over mountains and seas it may be higher and faster. A slow one looks like a zoom into a picture.
- Look at the subject, but not dead in the middle all the time: let the gaze wander from one thing to the next.
- The subject has to fill a third of the picture's height at some moment. A thing 20 metres high fills it from about 60 metres away.
- Give the size away: birds, steps, a door, columns.
- Exposure between -0.3 and 0.2. Nothing may burn out but the sun.
- The camera never flies through things. Keep three metres from everything.

## From real to surreal

The light, the ground and the weather stay true, always. One thing breaks the rules: its size (a moon that fills a quarter of the sky, letters as tall as houses), its material (liquid metal in the air, a black slab without a scratch in a desert), its place (stairs in the open sea, a screen between dunes) or its behaviour (a gate with another day behind it). One. Say it with the same calm as the rest.

## Into the next clip

When the job says that this world opens into the next clip, the next clip is seen through an opening and the camera flies into it. Then the cut cannot be seen. Give the opening a frame that belongs there: two stones and a beam, a gap between columns, the inside of a ring of blocks. `s.opening('Way through', { width, height, at })`: at is its middle, it stands a little behind the middle of the frame, and is a metre or two larger than the hole on every side. The last point of `fly` lies two metres behind the front of the frame, in the middle of the hole at eye level, the last look far beyond it. The flight is steady: pace [1.3, 0.4]. The opening has to fill the picture in the last frame.

When the job says that the next clip carries on from this one, its film begins with your last frame. End on a frame that holds as a picture, with the subject whole and a place where something can happen, and come to rest: pace [1.6, 0].
