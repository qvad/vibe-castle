// Stable numbers (1, 2, 3...) for agents that work or wait.
// An agent gets the lowest free number when it starts and keeps it until it finishes.

export class UnitNumbers {
  constructor() {
    this.mode = "live";
    this.byId = new Map();
  }

  sync(sim) {
    if (this.mode !== sim.mode) {
      this.mode = sim.mode;
      this.byId.clear();
    }
    const active = [];
    const activeIds = new Set();
    for (const u of sim.activeUnits.values()) {
      if (u.status === "working" || u.status === "waiting") {
        active.push(u);
        activeIds.add(u.id);
      }
    }
    for (const id of [...this.byId.keys()]) {
      if (!activeIds.has(id)) this.byId.delete(id);
    }
    const used = new Set(this.byId.values());
    const fresh = active
      .filter(u => !this.byId.has(u.id))
      .sort((a, b) => (b.status === "waiting") - (a.status === "waiting")
        || (a.since || 0) - (b.since || 0)
        || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    let next = 1;
    for (const u of fresh) {
      while (used.has(next)) next++;
      this.byId.set(u.id, next);
      used.add(next);
    }
  }

  of(id) { return this.byId.get(id) ?? null; }

  unitFor(sim, num) {
    for (const [id, n] of this.byId.entries()) {
      if (n === num) return sim.activeUnits.get(id) || null;
    }
    return null;
  }

  sortActive(units) {
    return [...units].sort((a, b) => {
      const wa = a.status === "waiting" ? 0 : 1;
      const wb = b.status === "waiting" ? 0 : 1;
      if (wa !== wb) return wa - wb;
      const na = this.byId.get(a.id) ?? 9999;
      const nb = this.byId.get(b.id) ?? 9999;
      return na - nb || (a.id < b.id ? -1 : 1);
    });
  }

  snapshot() {
    return Object.fromEntries(this.byId.entries());
  }
}
