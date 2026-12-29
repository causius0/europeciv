// UI: topbar yields, country scope, lenses, legend, panels, explorer, almanac, search, help, minimap.
import { tileColors } from "../render/map.v4.js";
import { hd, project } from "../render/hd.js";
import { world, LENS_STATE, lensStats, lensColor, YIELD_META, resourcesAt } from "../world.js";
import { displayName } from "./landmark.js";

export const fmtInt = n => n == null ? "—" : Math.round(n).toLocaleString("en-US");
export const fmtNum = (n, d = 1) => n == null ? "—" : Number(n).toLocaleString("en-US", { maximumFractionDigits: d });
export const fmtEur = n => {
  if (n == null) return "—";
  if (n >= 1e12) return "€" + (n / 1e12).toFixed(2) + "T";
  if (n >= 1e9) return "€" + (n / 1e9).toFixed(1) + "B";
  if (n >= 1e6) return "€" + (n / 1e6).toFixed(1) + "M";
  if (n >= 1e3) return "€" + (n / 1e3).toFixed(0) + "k";
  return "€" + Math.round(n);
};
const fmtCompact = n => {
  if (n == null) return "—";
  if (Math.abs(n) >= 1e12) return (n / 1e12).toFixed(1) + "T";
  if (Math.abs(n) >= 1e9) return (n / 1e9).toFixed(1) + "B";
  if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(1) + "M";
  if (Math.abs(n) >= 1e3) return (n / 1e3).toFixed(0) + "k";
  return Math.round(n).toString();
};
const fmtResUnit = (type, unit, val) => {
  if (!unit) return "";
  if (unit.startsWith("k ") && (type === "university" || val >= 1000)) return unit.slice(2);
  return unit;
};
const POP_COL = { good: "#2f9e5b", warn: "#c9a45c", bad: "#c05a4a" };
export const FLAG = { ALL: "🇪🇺", IT: "🇮🇹", FR: "🇫🇷", ES: "🇪🇸" };
const fold = s => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
/** the town that gives a French or Spanish province its life, where its name differs: Nord -> Lille */
const town = c => fold(c.name) === fold(c.cap_name) || c.country === "IT" ? "" : c.cap_name;
/** what the country calls this kind of city: Provincia, Département, Città metropolitana... */
const kindOf = (app, c) => c.metro ? app.nation.countries[c.country].metro : c.tipo === "Provincia" ? "Province" : c.tipo;

// ---------------- topbar ----------------
export function renderTopbar(app) {
  const nation = app.scopeTotals(), where = app.scope === "ALL" ? "Italy, France and Spain" : app.scopeName();
  const el = document.getElementById("yields");
  el.innerHTML = "";
  for (const ym of YIELD_META) {
    const b = document.createElement("button");
    b.className = "yield";
    b.innerHTML = `<span class="ico">${ym.emoji}</span><span>${fmtCompact(nation.yields[ym.id])}</span><span class="caret"></span>`;
    b.title = `${ym.label}: total of ${where} (${ym.unit}) — click to rank the cities`;
    b.onclick = () => app.explorer.open(ym.id);
    el.appendChild(b);
  }
  document.getElementById("turn").innerHTML = `Turn <b>1</b> · ${nation.population.toLocaleString("en-US")} citizens`;
  document.querySelector(".brand-text").textContent = app.scopeName();
  document.getElementById("btn-scope").title = `Showing totals and rankings of ${where} — click to choose`;
}

// ---------------- country scope ----------------
export function initScope(app) {
  const btn = document.getElementById("btn-scope"), menu = document.getElementById("scope-menu");
  const close = () => { menu.hidden = true; btn.setAttribute("aria-expanded", "false"); };
  const render = () => {
    menu.innerHTML = ["ALL", ...Object.keys(app.nation.countries)].map(iso => {
      const t = iso === "ALL" ? app.nation.nation : app.nation.countries[iso];
      return `<button class="sr-item ${app.scope === iso ? "sel" : ""}" role="menuitemradio" aria-checked="${app.scope === iso}" data-scope="${iso}">
        <span>${FLAG[iso]}</span><span class="sr-main"><b>${iso === "ALL" ? "All" : t.name}</b><span class="sr-sub">${iso === "ALL" ? "Italy, France and Spain" : `${app.cities.filter(c => c.country === iso).length} cities · ${t.regions} regions`}</span></span>
        <span class="sr-pop">${fmtCompact(t.population)}</span></button>`;
    }).join("");
    menu.querySelectorAll("[data-scope]").forEach(b => b.onclick = () => { close(); app.setScope(b.dataset.scope); });
  };
  btn.onclick = () => {
    if (!menu.hidden) return close();
    render();
    menu.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    menu.querySelector(".sel")?.focus();
  };
  menu.addEventListener("keydown", e => {
    const items = [...menu.querySelectorAll("[data-scope]")], i = items.indexOf(document.activeElement);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length].focus(); }
    else if (e.key === "Escape") { e.stopPropagation(); close(); btn.focus(); }
  });
  document.addEventListener("click", e => { if (!menu.contains(e.target) && !btn.contains(e.target)) close(); });
}

// ---------------- lens dock & picker ----------------
export function initLenses(app) {
  const quick = document.getElementById("lens-quick");
  const picker = document.getElementById("lens-picker");
  const btnMore = document.getElementById("btn-lenses");
  const legend = document.getElementById("legend");

  const QUICK = ["density", "gdp_pc", "unemployment", "age", "built"];
  quick.innerHTML = "";
  for (const id of QUICK) {
    const def = app.lensById[id];
    const b = document.createElement("button");
    b.className = "lens-btn";
    b.dataset.lens = id;
    b.innerHTML = `<span>${def.emoji}</span><span>${def.name}</span>`;
    b.onclick = () => app.toggleLens(id);
    quick.appendChild(b);
  }
  btnMore.onclick = () => {
    const open = picker.hidden;
    if (open) renderPicker(app);
    picker.hidden = !open;
    btnMore.setAttribute("aria-expanded", String(open));
    btnMore.textContent = open ? "Lenses ▴" : "Lenses ▾";
  };

  function renderPicker(app) {
    picker.innerHTML = "";
    const head = document.createElement("div");
    head.className = "lp-head";
    head.innerHTML = `<span>Lenses</span><button class="icon-btn" id="lp-close">✕</button>`;
    head.querySelector("#lp-close").onclick = () => { picker.hidden = true; btnMore.textContent = "Lenses ▾"; };
    picker.appendChild(head);
    const body = document.createElement("div");
    body.className = "lp-body";
    for (const g of app.lenses.groups || []) {
      const defs = app.lenses.lenses.filter(l => l.group === g.id);
      if (!defs.length) continue;
      const gd = document.createElement("div");
      gd.className = "lp-group";
      gd.innerHTML = `<h4>${g.name}</h4>`;
      const tiles = document.createElement("div");
      tiles.className = "lp-tiles";
      for (const def of defs) {
        const t = document.createElement("button");
        t.className = "lp-tile" + (LENS_STATE.def && LENS_STATE.def.id === def.id ? " active" : "");
        t.innerHTML = `<span class="lp-ic">${def.emoji}</span><span class="lp-nm">${def.name}</span>
          <span class="lp-ramp" style="background:linear-gradient(90deg, ${def.ramp.join(",")})"></span>`;
        t.onclick = () => { app.setLens(def.id); picker.hidden = true; btnMore.textContent = "Lenses ▾"; };
        tiles.appendChild(t);
      }
      gd.appendChild(tiles);
      body.appendChild(gd);
    }
    picker.appendChild(body);
  }
  return { renderPicker };
}

