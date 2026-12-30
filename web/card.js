// "What is this?" framed card over the map: appears on hover (after a short pause) or tap,
// stays near the pointer (never under it, never outside the map), and updates live numbers.
import { describeTarget, pickHoverTarget } from "./explain.js";
import { collectSignBoxes } from "./bubbles.js";
import { el } from "./screens.js";
import { scale } from "./tv.js";

const HOVER_DELAY_MS = 220;

export class InfoCard {
  constructor(mapPane, canvas, world, sim, renderer, numbers, pickUnit) {
    this.mapPane = mapPane;
    this.canvas = canvas;
    this.world = world;
    this.sim = sim;
    this.renderer = renderer;
    this.numbers = numbers;
    this.pickUnit = pickUnit;

    this.el = el("div", "hidden");
    this.el.id = "info-card";
    this.mapPane.append(this.el);

    this.timer = null;
    this.visible = false;
    this.pinned = false;
    this.target = null;
    this.anchor = { x: 0, y: 0 };   // in mapPane local CSS px
    this.lastDesc = null;
    this._lastSig = "";
    this._lastRefresh = 0;
  }

  _localPt(clientX, clientY) {
    const r = this.mapPane.getBoundingClientRect();
    return { x: (clientX - r.left) / scale, y: (clientY - r.top) / scale };
  }

  _targetKey(t) {
    if (!t) return "";
    if (t.type === "dwarf") return `d:${t.unit.id}`;
    return `${t.type}:${t.kind || ""}:${t.project || ""}:${t.terminal ? t.terminal.n : ""}`;
  }

  _pickHoverUnit(tx, ty) {
    let best = null, bestD = 0.9;
    for (const u of this.sim.activeUnits.values()) {
      const d = Math.hypot(u.x - tx, u.y - ty);
      if (d < bestD) { bestD = d; best = u; }
    }
    return best;
  }

  onPointerMove(clientX, clientY, dragging) {
    if (dragging) { this.hide(); return; }
    const tile = this.renderer.screenToTile(clientX, clientY);
    const room = this.world.getRoom(tile.x, tile.y);
    this.renderer.hover = this.world.inBounds(tile.x, tile.y) ? { x: tile.x, y: tile.y, room } : null;

    if (this.pinned) return;
    const dwarf = this._pickHoverUnit(tile.x, tile.y);
    const next = pickHoverTarget(this.world, this.sim, tile.x, tile.y, dwarf);
    const pt = this._localPt(clientX, clientY);
    if (!next) {
      this._clearTimer();
      this._hideCard();
      return;
    }
    const same = this._targetKey(next) === this._targetKey(this.target);
    this.target = next;
    this.anchor = pt;
    if (this.visible) {
      this._renderCard(true);
    } else if (!same || !this.timer) {
      this._clearTimer();
      this.timer = setTimeout(() => { this.timer = null; this._show(); }, HOVER_DELAY_MS);
    }
  }

  onPointerLeave() {
    this._clearTimer();
    if (!this.pinned) {
      this.renderer.hover = null;
      this._hideCard();
    }
  }

  /** Click on a hall's room or workshop keeps the card open without moving the camera. */
  onCanvasClick(clientX, clientY, isTouch = false) {
    const tile = this.renderer.screenToTile(clientX, clientY);
    const room = this.world.getRoom(tile.x, tile.y);
    const next = pickHoverTarget(this.world, this.sim, tile.x, tile.y, null);

    if (isTouch) {
      if (this.visible && (!next || this._targetKey(next) === this._targetKey(this.target))) {
        this.hide();
        return;
      }
      if (next) {
        this.renderer.hover = { x: tile.x, y: tile.y, room };
        this.target = next;
        this.anchor = this._localPt(clientX, clientY);
        this.pinned = true;
        this._show();
      } else {
        this.hide();
      }
      return;
    }

    // Desktop click (dwarves and works already handled by caller)
    if (next && (next.type === "room" || next.type === "hall" || next.type === "place")) {
      const samePinned = this.pinned && this._targetKey(next) === this._targetKey(this.target);
      if (samePinned) { this.hide(); return; }
      this.renderer.hover = { x: tile.x, y: tile.y, room };
      this.target = next;
      this.anchor = this._localPt(clientX, clientY);
      this.pinned = true;
      this._show();
    } else {
      this.hide();
    }
  }

  hide() {
    this._clearTimer();
    this.pinned = false;
    this.renderer.hover = null;
    this._hideCard();
  }

