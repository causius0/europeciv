// World model: cities, resources by hex, lens scales. A lens has one scale for all three countries.

let W = null;      // world.json
let CITIES = [];
let RES = null;
let resByCell = null, byCell = new Map();
export const LENS_STATE = { id: null, def: null };

export function setWorld(world, cities, resources) {
  W = world; CITIES = cities; RES = resources; resByCell = null;
  byCell = new Map(cities.map(c => [c.cell, c]));
}

export function world() { return W; }
export function cities() { return CITIES; }

export const YIELD_META = [
  { id: "food", label: "Food", emoji: "🍞", color: "#f2c14e", unit: "jobs" },
  { id: "production", label: "Production", emoji: "⚒️", color: "#e0645e", unit: "jobs" },
  { id: "gold", label: "Gold", emoji: "🪙", color: "#ecd08e", unit: "€" },
  { id: "science", label: "Science", emoji: "🔬", color: "#7fb3d5", unit: "R&D staff" },
  { id: "culture", label: "Culture", emoji: "🎭", color: "#c98bc9", unit: "nights" },
];

function mix(a, b, t) {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}
function hexToRgb(h) {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function lensRampColors(def) {
  return (def && def.ramp ? def.ramp : ["#1b1035", "#fff3a8"]).map(hexToRgb);
}

let lensStops = null;
export function invalidateLens(def) {
  LENS_STATE.def = def;
  lensStops = def ? makeStops(def) : null;
}

function makeStops(def) {
  const vals = [];
  for (const v of def.values) if (v != null && isFinite(v)) vals.push(v);
  vals.sort((a, b) => a - b);
  let lo, hi, log = def.scale === "log";
  if (!vals.length) return null;
  if (log) {
    const pos = vals.filter(v => v > 0);
    lo = pos.length ? pos[Math.floor(pos.length * 0.02)] : 1;
    hi = pos.length ? pos[Math.floor(pos.length * 0.98)] : 10;
    if (!(hi > lo)) hi = lo * 100;
  } else if (def.diverging) {
    const mid = vals[Math.floor(vals.length / 2)];
    lo = vals[Math.floor(vals.length * 0.02)];
    hi = vals[Math.floor(vals.length * 0.98)];
    lo = Math.min(lo, -1e-6); hi = Math.max(hi, 1e-6);
    return { lo, hi, mid, log, diverging: true };
  } else {
    lo = vals[Math.floor(vals.length * 0.02)];
    hi = vals[Math.floor(vals.length * 0.98)];
  }
  if (!(hi > lo)) hi = lo + 1;
  return { lo, hi, log, diverging: false };
}

export function lensStats(def) {
  return lensStops;
}

function rampAt(stops, t) {
  const ramp = lensRampColors(LENS_STATE.def);
  const n = ramp.length - 1;
  const x = Math.max(0, Math.min(1, t)) * n;
  const i = Math.min(Math.floor(x), n - 1);
  const f = x - i;
  return mix(ramp[i], ramp[i + 1], f);
}

export function lensColor(v) {
  const s = lensStops;
  if (!s) return [128, 128, 128];
  let t;
  if (s.diverging) {
    const mid = s.mid;
    if (v >= mid) t = 0.5 + 0.5 * (v - mid) / Math.max(s.hi - mid, 1e-9);
    else t = 0.5 - 0.5 * (mid - v) / Math.max(mid - s.lo, 1e-9);
    // diverging: ramp from red side to green side via mid colour
    const ramp = lensRampColors(LENS_STATE.def);
    const n = ramp.length - 1;
    const x = Math.max(0, Math.min(1, t)) * n;
    const i = Math.min(Math.floor(x), n - 1);
    return mix(ramp[i], ramp[i + 1], x - i);
  }
  if (s.log) {
    const vv = Math.max(v, s.lo);
    t = (Math.log(vv) - Math.log(s.lo)) / (Math.log(s.hi) - Math.log(s.lo));
  } else {
    t = (v - s.lo) / (s.hi - s.lo);
  }
  return rampAt(s, t);
}

export function cellCity(idx) {
  return byCell.get(idx) || null;
}

export function resourcesAt(idx) {
  if (!RES) return [];
  if (!resByCell) {
    resByCell = new Map();
    for (const r of RES.items) {
      const l = resByCell.get(r.cell);
      l ? l.push(r) : resByCell.set(r.cell, [r]);
    }
    for (const l of resByCell.values()) l.sort((a, b) => (b.lm ? 1 : 0) - (a.lm ? 1 : 0) || b.sl - a.sl);
  }
  return resByCell.get(idx) || [];
}
