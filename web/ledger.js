// A ledger stands in for the pencil of a picture that is kept. It notes what is to be painted, compares that with the last time,
// and paints only the places again where something differs: a flame, a dwarf's hammer, but not the wall between them.
// It knows what the drawing code uses: images, rectangles, lines, words, and clips that are upright rectangles. Anything else would need a line here.
const AHEAD = 12;    // so many entries the comparison looks ahead for one that was put in or left out
const PLACES = 12;   // at most so many places are painted one by one
const IMAGE = 0, FILL = 1, TEXT = 2, LINE = 3, FRAME = 4;

/** One thing that was painted. x, y, w, h as they were asked for, x0 to y1 the dots of the picture that it can touch. */
class Entry {
  constructor() {
    this.kind = FILL; this.img = null; this.color = ""; this.alpha = 1; this.smooth = false;
    this.sx = this.sy = this.sw = this.sh = this.x = this.y = this.w = this.h = 0;
    this.x0 = this.y0 = this.x1 = this.y1 = 0;
    this.more = null;   // what only few need: turned, clipped, lines and words
  }
}

const same = (a, b) => a.x === b.x && a.y === b.y && a.sx === b.sx && a.sy === b.sy && a.w === b.w && a.h === b.h && a.kind === b.kind && a.img === b.img
  && a.sw === b.sw && a.sh === b.sh && a.alpha === b.alpha && a.color === b.color && a.smooth === b.smooth && (a.more === b.more || a.more?.key === b.more?.key);

const inside = (o, p) => o.x0 >= p.x0 && o.y0 >= p.y0 && o.x1 <= p.x1 && o.y1 <= p.y1;
const area = (x0, y0, x1, y1) => (x1 - x0) * (y1 - y0);

/** Adds a box to the places. One that is near another is joined to it, because each place costs a clip and everything that reaches into it. */
function addPlace(places, x0, y0, x1, y1, dot) {
  for (let joined = true; joined;) {
    joined = false;
    let best = -1, least = Infinity;
    for (let i = 0; i < places.length; i++) {
      const p = places[i], more = area(Math.min(x0, p.x0), Math.min(y0, p.y0), Math.max(x1, p.x1), Math.max(y1, p.y1)) - area(p.x0, p.y0, p.x1, p.y1) - area(x0, y0, x1, y1);
      if (more < least) { least = more; best = i; }
    }
    if (best >= 0 && (least <= 1500 * dot * dot || places.length >= PLACES)) {
      const p = places[best];
      x0 = Math.min(x0, p.x0); y0 = Math.min(y0, p.y0); x1 = Math.max(x1, p.x1); y1 = Math.max(y1, p.y1);
      places.splice(best, 1);
      joined = true;
    }
  }
  places.push({ x0, y0, x1, y1 });
}

export class Ledger {
  constructor() {
    this.now = []; this.old = [];   // both keep their entries for the next time
    this.n = this.was = 0;
    this.stack = [];
    this.places = []; this.hits = [];
    this.vain = this.skip = 0;   // comparisons in a row that saved nothing, and how many pictures to paint whole before the next one
    this._reset();
  }

  _reset() {
    this.a = this.d = 1; this.b = this.c = this.e = this.f = 0;
    this._fill = this._stroke = "#000000"; this._alpha = 1; this._wide = 1; this._dash = null;
    this.font = "10px sans-serif"; this.textAlign = "start"; this.textBaseline = "alphabetic";
    this.lineDashOffset = 0; this.imageSmoothingEnabled = false;
    this.cut = null;
    this.path = []; this.stack.length = 0;
  }

  // As with a real one, a value that makes no sense changes nothing
  get fillStyle() { return this._fill; }
  set fillStyle(v) { if (v) this._fill = v; }
  get strokeStyle() { return this._stroke; }
  set strokeStyle(v) { if (v) this._stroke = v; }
  get globalAlpha() { return this._alpha; }
  set globalAlpha(v) { if (v >= 0 && v <= 1) this._alpha = v; }
  get lineWidth() { return this._wide; }
  set lineWidth(v) { if (v > 0) this._wide = v; }

  save() {
    const { a, b, c, d, e, f, _fill, _stroke, _alpha, _wide, _dash, font, textAlign, textBaseline, lineDashOffset, imageSmoothingEnabled, cut } = this;
    this.stack.push({ a, b, c, d, e, f, _fill, _stroke, _alpha, _wide, _dash, font, textAlign, textBaseline, lineDashOffset, imageSmoothingEnabled, cut });
  }
  restore() { if (this.stack.length) Object.assign(this, this.stack.pop()); }
  translate(x, y) { this.e += this.a * x + this.c * y; this.f += this.b * x + this.d * y; }
  scale(x, y) { this.a *= x; this.b *= x; this.c *= y; this.d *= y; }
  rotate(by) {
    const { a, b, c, d } = this, cos = Math.cos(by), sin = Math.sin(by);
    this.a = a * cos + c * sin; this.b = b * cos + d * sin; this.c = c * cos - a * sin; this.d = d * cos - b * sin;
  }
  setLineDash(dash) { this._dash = dash.length ? [...dash] : null; }