export function renderLegend(app) {
  const legend = document.getElementById("legend");
  const def = LENS_STATE.def;
  if (!def) { legend.hidden = true; return; }
  legend.hidden = false;
  const stats = lensStats(def);
  let scaleHtml = "";
  if (stats) {
    const rampCss = `linear-gradient(90deg, ${def.ramp.join(",")})`;
    let lo = stats.log ? fmtNum(stats.lo, 0) : fmtNum(stats.lo, Math.abs(stats.hi - stats.lo) < 4 ? 2 : 0);
    let hi = stats.log ? fmtNum(stats.hi, 0) : fmtNum(stats.hi, Math.abs(stats.hi - stats.lo) < 4 ? 2 : 0);
    const ticks = `<div class="ticks"><span style="left:0">${lo}</span><span style="left:50%">${fmtNum((stats.log ? Math.sqrt(stats.lo * stats.hi) : (stats.lo + stats.hi) / 2), 0)}</span><span style="left:100%">${hi}</span></div>`;
    const means = lensMeans(app, def);
    const nations = Object.entries(means).map(([iso, v]) => `<span title="${app.nation.countries[iso].name}: average, weighted by residents">${FLAG[iso]} ${fmtLensValue(def, v)}</span>`).join("");
    scaleHtml = `<div class="lg-scale"><canvas class="lg-hist" width="276" height="38"></canvas><div class="ramp" style="background:${rampCss}"></div>${ticks}</div><div class="lg-nations">${nations}</div>`;
  }
  const srcName = app.sourceById[def.source];
  legend.innerHTML = `
    <div class="lg-head"><span class="lg-ic">${def.emoji}</span><span class="title">${def.name}</span><button class="icon-btn lg-close">✕</button></div>
    <div class="desc">${def.description}</div>
    ${scaleHtml}
    <div class="lg-meta"><span>${def.unit}</span><span class="lg-src" title="Open the Almanac page for this source">${srcName ? srcName.publisher : def.source}</span></div>`;
  legend.querySelector(".lg-close").onclick = () => app.setLens(null);
  legend.querySelector(".lg-src").onclick = () => app.pedia.open("sources", def.source);
  // histogram
  if (stats) {
    const cv = legend.querySelector(".lg-hist");
    const vals = [];
    for (const v of def.values) if (v != null && isFinite(v)) vals.push(v);
    drawHist(cv, vals, stats, def);
  }
}

/** average of a lens over each country's residents */
function lensMeans(app, def) {
  const w = world(), sum = {}, n = {};
  for (let i = 0; i < w.owner.length; i++) {
    const v = def.values[i];
    if (w.owner[i] < 0 || v == null || !w.cellPop[i]) continue;
    const iso = w.counties[w.owner[i]].country;
    sum[iso] = (sum[iso] || 0) + v * w.cellPop[i]; n[iso] = (n[iso] || 0) + w.cellPop[i];
  }
  return Object.fromEntries(Object.keys(app.nation.countries).filter(k => n[k]).map(k => [k, sum[k] / n[k]]));
}

function drawHist(cv, vals, stats, def) {
  const ctx = cv.getContext("2d");
  const W = cv.width, H = cv.height;
  ctx.clearRect(0, 0, W, H);
  const NB = 48;
  let bins = new Array(NB).fill(0);
  let transform;
  if (stats.log) transform = v => Math.log(Math.max(v, stats.lo));
  else transform = v => v;
  const loT = transform(stats.lo), hiT = transform(stats.hi);
  for (const v of vals) {
    let t = (transform(v) - loT) / (hiT - loT);
    if (t < 0) t = 0; if (t > 1) t = 1;
    bins[Math.min(NB - 1, Math.floor(t * NB))]++;
  }
  const max = Math.max(...bins, 1);
  const c = cv.getContext("2d");
  for (let i = 0; i < NB; i++) {
    const t = i / (NB - 1);
    const col = lensColor(stats.log ? Math.exp(loT + t * (hiT - loT)) : stats.lo + t * (hiT - stats.lo));
    c.fillStyle = `rgb(${col[0] | 0},${col[1] | 0},${col[2] | 0})`;
    const h = Math.pow(bins[i] / max, 0.6) * (H - 4);
    c.fillRect(i * W / NB + 1, H - h, W / NB - 2, h);
  }
}

// ---------------- tooltip ----------------
export class Tooltip {
  constructor() { this.el = document.getElementById("tooltip"); }
  show(html, x, y) {
    this.el.innerHTML = html;
    this.el.hidden = false;
    const r = this.el.getBoundingClientRect();
    let left = x + 14, top = y + 14;
    if (left + r.width > innerWidth - 8) left = x - r.width - 12;
    if (top + r.height > innerHeight - 8) top = y - r.height - 10;
    this.el.style.left = left + "px";
    this.el.style.top = top + "px";
  }
  hide() { this.el.hidden = true; }
}

