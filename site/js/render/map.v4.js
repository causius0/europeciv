// Map renderer. Terrain, water, coast, borders and art are drawn from the fine lattice (render/hd.js,
// r = 8.3 km, 34,000 hexes); numbers come from the 25 km statistical grid through each fine cell's `parent`.
// Passes: 1 tiles (hillshaded terrain / lens colour) · 2 terrain art (LOD) · 3 coast foam + sand rim ·
// 4 lakes + rivers (vector, Natural Earth, true shapes) · 5 province / region / national / inner European borders · 6 resource badges at true
// lon/lat · 7 region labels · 8 city banners · vignette. main.js caches the result and only redraws the overlay on hover.
// Every badge drawn is recorded in window.__ICON_HITS, so each one answers to the mouse, on land and at sea.
import { hexLayout, cellCentre } from "../camera.js";
import { world, LENS_STATE, lensColor } from "../world.js";
import { hd, KIND, hexPathAt, terrainRGB, css, mix, shadeRGB, membersOf } from "./hd.js";
import { drawCellArt } from "./hdart.js";

const SERIF = '"Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif';
export const OCEAN_BG = "#0e2c4a";

const RESOURCE_EMOJI = {
  nuclear: "☢️", hydro: "💧", wind: "🌬️", solar: "☀️", geothermal: "♨️",
  refinery: "🛢️", steel: "🏭", mine: "⛏️", lng: "🔥",
  airport: "✈️", port: "⚓", military: "🎖️",
  hospital: "🏥", university: "🎓", stadium: "🏟️", ski: "🎿", museum: "🏛️",
  cathedral: "⛪", dam: "🌊", volcano: "🌋", wonder: "🏛️",
  castle: "🏰", palace: "🏛️", archaeology: "🏺", aqueduct: "🌊", theatre: "🎭",
  opera: "🎭", library: "📚", monastery: "⛪", synagogue: "✡️", lighthouse: "🗼",
  glacier: "🧊", mountain: "⛰️", island: "🏝️", waterfall: "💦", cave: "🕳️",
  observatory: "🔭", institute: "🔬", airbase: "🎖️", racetrack: "🏁", golf: "⛳",
  beach: "🏖️", roman_villa: "🏺", spa: "♨️", bridge: "🌉", lake: "🏞️", power: "⚡", cape: "🧭", marine: "🐠",
};


// ---------------------------------------------------------------- colour caches
let terrainCss = null, lensCss = null, lensKey = null;
export function tileColors() {
  const H = hd();
  if (!terrainCss) {
    terrainCss = new Array(H.n);
    for (let i = 0; i < H.n; i++) terrainCss[i] = css(terrainRGB(i));
  }
  const def = LENS_STATE.def;
  if (!def) return terrainCss;
  if (lensKey !== def.id) {
    lensCss = new Array(H.n);
    for (let i = 0; i < H.n; i++) {
      const k = H.kind[i];
      if (k === KIND.LAND) {
        const v = def.values[H.parent[i]];
        const base = v == null || !isFinite(v) ? [52, 60, 72] : lensColor(v);
        lensCss[i] = css(shadeRGB(base, H.shade[i] * 0.55));
      } else if (k === KIND.FOREIGN) {
        lensCss[i] = css(mix(terrainRGB(i), [24, 34, 48], 0.45));
      } else lensCss[i] = terrainCss[i];
    }
    lensKey = def.id;
  }
  return lensCss;
}