  // Corners are kept as the picture sees them: the map may turn between two of them
  beginPath() { this.path = []; }
  _corner(go, x, y) { this.path.push(go, this.a * x + this.c * y + this.e, this.b * x + this.d * y + this.f); }
  moveTo(x, y) { this._corner(0, x, y); }
  lineTo(x, y) { this._corner(1, x, y); }
  rect(x, y, w, h) { this._corner(0, x, y); this._corner(1, x + w, y); this._corner(1, x + w, y + h); this._corner(1, x, y + h); this._corner(1, x, y); }
  clip() {
    let { x0, y0, x1, y1 } = this._around(this.path);
    if (this.cut) { x0 = Math.max(x0, this.cut.x0); y0 = Math.max(y0, this.cut.y0); x1 = Math.min(x1, this.cut.x1); y1 = Math.min(y1, this.cut.y1); }
    this.cut = { x0, y0, x1: Math.max(x0, x1), y1: Math.max(y0, y1) };
  }
  _around(path) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (let i = 0; i < path.length; i += 3) {
      x0 = Math.min(x0, path[i + 1]); x1 = Math.max(x1, path[i + 1]);
      y0 = Math.min(y0, path[i + 2]); y1 = Math.max(y1, path[i + 2]);
    }
    return { x0, y0, x1, y1 };
  }

  drawImage(img, sx, sy, sw, sh, x, y, w, h) {
    if (sw === undefined) this._note(IMAGE, img, 0, 0, img.width, img.height, sx, sy, img.width, img.height);
    else if (x === undefined) this._note(IMAGE, img, 0, 0, img.width, img.height, sx, sy, sw, sh);
    else this._note(IMAGE, img, sx, sy, sw, sh, x, y, w, h);
  }
  fillRect(x, y, w, h) { this._note(FILL, null, 0, 0, 0, 0, x, y, w, h); }
  strokeRect(x, y, w, h) { this._note(FRAME, null, 0, 0, 0, 0, x, y, w, h); }
  measureText(words) { this.ctx.font = this.font; return this.ctx.measureText(words); }
  fillText(words, x, y) {
    const high = parseFloat(this.font.match(/([\d.]+)px/)?.[1]) || 16, wide = this.measureText(words).width, { textAlign: align } = this;
    const left = align === "center" ? wide / 2 : align === "right" || align === "end" ? wide : 0;
    this._note(TEXT, null, 0, 0, 0, 0, x - left - high / 4, y - 1.25 * high, wide + high / 2, 2.5 * high, { words, tx: x, ty: y });
  }
  stroke() {
    if (!this.path.length) return;
    const { x0, y0, x1, y1 } = this._around(this.path), { a, b, c, d, e, f } = this, by = Math.hypot(a, b) * this._wide;
    // The corners already are where they belong
    this.a = this.d = 1; this.b = this.c = this.e = this.f = 0;
    this._note(LINE, null, 0, 0, 0, 0, x0 - 2 * by, y0 - 2 * by, x1 - x0 + 4 * by, y1 - y0 + 4 * by, { path: this.path.slice(), by });
    this.a = a; this.b = b; this.c = c; this.d = d; this.e = e; this.f = f;
  }

  /** Writes an entry, unless nobody can see it. */
  _note(kind, img, sx, sy, sw, sh, x, y, w, h, more = null) {
    const { a, b, c, d, e, f, dot, cut } = this, plain = b === 0 && c === 0 && a > 0 && d > 0;
    if (!this._alpha || !w || !h) return;
    const edge = kind === FRAME ? this._wide : 0;
    let x0, y0, x1, y1;
    if (plain) {
      const p = a * (x - edge) + e, q = a * (x + w + edge) + e, r = d * (y - edge) + f, s = d * (y + h + edge) + f;
      x0 = Math.min(p, q); x1 = Math.max(p, q); y0 = Math.min(r, s); y1 = Math.max(r, s);
    } else {
      const l = x - edge, r = x + w + edge, o = y - edge, u = y + h + edge;
      x0 = Math.min(a * l, a * r) + Math.min(c * o, c * u) + e; x1 = Math.max(a * l, a * r) + Math.max(c * o, c * u) + e;
      y0 = Math.min(b * l, b * r) + Math.min(d * o, d * u) + f; y1 = Math.max(b * l, b * r) + Math.max(d * o, d * u) + f;
    }
    let held = null;   // the clip, if it takes something away
    if (cut && (x0 < cut.x0 || y0 < cut.y0 || x1 > cut.x1 || y1 > cut.y1)) {
      held = cut;
      x0 = Math.max(x0, cut.x0); y0 = Math.max(y0, cut.y0); x1 = Math.min(x1, cut.x1); y1 = Math.min(y1, cut.y1);
    }
    x0 = Math.max(0, Math.floor(x0 * dot + 0.001)); y0 = Math.max(0, Math.floor(y0 * dot + 0.001));
    x1 = Math.min(this.wide, Math.ceil(x1 * dot - 0.001)); y1 = Math.min(this.high, Math.ceil(y1 * dot - 0.001));
    if (!(x1 > x0 && y1 > y0)) return;

    const o = this.now[this.n] ??= new Entry();
    this.n++;
    o.kind = kind; o.img = img; o.sx = sx; o.sy = sy; o.sw = sw; o.sh = sh;
    o.alpha = this._alpha; o.smooth = this.imageSmoothingEnabled;
    o.color = kind === IMAGE ? "" : kind === FILL || kind === TEXT ? this._fill : this._stroke;
    o.x0 = x0; o.y0 = y0; o.x1 = x1; o.y1 = y1;
    if (plain && !held && (kind === IMAGE || kind === FILL)) {
      o.x = a * x + e; o.y = d * y + f; o.w = a * w; o.h = d * h; o.more = null;
      return;
    }
    o.x = x; o.y = y; o.w = w; o.h = h;
    const m = more || {};
    m.a = a; m.b = b; m.c = c; m.d = d; m.e = e; m.f = f; m.cut = held;
    m.key = `${a},${b},${c},${d},${e},${f}`;
    if (held) m.key += `|${held.x0},${held.y0},${held.x1},${held.y1}`;
    if (kind === TEXT) {
      m.font = this.font; m.align = this.textAlign; m.base = this.textBaseline;
      m.key += `|${m.font}|${m.align}|${m.base}|${m.words}`;
    } else if (kind === LINE || kind === FRAME) {
      m.by ??= this._wide; m.dash = this._dash; m.from = this.lineDashOffset;
      m.key += `|${m.by}|${m.dash}|${m.from}|${m.path || ""}`;
    }
    o.more = m;
  }

  /** Opens it for a picture with so many dots, dot of them for each pixel. */
  open(ctx, dot, wide = ctx.canvas.width, high = ctx.canvas.height) {
    const { now, n } = this;
    this.now = this.old; this.old = now; this.was = n; this.n = 0;
    this.ctx = ctx; this.dot = dot; this.wide = wide; this.high = high;
    this._reset();
    return this;
  }

  /** Closes it, and paints what has changed since the last time, or the whole picture. clear: false if the first entry covers all there was. */
  close(whole = false, clear = true) {
    const { ctx: g, now, n, places, dot, wide, high } = this;
    places.length = 0;
    let all = n;
    if (!whole && this.skip > 0) { this.skip--; whole = true; }
    if (!whole) {
      this._compare();
      if (!places.length) return this.vain = 0;
      let again = 0;
      for (const p of places) { again += 2; for (let i = 0; i < n; i++) { const o = now[i]; if (o.x0 < p.x1 && o.x1 > p.x0 && o.y0 < p.y1 && o.y1 > p.y0) again++; } }
      if (again >= n * 0.9) { whole = true; this.skip = Math.min(8, 2 ** this.vain++ - 1); } else { all = again; this.vain = 0; }
    }
    g.setTransform(dot, 0, 0, dot, 0, 0);
    g.globalAlpha = this.gAlpha = 1;
    g.imageSmoothingEnabled = this.gSmooth = false;
    this.gFill = null;
    if (whole) {
      if (clear) g.clearRect(0, 0, wide / dot, high / dot);
      for (let i = 0; i < n; i++) this._paint(g, now[i]);
      return all;
    }
    for (const p of places) this._place(g, p, clear);
    return all;
  }

  /**
   * Paints one place again. What reaches over its edge is cut off, which costs a graphics card nothing.
   * A clip costs a TV as much as five images, so only what is turned, and lines and words, get one.
   */
  _place(g, p, clear) {
    const { now, n, dot, hits } = this;
    let clip = false;
    hits.length = 0;
    for (let i = 0; i < n; i++) {
      const o = now[i];
      if (o.x0 >= p.x1 || o.x1 <= p.x0 || o.y0 >= p.y1 || o.y1 <= p.y0) continue;
      hits.push(o);
      if ((o.more || o.smooth) && !inside(o, p)) clip = true;
    }
    const { gAlpha, gSmooth, gFill } = this, x0 = p.x0 / dot, y0 = p.y0 / dot, x1 = p.x1 / dot, y1 = p.y1 / dot;
    if (clip) {
      g.save();
      if (dot !== 1) g.setTransform(1, 0, 0, 1, 0, 0);   // whole dots, so that the edge of the place leaves no seam
      g.beginPath();
      g.rect(p.x0, p.y0, p.x1 - p.x0, p.y1 - p.y0);
      g.clip();
      if (dot !== 1) g.setTransform(dot, 0, 0, dot, 0, 0);
    }
    if (clear) g.clearRect(x0, y0, x1 - x0, y1 - y0);
    for (const o of hits) {
      if (clip || inside(o, p)) { this._paint(g, o); continue; }
      const l = Math.max(o.x, x0), t = Math.max(o.y, y0), w = Math.min(o.x + o.w, x1) - l, h = Math.min(o.y + o.h, y1) - t;
      if (!(w > 0 && h > 0)) continue;
      if (o.alpha !== this.gAlpha) g.globalAlpha = this.gAlpha = o.alpha;
      if (o.kind === IMAGE) {
        if (this.gSmooth) g.imageSmoothingEnabled = this.gSmooth = false;
        const kx = o.sw / o.w, ky = o.sh / o.h;
        g.drawImage(o.img, o.sx + (l - o.x) * kx, o.sy + (t - o.y) * ky, w * kx, h * ky, l, t, w, h);
      } else {
        if (o.color !== this.gFill) g.fillStyle = this.gFill = o.color;
        g.fillRect(l, t, w, h);
      }
    }
    if (clip) { g.restore(); Object.assign(this, { gAlpha, gSmooth, gFill }); }
  }

  /** Goes through both lists side by side. What is in both, in the same order, looks the same as long as nothing else touches it: the boxes of all the rest are the places to paint. */
  _compare() {
    const { old, now, was, n, places, dot } = this, lost = o => addPlace(places, o.x0, o.y0, o.x1, o.y1, dot);
    let i = 0, j = 0;
    while (i < was && j < n) {
      const a = old[i], b = now[j];
      if (same(a, b)) { i++; j++; continue; }
      let skip = 0, add = 0;
      if (a.x !== b.x || a.y !== b.y || a.img !== b.img || a.kind !== b.kind) {   // else it is the same thing in its next pose
        for (let k = 1; k <= AHEAD; k++) {
          if (j + k < n && same(a, now[j + k])) { add = k; break; }
          if (i + k < was && same(old[i + k], b)) { skip = k; break; }
        }
      }
      if (add) while (add--) lost(now[j++]);
      else if (skip) while (skip--) lost(old[i++]);
      else { lost(a); lost(b); i++; j++; }
    }
    while (i < was) lost(old[i++]);
    while (j < n) lost(now[j++]);
  }

  _paint(g, o) {
    const m = o.more;
    if (o.alpha !== this.gAlpha) g.globalAlpha = this.gAlpha = o.alpha;
    if (!m) {
      if (o.kind === IMAGE) {
        if (o.smooth !== this.gSmooth) g.imageSmoothingEnabled = this.gSmooth = o.smooth;
        g.drawImage(o.img, o.sx, o.sy, o.sw, o.sh, o.x, o.y, o.w, o.h);
      } else {
        if (o.color !== this.gFill) g.fillStyle = this.gFill = o.color;
        g.fillRect(o.x, o.y, o.w, o.h);
      }
      return;
    }
    g.save();
    if (m.cut) { g.beginPath(); g.rect(m.cut.x0, m.cut.y0, m.cut.x1 - m.cut.x0, m.cut.y1 - m.cut.y0); g.clip(); }
    g.transform(m.a, m.b, m.c, m.d, m.e, m.f);
    if (o.kind === IMAGE) {
      g.imageSmoothingEnabled = o.smooth;
      g.drawImage(o.img, o.sx, o.sy, o.sw, o.sh, o.x, o.y, o.w, o.h);
    } else if (o.kind === FILL) {
      g.fillStyle = o.color;
      g.fillRect(o.x, o.y, o.w, o.h);
    } else if (o.kind === TEXT) {
      g.fillStyle = o.color; g.font = m.font; g.textAlign = m.align; g.textBaseline = m.base;
      g.fillText(m.words, m.tx, m.ty);
    } else {
      g.strokeStyle = o.color; g.lineWidth = m.by;
      g.setLineDash(m.dash || []); g.lineDashOffset = m.from;
      if (o.kind === FRAME) g.strokeRect(o.x, o.y, o.w, o.h);
      else {
        g.beginPath();
        for (let i = 0; i < m.path.length; i += 3) if (m.path[i]) g.lineTo(m.path[i + 1], m.path[i + 2]); else g.moveTo(m.path[i + 1], m.path[i + 2]);
        g.stroke();
      }
    }
    g.restore();
  }
}