export function cellTooltip(app, idx, tt, mx, my, ownerIdx = null) {
  const w = world();
  // the province drawn under the cursor (fine lattice) names the tooltip, as a click opens that province;
  // the numbers are those of the 25 km statistics cell behind it
  const own = ownerIdx != null && ownerIdx >= 0 ? ownerIdx : w.owner[idx];
  const prov = own >= 0 ? w.counties[own] : null;
  const city = prov ? app.cityById.get(prov.code) : app.cityByCell[idx];
  const def = LENS_STATE.def;
  const rows = [];
  const pop = app.cellPop[idx];
  if (pop) rows.push(`👥 ${fmtInt(pop)} residents · ${fmtNum(app.cellDensity[idx])} /km²`);
  rows.push(`⛰️ ${fmtInt(w.elev[idx])} m · ${["flat", "hilly", "mountainous", "high mountains"][w.relief[idx]] || "—"}`);
  const built = app.lensById.built.values[idx];
  if (built > 0.05) rows.push(`🏗️ ${fmtNum(built)}% built-up`);
  if (w.quake_max[idx] >= 4) rows.push(`🌋 strongest quake M ${fmtNum(w.quake_max[idx])}`);
  // one line per named place: serial UNESCO sites and long roads (Via Appia) have several points in one cell
  const seenRes = new Set();
  const res = resourcesAt(idx).filter(r => { const k = r.type + "|" + displayName(r.name); return seenRes.has(k) ? false : seenRes.add(k); });
  const resLine = res.slice(0, 4).map(r => {
    const unit = fmtResUnit(r.type, r.unit, r.value);
    return `${r.emoji} ${displayName(r.name)}${r.lm ? " 📖" : ""}${r.value ? " (" + fmtCompact(r.value) + (unit ? " " + unit : "") + ")" : ""}`;
  }).join("<br>");
  let lensLine = "";
  if (def) {
    const v = def.values[idx];
    lensLine = `<div class="muted">${def.name}: ${v == null ? "n/a" : fmtLensValue(def, v)}</div>`;
  }
  tt.show(`<b>${city.name}</b>
    <span class="muted">${town(city) ? town(city) + " · " : ""}${kindOf(app, city)} · ${FLAG[city.country]} ${app.nation.countries[city.country].name}</span>
    ${rows.length ? "<div>" + rows.join("<br>") + "</div>" : ""}
    ${lensLine}
    ${resLine ? '<div style="margin-top:3px">' + resLine + "</div>" : ""}
    <div class="muted">${city ? "Click to open the city" : ""}</div>`, mx, my);
}

/** a badge under the mouse, on land or at sea: what it is, its size, where it is */
const SIZE = { nuclear: "Output", hydro: "Output", wind: "Output", solar: "Output", geothermal: "Output", power: "Output", airport: "Passengers", stadium: "Capacity",
  university: "Students", hospital: "Beds", lighthouse: "Height", volcano: "Elevation", mountain: "Elevation", island: "Area", lake: "Area" };
export function resourceSize(r) {
  if (!r.value) return "";
  const n = v => fmtNum(v, v < 10 ? 2 : v < 100 ? 1 : 0);
  if (r.type === "stadium") return fmtInt(r.value * 1000) + " seats";
  if (r.type === "university") return fmtInt(r.value * 1000);
  if (r.type === "airport") return r.value >= 1 ? n(r.value) + "M a year" : fmtInt(r.value * 1e6) + " a year";
  if (r.type === "lighthouse") return n(r.value) + " m";
  return n(r.value) + (r.unit && r.type !== "hospital" ? " " + r.unit : "");
}
export function iconTooltip(app, r, tt, mx, my) {
  const [x, y] = project(r.lon, r.lat);
  let near = null, best = Infinity;
  for (const c of app.cities) {
    if (c.country !== r.country) continue;
    const [cx, cy] = project(c.cap_lon, c.cap_lat), d = Math.hypot(cx - x, cy - y);
    if (d < best) { best = d; near = c; }
  }
  const place = near.cap_name.split("/")[0], size = resourceSize(r);
  const kind = r.type === "wonder" ? `${r.typeName}${r.detail ? " · " + String(r.detail).replace("UNESCO ", "") : ""}` : r.typeName;
  tt.show(`<b>${r.emoji} ${displayName(r.name)}</b>
    <div class="muted">${kind}</div>
    ${size ? `<div>${SIZE[r.type] || "Size"}: ${size}</div>` : ""}
    <div>📍 ${best < 4 ? "In" : Math.round(best) + " km from"} ${place}${fold(place) !== fold(near.name) ? ", " + near.name : ""} · ${FLAG[r.country]} ${app.nation.countries[r.country].name}</div>
    ${r.lm ? '<div class="tt-cta">Click to open landmark</div>' : ""}`, mx, my);
}

export function fmtLensValue(def, v) {
  if (v == null) return "—";
  if (def.format === "pct") return fmtNum(v, 1) + "%";
  if (def.scale === "log" && Math.abs(v) >= 1000) return fmtCompact(v);
  return fmtNum(v, Math.abs(v) >= 100 ? 0 : 1);
}