// ---------------------------------------------------------------- static layer
export function drawStatic(ctx, cam, opts = {}) {
  const H = hd();
  const w = world();
  const layout = hexLayout(w);
  const dpr = opts.dpr || 1;
  const s = cam.s, px = 1 / s;
  const Rpx = H.r * s;                 // fine-hex radius in css px
  const RpxC = layout.R * s;           // 25 km hex radius in css px (banners, labels)
  const lensActive = !!LENS_STATE.def;
  const colors = tileColors();

  ctx.save();
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.fillStyle = OCEAN_BG;
  ctx.fillRect(0, 0, ctx.canvas.width, ctx.canvas.height);
  ctx.scale(dpr, dpr);
  ctx.translate(opts.cssWidth / 2 - cam.cx * s, opts.cssHeight / 2 - cam.cy * s);
  ctx.scale(s, s);

  const vx0 = cam.cx - opts.cssWidth / 2 / s, vx1 = cam.cx + opts.cssWidth / 2 / s;
  const vy0 = cam.cy - opts.cssHeight / 2 / s, vy1 = cam.cy + opts.cssHeight / 2 / s;
  const r0 = Math.max(0, Math.floor(vy0 / H.ph) - 1), r1 = Math.min(H.rows - 1, Math.ceil(vy1 / H.ph) + 1);
  const c0 = Math.max(0, Math.floor(vx0 / H.pw) - 1), c1 = Math.min(H.cols - 1, Math.ceil(vx1 / H.pw) + 1);
  const vis = [];
  const inView = i => { const r = (i / H.cols) | 0, c = i % H.cols; return r >= r0 && r <= r1 && c >= c0 && c <= c1; };
  for (let row = r0; row <= r1; row++) for (let col = c0; col <= c1; col++) vis.push(row * H.cols + col);

  // ---- pass 1: tiles. Group by colour string to cut fillStyle switches; slight overdraw hides AA seams.
  const groups = new Map();
  for (const i of vis) {
    const c = colors[i];
    let g = groups.get(c);
    if (!g) groups.set(c, g = []);
    g.push(i);
  }
  const over = 1 + Math.min(0.08, 0.6 / Math.max(Rpx, 1));
  for (const [c, cells] of groups) {
    ctx.fillStyle = c;
    ctx.beginPath();
    for (const i of cells) hexPathAt(ctx, H.cx[i], H.cy[i], over);
    ctx.fill();
  }
  // faint hex grid on land (the "game board" feel) once hexes are big enough
  if (Rpx >= 7) {
    ctx.strokeStyle = lensActive ? "rgba(10,14,20,0.18)" : "rgba(40,48,30,0.13)";
    ctx.lineWidth = px;
    ctx.beginPath();
    for (const i of vis) if (H.kind[i] === KIND.LAND) hexPathAt(ctx, H.cx[i], H.cy[i], 1);
    ctx.stroke();
  }

  // ---- pass 2: terrain art
  if (!lensActive && !opts.skip?.glyphs && Rpx >= 5) {
    for (const i of vis) if (H.kind[i] === KIND.LAND) drawCellArt(ctx, i, Rpx, px);
  }

  // ---- pass 3: coastline (foam outside, sand rim inside), lake shores
  {
    const coast = new Path2D(), lake = new Path2D();
    const C = H.corner;
    for (const i of vis) {
      if (H.kind[i] < KIND.LAND) continue;
      for (let k = 0; k < 6; k++) {
        const j = H.nb[i * 6 + k];
        if (j < 0 || H.kind[j] >= KIND.LAND) continue;
        const a = C[k], b = C[(k + 1) % 6];
        const p = H.kind[j] === KIND.LAKE ? lake : coast;
        p.moveTo(H.cx[i] + a[0], H.cy[i] + a[1]);
        p.lineTo(H.cx[i] + b[0], H.cy[i] + b[1]);
      }
    }
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    if (Rpx >= 3) {
      ctx.strokeStyle = "rgba(196,232,244,0.22)";
      ctx.lineWidth = Math.min(H.r * 0.5, 7 * px);
      ctx.stroke(coast);
    }
    ctx.strokeStyle = "rgba(236,222,176,0.85)";
    ctx.lineWidth = Math.max(1.1 * px, Math.min(H.r * 0.12, 2.6 * px));
    ctx.stroke(coast);
    ctx.strokeStyle = "rgba(210,232,240,0.8)";
    ctx.lineWidth = 1.1 * px;
    ctx.stroke(lake);
  }

  // ---- pass 4a: lakes as true shapes (Garda, Maggiore, Como, Iseo, Trasimeno... are narrower than a fine hex)
  if (w.lakes && !opts.skip?.rivers && !lensActive) {
    const path = new Path2D();
    for (const lk of w.lakes) {
      for (const r of lk.rings) {
        for (let i = 0; i < r.length; i += 2) i ? path.lineTo(r[i], r[i + 1]) : path.moveTo(r[i], r[i + 1]);
        path.closePath();
      }
    }
    ctx.fillStyle = "rgb(58,130,178)";
    ctx.fill(path, "evenodd");
    ctx.strokeStyle = "rgba(214,236,246,0.55)";
    ctx.lineWidth = Math.max(0.6, Math.min(1.6, Rpx * 0.08)) * px;
    ctx.stroke(path);
  }

  // ---- pass 4b: rivers (Natural Earth centrelines, true positions): major ones always, minor ones when zoomed in
  if (w.rivers && !opts.skip?.rivers && Rpx >= 2.5) {
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    const maxRank = Rpx >= 14 ? 2 : Rpx >= 6 ? 1 : 0;
    for (let rank = 0; rank <= maxRank; rank++) {
      const path = new Path2D();
      for (const rv of w.rivers) {
        if ((rv.rank ?? 0) !== rank) continue;
        const pts = rv.pts;
        for (let i = 0; i < pts.length; i += 2) i ? path.lineTo(pts[i], pts[i + 1]) : path.moveTo(pts[i], pts[i + 1]);
      }
      const k = rank === 0 ? 1 : rank === 1 ? 0.75 : 0.55;
      ctx.strokeStyle = "rgba(46,104,158,0.9)";
      ctx.lineWidth = Math.max(1.2, Math.min(3.6, Rpx * 0.22)) * k * px;
      ctx.stroke(path);
      ctx.strokeStyle = "rgba(132,190,228,0.75)";
      ctx.lineWidth = Math.max(0.5, Math.min(1.6, Rpx * 0.09)) * k * px;
      ctx.stroke(path);
    }
  }

  // ---- pass 5: borders, edge by edge (province thin, region medium, national bold)
  if (!opts.skip?.borders) {
    const prov = new Path2D(), reg = new Path2D(), nat = new Path2D(), inter = new Path2D();
    const C = H.corner;
    for (const i of vis) {
      if (H.kind[i] !== KIND.LAND) continue;
      const o = H.owner[i];
      for (let k = 0; k < 6; k++) {
        const j = H.nb[i * 6 + k];
        if (j < 0) continue;
        const kj = H.kind[j];
        let p = null;
        if (kj === KIND.FOREIGN) p = nat;
        else if (kj === KIND.LAND && H.owner[j] !== o && (j > i || !inView(j))) {
          const q = H.owner[j];
          p = H.countryOf[q] !== H.countryOf[o] ? inter : H.regionOf[q] !== H.regionOf[o] ? reg : prov;
        }
        if (!p) continue;
        const a = C[k], b = C[(k + 1) % 6];
        p.moveTo(H.cx[i] + a[0], H.cy[i] + a[1]);
        p.lineTo(H.cx[i] + b[0], H.cy[i] + b[1]);
      }
    }
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    if (Rpx >= 4) {
      ctx.setLineDash([3 * px, 2.5 * px]);
      ctx.strokeStyle = lensActive ? "rgba(12,16,22,0.45)" : "rgba(250,236,196,0.55)";
      ctx.lineWidth = 1 * px;
      ctx.stroke(prov);
      ctx.setLineDash([]);
    }
    ctx.strokeStyle = "rgba(14,18,24,0.45)";
    ctx.lineWidth = 3.4 * px;
    ctx.stroke(reg);
    ctx.strokeStyle = lensActive ? "rgba(255,240,205,0.85)" : "rgba(232,190,104,0.95)";
    ctx.lineWidth = 1.7 * px;
    ctx.stroke(reg);
    ctx.strokeStyle = "rgba(14,18,24,0.6)";
    ctx.lineWidth = 4.6 * px;
    ctx.stroke(nat);
    ctx.strokeStyle = "rgba(214,84,96,0.95)";
    ctx.lineWidth = 2.4 * px;
    ctx.stroke(nat);
    // Italy–France and France–Spain: the strongest line on the map, a red band with a light core
    for (const [style, width] of [["rgba(14,18,24,0.75)", 7.4], ["rgb(206,58,74)", 4.8], ["rgba(255,240,205,0.95)", 1.3]]) {
      ctx.strokeStyle = style;
      ctx.lineWidth = width * px;
      ctx.stroke(inter);
    }
  }

  // fade the lattice into open sea at the edges of the mapped area
  {
    const X1 = H.cols * H.pw - H.pw, Y1 = (H.rows - 1) * H.ph, F = 140;
    const fog = (x0, y0, x1, y1, gx0, gy0, gx1, gy1) => {
      const g = ctx.createLinearGradient(gx0, gy0, gx1, gy1);
      g.addColorStop(0, "rgba(14,44,74,1)"); g.addColorStop(1, "rgba(14,44,74,0)");
      ctx.fillStyle = g; ctx.fillRect(x0, y0, x1 - x0, y1 - y0);
    };
    if (vx0 < F) fog(vx0 - 10, vy0 - 10, F, vy1 + 10, 0, 0, F, 0);
    if (vx1 > X1 - F) fog(X1 - F, vy0 - 10, vx1 + 10, vy1 + 10, X1, 0, X1 - F, 0);
    if (vy0 < F) fog(vx0 - 10, vy0 - 10, vx1 + 10, F, 0, 0, 0, F);
    if (vy1 > Y1 - F) fog(vx0 - 10, Y1 - F, vx1 + 10, vy1 + 10, 0, Y1, 0, Y1 - F);
    ctx.fillStyle = "rgb(14,44,74)";
    if (vx0 < 0) ctx.fillRect(vx0 - 10, vy0 - 10, -vx0 + 10, vy1 - vy0 + 20);
    if (vx1 > X1) ctx.fillRect(X1, vy0 - 10, vx1 - X1 + 10, vy1 - vy0 + 20);
    if (vy0 < 0) ctx.fillRect(vx0 - 10, vy0 - 10, vx1 - vx0 + 20, -vy0 + 10);
    if (vy1 > Y1) ctx.fillRect(vx0 - 10, Y1, vx1 - vx0 + 20, vy1 - Y1 + 10);
  }

  // ---- pass 6: resource badges at their true position, decluttered on a grid fixed to the map (steady while panning)
  const hits = [];                           // every badge drawn, most important first
  const order = window.__RES_ORDER;
  if (Rpx >= 7 && order && opts.resources !== false && !opts.skip?.resources) {
    // few, meaningful badges (usaciv-like): only top-ranked places when zoomed out, all distinctive ones up close
    const { items, x: X, y: Y } = Rpx >= 30 ? order.near : Rpx >= 16 ? order.mid : order.far;
    const cellPx = Rpx >= 30 ? 46 : Rpx >= 16 ? 60 : 76;
    const taken = new Set();
    const fs = Math.min(15, 9 + Rpx * 0.2);
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = `${fs * px}px ${SERIF}`;
    for (let n = 0; n < items.length; n++) {
      const bx = X[n], by = Y[n];
      if (bx < vx0 - 10 || bx > vx1 + 10 || by < vy0 - 10 || by > vy1 + 10) continue;
      const key = Math.floor(bx * s / cellPx) * 100003 + Math.floor(by * s / cellPx);
      if (taken.has(key)) continue;
      const r = items[n];
      const gold = r.type === "wonder" || r.featured;
      const rad = fs * (r.featured ? 0.82 : 0.72) * px;
      if (hits.some(h => Math.abs(h.x - bx) < 1.9 * rad && Math.abs(h.y - by) < 1.9 * rad)) continue;   // neighbours across a grid line
      taken.add(key);
      ctx.beginPath();
      ctx.arc(bx, by, rad, 0, 6.283);
      ctx.fillStyle = gold ? "rgba(70,46,14,0.88)" : "rgba(16,22,30,0.78)";
      ctx.fill();
      ctx.strokeStyle = gold ? "rgba(255,214,120,0.95)" : "rgba(201,164,92,0.75)";
      ctx.lineWidth = (gold ? 1.6 : 1) * px;
      ctx.stroke();
      ctx.fillStyle = "#fff";
      ctx.fillText(RESOURCE_EMOJI[r.type] || "•", bx, by + fs * 0.05 * px);
      hits.push({ x: bx, y: by, r: rad, item: r });
    }
  }
  window.__ICON_HITS = hits;

  // ---- pass 7: region names, engraved
  if (!opts.skip?.labels) {
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    // the whole map: country names; closer in: region names, larger ones first, none over another
    const far = RpxC < 15;
    const sizePx = far ? 30 : Math.max(11, Math.min(30, RpxC * 1.05));
    const spacing = (sizePx * (far ? 0.6 : 0.32)) | 0;
    if ("letterSpacing" in ctx) ctx.letterSpacing = `${spacing * px}px`;
    ctx.font = `600 ${sizePx * px}px ${SERIF}`;
    const used = [];
    for (const rl of (far ? window.__COUNTRY_LABELS : window.__REGION_LABELS) || []) {
      const text = rl.name.toUpperCase();
      const w2 = ctx.measureText(text).width / 2, h2 = sizePx * 0.6 * px;
      if (used.some(u => Math.abs(u.x - rl.x) < u.w + w2 && Math.abs(u.y - rl.y) < u.h + h2)) continue;
      used.push({ x: rl.x, y: rl.y, w: w2, h: h2 });
      ctx.lineWidth = 2.5 * px;
      ctx.strokeStyle = "rgba(20,24,20,0.25)";
      ctx.strokeText(text, rl.x, rl.y);
      ctx.fillStyle = far ? "rgba(255,246,220,0.6)" : lensActive ? "rgba(255,250,235,0.45)" : "rgba(255,246,220,0.42)";
      ctx.fillText(text, rl.x, rl.y);
    }
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  }

  ctx.restore();

  // ---- pass 8: city banners, constant screen size (drawn in css px)
  if (opts.banners !== false && !opts.skip?.banners) {
    const all = window.__BANNERS_SMALL || window.__BANNERS || [];
    const allBanners = RpxC >= 16 ? all : all.filter(b => b.popK > 600e3 || b.capital);
    // anchor: the capital town's real coordinates (cities.json cap_lon/cap_lat); old data: the 25 km cell centre
    const toScreen = b => { const [x, y] = b.ax != null ? [b.ax, b.ay] : cellCentre(layout, b.cell); return [(x - vx0) * s, (y - vy0) * s]; };
    const visible = allBanners.filter(b => {
      const [bx, by] = toScreen(b);
      return bx >= -150 && bx <= opts.cssWidth + 150 && by >= -40 && by <= opts.cssHeight + 60;
    });
    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const boxes = drawBanners(ctx, visible, toScreen, { s: 1 }, RpxC) || [];
    // a badge under a city banner cannot be seen, so it must not catch the mouse either
    window.__ICON_HITS = hits.filter(h => {
      const x = (h.x - vx0) * s, y = (h.y - vy0) * s;
      return !boxes.some(b => x > b[0] && x < b[2] && y > b[1] && y < b[3]);
    });
    ctx.restore();
  }

  if (!lensActive) drawVignette(ctx, opts.cssWidth, opts.cssHeight, dpr);
}

