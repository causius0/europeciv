// Camera: pan/zoom over the km-space world, and the geometry of the 25 km statistics grid (pointy-top hexes, odd rows shifted right).

export class Camera {
  constructor(canvas, world) {
    this.canvas = canvas;
    this.w = world; // {width, height, grid}
    this.s = 0.28;              // css px per km
    this.cx = world.width / 2;  // centre in km
    this.cy = world.height / 2;
    this.minS = 0.12; this.maxS = 6;
    this.onchange = null;
    this.onhover = null;
    this.onclick = null;
    this._bind();
  }

  _bind() {
    const c = this.canvas;
    let drag = null, moved = 0;
    c.addEventListener("pointerdown", e => {
      c.setPointerCapture(e.pointerId);
      this._flight = null;
      drag = { x: e.clientX, y: e.clientY, cx: this.cx, cy: this.cy };
      moved = 0;
      c.classList.add("dragging");
    });
    c.addEventListener("pointermove", e => {
      if (!drag) { if (this.onhover) this.onhover(e); return; }
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      moved = Math.max(moved, Math.abs(dx) + Math.abs(dy));
      if (moved > 3) {
        this.cx = drag.cx - dx / this.s;
        this.cy = drag.cy - dy / this.s;
        this.clamp();
        this.emit();
      }
    });
    c.addEventListener("pointerup", e => {
      c.classList.remove("dragging");
      if (drag && moved <= 3) {
        const km = this.toKm(e);
        this.onclick && this.onclick(km, e);
      }
      drag = null;
    });
    c.addEventListener("pointercancel", () => { drag = null; c.classList.remove("dragging"); });
    c.addEventListener("pointerleave", () => { if (!drag && this.onleave) this.onleave(); });
    c.addEventListener("wheel", e => {
      e.preventDefault();
      this._flight = null;
      const f = Math.exp(-e.deltaY * 0.0016);
      this.zoomAt(e.clientX, e.clientY, f);
    }, { passive: false });
  }

  zoomAt(px, py, f) {
    const rect = this.canvas.getBoundingClientRect();
    const kmx = this.cx + (px - rect.left - rect.width / 2) / this.s;
    const kmy = this.cy + (py - rect.top - rect.height / 2) / this.s;
    this.s = Math.max(this.minS, Math.min(this.maxS, this.s * f));
    this.cx = kmx - (px - rect.left - rect.width / 2) / this.s;
    this.cy = kmy - (py - rect.top - rect.height / 2) / this.s;
    this.clamp();
    this.emit();
  }

  clamp() {
    const m = 300;
    this.cx = Math.max(-m, Math.min(this.w.width + m, this.cx));
    this.cy = Math.max(-m, Math.min(this.w.height + m, this.cy));
  }

  toKm(e) {
    const rect = this.canvas.getBoundingClientRect();
    return {
      x: this.cx + (e.clientX - rect.left - rect.width / 2) / this.s,
      y: this.cy + (e.clientY - rect.top - rect.height / 2) / this.s,
    };
  }

  flyTo(x, y, s) {
    const from = { cx: this.cx, cy: this.cy, s: this.s };
    const to = { cx: x, cy: y, s: s || Math.max(this.s, 0.5) };
    const t0 = performance.now();
    const D = 480;
    const flight = this._flight = {};              // a newer flight, a drag or the wheel ends this one
    const tick = (now) => {
      if (this._flight !== flight) return;
      const t = Math.min(1, (now - t0) / D);
      const e = 1 - Math.pow(1 - t, 3);
      this.cx = from.cx + (to.cx - from.cx) * e;
      this.cy = from.cy + (to.cy - from.cy) * e;
      this.s = from.s + (to.s - from.s) * e;
      this.emit();
      if (t < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  emit() { this.onchange && this.onchange(); }
}

// Hex index math shared by renderer & picking.
export function hexLayout(world) {
  const { radius: R, cols, rows } = world.grid;
  return { R, cols, rows, pitchX: Math.sqrt(3) * R, pitchY: 1.5 * R };
}

export function cellCentre(layout, idx) {
  const row = Math.floor(idx / layout.cols), col = idx % layout.cols;
  return [col * layout.pitchX + (row % 2 ? layout.pitchX / 2 : 0), row * layout.pitchY];
}
