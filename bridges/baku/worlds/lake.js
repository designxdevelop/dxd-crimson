// A lake between mountains in the last sun. The camera glides low over the water.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0 });
s.sky({ sun: 17, turn: 118, clouds: 0.45, seed: 2, haze: 0.00005, dust: 0.8 });
await s.land({ kind: 'peaks', seed: 1, along: 300, lake: 95 });
await s.sea({ swell: 0.03, wind: 2, foam: 0, along: 200, color: '#04181a', crest: '#1a4a48' });
s.birds({ count: 14, from: [-20, 70, 9], to: [34, 130, 16], spread: 12 });
s.fly([[0, 0, 2.2], [s.valley(60) + 4, 60, 3.4], [s.valley(130), 130, 7]], { look: [[0, 3000, 260], [s.valley(6000) * 0.5, 6000, 620]], lens: 24 });
s.lens({ bloom: 0.2, threshold: 1.8 });
return s.done();
