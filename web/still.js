// The picture of everything that stands still, in both looks. After a small change only the tiles that changed are painted again,
// and those that the camera does not see wait for the frames after it.
import { takeOut, together } from "./changes.js";

const EDGE = 4;             // tiles around the view that are painted with it
const PIECE = [14, 12];     // tiles painted at once where nobody looks

const SPARE = 48, NEXT = 30, MOST_HIGH = 16384, MOST_DOTS = 16e6;   // a canvas grows by so many rows, has room for so many more at least, and can be so many pixels high. A phone shows none with more dots

/** So high a canvas is made for a map of so many rows: with room for the next halls, because a higher canvas has to be copied. */
export const roomFor = (rows, t, wide) => Math.max(rows * t, Math.min(Math.ceil((rows + NEXT) / SPARE) * SPARE * t, MOST_HIGH, Math.floor(MOST_DOTS / wide / t) * t));

/** A canvas with room for so many rows and the same picture from the top on. */
export function taller(canvas, rows, t, settings) {
  const c = document.createElement("canvas");
  c.width = canvas.width;
  c.height = roomFor(rows, t, c.width);
  c.getContext("2d", settings).drawImage(canvas, 0, 0);
  return c;
}

export class StillMap {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.ctx = this.canvas.getContext("2d", { alpha: false });
    this.tile = 0;
    this.high = 0;    // the height of the map in pixels. The canvas can be higher, and what lies there is of no use
    this.todo = [];   // boxes that are not painted yet
  }

  /**
   * paint(ctx, box) paints the tiles of a box and nothing beside them. Without a view everything is painted now.
   * late are boxes that have to be painted again. Tells whether something was painted.
   */
  update(world, t, paint, view = null, late = []) {
    if (this.tile !== t) this.version = -1;
    this.tile = t;
    const { whole, boxes } = world.news(this);
    this.high = world.height * t;
    if (whole) {
      this.canvas.width = world.width * t;
      this.canvas.height = roomFor(world.height, t, this.canvas.width);
      this.todo = boxes;
    } else {
      if (this.canvas.height < this.high) this.canvas = taller(this.canvas, world.height, t, { alpha: false });
      if (boxes.length) this.todo = together(this.todo.concat(boxes), world.height);
    }
    this.ctx = this.canvas.getContext("2d", { alpha: false });
    let now = this.todo;
    if (view && now.length) {
      const x = Math.floor(view.x / EDGE) * EDGE, y = Math.floor(view.y / EDGE) * EDGE;
      now = takeOut(now, { x, y, w: Math.ceil((view.x + view.w) / EDGE) * EDGE - x, h: Math.ceil((view.y + view.h) / EDGE) * EDGE - y });
    } else this.todo = [];
    for (const box of now) this._box(box, paint);
    for (const box of late) this._box(box, paint);
    return now.length + late.length > 0;
  }

  /** Paints a piece of what nobody sees yet. */
  rest(paint) {
    const { x, y } = this.todo[0];
    for (const box of takeOut(this.todo, { x, y, w: PIECE[0], h: PIECE[1] })) this._box(box, paint);
  }

  /** Paints a box again that was painted too early. */
  late(box, paint) { this._box(box, paint); }

  _box(box, paint) {
    const { ctx, tile: t } = this;
    ctx.save();
    ctx.imageSmoothingEnabled = false;
    ctx.beginPath();
    ctx.rect(box.x * t, box.y * t, box.w * t, box.h * t);
    ctx.clip();
    paint(ctx, box);
    ctx.restore();
  }

  /** True if the camera sees nothing but the map. */
  covers({ camX, camY, viewW, viewH, tile }) {
    const k = this.tile / tile;
    return camX >= 0 && camY >= 0 && (camX + viewW) * k <= this.canvas.width && (camY + viewH) * k <= this.high;
  }

  /** Copies the part that the camera sees. */
  show(ctx, { camX, camY, viewW, viewH, tile, dpr }) {
    const k = this.tile / tile, x = Math.max(0, camX), y = Math.max(0, camY), w = Math.min(this.canvas.width / k, camX + viewW) - x, h = Math.min(this.high / k, camY + viewH) - y;
    if (!(w > 0 && h > 0)) return;
    ctx.imageSmoothingEnabled = k > dpr;   // it is made smaller
    ctx.drawImage(this.canvas, x * k, y * k, w * k, h * k, x - camX, y - camY, w, h);
    ctx.imageSmoothingEnabled = false;
  }
}
