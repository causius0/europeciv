// Terrain art for the fine lattice. Everything is deterministic per cell (hash01), drawn in map km with the
// canvas already scaled, and gated by Rpx = fine-hex radius in css px:
//   Rpx <  5   flat hillshaded colour only (whole-country view)
//   Rpx >= 5   peaks on mountains, tree dots on forests, town blocks
//   Rpx >= 9   field patchwork, olive rows, hills, reeds, full trees
//   Rpx >= 16  close detail: furrows, trunks and highlights, farmsteads, more buildings
import { hd, hash01, hexPathAt } from "./hd.js";

const rgba = (r, g, b, a) => `rgba(${r | 0},${g | 0},${b | 0},${a})`;

const FIELD_COLS = [
  [214, 192, 102], [196, 178, 88], [170, 176, 86], [146, 162, 78], [222, 206, 128], [180, 150, 92], [128, 154, 74],
];

export function drawCellArt(ctx, i, Rpx, px) {
  const H = hd();
  const cov = H.cover[i], rel = H.relief[i];
  const x = H.cx[i], y = H.cy[i], r = H.r;
  if (cov === 7 && Rpx >= 9 && rel < 2) fields(ctx, i, x, y, r, Rpx, px);
  else if ((cov === 4) && Rpx >= 9 && rel < 2) olives(ctx, i, x, y, r, Rpx, px);
  else if (cov === 6 && Rpx >= 9 && rel < 2) pasture(ctx, i, x, y, r, Rpx, px);
  else if (cov === 8 && Rpx >= 9) reeds(ctx, i, x, y, r, Rpx, px);
  if (rel === 1 && Rpx >= 9 && cov !== 9) hills(ctx, i, x, y, r, Rpx);
  if ((cov === 1 || cov === 2 || cov === 3) && Rpx >= 5) trees(ctx, i, x, y, r, Rpx, px, cov);
  if (rel >= 2 && Rpx >= 5) peaks(ctx, i, x, y, r, Rpx, px, rel, H.emax[i]);
  if (cov === 9 && Rpx >= 5) town(ctx, i, x, y, r, Rpx, px);
}

function clipHex(ctx, x, y, f) {
  ctx.save();
  ctx.beginPath();
  hexPathAt(ctx, x, y, f);
  ctx.clip();
}

// patchwork of fields: 2-3 strips rotated per cell, subdivided into parcels
function fields(ctx, i, x, y, r, Rpx, px) {
  clipHex(ctx, x, y, 0.97);
  const ang = (hash01(i, 11) - 0.5) * 1.2;
  ctx.translate(x, y);
  ctx.rotate(ang);
  const strips = 3;
  const sw = (2.2 * r) / strips;
  for (let s = 0; s < strips; s++) {
    const y0 = -1.1 * r + s * sw;
    let x0 = -1.2 * r;
    let p = 0;
    while (x0 < 1.2 * r) {
      const w = r * (0.35 + hash01(i, 40 + s * 9 + p) * 0.55);
      const c = FIELD_COLS[(hash01(i, 70 + s * 9 + p) * FIELD_COLS.length) | 0];
      ctx.fillStyle = rgba(c[0], c[1], c[2], 0.55);
      ctx.fillRect(x0 + px * 0.6, y0 + px * 0.6, w - px * 1.2, sw - px * 1.2);
      if (Rpx >= 16) {
        ctx.strokeStyle = rgba(c[0] * 0.78, c[1] * 0.78, c[2] * 0.7, 0.35);
        ctx.lineWidth = px * 0.7;
        ctx.beginPath();
        for (let f = x0 + px * 3; f < x0 + w - px * 2; f += px * 3.2) {
          ctx.moveTo(f, y0 + px * 1.5); ctx.lineTo(f, y0 + sw - px * 1.5);
        }
        ctx.stroke();
      }
      x0 += w; p++;
    }
  }
  // hedgerows between strips
  ctx.strokeStyle = "rgba(70,90,46,0.35)";
  ctx.lineWidth = px * 0.9;
  ctx.beginPath();
  for (let s = 1; s < strips; s++) { ctx.moveTo(-1.2 * r, -1.1 * r + s * sw); ctx.lineTo(1.2 * r, -1.1 * r + s * sw); }
  ctx.stroke();
  ctx.restore();
  if (Rpx >= 16 && hash01(i, 5) < 0.35) farmstead(ctx, x + (hash01(i, 6) - 0.5) * r, y + (hash01(i, 8) - 0.5) * r * 0.8, px);
}

