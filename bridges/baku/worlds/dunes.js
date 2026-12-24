// A desert under a moon that is far too large.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: -0.1 });
s.sky({ sun: 9, turn: -62, clouds: 0.25, seed: 4, haze: 0.00028, dust: 1.6 });
await s.land({ kind: 'dunes', height: 16, scale: 95, seed: 3, turn: 0.5 });
s.moon({ size: 24, up: 13, turn: 9 });
s.fly([[0, 0, 3], [6, 45, 5], [2, 95, 4]], { above: true, look: [[8, 90, 6], [14, 180, 12]], lens: 24 });
s.lens({ bloom: 0.2, threshold: 1.8 });
return s.done();
