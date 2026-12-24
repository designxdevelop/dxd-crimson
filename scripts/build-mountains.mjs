// Makes bridges/baku/mountains.png, the height map behind land({ kind: 'peaks' }): node scripts/build-mountains.mjs bridges/baku/mountains.png
// Another SEED after it makes other mountains; then VALLEY in stage.js has to be the line "valley" this prints.
// Mountains the way they come to be: the land rises, rivers cut into it from the valley up (stream power, solved from
// the mouth to the source as in Braun & Willett 2013), and what gets too steep slides down. First coarse, then finer.
import { writeFileSync } from 'node:fs';
import { deflateSync, crc32 } from 'node:zlib';

const [out = 'mountains.png', seed = '2'] = process.argv.slice(2);
const SIDE = 20480; // metres, the valley runs from the bottom edge to its head
const TALL = 2600; // metres, white in the picture

const hash = (x, y, s) => {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(s + 1, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1103515245);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
const noise = (x, y, s) => {
  const [i, j] = [Math.floor(x), Math.floor(y)];
  const [u, v] = [x - i, y - j].map((t) => t * t * t * (t * (t * 6 - 15) + 10));
  const [a, b, c, d] = [hash(i, j, s), hash(i + 1, j, s), hash(i, j + 1, s), hash(i + 1, j + 1, s)];
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
};
const fbm = (x, y, s, octaves = 5) => {
  let [sum, amp, all] = [0, 1, 0];
  for (let o = 0; o < octaves; o++, amp *= 0.5, x = x * 2.03 + 17.1, y = y * 2.03 + 9.7) { sum += amp * noise(x, y, s + o); all += amp; }
  return sum / all;
};
const step = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

const S = Number(seed) * 100;
const HEAD = 14500; // where the valley ends, in metres from the bottom edge
const axis = (y) => SIDE / 2 + 620 * Math.sin(y / 1500 + S) * step(1500, 6000, y) + 500 * (fbm(y / 2600, 3.3, S + 50, 3) - 0.5);
const floor = (y) => 330 * (1 - 0.72 * step(5000, HEAD, y)) * (0.75 + 0.5 * noise(y / 900, 7.7, S + 60));

/** Fills every hollow up to where it spills over, so that all water finds a way out (Barnes 2014). */
function fill(h, n, low) {
  const N = n * n;
  const done = new Uint8Array(N);
  const heap = new Int32Array(N + 1);
  let size = 0;
  const push = (i) => {
    let c = ++size;
    for (; c > 1 && h[heap[c >> 1]] > h[i]; c >>= 1) heap[c] = heap[c >> 1];
    heap[c] = i;
    done[i] = 1;
  };
  const pop = () => {
    const top = heap[1];
    const last = heap[size--];
    let c = 1;
    for (let k; (k = c * 2) <= size; c = k) {
      if (k < size && h[heap[k + 1]] < h[heap[k]]) k++;
      if (h[heap[k]] >= h[last]) break;
      heap[c] = heap[k];
    }
    heap[c] = last;
    return top;
  };
  for (let i = 0; i < N; i++) if (low[i]) push(i);
  while (size) {
    const i = pop();
    const [x, y] = [i % n, (i / n) | 0];
    for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
      if (x + di < 0 || x + di >= n || y + dj < 0 || y + dj >= n) continue;
      const q = i + dj * n + di;
      if (done[q]) continue;
      if (h[q] <= h[i]) h[q] = h[i] + 0.02 + 0.02 * hash(x + di, y + dj, 5);
      push(q);
    }
  }
}