// ---------------- city panel ----------------
export function openCityPanel(app, city) {
  document.body.classList.add("panel-open");
  const el = document.getElementById("city-panel");
  el.hidden = false;
  const country = app.nation.countries[city.country];
  const yields = city.yields;
  // rank among the cities the scope shows; a city outside it is ranked in its own country
  const pool = app.scope === "ALL" ? app.cities : app.cities.filter(c => c.country === city.country);
  const rank = id => `#${1 + pool.filter(c => c.yields[id] > yields[id]).length} of ${pool.length}`;
  const tiles = YIELD_META.map(ym => {
    const v = yields[ym.id];
    const perCap = v / city.population * (ym.id === "gold" ? 1e6 : 1e3);
    return `<div class="yield-tile" title="${ym.label} (${ym.unit}); per 1,000 citizens: ${fmtNum(ym.id === "gold" ? v / city.population : perCap)}">
      <div class="ico">${ym.emoji}</div>
      <div class="val">${ym.id === "gold" ? fmtEur(v) : fmtCompact(v)}</div>
      <div class="lbl">${ym.label}</div>
      <div class="rank">${rank(ym.id)}</div>
    </div>`;
  }).join("");
  const districts = cityDistricts(app, city);
  const chips = [
    city.capital ? `<span class="chip">★ Regional capital</span>` : "",
    city.metro ? `<span class="chip">${country.metro}</span>` : "",
    ...districts.map(d => `<span class="chip" title="${d.desc}">${d.emoji} ${d.name}</span>`),
  ].filter(Boolean).join("");

  const stat = (emoji, label, val, cmp, cls) => `
    <div class="stat-row"><span class="sl"><span class="emoji">${emoji}</span>${label}</span>
    <span><span class="${cls || ""}">${val}</span>${cmp ? `<span class="cmp">${cmp}</span>` : ""}</span></div>`;

  const jobs = city.jobs || {};
  const empTot = Object.values(jobs).reduce((a, b) => a + (b || 0), 0) || 1;
  const JOB_COLORS = { agriculture: "#f2c14e", industry: "#e0645e", construction: "#c98a4e", trade_transport_hospitality: "#7fb3d5", information: "#6aa84f", professional_science: "#9fc5e8", public_admin: "#b39ddb", arts_other: "#c98bc9", other: "#8f959d" };
  const jobBars = Object.entries(jobs).filter(([k, v]) => v > 0).sort((a, b) => b[1] - a[1]).map(([k, v]) => {
    const pct = v / empTot * 100;
    const label = k.replace(/_/g, " ");
    return `<div class="ind" title="${fmtInt(v)} jobs (${fmtNum(pct)}%)">
      <span>${label}</span><span class="n">${fmtNum(pct, 0)}%</span>
      <div class="bar"><i style="width:${pct}%;background:${JOB_COLORS[k] || "#999"}"></i></div></div>`;
  }).join("");

  const seenW = new Set();
  const wonders = (app.wondersByCity[city.id] || []).filter(w => {
    const k = w.name;
    if (seenW.has(k)) return false;
    seenW.add(k);
    return true;
  });
  // featured landmarks first; rows with a story open the landmark card
  const fRank = w => (w.featured ? (w.type === "stadium" ? 1 : 0) : 2);  // monuments, then venues, then UNESCO
  wonders.sort((a, b) => fRank(a) - fRank(b));
  const wonderHtml = wonders.length ? wonders.map((wn, k) => `
    <div class="stat-row${wn.lm ? " lm-row" : ""}" ${wn.lm ? `data-lm="${k}" role="button" tabindex="0" title="Read its history"` : ""}>
    <span class="sl"><span class="emoji">${wn.emoji}</span>${displayName(wn.name)}</span>
    <span><span class="muted">${wn.featured ? wn.typeName : wn.detail}</span>${wn.lm ? ' <span class="lm-go">📖</span>' : ""}</span></div>`).join("") : `<div class="muted">No wonders recorded here.</div>`;

  const resByType = {};
  for (const r of app.resByCity.get(city.id) || []) (resByType[r.type] = resByType[r.type] || []).push(r);
  const resList = Object.entries(resByType).map(([t, rs]) => {
    const n = rs.length;
    const tot = SUMMED.has(t) ? rs.reduce((a, b) => a + (b.value || 0), 0) : 0;
    const unit = fmtResUnit(rs[0].type, rs[0].unit, tot);
    return `<div class="stat-row"><span class="sl"><span class="emoji">${rs[0].emoji}</span>${rs[0].typeName}</span>
      <span>${n}${tot ? ` · ${fmtCompact(tot)}${unit ? " " + unit : ""}` : ""}</span></div>`;
  }).join("");

  const vs = (cityVal, natVal, fmt, higherGood = true) => {
    if (cityVal == null || !natVal) return { val: fmt(cityVal), cmp: "", cls: "" };
    const rel = (cityVal - natVal) / natVal;
    const cls = (rel > 0.08 && higherGood) || (rel < -0.08 && !higherGood) ? "good" : ((rel < -0.08 && higherGood) || (rel > 0.08 && !higherGood)) ? "bad" : "";
    return { val: fmt(cityVal), cmp: `${rel >= 0 ? "+" : ""}${fmtNum(rel * 100, 0)}% vs ${country.name}`, cls };
  };
  const avgUnemp = app.avgField("unemployment", city.country);
  const avgAge = app.avgField("median_age", city.country);
  const avgLife = app.avgField("life_expect", city.country);
  const avgTour = app.avgField("tourism_pc", city.country);
  const avgGdpPc = app.avgField("gdp_pc", city.country);

  el.innerHTML = `
    <div class="cp-head">
      <div class="stripe" style="background:${POP_COL[popClass(city)]}"></div>
      <div class="cp-kind">${FLAG[city.country]} <a data-act="region" role="button" tabindex="0" title="Open the region">${city.region.toUpperCase()}</a> · ${kindOf(app, city).toUpperCase()}</div>
      <h2 class="cp-name">${city.name}</h2>
      <div class="cp-full">${town(city) ? `Capital ${town(city)} · ` : ""}${city.full}${city.comuni_count ? ` · ${fmtInt(city.comuni_count)} ${country.municipality} · ${fmtNum(city.area_km2, 0)} km²` : ""}</div>
      <div class="chips">${chips}</div>
      <div class="cp-pop">👥 <b>${fmtInt(city.population)}</b>
        ${city.growth != null ? `<span class="growth">${city.growth >= 0 ? '<span class="good">▲' : '<span class="bad">▼'}${fmtNum(Math.abs(city.growth * 100), 1)}%/yr</span> <span class="since">${city.growth_years ? city.growth_years[0] + "–" + city.growth_years[1] : ""}</span></span>` : ""}
        ${city.foreign_pct != null ? `<span class="muted">🌍 ${fmtNum(city.foreign_pct)}% foreign</span>` : ""}
      </div>
      <button class="icon-btn cp-close">✕</button>
    </div>
    <div class="cp-section"><h3>City yields</h3><div class="yield-grid">${tiles}</div></div>
    <div class="cp-section"><h3>Vitals</h3>
      ${stat("🪙", "GDP", fmtEur(city.gdp), city.gdp_year ? city.gdp_year : "")}
      ${stat("👤", "GDP per person", ...spread(vs(city.gdp_pc, avgGdpPc, fmtEur)))}
      ${stat("💶", "Disposable income", city.income_pps ? fmtInt(city.income_pps) + " €PPS" : "—")}
      ${stat("📉", "Unemployment", ...spread(vs(city.unemployment, avgUnemp, v => fmtNum(v, 1) + "%", false)))}
      ${stat("🎂", "Median age", ...spread(vs(city.median_age, avgAge, v => fmtNum(v, 1), false)))}
      ${stat("❤️", "Life expectancy", ...spread(vs(city.life_expect, avgLife, v => fmtNum(v, 1))))}
      ${stat("🧳", "Tourist nights", ...spread(vs(city.tourism_pc, avgTour, v => fmtNum(v, 1) + " /resident")))}
      ${stat("🎓", "University students", city.students ? fmtInt(city.students) : "—")}
      ${stat("🔬", "R&D staff", city.researchers ? fmtInt(city.researchers) : "—")}
      ${stat("⚖️", "Natural balance", city.nat_growth != null ? (city.nat_growth >= 0 ? "+" : "") + fmtNum(city.nat_growth, 2) + "/1,000" : "—", "births − deaths", city.nat_growth >= 0 ? "good" : "bad")}
    </div>
    <div class="cp-section"><h3>What the citizens do</h3>${jobBars || '<div class="muted">No employment data.</div>'}</div>
    <div class="cp-section"><h3>Wonders & landmarks</h3>${wonderHtml}</div>
    ${resList ? `<div class="cp-section"><h3>Infrastructure</h3>${resList}</div>` : ""}
    <div class="cp-section"><h3>Region</h3><div class="city-list"></div></div>
    <div class="cp-foot">Sources: Eurostat regional accounts ${city.gdp_year}, ${city.country === "IT" ? "ISTAT residents 1 January 2026 on 2024 province boundaries" : `Eurostat residents 1 January ${country.pop_year}`} · <a data-act="pedia">what every number means</a></div>`;
  el.querySelector(".cp-close").onclick = () => app.clearSelection();
  const openReg = el.querySelector('[data-act="region"]');
  openReg.onclick = () => app.openRegion(city.region);
  openReg.onkeydown = e => { if (e.key === "Enter") app.openRegion(city.region); };
  el.querySelector('[data-act="pedia"]').onclick = () => app.pedia.open("about");
  el.querySelectorAll("[data-lm]").forEach(row => {
    const go = () => app.openLandmark(wonders[+row.dataset.lm]);
    row.onclick = go;
    row.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } };
  });
  // same-region cities
  const list = el.querySelector(".city-list");
  for (const q of app.cities.filter(c => c.region === city.region && c.id !== city.id).sort((a, b) => b.population - a.population)) {
    const row = document.createElement("button");
    row.className = "city-row";
    row.innerHTML = `<span class="cr-name">${q.name}${q.capital ? " ★" : ""} <span class="muted">${q.sigla}</span></span>
      <span class="cr-pop">${fmtCompact(q.population)}</span><span class="cr-go">›</span>`;
    row.onclick = () => app.selectCity(q);
    list.appendChild(row);
  }
}