function farmstead(ctx, x, y, px) {
  const s = px * 4.5;
  ctx.fillStyle = "rgba(40,30,24,0.35)";
  ctx.fillRect(x - s * 0.5 + px, y - s * 0.3 + px, s, s * 0.7);
  ctx.fillStyle = "#e9dcc0";
  ctx.fillRect(x - s * 0.5, y - s * 0.3, s, s * 0.7);
  ctx.fillStyle = "#b4553a";
  ctx.beginPath();
  ctx.moveTo(x - s * 0.62, y - s * 0.3); ctx.lineTo(x, y - s * 0.8); ctx.lineTo(x + s * 0.62, y - s * 0.3);
  ctx.closePath(); ctx.fill();
}

// olive groves / maquis: dotted rows of grey-green crowns
function olives(ctx, i, x, y, r, Rpx, px) {
  clipHex(ctx, x, y, 0.95);
  const ang = (hash01(i, 13) - 0.5) * 0.9;
  ctx.translate(x, y); ctx.rotate(ang);
  const step = Math.max(r * 0.22, px * 4);
  const rad = Math.min(step * 0.32, px * 2.6);
  ctx.fillStyle = "rgba(92,108,64,0.75)";
  ctx.beginPath();
  for (let yy = -r; yy <= r; yy += step) {
    for (let xx = -r; xx <= r; xx += step) {
      const jx = (hash01(i, (xx * 13 + yy * 7) | 0) - 0.5) * step * 0.3;
      ctx.moveTo(xx + jx + rad, yy); ctx.arc(xx + jx, yy, rad, 0, 6.283);
    }
  }
  ctx.fill();
  ctx.restore();
}

function pasture(ctx, i, x, y, r, Rpx, px) {
  ctx.strokeStyle = "rgba(78,112,52,0.55)";
  ctx.lineWidth = px * 0.8;
  ctx.beginPath();
  const n = Rpx >= 16 ? 14 : 8;
  for (let k = 0; k < n; k++) {
    const tx = x + (hash01(i, 200 + k) - 0.5) * r * 1.4, ty = y + (hash01(i, 300 + k) - 0.5) * r * 1.2;
    const h = px * 2.6;
    ctx.moveTo(tx - h * 0.5, ty); ctx.lineTo(tx - h * 0.2, ty - h);
    ctx.moveTo(tx, ty); ctx.lineTo(tx, ty - h * 1.2);
    ctx.moveTo(tx + h * 0.5, ty); ctx.lineTo(tx + h * 0.25, ty - h);
  }
  ctx.stroke();
}

function reeds(ctx, i, x, y, r, Rpx, px) {
  ctx.strokeStyle = "rgba(60,96,84,0.6)";
  ctx.lineWidth = px * 0.8;
  ctx.beginPath();
  for (let k = 0; k < 10; k++) {
    const tx = x + (hash01(i, 400 + k) - 0.5) * r * 1.4, ty = y + (hash01(i, 500 + k) - 0.5) * r * 1.2;
    ctx.moveTo(tx - px * 2, ty); ctx.lineTo(tx + px * 2, ty);
    ctx.moveTo(tx - px * 1.2, ty - px * 1.6); ctx.lineTo(tx + px * 1.2, ty - px * 1.6);
  }
  ctx.stroke();
}