function drawVignette(ctx, cw, ch, dpr) {
  ctx.save();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const g = ctx.createRadialGradient(cw / 2, ch / 2, Math.min(cw, ch) * 0.45, cw / 2, ch / 2, Math.max(cw, ch) * 0.78);
  g.addColorStop(0, "rgba(0,0,0,0)");
  g.addColorStop(1, "rgba(4,8,14,0.42)");
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, cw, ch);
  ctx.restore();
}

// Banner: gold-bordered pill with soft shadow, city dot connector.
function drawBanners(ctx, banners, centreOf, cam, Rpx) {
  if (Rpx < 6) return;
  ctx.textBaseline = "middle";
  const placed = [];
  // regional capitals claim space first, then by population (Campobasso before Isernia, Pescara's neighbours aside)
  const sorted = banners.slice().sort((a, b) => (b.capital - a.capital) || b.popK - a.popK);
  for (const b of sorted) {
    const [cx, cy] = centreOf(b);
    const fs = Math.max(11, Math.min(14, Rpx * 0.5));
    ctx.font = `600 ${fs}px ${SERIF}`;
    const name = b.name.toUpperCase();
    const popTxt = b.pop || "";
    const nw = ctx.measureText(name).width;
    ctx.font = `${fs - 2}px ${SERIF}`;
    const pw = ctx.measureText(popTxt).width;
    ctx.font = `600 ${fs}px ${SERIF}`;
    const padX = 7, h = fs * 1.9, w = nw + pw + padX * 3 + 6;
    const y0 = cy - h - 10;  // pill floats just above the town; a leader line joins them
    const box = [cx - w / 2 - 3, y0 - 3, cx + w / 2 + (b.capital ? fs * 1.4 : 3), y0 + h + 3];
    if (placed.some(p => box[0] < p[2] && box[2] > p[0] && box[1] < p[3] && box[3] > p[1])) continue;
    placed.push(box);
    // leader line + dot on the town itself
    ctx.beginPath();
    ctx.moveTo(cx, y0 + h);
    ctx.lineTo(cx, cy);
    ctx.strokeStyle = "rgba(201,164,92,0.85)";
    ctx.lineWidth = 1.2;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(cx, cy, Math.max(2, fs * 0.14), 0, 7);
    ctx.fillStyle = "rgba(16,22,30,0.8)";
    ctx.fill();
    ctx.strokeStyle = "rgba(201,164,92,0.7)";
    ctx.lineWidth = 1 / cam.s;
    ctx.stroke();
    // pill with shadow
    ctx.save();
    ctx.shadowColor = "rgba(0,0,0,0.55)";
    ctx.shadowBlur = 5;
    ctx.shadowOffsetY = 1.5;
    roundRect(ctx, cx - w / 2, y0, w, h, h / 2);
    const grd = ctx.createLinearGradient(0, y0, 0, y0 + h);
    grd.addColorStop(0, b.color || "#24364a");
    grd.addColorStop(1, b.color2 || "#131e2a");
    ctx.fillStyle = grd;
    ctx.fill();
    ctx.restore();
    // gold double border
    roundRect(ctx, cx - w / 2, y0, w, h, h / 2);
    ctx.strokeStyle = "rgba(201,164,92,0.95)";
    ctx.lineWidth = 1.3 / cam.s;
    ctx.stroke();
    roundRect(ctx, cx - w / 2 + 1.6, y0 + 1.6, w - 3.2, h - 3.2, (h - 3.2) / 2);
    ctx.strokeStyle = "rgba(255,235,190,0.28)";
    ctx.lineWidth = 0.8 / cam.s;
    ctx.stroke();
    // pop chip
    roundRect(ctx, cx - w / 2 + 2, y0 + 2, pw + padX * 2 - 2, h - 4, (h - 4) / 2);
    ctx.fillStyle = b.popColor || "#2f9e5b";
    ctx.fill();
    ctx.textAlign = "left";
    ctx.fillStyle = "rgba(10,14,10,.9)";
    ctx.font = `${fs - 2}px ${SERIF}`;
    ctx.fillText(popTxt, cx - w / 2 + padX - 1, y0 + h / 2 + 0.5);
    ctx.fillStyle = "#f5ecd4";
    ctx.font = `600 ${fs}px ${SERIF}`;
    ctx.fillText(name, cx - w / 2 + padX + pw + padX, y0 + h / 2 + 0.5);
    if (b.capital) {
      ctx.textAlign = "center";
      ctx.fillStyle = "#ffe9a8";
      ctx.font = `${fs + 2}px ${SERIF}`;
      ctx.fillText("★", cx + w / 2 + fs * 0.7, y0 + h / 2);
    }
  }
  ctx.textAlign = "center";
  return placed;
}

