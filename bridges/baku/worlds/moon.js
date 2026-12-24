// A still lake at dusk, and over the peaks a moon that is broken. A small light flies up into it.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0, contrast: 1.2 });
s.sky({ sun: 3, turn: -84, clouds: 0.35, seed: 2, haze: 0.00005, dust: 1.2 });
await s.land({ kind: 'peaks', seed: 1, snow: 0.6, lake: 95, along: 160 });
await s.sea({ swell: 0.025, wind: 2, foam: 0, along: 200, color: '#04131a', crest: '#163a40' });
s.moon({ size: 31, up: 19.5, turn: 0, color: '#d9ccb6', broken: 0.6, wakes: [0.4, 0.95] });
s.spark([[1.4, 22, 2.6], [6, 120, 24], [15, 520, 165], [-8, 1500, 545]], { during: [0, 0.42], size: 0.16, rush: 2.2 });
s.fly([[0, 0, 1.7], [s.valley(60) * 0.4, 45, 2.1], [s.valley(120) * 0.4, 90, 2.4]], { look: [[0, 1500, 150], [0, 1500, 230]], lens: 18, pace: [1.4, 0.5] });
s.lens({ bloom: 0.4, threshold: 1.4 });
return s.done();
