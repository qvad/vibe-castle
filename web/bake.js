// Small pictures that are put together once and then copied with a single call: a dwarf with his sash, a bubble with its words.
// They share one canvas, because a graphics card copies many pieces of one picture faster than pieces of many pictures.
const SIZE = 1024, REST_MS = 5000;
const MOST_LARGE = 12, UNUSED = 120;   // so many pictures too large for it have a canvas of their own. One that was not shown for so many frames makes room

const lost = [];
/** Calls f when the browser has taken back the memory of its graphics card: every picture kept until then is empty. */
export const whenLost = f => { lost.push(f); };
export const forgetKept = () => lost.forEach(f => f());

export class Bakery {
  constructor() {
    this.entries = new Map();
    this.canvas = this.ctx = null;
    this.sig = "";
    this.on = this.whole = false;
    this.restUntil = 0;
    this._emptiedAt = -Infinity;
    this.frame = 0;
    this.turn = 0;   // counts how often the shared canvas was emptied: after that, the same place shows something else
    this._clear();
  }

  _clear() {
    this.turn++;
    this.entries.clear();
    this.large = new Map();
    this.seen = new Set();
    this.queue = new Map();
    this.shelves = [];
    this.bottom = 0;
    this.ctx?.clearRect(0, 0, SIZE, SIZE);
  }

  /** Before each frame. Pictures are made for one size of the tiles. On a screen with broken pixel sizes only boards are kept, because small pictures would lose pixels. */
  begin(tile, dpr) {
    const sig = `${tile}|${dpr}`;
    if (sig !== this.sig) { this.sig = sig; this.whole = Number.isInteger(dpr); this.dpr = this.whole ? dpr : 1; this._clear(); }
    this.on = performance.now() >= this.restUntil;
    this.frame++;
  }

  /** Copies the picture to x, y, which are whole numbers. False if there is none yet: then call make(). */
  put(ctx, key, x, y) {
    const e = this.entries.get(key);
    if (!e || !this.on) return false;
    e.used = this.frame;
    ctx.drawImage(e.canvas, e.x, e.y, e.pw, e.ph, x + e.ox, y + e.oy, e.w, e.h);
    return true;
  }

  /**
   * Paints it straight away, and keeps it from the second time on. paint(g) has its zero point at x, y
   * and stays within the box ox, oy, w, h around it. It must leave globalAlpha at 1.
   * always: also on a screen with broken pixel sizes, for letters, which are best painted in whole pixels.
   */
  make(ctx, key, x, y, ox, oy, w, h, paint, always = false) {
    ctx.translate(x, y);
    paint(ctx);
    ctx.translate(-x, -y);
    if (!this.on || !(this.whole || always) || this.entries.has(key)) return;
    if (this.seen.has(key)) this.queue.set(key, { ox, oy, w, h, paint });
    else { if (this.seen.size > 4000) this.seen.clear(); this.seen.add(key); }
  }

  /** After each frame: all new pictures at once, so that the shared canvas changes only once. */
  flush() {
    if (!this.queue.size) return;
    if (!this.canvas) {
      this.canvas = document.createElement("canvas");
      this.canvas.width = this.canvas.height = SIZE;
      this.ctx = this.canvas.getContext("2d");
    }
    const { dpr } = this, todo = this.queue;
    this.queue = new Map();
    for (const [key, { ox, oy, w, h, paint }] of todo) {
      const pw = Math.ceil(w * dpr), ph = Math.ceil(h * dpr);
      const large = pw > SIZE / 2 || ph > SIZE / 2, at = large ? { x: 0, y: 0 } : this._room(pw + 1, ph + 1);
      if (large && !this._place()) continue;
      if (!at) {   // full: start again, and if that happens too often, paint without it for a while
        const now = performance.now();
        if (now - this._emptiedAt < REST_MS) this.restUntil = now + REST_MS;
        this._emptiedAt = now;
        this._clear();
        return;
      }
      const canvas = large ? Object.assign(document.createElement("canvas"), { width: pw, height: ph }) : this.canvas, g = large ? canvas.getContext("2d") : this.ctx;
      g.save();
      g.beginPath();
      g.rect(at.x, at.y, pw, ph);
      g.clip();
      g.imageSmoothingEnabled = false;
      g.setTransform(dpr, 0, 0, dpr, at.x - ox * dpr, at.y - oy * dpr);
      paint(g);
      g.restore();
      const entry = { canvas, x: at.x, y: at.y, pw, ph, ox, oy, w: pw / dpr, h: ph / dpr, used: this.frame };
      this.entries.set(key, entry);
      if (large) this.large.set(key, entry);
    }
  }

  /** Makes room for one more large picture, if there is one that nobody looks at. */
  _place() {
    if (this.large.size < MOST_LARGE) return true;
    for (const [key, e] of this.large) {
      if (this.frame - e.used <= UNUSED) continue;
      this.large.delete(key);
      this.entries.delete(key);
      return true;
    }
    return false;
  }

  /** A free place on a shelf that is a little higher than the picture at most. */
  _room(w, h) {
    const high = Math.ceil(h / 8) * 8;
    let shelf = this.shelves.find(s => s.h === high && s.x + w <= SIZE);
    if (!shelf) {
      if (this.bottom + high > SIZE) return null;
      shelf = { x: 0, y: this.bottom, h: high };
      this.bottom += high;
      this.shelves.push(shelf);
    }
    const at = { x: shelf.x, y: shelf.y };
    shelf.x += w;
    return at;
  }
}
