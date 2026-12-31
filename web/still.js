// The picture of everything that stands still, in both looks. After a small change only the tiles that changed are painted again.

export class StillMap {
  constructor() {
    this.canvas = document.createElement("canvas");
    this.ctx = this.canvas.getContext("2d", { alpha: false });
    this.tile = 0;
  }

  /** paint(ctx, box) paints the tiles of a box and nothing beside them. */
  update(world, t, paint) {
    const { canvas, ctx } = this;
    if (this.tile !== t) this.version = -1;
    this.tile = t;
    const { whole, boxes } = world.news(this);
    if (whole) {
      canvas.width = world.width * t;
      canvas.height = world.height * t;
      ctx.imageSmoothingEnabled = false;
    }
    for (const box of boxes) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(box.x * t, box.y * t, box.w * t, box.h * t);
      ctx.clip();
      paint(ctx, box);
      ctx.restore();
    }
  }

  /** Copies the part that the camera sees. */
  show(ctx, { camX, camY, viewW, viewH, tile, dpr }) {
    const k = this.tile / tile, x = Math.max(0, camX), y = Math.max(0, camY), w = Math.min(this.canvas.width / k, camX + viewW) - x, h = Math.min(this.canvas.height / k, camY + viewH) - y;
    if (!(w > 0 && h > 0)) return;
    ctx.imageSmoothingEnabled = k > dpr;   // it is made smaller
    ctx.drawImage(this.canvas, x * k, y * k, w * k, h * k, x - camX, y - camY, w, h);
    ctx.imageSmoothingEnabled = false;
  }
}
