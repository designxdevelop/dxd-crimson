// A dusk sea and a stone gate as tall as a house. The next clip plays behind it, and the camera flies through.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: -0.15, contrast: 1.2 });
s.sky({ sun: 3.6, turn: -22, clouds: 0.7, seed: 9, haze: 0.0008, dust: 1.4 });
const G = 118; // where the gate stands
const [W, H] = [13, 27];
await s.stone('Stone left', [6, 6.5, H + 16], [-W / 2 - 3, G, (H + 16) / 2 - 15.5], { seed: 1, wear: 0.6 });
await s.stone('Stone right', [6, 6.5, H + 16], [W / 2 + 3, G, (H + 16) / 2 - 15.5], { seed: 2, wear: 0.6 });
await s.stone('Beam', [W + 15, 7.2, 5.4], [0, G, H + 3], { seed: 3, wear: 0.6 });
// Rocks around its foot, and some on the way: they pass close by, so you feel how large all this is.
const rocks = [[-15.5, G - 5, 7, 8, 7], [14.5, G - 7, 6, 5, 5], [18, G + 3, 9, 8, 9], [-21, G + 8, 8, 9, 6], [9.5, 78, 4.5, 6, 4], [-19, 58, 6, 5, 5], [4.6, 33, 2.6, 3.4, 2.4]];
let i = 10;
for (const [x, y, w, d, h] of rocks) await s.stone('Rock', [w, d, h], [x, y, h * 0.02], { seed: ++i, wear: 1.5, round: 0.8, turn: i, step: 0.13 });
await s.sea({ swell: 1.4, wind: 10, foam: 0.12, along: G });
s.opening('Way through', { width: W + 2, height: H + 3, at: [0, G + 2.6, H / 2] });
s.birds({ count: 26, from: [-34, G - 22, 25], to: [38, G - 4, 36], spread: 18 });
s.fly([[-13, -4, 2.8], [-7, 34, 2.1], [-1.5, 78, 2.2], [0, G + 1.7, 2.7]], { look: [[1, 90, 13], [1, G, 10], [0, G + 24, 3.5], [0, G + 52, -1.6]], pace: [1.35, 0.4], lens: 24, shake: 0.6 });
s.lens({ bloom: 0.25, threshold: 1.6, fringe: 0.004 });
return s.done();
