// Main: loads data, drives camera + renderer, wires the UI. One map holds Italy, France and Spain; the scope (All or one country)
// only decides which totals and rankings are shown and where the camera goes.
import { setWorld, world, invalidateLens, LENS_STATE } from "./world.js";
import { expandHD, expandLenses, expandResources } from "./data.js";
import { Camera } from "./camera.js";
import { drawStatic, drawOverlay } from "./render/map.v4.js";
import { setHD, hd, hdAt, KIND, project } from "./render/hd.js";
import { renderTopbar, initScope, initLenses, renderLegend, Tooltip, cellTooltip, iconTooltip, openCityPanel, closeCityPanel, openRegionPanel, Explorer, Minimap, initSearch, initHelp } from "./ui/ui.js";
import { Pedia } from "./ui/pedia.js";
import { openLandmark } from "./ui/landmark.js";

export const DATA_V = "42";

/** compare names without accents or case: "malaga" finds Málaga, "orleans" Orléans */
export const fold = s => String(s || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();

async function loadJSON(name, optional = false) {
  try {
    const r = await fetch(`data/${name}.json?v=${DATA_V}`);
    if (!r.ok) throw new Error(`data/${name}.json: HTTP ${r.status}`);
    return await r.json();
  } catch (err) {
    if (optional) return null;
    throw err;
  }
}

class App {
  constructor(worldData, citiesData, nationData, lensesData, sourcesIndex, resourcesData) {
    this.worldData = worldData;
    this.cities = citiesData;
    this.nation = nationData;
    this.lenses = lensesData;
    this.lensById = Object.fromEntries(lensesData.lenses.map(l => [l.id, l]));
    // titles and publishers of the datasets; the full manifest (files, checksums) loads with the Almanac's Sources page
    this.sources = null;
    this.sourcesCount = sourcesIndex ? sourcesIndex.count : 0;
    this.sourceById = {};
    for (const [id, [title, publisher]] of Object.entries(sourcesIndex ? sourcesIndex.pub : {})) this.sourceById[id] = { id, title, publisher };
    this.cityById = new Map(citiesData.map(c => [c.id, c]));
    this.cityByCell = Object.fromEntries(citiesData.map(c => [c.cell, c]));
    this.setResources(resourcesData);
    // per-cell population/density arrays for tooltip
    this.cellPop = worldData.cellPop;
    this.cellDensity = worldData.cellDensity;
    this.scope = "ALL";
    this.selectedCity = null;
    this.selectedRegion = null;
    this.hoverCell = -1;
    this.hoverIcon = null;
    this.ownerByCode = Object.fromEntries(worldData.counties.map((c, i) => [c.code, i]));
  }

  setResources(res) {
    this.resources = res || { items: [], types: [] };
    this.resByCity = new Map();
    this.wondersByCity = {};
    for (const r of this.resources.items) {
      const l = this.resByCity.get(r.cbsa);
      l ? l.push(r) : this.resByCity.set(r.cbsa, [r]);
      if (r.type === "wonder" || r.featured) (this.wondersByCity[r.cbsa] = this.wondersByCity[r.cbsa] || []).push(r);
    }
  }

  async loadSources() {
    if (!this.sources) {
      const s = await loadJSON("sources", true);
      if (s) this.sources = s;
      for (const x of s || []) this.sourceById[x.id] = x;
    }
    return this.sources || [];
  }

  // ---- scope: all three countries, or one
  scopeName(iso = this.scope) { return iso === "ALL" ? "Europe" : this.nation.countries[iso].name; }
  scopeTotals() { return this.scope === "ALL" ? this.nation.nation : this.nation.countries[this.scope]; }
  scopeCities() { return this.scope === "ALL" ? this.cities : this.cities.filter(c => c.country === this.scope); }
  /** show the totals and rankings of one country (or "ALL") and fly there; the map itself always holds all three */
  setScope(iso, { fly = true } = {}) {
    iso = String(iso || "ALL").toUpperCase();
    this.scope = this.nation.countries[iso] ? iso : "ALL";
    renderTopbar(this);
    if (!this.explorer.el.hidden) this.explorer.render();
    if (fly) this.flyToOwners(o => this.scope === "ALL" || hd().countryOf[o] === this.scope);
  }
  /** frame the land of some provinces */
  frame(has) {
    const H = hd();
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < H.n; i++) {
      if (H.kind[i] !== KIND.LAND || !has(H.owner[i])) continue;
      const cx = H.cx[i], cy = H.cy[i];
      if (cx < x0) x0 = cx; if (cx > x1) x1 = cx; if (cy < y0) y0 = cy; if (cy > y1) y1 = cy;
    }
    const wide = innerWidth > 800;
    const panel = wide && document.body.classList.contains("panel-open") ? 400 : 0;
    const usableW = innerWidth * (wide && !panel ? 0.94 : 1) - 20 - panel, usableH = innerHeight - (wide ? 80 : 150);
    const s = Math.min(3, usableW / (x1 - x0 + 40), usableH / (y1 - y0 + 40));
    return { x: (x0 + x1) / 2 + panel / 2 / s, y: (y0 + y1) / 2 - (wide ? 16 : -10) / s, s };
  }
  flyToOwners(has) { const f = this.frame(has); this.cam.flyTo(f.x, f.y, f.s); }

  toggleLens(id) {
    if (LENS_STATE.def && LENS_STATE.def.id === id) this.setLens(null);
    else this.setLens(id);
  }

  setLens(id) {
    const def = id ? this.lensById[id] : null;
    invalidateLens(def);
    document.querySelectorAll(".lens-quick .lens-btn").forEach(b => {
      b.classList.toggle("active", def && b.dataset.lens === id);
    });
    renderLegend(this);
    this.renderStatic();
  }

  selectCity(c, { fly = true } = {}) {
    if (!c) return;
    this.selectedCity = c;
    this.selectedRegion = null;
    openCityPanel(this, c);
    this.renderOverlay();
    if (!fly) return;
    const [cx, cy] = project(c.cap_lon, c.cap_lat);
    this.cam.flyTo(cx, cy, Math.max(this.cam.s, 0.9));
  }

  openRegion(name) {
    const reg = this.nation.regions.find(r => fold(r.name) === fold(name) || r.code === name);
    if (!reg) return;
    this.selectedCity = null;
    this.selectedRegion = reg;
    openRegionPanel(this, reg);
    this.renderOverlay();
    this.flyToOwners(o => hd().regionOf[o] === reg.code);
  }

  clearSelection() {
    this.selectedCity = this.selectedRegion = null;
    closeCityPanel();
    this.renderOverlay();
  }
  selection() {
    if (this.selectedCity) { const o = this.ownerByCode[this.selectedCity.id]; return { key: "p" + o, has: q => q === o }; }
    if (this.selectedRegion) { const c = this.selectedRegion.code; return { key: "r" + c, has: q => hd().regionOf[q] === c }; }
    return null;
  }

  /** average of a rate over a country's people (weights: residents) */
  avgField(field, iso) {
    let num = 0, den = 0;
    for (const c of this.cities) {
      if ((iso && c.country !== iso) || c[field] == null || !isFinite(c[field])) continue;
      num += c[field] * c.population; den += c.population;
    }
    return den ? num / den : null;
  }
  avgShare(sector, iso) {
    let num = 0, den = 0;
    for (const c of this.cities) {
      if (iso && c.country !== iso) continue;
      const jobs = c.jobs || {};
      const tot = Object.values(jobs).reduce((a, b) => a + (b || 0), 0);
      if (!tot) continue;
      num += (jobs[sector] || 0);
      den += tot;
    }
    return den ? num / den : null;
  }
  hasSeaPort(cityId) {
    // a port only counts when it sits on (or beside) water: kills river/inland "ports"
    const w = world();
    const cols = w.grid.cols, rows = w.grid.rows;
    const isWater = i => i >= 0 && i < cols * rows && (w.water[i] === 1 || w.water[i] === 2); // 0 our land, 4 a neighbour's
    const nearWater = i => {
      const row = Math.floor(i / cols), col = i % cols;
      for (let dr = -1; dr <= 1; dr++) for (let dc = -1; dc <= 1; dc++) {
        const r2 = row + dr, c2 = col + dc;
        if (r2 >= 0 && r2 < rows && c2 >= 0 && c2 < cols && isWater(r2 * cols + c2)) return true;
      }
      return false;
    };
    return (this.resByCity.get(cityId) || []).some(r => r.type === "port" && nearWater(r.cell));
  }

  // The static layer (terrain, borders, banners...) is drawn into an offscreen canvas only when the view, lens
  // or data change; hover and selection are an overlay composited on top every frame.
  renderStatic() { this._staticDirty = true; this._schedule(); }
  renderOverlay() { this._schedule(); }
  _schedule() {
    if (!this._raf) this._raf = requestAnimationFrame(() => this._frame());
  }
  _frame() {
    this._raf = 0;
    const view = { dpr: this.dpr, cssWidth: this.cssWidth, cssHeight: this.cssHeight };
    if (this._staticDirty) {
      this._staticDirty = false;
      const q = new URLSearchParams(location.search);
      const skip = {};
      for (const k of ["rivers", "borders", "glyphs", "resources", "labels", "banners"]) if (q.has("no" + k)) skip[k] = true;
      const t0 = performance.now();
      drawStatic(this.sctx, this.cam, { ...view, banners: !skip.banners, resources: !skip.resources, skip });
      this.lastStaticMs = performance.now() - t0;
      this.minimap.draw();
      this._rehover = true;                    // badges moved under a resting mouse
    }
    if (this._rehover && this._mouse && !this.canvas.classList.contains("dragging")) { this._rehover = false; this.hover(this._mouse); }
    const ctx = this.ctx;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(this.scv, 0, 0);
    drawOverlay(ctx, this.cam, {
      ...view,
      hoverParent: this.hoverCell,
      hoverIcon: this.hoverIcon,
      selection: this.selection(),
    });
  }

  resize() {
    this.cssWidth = innerWidth; this.cssHeight = innerHeight;
    this.dpr = Math.min(devicePixelRatio || 1, 2.5);
    this.canvas.width = Math.round(this.cssWidth * this.dpr);
    this.canvas.height = Math.round(this.cssHeight * this.dpr);
    this.canvas.style.width = this.cssWidth + "px";
    this.canvas.style.height = this.cssHeight + "px";
    this.scv.width = this.canvas.width; this.scv.height = this.canvas.height;
    this.renderStatic();
  }

  openLandmark(item) {
    const city = this.cityById.get(item.cbsa);
    openLandmark(item, city, DATA_V);
  }

  /** the badge under a map point: the nearest one drawn within a comfortable reach */
  iconAt(km) {
    const pad = 5 / this.cam.s;
    let best = null, bestD = Infinity;
    for (const h of window.__ICON_HITS || []) {
      const d = Math.hypot(h.x - km.x, h.y - km.y);
      if (d < h.r + pad && d < bestD) { best = h; bestD = d; }
    }
    return best;
  }

  /** badge first, then the hex underneath; only the overlay is redrawn */
  hover(e) {
    const km = this.cam.toKm(e);
    const icon = this.iconAt(km);
    if (icon) {
      if (this.hoverIcon?.item !== icon.item || this.hoverIcon.x !== icon.x || this.hoverIcon.r !== icon.r || this.hoverCell !== -1) {
        this.hoverIcon = icon; this.hoverCell = -1;
        this.renderOverlay();
      }
      this.canvas.style.cursor = icon.item.lm ? "pointer" : "help";
      iconTooltip(this, icon.item, this.tt, e.clientX, e.clientY);
      return;
    }
    this.canvas.style.cursor = "";
    const i = hdAt(km.x, km.y), H = hd();
    const idx = i >= 0 && H.kind[i] === KIND.LAND ? H.parent[i] : -1;
    if (idx !== this.hoverCell || this.hoverIcon) { this.hoverCell = idx; this.hoverIcon = null; this.renderOverlay(); }
    if (idx >= 0) cellTooltip(this, idx, this.tt, e.clientX, e.clientY, H.owner[i]);
    else this.tt.hide();
  }

  run() {
    const canvas = document.getElementById("map");
    this.canvas = canvas;
    this.cam = new Camera(canvas, world());
    this.ctx = canvas.getContext("2d");
    this.scv = document.createElement("canvas");
    this.sctx = this.scv.getContext("2d");
    this.cam.onchange = () => this.renderStatic();
    this.cam.onclick = (km) => {
      // a badge with a story opens it; any other badge belongs to the province it stands in, even out at sea
      const icon = this.iconAt(km);
      if (icon) {
        if (icon.item.lm) this.openLandmark(icon.item);
        else this.selectCity(this.cityById.get(icon.item.cbsa), { fly: false });
        return;
      }
      const i = hdAt(km.x, km.y), H = hd();
      if (i >= 0 && H.kind[i] === KIND.LAND) { this.selectCity(this.cityById.get(world().counties[H.owner[i]].code)); return; }
      this.clearSelection();
    };
    this.cam.onhover = e => { this._mouse = { clientX: e.clientX, clientY: e.clientY }; this.hover(this._mouse); };
    this.cam.onleave = () => {
      this._mouse = null;
      this.tt.hide();
      if (this.hoverIcon || this.hoverCell >= 0) { this.hoverIcon = null; this.hoverCell = -1; this.renderOverlay(); }
    };

    // expose render-time globals for the renderer
    window.__RES_ORDER = resourceOrder(this.resources.items);
    // city banners: Italian provinces carry their capital's name; French and Spanish ones are shown by it (Lille, not Nord)
    const POP_COLOR = c => c.population > 1e6 ? { popColor: "#2f9e5b" } : c.population > 400e3 ? { popColor: "#c9a45c" } : { popColor: "#c05a4a" };
    const mkBanner = c => ({
      cell: c.cell, name: c.country === "IT" ? c.name : c.cap_name.split("/")[0], capital: c.capital,
      ...(([ax, ay]) => ({ ax, ay }))(project(c.cap_lon, c.cap_lat)),
      pop: Math.round(c.population / 1e3) >= 1000 ? (c.population / 1e6).toFixed(1) + "M" : Math.round(c.population / 1e3) + "k",
      popK: c.population, ...POP_COLOR(c),
    });
    window.__BANNERS = this.cities.slice().sort((a, b) => b.population - a.population).map(mkBanner);
    // region labels at centroid of their cities
    window.__REGION_LABELS = regionLabels(this.nation.regions, this.cities);
    window.__COUNTRY_LABELS = countryLabels(this.nation.countries);

    this.tt = new Tooltip();
    this.pedia = new Pedia(this);
    this.explorer = new Explorer(this);
    initScope(this);
    this.lensDock = initLenses(this);
    this.minimap = new Minimap(this, this.cam);
    initSearch(this);
    initHelp(this);
    document.getElementById("minimap").addEventListener("click", (e) => {
      const r = e.target.getBoundingClientRect();
      const sc = e.target.width / r.width;
      const x = (e.clientX - r.left) * sc - this.minimap._ox, y = (e.clientY - r.top) * sc - this.minimap._oy;
      this.cam.flyTo(x / this.minimap._sc, y / this.minimap._sc, this.cam.s);
    });
    addEventListener("resize", () => this.resize());

    // keyboard
    addEventListener("keydown", (e) => {
      if (e.target.tagName === "INPUT" || e.target.tagName === "SELECT") return;
      const quick = ["density", "gdp_pc", "unemployment", "age", "built"];
      if (e.key === "Escape") {
        const help = document.getElementById("help");
        if (help && !help.hidden) { help.hidden = true; return; }
        if (this.pedia && !this.pedia.el.hidden) { this.pedia.el.hidden = true; return; }
        if (this.explorer && !this.explorer.el.hidden) { this.explorer.el.hidden = true; return; }
        const menu = document.getElementById("scope-menu");
        if (!menu.hidden) { menu.hidden = true; return; }
        this.setLens(null);
      } else if (e.key === "l" || e.key === "L") {
        const cur = LENS_STATE.def ? quick.indexOf(LENS_STATE.def.id) : -1;
        this.setLens(quick[(cur + 1) % quick.length]);
      } else if (e.key === "e" || e.key === "E") this.explorer.toggle();
      else if (e.key === "a" || e.key === "A") this.pedia.open();
      else if (e.key === "?" ) document.getElementById("help").hidden = false;
      else if (e.key === "/") { e.preventDefault(); document.getElementById("search-input").focus(); }
    });

    renderTopbar(this);
    this.resize();
    // initial view: the land of all three countries, not the whole padded grid
    const f = this.frame(() => true);
    Object.assign(this.cam, { cx: f.x, cy: f.y, s: f.s });
    this.renderStatic();

    document.getElementById("loading").hidden = true;

    // deep links: ?country=IT|FR|ES&lens=<id>&city=<name|NUTS code|ISTAT code>&region=<name>&explorer=<metric>&pedia=<page>
    const q = new URLSearchParams(location.search);
    if (q.get("country")) {
      const v = fold(q.get("country"));
      const hit = Object.entries(this.nation.countries).find(([iso, c]) => iso.toLowerCase() === v || fold(c.name) === v || fold(c.native) === v);
      this.setScope(hit ? hit[0] : "ALL");
    }
    if (this.lensById[q.get("lens")]) this.setLens(q.get("lens"));
    if (q.get("region")) this.openRegion(q.get("region"));
    if (q.get("city")) {
      const v = fold(q.get("city"));
      const c = this.cities.find(c => fold(c.id) === v || c.istat === v || fold(c.name) === v) || this.cities.find(c => fold(c.cap_name).split("/").includes(v));
      if (c) this.selectCity(c);
    }
    if (q.get("pedia")) this.pedia.open(q.get("pedia"), q.get("src"));
    if (q.get("explorer")) this.explorer.open(q.get("explorer"));
  }
}

