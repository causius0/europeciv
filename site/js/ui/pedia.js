// Almanac (pedia): methods, yields, lenses, wonders, resources, sources.
import { FLAG } from "./ui.js";
export class Pedia {
  constructor(app) {
    this.app = app;
    this.el = document.getElementById("pedia");
    this.nav = document.getElementById("pedia-nav");
    this.body = document.getElementById("pedia-body");
    this.page = "about";
    document.getElementById("btn-pedia").onclick = () => this.open();
    this.el.querySelector("[data-close]").onclick = () => this.el.hidden = true;
    this.el.addEventListener("click", e => { if (e.target === this.el) this.el.hidden = true; });
  }
  open(page, arg, extra) {
    this.page = page || this.page;
    this.el.hidden = false;
    this.render(arg, extra);
  }
  render(arg, extra) {
    const app = this.app;
    const pages = [
      ["about", "Method"],
      ["yields", "Yields & jobs"],
      ["lenses", "Lenses"],
      ["wonders", "Wonders"],
      ["resources", "Resources"],
      ["sources", "Sources"],
    ];
    this.nav.innerHTML = `<div class="hd">Almanac</div>` + pages.map(([id, name]) =>
      `<button data-p="${id}" class="${this.page === id ? "active" : ""}">${name}</button>`).join("");
    this.nav.querySelectorAll("button").forEach(b => b.onclick = () => { this.page = b.dataset.p; this.render(); });
    const B = this.body;
    if (this.page === "about") this.renderAbout(B, extra);
    else if (this.page === "yields") this.renderYields(B);
    else if (this.page === "lenses") this.renderLenses(B);
    else if (this.page === "wonders") this.renderWonders(B);
    else if (this.page === "resources") this.renderResources(B);
    else if (this.page === "sources") this.renderSources(B, arg);
  }
  renderAbout(B, metric) {
    const app = this.app;
    const C = app.nation.countries;
    B.innerHTML = `
      <h2>How this map is made</h2>
      <p>Italy, France and Spain lie on one map: one projection, one lattice, one colour scale per lens. Every hex is a real
      25 km tile. ${app.nation.nation.comuni.toLocaleString("en-US")} municipalities (${C.IT.comuni.toLocaleString("en-US")} comuni, ${C.FR.comuni.toLocaleString("en-US")} communes,
      ${C.ES.comuni.toLocaleString("en-US")} municipios) are each counted in one hex of their own province, so hexes always add up to provinces and provinces to countries.
      Where a hex straddles a border it goes to the province with most of its land and people, and every one of the ${app.cities.length} provincial
      capitals owns its own hex.</p>
      <p>The map shows metropolitan France with Corsica, and mainland Spain with the Balearics, Ceuta and Melilla. Overseas France
      and the Canary Islands are left out of the map and of every total. Neighbouring countries are drawn as quiet slate land, without data.</p>
      <p>What you <i>see</i> is drawn on a finer lattice of 8.3 km hexes (34,000 of them). Each takes its land or sea status, depth and
      hillshaded relief from the AWS Terrain tiles, lakes and towns from Natural Earth outlines, and its province from the official NUTS and ISTAT
      boundaries; its numbers (tooltips, lenses) come from the 25 km hex it belongs to, which lights up when you hover. Field, forest,
      olive-grove and mountain art is decorative, derived from altitude, rainfall and temperature.</p>
      <h3 class="grp">One baseline, one adapter</h3>
      <p>Every statistic starts from the same pan-European source for the three countries: Eurostat for people, money, work, health and
      tourism; GISCO for boundaries; JRC for built-up land; WorldClim for climate; UNESCO and Wikidata for landmarks. For Italy, ISTAT
      then replaces what it publishes in more detail: residents, ages, foreigners, births and deaths by comune, and life expectancy
      by province. Earthquakes come from INGV for Italy and EMSC for France and Spain, both at magnitude 2.5 and above.</p>
      <p>Rates are averaged with residents as weights. Where Eurostat publishes only a region (unemployment, income, hospital beds, students,
      researchers), all its provinces show the region's rate. Regional amounts, such as jobs by sector, are shared out by where people work.</p>
      <h3 class="grp">Terrain</h3>
      <p>Elevation comes from the AWS Terrain tile set at about 500 m: mean, maximum and standard deviation of the land in each hex. Under 85 m
      of standard deviation is <b>flat</b>; over 260 m, or a mean above 1,500 m, is <b>mountains</b>; peaks above 2,400 m are <b>alpine</b>.
      Temperature and rainfall are the 1970–2000 normals of WorldClim v2.1.</p>
      <h3 class="grp">Cities</h3>
      <p>The map's “cities” are Italy's ${C.IT.city.toLowerCase()} and metropolitan cities (107), France's départements (96) and Spain's provinces with Ceuta and
      Melilla (52). French and Spanish banners show the capital town. GDP is Eurostat's for ${app.nation.nation.gdp_year}: Italian and Spanish provinces share
      their region's figure for that year by their latest published provincial accounts. Each city's <b>districts</b> are rules applied against its own
      country's average: an <b>Industrial zone</b> when industry employs 20 % more than usual, a <b>Digital district</b> for information and
      communication, a <b>Campus</b> above 40,000 students, <b>Harbour</b> and <b>Airport hub</b> from the infrastructure register,
      <b>Leisure & tourism</b> when nights per resident far exceed the norm, and a <b>Food valley</b> where farming still employs many.</p>
      <p class="muted">Italian provinces follow ISTAT's 2024 boundaries; Sardinia's 2025–26 reform is not shown yet, because Eurostat still publishes
      the old provinces. Students and residents of French and Spanish provinces are Eurostat figures for ${C.FR.pop_year}; Italy's are ISTAT's for 1 January 2026.</p>
      <h3 class="grp">Wonders and landmarks</h3>
      <p>Every <b>UNESCO World Heritage</b> inscription on this land is a wonder, one marker per component (very large serial sites are thinned).
      The other 45 categories come from the same Wikidata queries in each country; Italy adds OpenStreetMap museums. Icons compete for space by
      kind and by how many Wikipedia editions write about them. Hover any icon, on land or at sea, to see what it is; the ones with a story open it.</p>
      <h3 class="grp">What this is</h3>
      <p>A browsable portrait of the real economy, not a playable game. ${app.sourcesCount} public datasets are reconciled
      on one grid; every lens, number and resource on the map can be traced to its dataset in the <b>Sources</b> page.
      Built with ZCode (GLM). Errors of interpretation are ours; the numbers themselves are the official ones.</p>`;
  }
  renderYields(B) {
    const app = this.app;
    const C = app.nation.countries, N = app.nation.nation, isos = Object.keys(C);
    const f = v => Math.round(v).toLocaleString("en-US");
    const row = (name, what, src, get, fmt = f) => `<tr><td>${name}</td><td>${what}<div class="muted">${src}</div></td>${
      isos.map(i => `<td class="num">${fmt(get(C[i]))}</td>`).join("")}<td class="num">${fmt(get(N))}</td></tr>`;
    B.innerHTML = `
      <h2>Yields — the Civ language</h2>
      <p>Real indicators are translated into the five classic yields. The top bar shows the total of the countries you chose.</p>
      <table>
        <tr><th>Yield</th><th>Real indicator</th>${isos.map(i => `<th class="num">${C[i].name}</th>`).join("")}<th class="num">All</th></tr>
        ${row("🍞 Food", "Agriculture, forestry & fishing jobs", "Eurostat lfst_r_lfe2en2, nama_10r_3empers", x => x.yields.food)}
        ${row("⚒️ Production", "Industry jobs (mining, manufacturing, energy, water)", "Eurostat lfst_r_lfe2en2, nama_10r_3empers", x => x.yields.production)}
        ${row("🪙 Gold", "Gross domestic product (current €)", "Eurostat nama_10r_2gdp, nama_10r_3gdp", x => x.yields.gold, v => "€" + (v / 1e12).toFixed(2) + "T")}
        ${row("🔬 Science", "R&D personnel (full-time equivalents)", "Eurostat rd_p_persreg", x => x.yields.science)}
        ${row("🎭 Culture", "Nights in tourist accommodation", "Eurostat tour_occ_nin3", x => x.yields.culture)}
      </table>
      <h3 class="grp">Citizens</h3>
      <p>A city's “citizens” are its real residents: ISTAT, 1 January 2026, in Italy; Eurostat, 1 January ${C.FR.pop_year}, in France and Spain.</p>`;
  }
  renderLenses(B) {
    const app = this.app;
    B.innerHTML = `<h2>Lenses</h2><p>Each lens recolours the map by one indicator, hex by hex, on a single scale for the three countries.</p>` +
      app.lenses.lenses.map(def => {
        const src = app.sourceById[def.source];
        return `<div class="lens-entry"><span class="le-ic">${def.emoji}</span><div>
          <h4>${def.name} <span class="muted">— ${def.unit}</span></h4>
          <div class="le-ramp" style="background:linear-gradient(90deg, ${def.ramp.join(",")})"></div>
          <p>${def.description}</p>
          <p class="muted">Source: ${src ? `${src.title} — ${src.publisher}` : def.source}</p>
        </div></div>`;
      }).join("");
  }
  renderWonders(B) {
    const app = this.app;
    const list = app.resources.items.filter(r => r.type === "wonder" && (app.scope === "ALL" || r.country === app.scope));
    const grouped = new Map();
    for (const r of list) {
      let g = grouped.get(r.name);
      if (!g) {
        g = { name: r.name, cities: new Set(), flags: new Set(), detail: String(r.detail || "").replace("UNESCO since ", ""), count: 0 };
        grouped.set(r.name, g);
      }
      g.count++;
      g.cities.add(r.city); g.flags.add(FLAG[r.country]);
    }
    const rows = [...grouped.values()].sort((a, b) => a.detail.localeCompare(b.detail) || a.name.localeCompare(b.name));
    B.innerHTML = `<h2>Wonders</h2>
      <p>Every UNESCO World Heritage site on this map in ${app.scope === "ALL" ? "Italy, France and Spain" : app.scopeName()}, from the official World Heritage List (${rows.length} sites, ${list.length} markers: many sites have several parts).
      Inscription year shown next to each name.</p>
      <table><tr><th>Wonder</th><th>Where</th><th class="num">Since</th></tr>` +
      rows.map(g =>
        `<tr><td>${[...g.flags].join("")} ${g.name}${g.count > 1 ? ` <span class="muted">(${g.count} sites)</span>` : ""}</td><td class="muted">${[...g.cities].slice(0, 6).join(", ")}${g.cities.size > 6 ? ` and ${g.cities.size - 6} more` : ""}</td><td class="num">${g.detail}</td></tr>`).join("") +
      `</table>`;
  }
  renderResources(B) {
    const app = this.app;
    if (app.resources.partial) window.__loadFullResources?.();
    const byType = {};
    for (const r of app.resources.items || []) (byType[r.type] = byType[r.type] || []).push(r);
    const types = Array.isArray(app.resources.types)
      ? app.resources.types
      : Object.entries(app.resources.types || {}).map(([id, t]) => ({ id, ...t }));
    const fmtSource = id => {
      if (!id) return "";
      if (app.sourceById[id]) return app.sourceById[id].title;
      const titleCase = s => s.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
      if (id.startsWith("wikidata_")) return `Wikidata — ${titleCase(id.slice("wikidata_".length))}`;
      return titleCase(id);
    };
    B.innerHTML = `<h2>Resources</h2><p>Real infrastructure and landmarks pinned to their coordinates: count in 🇮🇹 Italy · 🇫🇷 France · 🇪🇸 Spain.</p>` +
      (app.resources.partial ? `<p class="muted">Loading full resource counts…</p>` : "") +
      types.map(t => {
        const rs = byType[t.id] || [];
        const n = iso => rs.filter(r => r.country === iso).length.toLocaleString("en-US");
        return `<div class="src-entry"><div class="src-title">${t.emoji} ${t.name} <span class="src-vintage">🇮🇹 ${n("IT")} · 🇫🇷 ${n("FR")} · 🇪🇸 ${n("ES")}</span></div>
          <div class="src-desc">${t.description || ""}</div>
          <div class="src-files">Source: ${fmtSource(t.source)}</div></div>`;
      }).join("");
  }
  async renderSources(B, focus) {
    const app = this.app;
    if (!app.sources) {
      B.innerHTML = `<h2>Sources</h2><p class="muted">Loading ${app.sourcesCount} datasets…</p>`;
      await app.loadSources();
      if (this.page !== "sources") return;
      if (!app.sources) { B.innerHTML = `<h2>Sources</h2><p class="muted">The list of datasets could not be loaded. Open this page again to retry.</p>`; return; }
    }
    const srcs = app.sources.slice().sort((a, b) => (a.publisher + a.title).localeCompare(b.publisher + b.title));
    B.innerHTML = `<h2>Sources — ${app.sources.length} public datasets</h2>
      <p class="muted">Every dataset downloaded for this map, with publisher, licence and vintage. Files are checksummed (SHA-256) in the site's manifest, data/sources.json.</p>` +
      (focus ? `<p>Filter: <b>${focus}</b> — <a data-act="all">show all</a></p>` : "") +
      `<div id="src-list">` + srcs.map((s, i) => `
        <div class="src-entry" data-search="${(s.id + " " + s.title + " " + s.publisher).toLowerCase()}">
          <div class="src-title">${i + 1}. ${s.title}</div>
          <div class="src-pub">${s.publisher} · <span class="src-vintage">${s.vintage || ""}</span> · ${s.license || ""}</div>
          <div class="src-desc">${s.description || ""}</div>
          <div class="src-files">${(s.files || []).length} file(s) · ${s.files && s.files[0] && s.files[0].url ? `<a href="${s.files[0].url}" target="_blank" rel="noopener">${s.homepage || "link"}</a>` : ""}</div>
        </div>`).join("") + `</div>`;
    if (focus) {
      B.querySelectorAll(".src-entry").forEach(el => {
        if (!el.dataset.search.includes(focus.toLowerCase())) el.style.display = "none";
      });
      const all = B.querySelector('[data-act="all"]');
      if (all) all.onclick = () => this.render();
    }
  }
}