/** One round of rising, cutting and sliding on a map of n by n. */
function age(h, n, { up, soft, low }, k, m, wander) {
  fill(h, n, low);
  const dx = SIDE / n;
  const N = n * n;
  const to = new Int32Array(N);
  const run = new Float32Array(N);
  const count = new Int32Array(N + 1);
  for (let j = 0, i = 0; j < n; j++) for (let x = 0; x < n; x++, i++) {
    let [best, slope, far] = [i, 0, 1];
    if (!low[i]) for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) {
      if ((!di && !dj) || x + di < 0 || x + di >= n || j + dj < 0 || j + dj >= n) continue;
      const q = i + dj * n + di;
      const d = di && dj ? Math.SQRT2 : 1;
      const s = ((h[i] - h[q]) / d) * (1 + wander * (hash(x + di * 7, j + dj * 13, wander * 1000 + n) - 0.5));
      if (s > slope) { slope = s; best = q; far = d; }
    }
    to[i] = best;
    run[i] = far * dx;
    if (best !== i) count[best + 1]++;
  }
  for (let i = 0; i < N; i++) count[i + 1] += count[i];
  const from = new Int32Array(N);
  const at = count.slice();
  for (let i = 0; i < N; i++) if (to[i] !== i) from[at[to[i]]++] = i;
  const order = new Int32Array(N);
  let [filled, read] = [0, 0];
  for (let i = 0; i < N; i++) if (to[i] === i) order[filled++] = i;
  while (read < filled) { const i = order[read++]; for (let c = count[i]; c < count[i + 1]; c++) order[filled++] = from[c]; }
  const area = new Float32Array(N).fill(dx * dx);
  for (let o = N - 1; o >= 0; o--) { const i = order[o]; if (to[i] !== i) area[to[i]] += area[i]; }
  for (let o = 0; o < N; o++) {
    const i = order[o];
    if (low[i]) continue;
    const r = to[i];
    if (r === i) { h[i] += up[i]; continue; }
    const f = (k * soft[i] * (area[i] + 24000) ** m) / run[i];
    h[i] = Math.min((h[i] + up[i] + f * h[r]) / (1 + f), h[r] + 4 * run[i]);
  }
  return area;
}

/** What stands steeper than its rock can hold slides to all sides. */
function slide(h, n, steep, low, rounds) {
  const dx = SIDE / n;
  const ways = [[-1, -1], [0, -1], [1, -1], [-1, 0], [1, 0], [-1, 1], [0, 1], [1, 1]].map(([x, y]) => [y * n + x, Math.hypot(x, y) * dx]);
  const move = new Float32Array(n * n);
  for (let r = 0; r < rounds; r++) {
    move.fill(0);
    for (let j = 1; j < n - 1; j++) for (let i = j * n + 1; i < j * n + n - 1; i++) {
      let [sum, most] = [0, 0];
      for (const [d, far] of ways) { const over = h[i] - h[i + d] - steep[i] * far; if (over > 0) { sum += over; if (over > most) most = over; } }
      if (!sum) continue;
      const give = most * 0.4;
      move[i] -= give;
      for (const [d, far] of ways) { const over = h[i] - h[i + d] - steep[i] * far; if (over > 0) move[i + d] += (give * over) / sum; }
    }
    for (let i = 0; i < h.length; i++) if (!low[i]) h[i] += move[i];
  }
}

