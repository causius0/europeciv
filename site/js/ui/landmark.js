// Landmark story card: description + history of a landmark, quoted from Wikipedia (CC BY-SA 4.0) with facts from
// Wikidata. Texts live in data/landmarks.json (built by tools/landmarks.py), fetched the first time a card opens.

let storiesPromise = null;
function stories(dataV) {
  if (!storiesPromise) {
    storiesPromise = fetch(`data/landmarks.json?v=${dataV}`)
      .then(r => (r.ok ? r.json() : { landmarks: {} }))
      .then(d => d.landmarks || {})
      .catch(() => ({}));
  }
  return storiesPromise;
}

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const paras = text => String(text || "").split(/\n\s*\n/).filter(Boolean).map(p => `<p>${esc(p)}</p>`).join("");
/** display form of a resource name: tags stripped, first letter capitalised ("stadio San Nicola" -> "Stadio San Nicola") */
export const displayName = s => { const t = String(s || "").replace(/<[^>]+>/g, "").trim(); return t.charAt(0).toUpperCase() + t.slice(1); };

function el() {
  let m = document.getElementById("landmark");
  if (m) return m;
  m = document.createElement("div");
  m.id = "landmark";
  m.className = "modal";
  m.hidden = true;
  m.innerHTML = `<div class="lm-card panel" role="dialog" aria-modal="true" aria-labelledby="lm-title">
      <button class="icon-btn close" aria-label="Close">✕</button><div class="lm-body"></div></div>`;
  document.body.appendChild(m);
  const close = () => { m.hidden = true; };
  m.querySelector(".close").onclick = close;
  m.addEventListener("click", e => { if (e.target === m) close(); });
  addEventListener("keydown", e => { if (e.key === "Escape" && !m.hidden) { e.stopPropagation(); close(); } }, true);
  return m;
}

/** true when the item has a story in landmarks.json */
export const hasStory = r => !!(r && r.lm);

/** open the card for a resource item; `city` (optional) names where it is */
export async function openLandmark(item, city, dataV) {
  const m = el();
  const body = m.querySelector(".lm-body");
  const kind = `<div class="lm-kind">${esc(item.typeName || "Landmark")}${city ? " · " + esc(city.name) : ""}</div>`;
  const h2 = (name, sub) => `<h2 id="lm-title"><span class="emoji">${item.emoji || "🏛️"}</span> ${esc(name)}</h2>`
    + (sub ? `<div class="lm-sub">${esc(sub)}</div>` : "");
  const local = displayName(item.name);
  body.innerHTML = kind + h2(local) + `<div class="muted">Loading…</div>`;
  m.hidden = false;
  m.querySelector(".close").focus();
  const s = (await stories(dataV))[item.lm];
  // featured landmarks: English article title, local name underneath; UNESCO sites keep their official listing name
  const head = s && item.featured && s.title && s.title.toLowerCase() !== local.toLowerCase()
    ? kind + h2(s.title, local) : kind + h2(local);
  if (!s) {
    body.innerHTML = head + `<p class="muted">No description recorded for this landmark yet.</p>`;
    return;
  }
  const facts = Object.entries(s.facts || {}).map(([k, v]) =>
    `<div class="lm-fact"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("");
  body.innerHTML = head
    + (facts ? `<div class="lm-facts">${facts}</div>` : "")
    + `<div class="lm-text">${paras(s.summary)}</div>`
    + (s.history ? `<h3>History</h3><div class="lm-text">${paras(s.history)}</div>` : "")
    + `<div class="lm-foot">Text from the Wikipedia article
         <a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>
         (<a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a>),
         facts from <a href="${esc(s.wikidata)}" target="_blank" rel="noopener">Wikidata</a>.</div>`;
}