// Badge priority when icons compete for space: wonders, then rarer / bigger infrastructure. Fame (the number of Wikipedia
// editions with an article) lifts a place by up to three ranks, so Capri shows before an islet and the Louvre shows at all.
const RES_RANK = { wonder: 0, volcano: 2, nuclear: 1, airport: 2, port: 3, geothermal: 3, steel: 3, dam: 5, lng: 4, refinery: 4,
  university: 4, stadium: 4, opera: 4, cathedral: 5, ski: 5, power: 6, hydro: 7, wind: 5, solar: 6, lighthouse: 5, glacier: 6, island: 6,
  cape: 6, marine: 6, observatory: 7, castle: 7, synagogue: 7, aqueduct: 7, spa: 7, mine: 7, monastery: 8, theatre: 8, roman_villa: 8,
  palace: 9, archaeology: 9, military: 9, institute: 9 };
// too many to draw: only the famous ones get a badge (all are listed in tooltips and city panels)
const ONLY_FAMOUS = new Set(["museum", "library", "mountain", "lake", "beach", "cave", "hospital", "bridge"]);
/** airfields without scheduled traffic wait until there is room for them */
const rankOf = r => r.type === "airport" && !(r.value >= 0.3) && r.sl < 20 ? 8 : RES_RANK[r.type] ?? 9;
/** badge candidates for the three zoom bands, each sorted by priority, with their map coordinates */
function resourceOrder(items) {
  const cand = [];
  for (const r of items) {
    if (r.edge && r.type !== "wonder") continue;              // own soil, but drawn on the neighbour's hex
    const fame = r.sl >= 60 ? 3 : r.sl >= 30 ? 2 : r.sl >= 12 ? 1 : 0;
    if (ONLY_FAMOUS.has(r.type) && !r.featured && fame < 2) continue;
    cand.push({ r, k: r.featured ? -1 : r.type === "wonder" ? 0 : rankOf(r) - fame });
  }
  cand.sort((a, b) => a.k - b.k || b.r.sl - a.r.sl || (b.r.value || 0) - (a.r.value || 0));
  const band = max => {
    const l = cand.filter(c => c.k <= max);
    const x = new Float32Array(l.length), y = new Float32Array(l.length);
    l.forEach((c, i) => { [x[i], y[i]] = project(c.r.lon, c.r.lat); });
    return { items: l.map(c => c.r), x, y };
  };
  return { far: band(3), mid: band(6), near: band(9) };
}