/** Rain: every drop runs down the slope, takes ground with it where it is fast and leaves it where it slows down. */
function rain(h, n, low, drops, bite) {
  const dx = SIDE / n;
  const brush = [];
  const R = 2.6;
  for (let y = -3; y <= 3; y++) for (let x = -3; x <= 3; x++) if (Math.hypot(x, y) < R) brush.push([y * n + x, R - Math.hypot(x, y)]);
  const all = brush.reduce((a, b) => a + b[1], 0);
  for (const b of brush) b[1] /= all;
  let state = 12345 + S;
  const any = () => { state = (Math.imul(state, 1664525) + 1013904223) >>> 0; return state / 4294967296; };
  for (let d = 0; d < drops; d++) {
    let [x, y, vx, vy, speed, water, load] = [4 + any() * (n - 9), 4 + any() * (n - 9), 0, 0, 1, 1, 0];
    for (let t = 0; t < 48; t++) {
      const [i, j] = [x | 0, y | 0];
      const [u, v, c] = [x - i, y - j, j * n + i];
      if (low[c]) break;
      const [a, b, e, f] = [h[c], h[c + 1], h[c + n], h[c + n + 1]];
      const gx = ((b - a) * (1 - v) + (f - e) * v) / dx;
      const gy = ((e - a) * (1 - u) + (f - b) * u) / dx;
      vx = vx * 0.12 - gx * 0.88;
      vy = vy * 0.12 - gy * 0.88;
      const len = Math.hypot(vx, vy);
      if (len < 1e-6) break;
      vx /= len; vy /= len;
      const was = a * (1 - u) * (1 - v) + b * u * (1 - v) + e * (1 - u) * v + f * u * v;
      x += vx; y += vy;
      if (x < 4 || y < 4 || x > n - 5 || y > n - 5) break;
      const [k, l] = [x | 0, y | 0];
      const [p, q, m] = [x - k, y - l, l * n + k];
      const drop = h[m] * (1 - p) * (1 - q) + h[m + 1] * p * (1 - q) + h[m + n] * (1 - p) * q + h[m + n + 1] * p * q - was;
      const can = Math.max(-drop, 0.15) * speed * water * 3;
      if (load > can || drop > 0) {
        const put = drop > 0 ? Math.min(drop, load) : (load - can) * 0.3;
        load -= put;
        h[c] += put * (1 - u) * (1 - v); h[c + 1] += put * u * (1 - v); h[c + n] += put * (1 - u) * v; h[c + n + 1] += put * u * v;
      } else {
        const take = Math.min((can - load) * bite, -drop * 0.6);
        load += take;
        for (const [o, w] of brush) h[c + o] -= take * w;
      }
      speed = Math.sqrt(Math.max(0, speed * speed - (drop / dx) * 3));
      water *= 0.975;
    }
  }
}

const fields = (n) => {
  const dx = SIDE / n;
  const [up, soft, steep] = [0, 1, 2].map(() => new Float32Array(n * n));
  const low = new Uint8Array(n * n);
  const bed = new Float32Array(n * n);
  for (let j = 0, i = 0; j < n; j++) for (let x = 0; x < n; x++, i++) {
    const [X, Y] = [(x + 0.5) * dx, (j + 0.5) * dx];
    const wild = (fbm(X / 700, Y / 700, S + 20, 4) - 0.5) * 420;
    const side = Math.abs(X - axis(Y)) + wild * 0.6;
    const beyond = Math.max(0, Y - HEAD);
    const away = Math.hypot(side, beyond * 1.4);
    const edge = x && j && x < n - 1 && j < n - 1 ? 0 : 1;
    low[i] = edge || (Y < HEAD && side < floor(Y)) ? 1 : 0;
    bed[i] = 0.011 * Math.min(Y, HEAD) + 14 * fbm(X / 260, Y / 260, S + 30, 4) + (edge ? 500 * step(500, 3000, side) : 0);
    const crown = 1.5 * Math.exp(-(((X - SIDE / 2 - 350) / 2300) ** 2) - ((Y - HEAD - 2600) / 2100) ** 2);
    up[i] = (0.32 + 0.9 * step(300, 3800, away)) * (0.45 + 1.1 * fbm(X / 3600, Y / 3600, S, 3)) + crown;
    soft[i] = 0.55 + 0.9 * fbm(X / 900, Y / 900, S + 10, 5);
    steep[i] = 0.7 + 1.5 * step(0.42, 0.68, fbm(X / 1300, Y / 1300, S + 40, 5)); // 35 degrees of scree up to 65 of bare rock
  }
  return { up, soft, steep, low, bed };
};

