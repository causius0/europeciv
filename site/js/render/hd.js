// High-resolution drawing lattice (data/world_hd.json, built by tools/build_hd.py).
// The statistics stay on the 25 km world.json grid; this lattice (r = 25/3 km, 34,000 pointy-top hexes) only
// decides what the map LOOKS like: true coastline, lakes, hillshaded relief, province borders, terrain art.
// Every fine cell carries `parent`, the 25 km cell whose numbers it shows.

export const KIND = { SEA: 0, LAKE: 1, LAND: 2, FOREIGN: 3 };

let HD = null;

export function setHD(hd, worldData) {
  const g = hd.grid;
  const r = g.r, pw = Math.sqrt(3) * r, ph = 1.5 * r;
  HD = {
    raw: hd, r, pw, ph, cols: g.cols, rows: g.rows, n: g.cols * g.rows,
    kind: Uint8Array.from(hd.kind), elev: Int16Array.from(hd.elev), emax: Int16Array.from(hd.emax),
    relief: Uint8Array.from(hd.relief), cover: Uint8Array.from(hd.cover),
    owner: Int16Array.from(hd.owner), parent: Int32Array.from(hd.parent),
    proj: hd.proj,
    regionOf: worldData.counties.map(c => c.reg), countryOf: worldData.counties.map(c => c.country),
  };
  HD.cx = new Float32Array(HD.n); HD.cy = new Float32Array(HD.n);
  for (let i = 0; i < HD.n; i++) {
    const row = (i / HD.cols) | 0, col = i % HD.cols;
    HD.cx[i] = col * pw + (row & 1 ? pw / 2 : 0);
    HD.cy[i] = row * ph;
  }
  HD.nb = new Int32Array(HD.n * 6);
  for (let i = 0; i < HD.n; i++) {
    const row = (i / HD.cols) | 0, col = i % HD.cols, odd = row & 1;
    // edge k joins corner k and k+1 (corners at -30° + 60°k, y down): E, SE, SW, W, NW, NE
    const d = odd
      ? [[0, 1], [1, 1], [1, 0], [0, -1], [-1, 0], [-1, 1]]
      : [[0, 1], [1, 0], [1, -1], [0, -1], [-1, -1], [-1, 0]];
    for (let k = 0; k < 6; k++) {
      const r2 = row + d[k][0], c2 = col + d[k][1];
      HD.nb[i * 6 + k] = r2 >= 0 && r2 < HD.rows && c2 >= 0 && c2 < HD.cols ? r2 * HD.cols + c2 : -1;
    }
  }
  HD.corner = [];
  for (let k = 0; k < 6; k++) {
    const a = (60 * k - 30) * Math.PI / 180;
    HD.corner.push([Math.cos(a) * r, Math.sin(a) * r]);
  }
  computeHillshade();
  HD.members = null;
  return HD;
}

export function hd() { return HD; }

/** lon/lat → map km */
export function project(lon, lat) {
  const p = HD.proj;
  return [(lon - p.lon0) * p.kx + p.dx, (p.lat0 - lat) * p.ky + p.dy];
}

/** fine cell under a map point (km), or -1 */
export function hdAt(x, y) {
  if (!HD) return -1;
  const rowF = y / HD.ph;
  let best = -1, bd = Infinity;
  for (let row = Math.floor(rowF) - 1; row <= Math.ceil(rowF) + 1; row++) {
    if (row < 0 || row >= HD.rows) continue;
    const colF = (x - (row & 1 ? HD.pw / 2 : 0)) / HD.pw;
    for (let col = Math.floor(colF) - 1; col <= Math.ceil(colF) + 1; col++) {
      if (col < 0 || col >= HD.cols) continue;
      const i = row * HD.cols + col;
      const d = (HD.cx[i] - x) ** 2 + (HD.cy[i] - y) ** 2;
      if (d < bd) { bd = d; best = i; }
    }
  }
  return bd <= HD.r * HD.r * 1.05 ? best : -1;
}

