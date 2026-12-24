// A flooded colonnade. At its end liquid metal hangs in the air over stairs that lead nowhere.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: -0.1 });
s.sky({ sun: 7, turn: 40, clouds: 0.5, seed: 6, haze: 0.0009, dust: 1.6 });
await s.sea({ swell: 0.05, wind: 2.5, foam: 0, along: 90, color: '#0b1a1c', crest: '#22484a' });
const spots = [];
for (let i = 0; i < 12; i++) spots.push([-7, 14 + i * 9, -1], [7, 14 + i * 9, -1]);
await s.columns(spots, { height: 17, radius: 1.1, broken: [3, 10] });
s.steps({ count: 22, width: 7, at: [0, 96, -0.4] });
s.liquid({ at: [0, 60, 7], size: 6, look: 'chrome' });
s.fly([[-1.5, 0, 1.7], [0.8, 26, 2.2], [0, 44, 2.6]], { look: [[0, 60, 6], [0, 60, 6.6]], lens: 24 });
s.lens({ bloom: 0.25, threshold: 1.6 });
return s.done();