  _hideCard() {
    this.visible = false;
    this.target = null;
    this.lastDesc = null;
    this._lastSig = "";
    this.el.classList.add("hidden");
  }

  _clearTimer() {
    if (this.timer) { clearTimeout(this.timer); this.timer = null; }
  }

  _show() {
    if (!this.target) return;
    this.visible = true;
    this.el.classList.remove("hidden");
    this._renderCard(true);
  }

  refresh(nowMs) {
    if (this._layout !== this.world.projectOrder) {
      this._layout = this.world.projectOrder;
      const at = this.renderer.hover;
      if (at && this.target?.type !== "dwarf") {
        at.room = this.world.getRoom(at.x, at.y);
        this.target = pickHoverTarget(this.world, this.sim, at.x, at.y);
        if (!this.target) this.hide();
      }
    }
    if (!this.visible || !this.target) return;
    if (nowMs - this._lastRefresh < 500) return;
    this._lastRefresh = nowMs;
    this._renderCard(false);
  }

  _renderCard(reposition) {
    if (!this.visible || !this.target) return;
    if (this.target.type === "dwarf") {
      const fresh = this.sim.activeUnits.get(this.target.unit.id);
      if (!fresh) { this.hide(); return; }
      this.target = { ...this.target, unit: fresh };
    }
    const desc = describeTarget(this.world, this.sim, this.target, this.numbers);
    if (!desc) { this._hideCard(); return; }
    this.lastDesc = desc;
    const sig = `${desc.title}|${desc.titleColor}|${desc.lines.map(l => `${l.color}:${l.text}`).join("|")}`;
    if (sig !== this._lastSig) {
      this._lastSig = sig;
      this.el.replaceChildren(
        el("div", `card-title c-${desc.titleColor || "yellow"}`, desc.title),
        ...desc.lines.map(l => el("div", `card-line c-${l.color || "white"}`, l.text)),
      );
      reposition = true;
    }
    if (reposition) this._position();
  }

  _position() {
    const pw = this.mapPane.clientWidth, ph = this.mapPane.clientHeight;
    const cw = this.el.offsetWidth || 220, ch = this.el.offsetHeight || 60;
    const ax = this.anchor.x, ay = this.anchor.y, gap = 16;
    const signs = collectSignBoxes(this.renderer);
    const hitsSign = (x, y) => signs.some(s => x < s.x + s.w && x + cw > s.x && y < s.y + s.h && y + ch > s.y);
    const underPtr = (x, y) => ax >= x - 4 && ax <= x + cw + 4 && ay >= y - 4 && ay <= y + ch + 4;

    const candidates = [
      [ax + gap, ay + gap],
      [ax - cw - gap, ay + gap],
      [ax + gap, ay - ch - gap],
      [ax - cw - gap, ay - ch - gap],
      [ax + gap, Math.max(4, Math.min(ph - ch - 4, ay - ch / 2))],
      [ax - cw - gap, Math.max(4, Math.min(ph - ch - 4, ay - ch / 2))],
    ];

    let chosen = null;
    for (const [rx, ry] of candidates) {
      const x = Math.round(rx), y = Math.round(ry);
      if (x >= 4 && y >= 4 && x + cw <= pw - 4 && y + ch <= ph - 4 && !underPtr(x, y) && !hitsSign(x, y)) {
        chosen = [x, y]; break;
      }
    }
    if (!chosen) {
      for (const [rx, ry] of candidates) {
        const x = Math.round(Math.max(4, Math.min(pw - cw - 4, rx)));
        const y = Math.round(Math.max(4, Math.min(ph - ch - 4, ry)));
        if (!underPtr(x, y)) { chosen = [x, y]; break; }
      }
    }
    const [fx, fy] = chosen || [Math.max(4, Math.min(pw - cw - 4, Math.round(ax + gap))), Math.max(4, Math.min(ph - ch - 4, Math.round(ay + gap)))];
    this.el.style.left = `${fx}px`;
    this.el.style.top = `${fy}px`;
  }

  debugState() {
    if (!this.visible || !this.lastDesc) return null;
    const r = this.el.getBoundingClientRect();
    return {
      visible: true,
      pinned: this.pinned,
      title: this.lastDesc.title,
      lines: this.lastDesc.lines.map(l => l.text),
      rect: { left: Math.round(r.left), top: Math.round(r.top), right: Math.round(r.right), bottom: Math.round(r.bottom) },
    };
  }
}