function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

// ---------------------------------------------------------------- overlay (hover + selection), every frame
function outline(ctx, set, cells) {
  const H = hd(), C = H.corner;
  ctx.beginPath();
  for (const i of cells) {
    for (let k = 0; k < 6; k++) {
      const j = H.nb[i * 6 + k];
      if (j >= 0 && set.has(j)) continue;
      const a = C[k], b = C[(k + 1) % 6];
      ctx.moveTo(H.cx[i] + a[0], H.cy[i] + a[1]);
      ctx.lineTo(H.cx[i] + b[0], H.cy[i] + b[1]);
    }
  }
}

let selCache = { key: null, cells: null, set: null };
/** opts: hoverParent (25 km hex), hoverIcon ({x, y, r}), selection ({key, has(owner)}: a province or a region) */
export function drawOverlay(ctx, cam, opts = {}) {
  const H = hd();
  const dpr = opts.dpr || 1;
  ctx.save();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.translate(opts.cssWidth / 2 - cam.cx * cam.s, opts.cssHeight / 2 - cam.cy * cam.s);
  ctx.scale(cam.s, cam.s);
  ctx.lineJoin = "round"; ctx.lineCap = "round";
  if (opts.selection) {
    if (selCache.key !== opts.selection.key) {
      const cells = [];
      for (let i = 0; i < H.n; i++) if (H.kind[i] === KIND.LAND && opts.selection.has(H.owner[i])) cells.push(i);
      selCache = { key: opts.selection.key, cells, set: new Set(cells) };
    }
    outline(ctx, selCache.set, selCache.cells);
    ctx.strokeStyle = "rgba(10,12,16,0.6)";
    ctx.lineWidth = 5.5 / cam.s;
    ctx.stroke();
    ctx.strokeStyle = "#ffe9a8";
    ctx.lineWidth = 2.6 / cam.s;
    ctx.stroke();
  }
  if (opts.hoverParent >= 0) {
    const cells = membersOf(opts.hoverParent);
    if (cells.length) {
      const set = new Set(cells);
      ctx.beginPath();
      for (const i of cells) hexPathAt(ctx, H.cx[i], H.cy[i], 1.01);
      ctx.fillStyle = "rgba(255,235,190,.16)";
      ctx.fill();
      outline(ctx, set, cells);
      ctx.strokeStyle = "rgba(255,235,190,.9)";
      ctx.lineWidth = 1.8 / cam.s;
      ctx.stroke();
    }
  }
  if (opts.hoverIcon) {
    // gold halo around the badge under the mouse
    const { x, y, r } = opts.hoverIcon, px = 1 / cam.s;
    const g = ctx.createRadialGradient(x, y, r, x, y, r + 9 * px);
    g.addColorStop(0, "rgba(255,224,140,0.55)"); g.addColorStop(1, "rgba(255,224,140,0)");
    ctx.beginPath();
    ctx.arc(x, y, r + 9 * px, 0, 6.2832);
    ctx.arc(x, y, r, 0, 6.2832, true);
    ctx.fillStyle = g;
    ctx.fill();
    ctx.beginPath();
    ctx.arc(x, y, r + 2.2 * px, 0, 6.2832);
    ctx.strokeStyle = "rgba(20,14,4,0.65)";
    ctx.lineWidth = 3.4 * px;
    ctx.stroke();
    ctx.strokeStyle = "#ffe08c";
    ctx.lineWidth = 1.8 * px;
    ctx.stroke();
  }
  ctx.restore();
}