function hills(ctx, i, x, y, r, Rpx) {
  for (let k = 0; k < 2; k++) {
    const bx = x + (hash01(i, 110 + k) - 0.5) * r * 0.9, by = y + (k - 0.3) * r * 0.45;
    const w = r * (0.55 + hash01(i, 130 + k) * 0.3), h = w * 0.42;
    ctx.beginPath();
    ctx.moveTo(bx - w, by);
    ctx.quadraticCurveTo(bx - w * 0.15, by - h * 1.6, bx + w, by);
    ctx.closePath();
    ctx.fillStyle = "rgba(255,246,214,0.16)";
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(bx - w * 0.05, by - h * 0.78);
    ctx.quadraticCurveTo(bx + w * 0.45, by - h * 0.55, bx + w, by);
    ctx.lineTo(bx - w * 0.05, by);
    ctx.closePath();
    ctx.fillStyle = "rgba(30,36,24,0.18)";
    ctx.fill();
  }
}

// forests: clusters of round (deciduous) or conical (conifer) trees with shadow
function trees(ctx, i, x, y, r, Rpx, px, cov) {
  const n = Rpx >= 16 ? 9 : Rpx >= 9 ? 6 : 3;
  const conifer = cov === 2 || (cov === 3 && hash01(i, 3) < 0.5);
  const s = Math.max(r * 0.2, px * (Rpx >= 9 ? 3.2 : 2.4));
  for (let k = 0; k < n; k++) {
    const tx = x + (hash01(i, 600 + k) - 0.5) * r * 1.35;
    const ty = y + (hash01(i, 700 + k) - 0.5) * r * 1.15;
    const z = 0.75 + hash01(i, 800 + k) * 0.5, ss = s * z;
    const shade = hash01(i, 900 + k) * 0.25;
    if (conifer) {
      ctx.fillStyle = "rgba(10,20,10,0.25)";
      ctx.beginPath(); ctx.ellipse(tx + ss * 0.25, ty + ss * 0.08, ss * 0.45, ss * 0.18, 0, 0, 6.283); ctx.fill();
      ctx.fillStyle = rgba(34 + shade * 40, 72 + shade * 50, 42 + shade * 30, 0.95);
      ctx.beginPath(); ctx.moveTo(tx, ty - ss * 1.25); ctx.lineTo(tx + ss * 0.48, ty); ctx.lineTo(tx - ss * 0.48, ty); ctx.closePath(); ctx.fill();
      if (Rpx >= 16) {
        ctx.fillStyle = "rgba(160,200,130,0.35)";
        ctx.beginPath(); ctx.moveTo(tx, ty - ss * 1.25); ctx.lineTo(tx - ss * 0.48, ty); ctx.lineTo(tx - ss * 0.1, ty); ctx.closePath(); ctx.fill();
      }
    } else {
      if (Rpx >= 16) {
        ctx.fillStyle = "#5a4030";
        ctx.fillRect(tx - px * 0.5, ty - ss * 0.1, px, ss * 0.45);
      }
      ctx.fillStyle = "rgba(10,20,10,0.25)";
      ctx.beginPath(); ctx.ellipse(tx + ss * 0.25, ty + ss * 0.3, ss * 0.5, ss * 0.2, 0, 0, 6.283); ctx.fill();
      ctx.fillStyle = rgba(66 + shade * 60, 108 + shade * 50, 48 + shade * 20, 0.95);
      ctx.beginPath(); ctx.arc(tx, ty - ss * 0.3, ss * 0.5, 0, 6.283); ctx.fill();
      if (Rpx >= 9) {
        ctx.fillStyle = "rgba(190,220,140,0.32)";
        ctx.beginPath(); ctx.arc(tx - ss * 0.16, ty - ss * 0.45, ss * 0.22, 0, 6.283); ctx.fill();
      }
    }
  }
}