// Region names sit on the region's own land: start from the population-weighted centre, then take the nearest fine
// cell that lies well inside the region (BFS depth from its edge), so arc-shaped Liguria is not labelled in the sea.
function regionLabels(regions, cities) {
  const H = hd();
  const cellsOf = new Map(regions.map(r => [r.code, []]));
  for (let i = 0; i < H.n; i++) if (H.kind[i] === KIND.LAND) cellsOf.get(H.regionOf[H.owner[i]]).push(i);
  const depth = new Int16Array(H.n);
  return regions.map(({ code, name }) => {
    let x = 0, y = 0, sum = 0;
    for (const c of cities) {
      if (c.reg !== code) continue;
      const [lx, ly] = project(c.cap_lon, c.cap_lat);
      x += lx * c.population; y += ly * c.population; sum += c.population;
    }
    x /= sum; y /= sum;
    const cells = cellsOf.get(code);
    const inReg = i => i >= 0 && H.kind[i] === KIND.LAND && H.regionOf[H.owner[i]] === code;
    let queue = [];
    for (const i of cells) for (let k = 0; k < 6; k++) if (!inReg(H.nb[i * 6 + k])) { depth[i] = 1; queue.push(i); break; }
    let maxD = queue.length ? 1 : 0;
    while (queue.length) {
      const next = [];
      for (const i of queue) for (let k = 0; k < 6; k++) {
        const j = H.nb[i * 6 + k];
        if (inReg(j) && !depth[j]) { depth[j] = depth[i] + 1; maxD = Math.max(maxD, depth[j]); next.push(j); }
      }
      queue = next;
    }
    const want = Math.min(maxD, 3);
    let best = -1, bestD = Infinity;
    for (const i of cells) {
      if (depth[i] < want) continue;
      const d = Math.hypot(H.cx[i] - x, H.cy[i] - y);
      if (d < bestD) { bestD = d; best = i; }
    }
    return { name: name.split("/")[0], x: best >= 0 ? H.cx[best] : x, y: best >= 0 ? H.cy[best] : y, size: cells.length };
  }).sort((a, b) => b.size - a.size);
}

