// The words of the clip as stone letters in falling snow.
import { Stage } from './stage.js';

const s = new Stage(PARAMS, { exposure: 0 });
s.sky({ sun: 5, turn: -140, clouds: 0.6, seed: 3, haze: 0.0012, dust: 1.2 });
await s.land({ kind: 'dunes', height: 7, scale: 70, seed: 8, color: '#e8edf2' });
s.letters(PARAMS.headline || 'NOWHERE', { height: 9, depth: 2.4, at: [0, 62, 1], look: 'stone' });
s.slab('Slab', [3, 0.6, 12], [-16, 40, 6], { look: 'black', turn: 0.3 });
s.drift({ kind: 'snow', along: 60 });
s.fly([[0, 0, 2], [2, 22, 2.4]], { above: true, look: [0, 60, 6], lens: 28 });
s.lens({});
return s.done();