/** fine cells that show a given 25 km cell (for hover highlight), built lazily */
export function membersOf(parentIdx) {
  if (!HD.members) {
    HD.members = new Map();
    for (let i = 0; i < HD.n; i++) {
      if (HD.kind[i] !== KIND.LAND) continue;
      const p = HD.parent[i];
      if (!HD.members.has(p)) HD.members.set(p, []);
      HD.members.get(p).push(i);
    }
  }
  return HD.members.get(parentIdx) || [];
}

export function hexPathAt(ctx, x, y, f = 1) {
  const c = HD.corner;
  ctx.moveTo(x + c[0][0] * f, y + c[0][1] * f);
  for (let k = 1; k < 6; k++) ctx.lineTo(x + c[k][0] * f, y + c[k][1] * f);
  ctx.closePath();
}

// ---------------------------------------------------------------- colour
export function hash01(n, salt) {
  let x = (n | 0) ^ Math.imul(salt | 0, 0x9e3779b1);
  x = Math.imul(x ^ (x >>> 16), 0x45d9f3b);
  x = Math.imul(x ^ (x >>> 16), 0x45d9f3b);
  x ^= x >>> 16;
  return (x >>> 0) / 4294967296;
}

// cover → base rgb (Civ-like, warm and saturated)
const COVER = {
  1: [104, 142, 70],   // deciduous
  2: [62, 104, 64],    // conifer
  3: [86, 124, 66],    // mixed
  4: [168, 160, 98],   // olive groves & maquis
  5: [150, 172, 88],   // grassland
  6: [138, 168, 84],   // pasture
  7: [196, 184, 104],  // cropland
  8: [102, 140, 112],  // wetland
  9: [150, 140, 126],  // urban
  10: [150, 140, 128], // bare rock
  11: [232, 238, 244], // ice
};

function computeHillshade() {
  const n = HD.n, sh = new Float32Array(n);
  const e = HD.elev, nb = HD.nb;
  for (let i = 0; i < n; i++) {
    if (HD.kind[i] < KIND.LAND) { sh[i] = 0; continue; }
    const g = k => { const j = nb[i * 6 + k]; return j < 0 || HD.kind[j] < KIND.LAND ? Math.max(0, e[i]) : e[j]; };
    // light from the north-west: compare the NW/W/NE side with SE/E/SW
    const up = (g(4) * 2 + g(3) + g(5)) / 4, down = (g(1) * 2 + g(0) + g(2)) / 4;
    const slope = (up - down) / (HD.r * 1000) * 9; // vertical exaggeration
    sh[i] = Math.max(-0.42, Math.min(0.32, -slope));
  }
  HD.shade = sh;
}

const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const shadeRGB = (c, s) => s >= 0 ? mix(c, [255, 248, 226], s * 0.7) : mix(c, [22, 26, 34], -s);

/** terrain colour of a fine cell (no lens) */
export function terrainRGB(i) {
  const k = HD.kind[i];
  if (k === KIND.SEA) {
    const d = Math.max(0, -HD.elev[i]);
    const t = Math.min(1, Math.sqrt(d / 2600));
    let c = mix([52, 118, 160], [14, 44, 76], t);
    if (isCoastWater(i)) c = mix(c, [74, 150, 182], 0.45);
    return c;
  }
  if (k === KIND.LAKE) return [58, 130, 178];
  let c = COVER[HD.cover[i]] || COVER[7];
  // altitude tint: lowlands warmer, uplands cooler and darker
  const e = HD.elev[i];
  if (HD.cover[i] < 10) c = mix(c, [74, 86, 70], Math.min(0.3, Math.max(0, (e - 300) / 5000)));
  // per-cell variety
  const j = (hash01(i, 7) - 0.5) * 0.09;
  c = [c[0] * (1 + j), c[1] * (1 + j), c[2] * (1 + j * 0.6)];
  c = shadeRGB(c, HD.shade[i]);
  if (k === KIND.FOREIGN) c = mix(c, [88, 97, 109], 0.76);
  return c;
}

export function isCoastWater(i) {
  for (let k = 0; k < 6; k++) {
    const j = HD.nb[i * 6 + k];
    if (j >= 0 && HD.kind[j] >= KIND.LAND) return true;
  }
  return false;
}

export const css = c => `rgb(${c[0] | 0},${c[1] | 0},${c[2] | 0})`;
export { mix, shadeRGB };