/** country names for the widest view, on the middle of each country's land */
function countryLabels(countries) {
  const H = hd();
  return Object.entries(countries).map(([iso, c]) => {
    const cells = [];
    for (let i = 0; i < H.n; i++) if (H.kind[i] === KIND.LAND && H.countryOf[H.owner[i]] === iso) cells.push(i);
    const mean = a => cells.reduce((t, i) => t + a[i], 0) / cells.length;
    return { name: c.native, x: mean(H.cx), y: mean(H.cy) };
  });
}

async function main() {
  const [worldData, citiesData, nationData, lensesData, sourcesIndex, coreData, hdData] = await Promise.all([
    loadJSON("world"), loadJSON("cities"), loadJSON("nation"),
    loadJSON("lenses"), loadJSON("sources-index", true), loadJSON("resources-core", true), loadJSON("world_hd"),
  ]);
  setHD(expandHD(hdData), worldData);
  expandLenses(lensesData, worldData.owner.length);
  const resourcesData = expandResources(coreData, worldData.counties);
  setWorld(worldData, citiesData, resourcesData);
  window.__app = new App(worldData, citiesData, nationData, lensesData, sourcesIndex, resourcesData);
  window.__app.run();
}

// Resources are the heaviest file (170,000 places): first paint uses resources-core.json (wonders, stories, best-known places);
// the full set is fetched once the page is idle, cached like any other data file.
let loadingResources = false;
function loadFullResources() {
  if (loadingResources || (window.__app && !window.__app.resources.partial && window.__app.resources.items.length)) return;
  loadingResources = true;
  fetch(`data/resources.json?v=${DATA_V}`)
    .then(r => r.json())
    .then(raw => {
      const app = window.__app;
      if (!app) return;
      const fresh = expandResources(raw, app.worldData.counties);
      app.setResources(fresh);
      setWorld(app.worldData, app.cities, fresh);
      window.__RES_ORDER = resourceOrder(fresh.items);
      app.renderStatic();
      if (app.selectedCity) app.selectCity(app.selectedCity, { fly: false });
      if (app.pedia && !app.pedia.el.hidden) app.pedia.render();
    })
    .catch(err => console.warn("resources.json deferred load failed", err))
    .finally(() => { loadingResources = false; });
}
window.__loadFullResources = loadFullResources;
window.addEventListener("load", () => {
  const go = () => setTimeout(loadFullResources, 2500); // never competes with first paint
  if ("requestIdleCallback" in window) requestIdleCallback(go, { timeout: 4000 });
  else setTimeout(go, 1500);
});

main().catch(err => {
  const el = document.getElementById("loading");
  el.classList.add("error");
  el.textContent = "Failed to load the map: " + err.message;
  console.error(err);
});