let [n, h, lift] = [128, null, 1];
for (const [size, rounds] of [[128, 130], [256, 60], [512, 34], [1024, 16]]) {
  const f = fields(size);
  const next = new Float64Array(size * size);
  for (let j = 0, i = 0; j < size; j++) for (let x = 0; x < size; x++, i++) {
    if (!h) { next[i] = f.bed[i] + 20 * hash(x, j, S); continue; }
    const [u, v] = [Math.min(n - 1.001, Math.max(0, (x + 0.5) / 2 - 0.5)), Math.min(n - 1.001, Math.max(0, (j + 0.5) / 2 - 0.5))];
    const [a, b] = [Math.floor(u), Math.floor(v)];
    const [p, q] = [u - a, v - b];
    next[i] = h[b * n + a] * (1 - p) * (1 - q) + h[b * n + a + 1] * p * (1 - q) + h[(b + 1) * n + a] * (1 - p) * q + h[(b + 1) * n + a + 1] * p * q + (hash(x, j, S + 5) - 0.5) * 0.12 * (SIDE / size);
  }
  [h, n] = [next, size];
  for (let i = 0; i < n * n; i++) if (f.low[i]) h[i] = f.bed[i];
  const up = f.up.slice();
  for (let r = 0; r < rounds; r++) {
    for (let i = 0; i < up.length; i++) up[i] = f.up[i] * lift;
    age(h, n, { ...f, up }, 0.035, 0.46, 0.25);
    slide(h, n, f.steep, f.low, size < 256 ? 4 : 3);
    if (size === 128 && r % 10 === 9) { // as high as wanted
      let top = 0;
      for (let i = 0; i < n * n; i++) top = Math.max(top, h[i]);
      const by = (TALL * 0.94) / top;
      lift *= by;
      for (let i = 0; i < n * n; i++) if (!f.low[i]) h[i] = f.bed[i] + (h[i] - f.bed[i]) * by;
    }
  }
  if (size > 256) { rain(h, n, f.low, n * n * 0.9, 0.16); slide(h, n, f.steep, f.low, 4); }
  let top = 0;
  for (const v of h) top = Math.max(top, v);
  console.log(size, 'highest', Math.round(top), 'lift', lift.toFixed(2));
}

let top = 0;
for (const v of h) top = Math.max(top, v);
for (let i = 0; i < h.length; i++) h[i] = Math.max(0, h[i]) * ((TALL * 0.99) / top);
// Where the middle of the valley lies, every 1000 m: for the camera.
console.log('valley', JSON.stringify(Array.from({ length: 16 }, (_, k) => Math.round(axis(k * 1000) - SIDE / 2))));
console.log('floor', JSON.stringify(Array.from({ length: 16 }, (_, k) => Math.round(h[Math.floor((k * 1000) / SIDE * n) * n + Math.floor(axis(k * 1000) / SIDE * n)]))));

const chunk = (type, data) => {
  const body = Buffer.concat([Buffer.from(type), data]);
  const [size, sum] = [Buffer.alloc(4), Buffer.alloc(4)];
  size.writeUInt32BE(data.length);
  sum.writeUInt32BE(crc32(body));
  return Buffer.concat([size, body, sum]);
};
const rows = Buffer.alloc(n * (1 + n * 2));
for (let j = 0, p = 0; j < n; j++) { // the picture's top row lies furthest away
  rows[p++] = 2; // each row as its difference to the one above: much smaller
  for (let x = 0; x < n; x++, p += 2) {
    const v = (r) => (r < 0 ? 0 : Math.round(Math.min(1, Math.max(0, h[(n - 1 - r) * n + x] / TALL)) * 65535));
    const [a, b] = [v(j), v(j - 1)];
    rows[p] = ((a >> 8) - (b >> 8)) & 255;
    rows[p + 1] = ((a & 255) - (b & 255)) & 255;
  }
}
const head = Buffer.alloc(13);
head.writeUInt32BE(n, 0);
head.writeUInt32BE(n, 4);
head[8] = 16;
writeFileSync(out, Buffer.concat([Buffer.from('89504e470d0a1a0a', 'hex'), chunk('IHDR', head), chunk('IDAT', deflateSync(rows, { level: 9 })), chunk('IEND', Buffer.alloc(0))]));
