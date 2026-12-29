// Opens the map in Chromium and uses it like a visitor would. `npm test` serves site/ itself; BASE=https://… tests a running copy.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { chromium } from "playwright";

const root = new URL("../site/", import.meta.url).pathname;
const types = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png" };
const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/\/$/, "/index.html");
  try { const body = await readFile(join(root, path)); res.writeHead(200, { "content-type": types[extname(path)] || "text/plain" }); res.end(body); }
  catch { res.writeHead(404); res.end(); }
});
await new Promise(r => server.listen(0, "127.0.0.1", r));
const BASE = process.env.BASE || `http://127.0.0.1:${server.address().port}/`;
const browser = await chromium.launch({ channel: process.env.CHANNEL });
let fails = 0;
const ok = (good, what, detail = "") => { if (!good) fails++; console.log((good ? "ok    " : "FAIL  ") + what, detail); };

async function open(query = "") {
  const p = await browser.newPage({ viewport: { width: 1440, height: 900 } }), errors = [];
  p.on("console", m => { if (m.type() === "error") errors.push(m.text()); });
  p.on("pageerror", e => errors.push(e.message));
  p.on("response", r => { if (r.status() >= 400) errors.push(r.status() + " " + r.url()); });
  await p.goto(BASE + query);
  await p.waitForFunction(() => window.__app && document.getElementById("loading").hidden, null, { timeout: 30000 });
  await p.waitForTimeout(700);
  return { p, errors };
}
const text = (p, sel) => p.textContent(sel);
const view = (p, lon, lat, s) => p.evaluate(async ([lon, lat, s]) => {
  const { project } = await import(new URL("js/render/hd.js", document.baseURI)), a = window.__app;
  a.cam._flight = null; [a.cam.cx, a.cam.cy] = project(lon, lat); a.cam.s = s; a.renderStatic();
  await new Promise(r => setTimeout(r, 250));
}, [lon, lat, s]);

async function links() {
  const name = p => text(p, ".cp-name");
  for (const [query, read, want] of [
    ["?country=FR&lens=gdp_pc", async p => (await text(p, ".brand-text")) + (await text(p, "#legend")), /france[^]*GDP/i],
    ["?city=Sevilla", name, /^Sevilla$/], ["?city=201", name, /^Torino$/], ["?region=Corse", name, /^Corse$/],
    ["?explorer=unemployment&country=ES", async p => String((await p.$$(".yr-row")).length), /^52$/],
    ["?pedia=sources", async p => { await p.waitForSelector("#src-list"); return text(p, "#src-list"); }, /WorldClim/],
    ["?country=xx&lens=zz&region=qq&city=none", p => text(p, ".brand-text"), /europe/i],
  ]) {
    const { p, errors } = await open(query), got = await read(p);
    ok(want.test(got.trim()) && !errors.length, "link " + query, errors.join());
    await p.close();
  }
}

async function interface_() {
  const { p, errors } = await open();
  for (const [iso, people] of [["FR", "66,"], ["ES", "46,"], ["IT", "58,"], ["ALL", "172,"]]) {
    if (await p.isHidden("#scope-menu")) await p.click("#btn-scope");
    await p.click(`#scope-menu [data-scope=${iso}]`); await p.waitForTimeout(750);
    ok((await text(p, "#turn")).includes(people), "scope " + iso, await text(p, "#turn"));
  }
  for (const [q, want] of [["malaga", "Málaga"], ["marseille", "Bouches-du-Rhône"], ["bari", "Bari"], ["bretagne", "Bretagne"]]) {
    await p.fill("#search-input", q); await p.waitForTimeout(80); await p.keyboard.press("Enter"); await p.waitForTimeout(300);
    ok((await text(p, ".cp-name")) === want, "search " + q, await text(p, ".cp-name"));
  }
  await p.evaluate(() => window.__app.clearSelection());
  for (const id of await p.evaluate(() => window.__app.lenses.lenses.map(l => l.id))) {
    await p.evaluate(i => window.__app.setLens(i), id);
    const t = await text(p, "#legend");
    if (/undefined|NaN/.test(t)) ok(false, "lens " + id, t);
  }
  await p.evaluate(() => window.__app.setLens(null));
  await p.click("#btn-explorer");
  for (const m of await p.$$eval("#yr-metric option", o => o.map(x => x.value))) {
    await p.selectOption("#yr-metric", m);
    const n = (await p.$$(".yr-row")).length;
    if (n < 250) ok(false, "explorer metric " + m, n + " rows");
  }
  await p.click(".yr-close");
  await p.click("#btn-pedia");
  for (const page of ["yields", "lenses", "wonders", "resources", "sources"]) {
    await p.click(`#pedia-nav [data-p=${page}]`); await p.waitForTimeout(500);
    const t = await text(p, "#pedia-body");
    ok(t.length > 400 && !/undefined|NaN/.test(t), "almanac " + page);
  }
  ok(!errors.length, "no errors in the interface", errors.join());
  await p.close();
}

async function icons() {
  const { p, errors } = await open();
  await p.evaluate(async () => {
    window.__loadFullResources();
    while (window.__app.resources.partial) await new Promise(r => setTimeout(r, 100));
    const a = window.__app, draw = a.renderStatic.bind(a);
    window.__n = 0; a.renderStatic = (...x) => { window.__n++; return draw(...x); };
  });
  for (const [where, lon, lat, s] of [["Balearics", 2.4, 39.6, 2], ["Bretagne", -3.9, 48.2, 2.2], ["Sardinia", 9.2, 41.2, 2.4]]) {
    await view(p, lon, lat, s);
    const all = await p.evaluate(async () => {
      const { hdAt, hd } = await import(new URL("js/render/hd.js", document.baseURI)), a = window.__app;
      return window.__ICON_HITS.map(h => ({ x: (h.x - a.cam.cx) * a.cam.s + innerWidth / 2, y: (h.y - a.cam.cy) * a.cam.s + innerHeight / 2,
        name: h.item.name, story: !!h.item.lm, sea: hd().kind[hdAt(h.x, h.y)] === 0 })).filter(h => h.x > 280 && h.x < 1420 && h.y > 60 && h.y < 650);
    });
    await p.evaluate(() => { window.__n = 0; });
    const silent = [];
    for (const h of all) {
      await p.mouse.move(h.x, h.y); await p.waitForTimeout(20);
      const [name, cursor] = await p.evaluate(() => [window.__app.hoverIcon?.item.name, document.getElementById("map").style.cursor]);
      if (name !== h.name || (cursor === "pointer") !== h.story) silent.push(h.name);
    }
    const sea = all.filter(h => h.sea);
    ok(!silent.length && sea.length > 3 && await p.evaluate(() => window.__n) === 0, `${where}: ${all.length} icons answer, ${sea.length} at sea, map not redrawn`, silent.join());
    const story = sea.find(h => h.story);
    if (story) {
      await p.mouse.click(story.x, story.y); await p.waitForTimeout(500);
      ok(await p.isVisible("#lm-title"), "a click at sea opens " + story.name);
      await p.keyboard.press("Escape");
    }
  }
  ok(!errors.length, "no errors on the map", errors.join());
  await p.close();
}

await Promise.all([links(), interface_(), icons()]);
await browser.close(); server.close();
console.log(fails ? `\n${fails} failed` : "\nall passed");
process.exit(fails ? 1 : 0);