function spread(o) { return [o.val, o.cmp, o.cls]; }

function popClass(c) { return c.population > 1e6 ? "good" : c.population > 400e3 ? "warn" : "bad"; }

export function closeCityPanel() {
  document.getElementById("city-panel").hidden = true;
  document.body.classList.remove("panel-open");
}

// resource types whose values add up (megawatts, seats); summing summit heights would mean nothing
const SUMMED = new Set(["nuclear", "hydro", "wind", "solar", "geothermal", "airport", "hospital", "university", "stadium"]);

// District rules (civ-style industry specializations)
export function cityDistricts(app, city) {
  const out = [];
  const iso = city.country, home = app.nation.countries[iso].name;
  const avg = (f) => app.avgField(f, iso);
  const jobs = city.jobs || {};
  const emp = Object.values(jobs).reduce((a, b) => a + (b || 0), 0) || 1;
  const agriShare = (jobs.agriculture || 0) / emp;
  const natAgri = app.avgShare("agriculture", iso);
  const mfgShare = (jobs.industry || 0) / emp;
  const natMfg = app.avgShare("industry", iso);
  const finShare = (jobs.information || 0) / emp;
  const natFin = app.avgShare("information", iso);
  const sciShare = (jobs.professional_science || 0) / emp;
  const natSci = app.avgShare("professional_science", iso);
  if ((city.students || 0) > 40e3) out.push({ name: "Campus", emoji: "🎓", desc: "Major university city: " + fmtInt(city.students || 0) + " tertiary students." });
  if (mfgShare > natMfg * 1.2) out.push({ name: "Industrial zone", emoji: "🏭", desc: "Industrial employment " + fmtNum(mfgShare * 100, 0) + "% of jobs (" + home + " " + fmtNum(natMfg * 100, 0) + "%)." });
  if (finShare > natFin * 1.25) out.push({ name: "Digital district", emoji: "💻", desc: "Information and communication jobs " + fmtNum(finShare * 100, 0) + "% of employment." });
  if ((app.resByCity.get(city.id) || []).some(r => r.type === "airport" && r.value > 4)) out.push({ name: "Airport hub", emoji: "✈️", desc: "An airport with more than 4 million passengers a year." });
  if (app.hasSeaPort(city.id)) out.push({ name: "Harbour", emoji: "⚓", desc: "Seaport infrastructure in the province." });
  if ((city.tourism_pc || 0) > (avg("tourism_pc") || 0) * 1.5) out.push({ name: "Leisure & tourism", emoji: "🧳", desc: fmtNum(city.tourism_pc, 1) + " tourist nights per resident." });
  if (agriShare > natAgri * 1.5 && agriShare > 0.03) out.push({ name: "Food valley", emoji: "🌾", desc: "Agriculture jobs " + fmtNum(agriShare * 100, 1) + "% of employment (" + home + " " + fmtNum(natAgri * 100, 1) + "%)." });
  if (sciShare > natSci * 1.3) out.push({ name: "Science district", emoji: "🔬", desc: "Professional & scientific jobs well above the average of " + home + "." });
  if ((city.researchers_share || 0) > 14) out.push({ name: "Research hub", emoji: "🧪", desc: fmtNum(city.researchers_share, 1) + " researchers per 1,000 workers." });
  if ((city.hospital_beds_pc || 0) > 60) out.push({ name: "Health system", emoji: "🏥", desc: fmtNum(city.hospital_beds_pc, 0) + " hospital beds per 100k." });
  return out.slice(0, 5);
}

// ---------------- region panel ----------------
export function openRegionPanel(app, reg) {
  const country = app.nation.countries[reg.country];
  document.body.classList.add("panel-open");
  const el = document.getElementById("city-panel");
  el.hidden = false;
  const cs = app.cities.filter(c => c.reg === reg.code).sort((a, b) => b.population - a.population);
  const pop = cs.reduce((a, b) => a + b.population, 0);
  const gdp = cs.reduce((a, b) => a + (b.gdp || 0), 0);
  el.innerHTML = `
    <div class="cp-head">
      <div class="stripe" style="background:#4a6584"></div>
      <div class="cp-kind">${FLAG[reg.country]} ${country.region.toUpperCase()}${reg.group ? " · " + reg.group.toUpperCase() : ""}</div>
      <h2 class="cp-name">${reg.name}</h2>
      <div class="cp-pop">👥 <b>${fmtInt(pop)}</b> <span class="muted">· 🪙 ${fmtEur(gdp)}</span></div>
      <button class="icon-btn cp-close">✕</button>
    </div>
    <div class="cp-section"><h3>${reg.country === "FR" ? "Départements" : "Provinces"}</h3>
      <div class="city-list">
        ${cs.map(c => `<button class="city-row" data-id="${c.id}">
          <span class="cr-name">${c.capital ? "★ " : ""}${c.name} <span class="muted">${town(c) || c.sigla}</span></span>
          <span class="cr-pop">${fmtCompact(c.population)}</span><span class="cr-go">›</span></button>`).join("")}
      </div></div>
    <div class="cp-foot">${cs.length} ${reg.country === "FR" ? "départements" : "provinces"} · sources: ${reg.country === "IT" ? "ISTAT, " : ""}Eurostat</div>`;
  el.querySelector(".cp-close").onclick = () => app.clearSelection();
  el.querySelectorAll(".city-row").forEach(b => {
    b.onclick = () => app.selectCity(app.cities.find(c => c.id === b.dataset.id));
  });
}