// mountains: lit/shadowed peaks, snow caps above ~2300 m
function peaks(ctx, i, x, y, r, Rpx, px, rel, emax) {
  const n = rel === 3 ? 2 : (hash01(i, 21) < 0.5 ? 1 : 2);
  for (let k = 0; k < n; k++) {
    const w = r * (rel === 3 ? 1.0 : 0.8) * (0.8 + hash01(i, 80 + k) * 0.35) / (n === 2 ? 1.25 : 1);
    const h = w * (rel === 3 ? 0.95 : 0.72);
    const bx = x + (n === 2 ? (k ? 0.36 : -0.36) * r : 0) + (hash01(i, 60 + k) - 0.5) * r * 0.25;
    const by = y + r * 0.45 + (k ? -0.12 : 0) * r;
    const tx = bx + (hash01(i, 90 + k) - 0.5) * w * 0.25, ty = by - h;
    ctx.beginPath(); ctx.moveTo(bx - w / 2, by); ctx.lineTo(tx, ty); ctx.lineTo(bx + w / 2, by); ctx.closePath();
    ctx.fillStyle = rel === 3 ? "rgb(150,150,156)" : "rgb(122,116,100)";
    ctx.fill();
    ctx.beginPath(); ctx.moveTo(bx - w / 2, by); ctx.lineTo(tx, ty); ctx.lineTo(tx - w * 0.06, by); ctx.closePath();
    ctx.fillStyle = rel === 3 ? "rgb(206,208,214)" : "rgb(170,160,134)";
    ctx.fill();
    if (emax > 2300 || rel === 3) {
      const f = emax > 3200 ? 0.5 : 0.34;
      ctx.beginPath();
      ctx.moveTo(tx, ty);
      ctx.lineTo(tx + (bx + w / 2 - tx) * f, ty + h * f);
      ctx.lineTo(tx + (bx + w / 2 - tx) * f * 0.4, ty + h * f * 0.75);
      ctx.lineTo(tx, ty + h * f * 0.95);
      ctx.lineTo(tx - (tx - (bx - w / 2)) * f * 0.5, ty + h * f * 0.7);
      ctx.lineTo(tx - (tx - (bx - w / 2)) * f, ty + h * f);
      ctx.closePath();
      ctx.fillStyle = "rgba(250,252,255,0.96)";
      ctx.fill();
    }
    if (Rpx >= 9) {
      ctx.strokeStyle = "rgba(30,30,30,0.35)";
      ctx.lineWidth = px * 0.8;
      ctx.beginPath(); ctx.moveTo(bx - w / 2, by); ctx.lineTo(tx, ty); ctx.lineTo(bx + w / 2, by); ctx.stroke();
    }
  }
}

// towns: terracotta-roofed blocks (Italian palette)
function town(ctx, i, x, y, r, Rpx, px) {
  const n = Rpx >= 16 ? 14 : Rpx >= 9 ? 9 : 5;
  const ROOF = [[184, 92, 62], [198, 112, 74], [168, 84, 60], [214, 200, 176], [190, 120, 86]];
  for (let k = 0; k < n; k++) {
    const a = hash01(i, 1000 + k) * 6.283, d = Math.sqrt(hash01(i, 1100 + k)) * r * 0.72;
    const bx = x + Math.cos(a) * d, by = y + Math.sin(a) * d * 0.85;
    const s = Math.max(px * 2.2, r * (0.12 + hash01(i, 1200 + k) * 0.1));
    const c = ROOF[(hash01(i, 1300 + k) * ROOF.length) | 0];
    ctx.fillStyle = "rgba(30,24,20,0.35)";
    ctx.fillRect(bx - s / 2 + px * 0.8, by - s / 2 + px * 0.8, s, s * 0.8);
    ctx.fillStyle = rgba(c[0], c[1], c[2], 1);
    ctx.fillRect(bx - s / 2, by - s / 2, s, s * 0.8);
    if (Rpx >= 9) {
      ctx.fillStyle = "rgba(255,240,220,0.35)";
      ctx.fillRect(bx - s / 2, by - s / 2, s, s * 0.25);
    }
  }
}
