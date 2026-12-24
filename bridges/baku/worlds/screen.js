// The clip's picture on a huge screen between dunes.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: -0.1 });
s.sky({ sun: 5, turn: 150, clouds: 0.5, seed: 11, haze: 0.0004, dust: 1.5 });
await s.land({ kind: 'dunes', height: 9, scale: 80, seed: 5 });
s.screen({ width: 26, at: [0, 58, s.level(0, 58) - 1.5], turn: 0.25 });
s.fly([[-6, 0, 2.2], [2, 26, 3.4]], { above: true, look: [0, 58, 8], lens: 26 });
s.lens({ bloom: 0.25, threshold: 1.6 });
return s.done();