// ---------------- explorer ----------------
const DOT = { IT: "rgba(126,201,120,.85)", FR: "rgba(112,170,240,.85)", ES: "rgba(245,166,74,.85)" };
export class Explorer {
  constructor(app) {
    this.app = app;
    this.el = document.getElementById("yield-report");
    this.metric = "population";
    this.mode = "cities";
    this.scatterX = "population";
    document.getElementById("btn-explorer").onclick = () => this.toggle();
  }
  toggle() { if (this.el.hidden) this.open(this.metric); else this.el.hidden = true; }
  open(metric) {
    if (metric === "gold") metric = "gdp";
    this.metric = metric || this.metric;
    this.el.hidden = false;
    this.render();
  }
  metrics() {
    const app = this.app;
    const M = [
      { id: "population", name: "Population", get: c => c.population, fmt: fmtInt, unit: "residents", good: "high" },
      { id: "density", name: "Density", get: c => c.density, fmt: v => fmtNum(v, 0) + " /km²", unit: "people / km²", good: "neutral" },
      { id: "gdp", name: "GDP", get: c => c.gdp, fmt: fmtEur, unit: "€", good: "high" },
      { id: "gdp_pc", name: "GDP per person", get: c => c.gdp_pc, fmt: fmtEur, unit: "€ / resident", good: "high" },
      { id: "income_pps", name: "Disposable income", get: c => c.income_pps, fmt: v => fmtInt(v) + " €PPS", unit: "€ PPS / resident", good: "high" },
      { id: "unemployment", name: "Unemployment", get: c => c.unemployment, fmt: v => fmtNum(v, 1) + "%", unit: "% labour force", good: "low" },
      { id: "median_age", name: "Median age", get: c => c.median_age, fmt: v => fmtNum(v, 1) + " yrs", unit: "years", good: "low" },
      { id: "life_expect", name: "Life expectancy", get: c => c.life_expect, fmt: v => fmtNum(v, 1) + " yrs", unit: "years", good: "high" },
      { id: "foreign_pct", name: "Foreign residents", get: c => c.foreign_pct, fmt: v => fmtNum(v, 1) + "%", unit: "% population", good: "neutral" },
      { id: "nat_growth", name: "Natural balance", get: c => c.nat_growth, fmt: v => (v >= 0 ? "+" : "") + fmtNum(v, 2), unit: "per 1,000", good: "high" },
      { id: "tourism_pc", name: "Tourist nights", get: c => c.tourism_pc, fmt: v => fmtNum(v, 1), unit: "nights / resident", good: "high" },
      { id: "students_pc", name: "Students", get: c => c.students_pc, fmt: v => fmtNum(v, 1), unit: "per 1,000 residents", good: "high" },
      { id: "researchers_share", name: "Researchers", get: c => c.researchers_share, fmt: v => fmtNum(v, 1), unit: "per 1,000 workers", good: "high" },
      { id: "hospital_beds_pc", name: "Hospital beds", get: c => c.hospital_beds_pc, fmt: v => fmtNum(v, 0), unit: "per 100k", good: "high" },
      { id: "cars_pc", name: "Cars", get: c => c.cars_pc, fmt: v => fmtNum(v, 2), unit: "per resident", good: "neutral" },
      { id: "food", name: "Farm jobs", get: c => c.yields.food, fmt: fmtInt, unit: "🍞 Food: agriculture, forestry and fishing jobs", good: "high" },
      { id: "production", name: "Industry jobs", get: c => c.yields.production, fmt: fmtInt, unit: "⚒️ Production: industry jobs", good: "high" },
      { id: "industry_share", name: "Industry share", get: c => c.industry_share, fmt: v => fmtNum(v, 1) + "%", unit: "% of workers", good: "neutral" },
      { id: "science", name: "R&D staff", get: c => c.yields.science || null, fmt: fmtInt, unit: "🔬 Science: R&D personnel, full-time equivalents", good: "high" },
      { id: "culture", name: "Tourist nights, total", get: c => c.yields.culture, fmt: fmtCompact, unit: "🎭 Culture: nights in tourist accommodation", good: "high" },
      { id: "growth", name: "Population growth", get: c => c.growth, fmt: v => (v >= 0 ? "+" : "") + fmtNum(v * 100, 2) + "%", unit: "% a year since " + app.cities[0].growth_years[0], good: "high" },
    ];
    return M;
  }
  render() {
    const app = this.app;
    const metas = this.metrics();
    const m = metas.find(x => x.id === this.metric) || metas[0];
    const rowsData = app.scopeCities().map(c => ({ c, v: m.get(c) })).filter(x => x.v != null && isFinite(x.v));
    rowsData.sort((a, b) => (m.good === "low" ? a.v - b.v : b.v - a.v));
    const max = Math.max(...rowsData.map(x => x.v), 0);
    const min = Math.min(...rowsData.map(x => x.v), 0);
    const list = rowsData.map((x, i) => `
      <button class="yr-row" data-id="${x.c.id}">
        <span class="yr-rk">${i + 1}</span>
        <span class="yr-nm">${FLAG[x.c.country]} ${x.c.name} <span class="muted">${town(x.c) || x.c.sigla}</span></span>
        <span class="yr-v">${m.fmt(x.v)}</span>
        <span class="yr-track"><i style="width:${Math.max(1.5, (x.v - min) / (max - min || 1) * 100)}%"></i></span>
      </button>`).join("");
    const options = metas.map(x => `<option value="${x.id}" ${x.id === this.metric ? "selected" : ""}>${x.name}</option>`).join("");
    const scatX = metas.find(x => x.id === this.scatterX) || metas[0];
    this.el.innerHTML = `
      <div class="yr-head">
        <div class="yr-titles">
          <div class="yr-kind">EXPLORER · ${app.scope === "ALL" ? "ITALY, FRANCE & SPAIN" : app.scopeName().toUpperCase()}</div>
          <h2>${m.name}</h2>
        </div>
        <button class="icon-btn yr-close">✕</button>
      </div>
      <div class="yr-controls">
        <div class="yr-tabs"><button data-tab="cities" aria-selected="${this.mode === "cities"}">Cities</button><button data-tab="about" aria-selected="${this.mode === "about"}">Metric</button></div>
        <div class="yr-tabs" role="group" aria-label="Countries">${["ALL", ...Object.keys(app.nation.countries)].map(iso =>
          `<button data-scope="${iso}" aria-selected="${app.scope === iso}">${iso === "ALL" ? "All" : FLAG[iso] + " " + app.scopeName(iso)}</button>`).join("")}</div>
        <select class="yr-select" id="yr-metric" aria-label="Metric">${options}</select>
      </div>
      <div class="yr-note">${m.unit} · ${m.good === "low" ? "lower is better" : m.good === "high" ? "higher is better" : "neutral"} · rank of ${rowsData.length} cities with data</div>
      <div class="yr-body">
        <div class="yr-listwrap"><div class="yr-list">${list || '<div class="yr-empty">No data.</div>'}</div></div>
        <div class="yr-scatterwrap">
          <canvas class="yr-scatter" width="620" height="480"></canvas>
          <div class="yr-controls" style="padding:8px 0 0">
            <span class="muted">x-axis:</span>
            <select class="yr-select" id="yr-scatter-x">
              ${["population", "gdp", "gdp_pc", "density", "median_age"].map(id => {
                const mm = metas.find(z => z.id === id);
                return `<option value="${id}" ${id === this.scatterX ? "selected" : ""}>${mm.name}</option>`;
              }).join("")}
            </select>
          </div>
        </div>
      </div>
      <div class="yr-foot">Click a row or a dot to fly to the city. Data: see Almanac → Sources.</div>`;
    this.el.querySelector(".yr-close").onclick = () => this.el.hidden = true;
    this.el.querySelector("#yr-metric").onchange = e => { this.metric = e.target.value; this.render(); };
    this.el.querySelector("#yr-scatter-x").onchange = e => { this.scatterX = e.target.value; this.render(); };
    this.el.querySelectorAll("[data-scope]").forEach(b => b.onclick = () => app.setScope(b.dataset.scope));
    this.el.querySelectorAll("[data-tab]").forEach(b => b.onclick = () => { if (b.dataset.tab === "about") this.app.pedia.open("about", null, m.id); else this.render(); });
    this.el.querySelectorAll(".yr-row").forEach(b => b.onclick = () => this.app.selectCity(app.cityById.get(b.dataset.id)));
    this.drawScatter(rowsData, m, scatX);
  }
  drawScatter(rowsData, m, scatX) {
    const cv = this.el.querySelector(".yr-scatter");
    const ctx = cv.getContext("2d");
    const W = cv.width, H = cv.height;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = "rgba(0,0,0,0.15)";
    ctx.fillRect(0, 0, W, H);
    const pad = { l: 56, r: 12, t: 30, b: 34 };
    const xlog = true, ylog = m.id !== "nat_growth" && m.id !== "growth";
    const pts = rowsData.filter(x => scatX.get(x.c) != null && scatX.get(x.c) > 0 && x.v != null && (x.v > 0 || !ylog));
    if (!pts.length) {
      ctx.fillStyle = "#b9ab88"; ctx.font = "13px sans-serif";
      ctx.fillText("No overlapping data for this pair of columns.", pad.l, H / 2);
      return;
    }
    const xs = pts.map(p => scatX.get(p.c)), ys = pts.map(p => p.v);
    const xmin = Math.min(...xs), xmax = Math.max(...xs);
    const ymin = Math.min(...ys), ymax = Math.max(...ys);
    const tx = v => xlog ? Math.log10(Math.max(v, 1e-3)) : v;
    const ty = v => ylog ? Math.log10(Math.max(v, 1e-3)) : v;
    const x0 = tx(xmin), x1 = tx(xmax), y0 = ty(ymin), y1 = ty(ymax);
    const px = v => pad.l + (tx(v) - x0) / (x1 - x0 || 1) * (W - pad.l - pad.r);
    const py = v => H - pad.b - (ty(v) - y0) / (y1 - y0 || 1) * (H - pad.t - pad.b);
    // axes ticks
    ctx.strokeStyle = "rgba(201,164,92,.35)"; ctx.fillStyle = "#b9ab88"; ctx.font = "10px sans-serif";
    for (const frac of [0, 0.25, 0.5, 0.75, 1]) {
      const xv = xlog ? Math.pow(10, x0 + frac * (x1 - x0)) : xmin + frac * (xmax - xmin);
      const yv = ylog ? Math.pow(10, y0 + frac * (y1 - y0)) : ymin + frac * (ymax - ymin);
      const X = pad.l + frac * (W - pad.l - pad.r), Y = H - pad.b - frac * (H - pad.t - pad.b);
      ctx.globalAlpha = 0.3;
      ctx.beginPath(); ctx.moveTo(X, pad.t); ctx.lineTo(X, H - pad.b); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pad.l, Y); ctx.lineTo(W - pad.r, Y); ctx.stroke();
      ctx.globalAlpha = 1;
      const lbl = scatX.id === "population" ? fmtCompact(xv) : scatX.fmt(xv);
      ctx.fillText(lbl, X - 10, H - pad.b + 14);
    }
    // dots
    for (const p of pts) {
      const X = px(scatX.get(p.c)), Y = py(p.v);
      ctx.fillStyle = DOT[p.c.country];
      ctx.beginPath(); ctx.arc(X, Y, 3.4, 0, 7); ctx.fill();
    }
    // labels for extremes
    for (const p of pts.slice(0, 3).concat(pts.slice(-3))) {
      const X = px(scatX.get(p.c)), Y = py(p.v);
      ctx.fillStyle = "#ecd08e"; ctx.font = "11px serif";
      ctx.fillText(p.c.name, X + 5, Y - 4);
    }
    // legend and axis titles
    ctx.font = "11px sans-serif";
    let lx = W - pad.r;
    for (const iso of Object.keys(DOT).filter(k => pts.some(p => p.c.country === k)).reverse()) {
      const t = this.app.scopeName(iso);
      lx -= ctx.measureText(t).width;
      ctx.fillStyle = "#b9ab88"; ctx.fillText(t, lx, 11);
      ctx.fillStyle = DOT[iso];
      ctx.beginPath(); ctx.arc(lx - 8, 7, 3.4, 0, 7); ctx.fill();
      lx -= 24;
    }
    ctx.fillStyle = "#b9ab88"; ctx.font = "11px serif";
    ctx.fillText(scatX.name + (xlog ? " (log)" : ""), pad.l, 12);
    ctx.save(); ctx.translate(12, H - pad.b); ctx.rotate(-Math.PI / 2);
    ctx.fillText(m.name + (ylog ? " (log)" : ""), 0, 0); ctx.restore();
    // click
    cv.onclick = (e) => {
      const r = cv.getBoundingClientRect();
      const cx = (e.clientX - r.left) * (W / r.width), cy = (e.clientY - r.top) * (H / r.height);
      let best = null, bestD = 400;
      for (const p of pts) {
        const X = px(scatX.get(p.c)), Y = py(p.v);
        const d = (X - cx) ** 2 + (Y - cy) ** 2;
        if (d < bestD) { bestD = d; best = p; }
      }
      if (best) this.app.selectCity(best.c);
    };
  }
}

