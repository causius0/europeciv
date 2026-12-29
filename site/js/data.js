// Decoders for the compact data files (written by tools/build_hd.py, build_world.py and publish.py).

/** [value, count, value, count...] -> plain array */
export function unrle(a) {
  const out = [];
  for (let i = 0; i < a.length; i += 2) for (let k = a[i + 1]; k > 0; k--) out.push(a[i]);
  return out;
}

export function expandHD(hd) {
  if (hd.enc !== "rle") return hd;
  const out = { ...hd, enc: null };
  for (const k of ["kind", "elev", "emax", "relief", "cover", "owner", "parent"]) out[k] = unrle(hd[k]);
  return out;
}

/** lens values are stored for land hexes only; the app indexes them by hex */
export function expandLenses(data, nCells) {
  for (const l of data.lenses) {
    const v = new Array(nCells).fill(null);
    data.cells.forEach((c, i) => { v[c] = l.values[i]; });
    l.values = v;
  }
  return data;
}

/** columns -> records {type, name, lon, lat, cell, cbsa, city, country, value, detail, sl, lm, featured, emoji, unit, typeName} */
export function expandResources(d, counties) {
  if (!d || d.v !== 3) return d || { items: [], types: [] };
  const types = Object.fromEntries(d.types.map(t => [t.id, t]));
  const p = unrle(d.p), cell = unrle(d.cell);
  const items = new Array(d.name.length);
  let i = 0;
  for (const [type, n] of d.runs) {
    const t = types[type];
    for (let k = 0; k < n; k++, i++) {
      const c = counties[p[i]];
      items[i] = {
        type, name: d.name[i], lon: d.lon[i] / 1e4, lat: d.lat[i] / 1e4, cell: cell[i], cbsa: c.code, city: c.name, country: c.country,
        value: null, detail: "", sl: d.sl[i], lm: null, featured: false, edge: false, emoji: t.emoji, unit: t.unit, typeName: t.name,
      };
    }
  }
  for (const k of ["value", "detail", "lm", "featured", "edge"]) for (let j = 0; j < d[k].length; j += 2) items[d[k][j]][k] = d[k][j + 1];
  return { items, types: d.types, partial: d.partial, counts: d.counts };
}