// ---------------- minimap ----------------
export class Minimap {
  constructor(app, cam) {
    this.app = app; this.cam = cam;
    this.cv = document.getElementById("minimap");
    this.wrap = document.getElementById("minimap-wrap");
  }
  draw() {
    const w = world();
    const H = hd();
    const TARGET_W = 230;
    const sc = TARGET_W / w.width;
    const ox = 5, oy = 5;
    this.cv.width = Math.ceil(w.width * sc + 10);
    this.cv.height = Math.ceil(w.height * sc + 10);
    this._sc = sc; this._ox = ox; this._oy = oy;
    const ctx = this.cv.getContext("2d");
    const colors = tileColors();
    if (this._colors !== colors) {
      // the map image only changes with the lens: cache it
      this._colors = colors;
      this._img = document.createElement("canvas");
      this._img.width = this.cv.width; this._img.height = this.cv.height;
      const ic = this._img.getContext("2d");
      ic.fillStyle = OCEAN_BG;
      ic.fillRect(0, 0, this._img.width, this._img.height);
      const cw = H.pw * sc + 0.6, ch = H.ph * sc * 1.34 + 0.6;
      for (let i = 0; i < H.n; i++) {
        ic.fillStyle = colors[i];
        ic.fillRect(ox + (H.cx[i] - H.pw / 2) * sc, oy + (H.cy[i] - H.ph * 0.67) * sc, cw, ch);
      }
    }
    ctx.drawImage(this._img, 0, 0);
    // viewport rect
    const cam = this.cam;
    const vw = this.app.cssWidth / cam.s * sc, vh = this.app.cssHeight / cam.s * sc;
    const vx = (cam.cx - this.app.cssWidth / 2 / cam.s) * sc + ox, vy = (cam.cy - this.app.cssHeight / 2 / cam.s) * sc + oy;
    ctx.strokeStyle = "rgba(255,235,190,.9)";
    ctx.lineWidth = 1.5;
    const cx0 = Math.max(1, vx), cy0 = Math.max(1, vy);
    ctx.strokeRect(cx0, cy0, Math.min(this.cv.width - 1, vx + vw) - cx0, Math.min(this.cv.height - 1, vy + vh) - cy0);
  }
}
const OCEAN_BG = "#0d2a47";

// ---------------- search ----------------
export function initSearch(app) {
  const input = document.getElementById("search-input");
  const results = document.getElementById("search-results");
  let sel = -1, items = [];
  const run = (keep = false) => {
    const q = fold(input.value);
    if (!q) { results.hidden = true; return; }
    items = [];
    // names that start with the query come first, then the largest; the country in scope is not a filter here
    for (const c of app.cities) {
      const names = [fold(c.name), ...fold(c.cap_name).split("/")];
      if (names.some(n => n.includes(q)) || fold(c.sigla) === q) items.push({ city: c, k: names.some(n => n.startsWith(q)) ? 0 : 1, pop: c.population });
    }
    for (const r of app.nation.regions) {
      if (fold(r.name).includes(q)) items.push({ region: r, k: fold(r.name).startsWith(q) ? 0 : 1, pop: r.population });
    }
    items.sort((a, b) => a.k - b.k || b.pop - a.pop);
    items = items.slice(0, 9);
    sel = !items.length ? -1 : keep === true ? Math.min(sel, items.length - 1) : 0;
    if (!items.length) {
      results.innerHTML = `<div class="sr-empty">Nothing found for “${input.value.replace(/[<&]/g, "")}”.</div>`;
    } else {
      results.innerHTML = items.map((it, i) => {
        if (it.city) {
          const c = it.city;
          return `<div class="sr-item ${i === sel ? "sel" : ""}" data-i="${i}">
            <span>${FLAG[c.country]}</span><div class="sr-main"><b>${c.name}${town(c) ? ` <span class="muted">${town(c)}</span>` : ""}</b><div class="sr-sub">${c.full}</div></div>
            <span class="sr-pop">${fmtCompact(c.population)}</span></div>`;
        }
        const r = it.region;
        return `<div class="sr-item ${i === sel ? "sel" : ""}" data-i="${i}">
          <span>🧭</span><div class="sr-main"><b>${r.name}</b><div class="sr-sub">${FLAG[r.country]} ${app.nation.countries[r.country].region}${r.group ? " · " + r.group : ""}</div></div>
          <span class="sr-pop">${fmtCompact(r.population)}</span></div>`;
      }).join("");
    }
    const box = input.getBoundingClientRect();
    results.style.left = Math.max(8, Math.min(box.left, innerWidth - 370)) + "px";
    results.hidden = false;
    results.querySelectorAll(".sr-item").forEach(el => {
      el.onclick = () => pick(parseInt(el.dataset.i));
    });
  };
  const pick = (i) => {
    const it = items[i];
    results.hidden = true; input.value = "";
    if (!it) return;
    if (it.city) app.selectCity(it.city);
    else app.openRegion(it.region.name);
  };
  input.addEventListener("input", run);
  input.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") { sel = Math.min(items.length - 1, sel + 1); run(true); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); run(true); e.preventDefault(); }
    else if (e.key === "Enter") { pick(sel); }
    else if (e.key === "Escape") { results.hidden = true; input.blur(); }
  });
  document.addEventListener("click", e => {
    if (!results.contains(e.target) && e.target !== input) results.hidden = true;
  });
}

// ---------------- help ----------------
export function initHelp(app) {
  const modal = document.getElementById("help");
  const card = modal.querySelector(".help-card");
  document.getElementById("btn-help").onclick = () => { modal.hidden = false; };
  card.innerHTML = `
    <button class="icon-btn help-close">✕</button>
    <h2>Help</h2>
    <div class="help-cols">
      <div>
        <h3>Map</h3>
        <div class="help-row"><b>Drag</b> to pan · <b>scroll / pinch</b> to zoom</div>
        <div class="help-row"><b>Hover</b> a hex or any icon, at sea too; <b>click</b> to select the city or read a landmark's story</div>
        <div class="help-row"><b>★ Europe ▾</b> shows totals and rankings of all three countries or one, and flies there</div>
        <div class="help-row"><b>Click</b> a top-bar yield to rank every city on it</div>
      </div>
      <div>
        <h3>Lenses</h3>
        <div class="help-row"><b>L</b> cycles quick lenses · <b>Esc</b> clears</div>
        <div class="help-row">Pick any of ${app.lenses.lenses.length} lenses from the dock (bottom right)</div>
      </div>
      <div>
        <h3>More</h3>
        <div class="help-row"><b>E</b> opens the Explorer (table + scatter for any column)</div>
        <div class="help-row"><b>A</b> opens the Almanac — every dataset and its licence</div>
        <div class="help-row"><b>/</b> search cities and regions · <b>?</b> this panel</div>
      </div>
    </div>
    <div class="help-foot">A data portrait of Italy, France and Spain drawn like a strategy map: ${app.cities.length} provinces and départements, ${app.sourcesCount} public datasets, one 25 km hex grid. Everything is real data — see the Almanac. Found a mistake, or want to add something? <a href="https://github.com/causius0/europeciv" target="_blank" rel="noopener">Join in on GitHub</a>.</div>`;
  card.querySelector(".help-close").onclick = () => modal.hidden = true;
  modal.addEventListener("click", e => { if (e.target === modal) modal.hidden = true; });
}
