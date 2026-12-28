/**
 * The terminals in the mines. Every command that runs has one of its own. When all of a mine are taken, the mine is dug further.
 *
 * A terminal: { project, n, x, y, w, h, standX, standY, face, state, since, until, key, unitId, job }
 *   n: its number in the mine, in the order in which they are taken. x, y, w, h: its tiles.
 *   standX, standY, face: where a dwarf works at it, and which way he looks. standX can lie between two tiles.
 *   state: "off", "run", "ok" or "fail". since: when it was lit. until: when the colour of the end goes out.
 *   key: the command that has it, null when it is free. unitId: the agent of this command. job: what is known of it: { l, w, t }.
 */
export class Terminals {
  /** dig(project) digs the mine of a project further. It gives the new terminals, or an empty list when no rock is left. */
  constructor(dig) {
    this.dig = dig;
    this._empty();
  }

  _empty() {
    this.all = [];
    this.mines = new Map();    // project: its terminals
    this.byKey = new Map();
    this.byTile = new Map();
  }

  /** New ones stand dark in the mine. */
  add(project, list) {
    const mine = this.mines.get(project) || [];
    this.mines.set(project, mine);
    for (const con of list) {
      Object.assign(con, { project, n: mine.length, state: "off", since: 0, until: 0, key: null, unitId: null, job: null });
      mine.push(con);
      this.all.push(con);
      for (let y = con.y; y < con.y + con.h; y++) for (let x = con.x; x < con.x + con.w; x++) this.byTile.set((y << 10) | x, con);
    }
  }

  of(key) { return this.byKey.get(key) || null; }
  ofUnit(unitId) { return this.all.filter(c => c.unitId === unitId); }
  at(x, y) { return this.byTile.get((y << 10) | x) || null; }

  /** The terminal that is pointed at: on it, or on the number of its agent, which stands before it while he is elsewhere. */
  pointed(x, y, units) {
    const behind = this.at(x, y - 1), u = behind && units.get(behind.unitId);
    const number = u && y === behind.standY && Math.abs(x - behind.standX) < 1 && (u.x !== behind.standX || u.y !== y);
    return this.at(x, y) || (number ? behind : null);
  }

  /**
   * The terminal of a command: the one that it has, or a free one, which is lit now.
   * near: where its dwarf stands; he stays there if he can. taken: the tiles where others stand, (y << 10) | x. t: the time.
   * Null when all are taken and no rock is left.
   */
  claim(project, key, unitId, { job = null, near = null, taken = null, t = 0 } = {}) {
    let con = this.byKey.get(key);
    if (!con) {
      const free = c => !c.key && !(taken && (taken.has((c.standY << 10) | c.standX) || taken.has((c.standY << 10) | Math.round(c.standX))));
      const find = () => { const mine = this.mines.get(project) || []; return mine.find(c => free(c) && c.state === "off") || mine.find(free); };
      con = near && near.project === project && free(near) ? near : find();
      if (!con) {
        const more = this.dig(project);
        if (more.length) {
          this.add(project, more);
          this.onDig?.(project, more);
        }
        con = find();
      }
      if (!con) return null;
      Object.assign(con, { key, unitId, state: "run", since: t, until: 0, job: null });
      this.byKey.set(key, con);
    }
    if (job) con.job = job;
    return con;
  }

  /** The command has ended. Its terminal shows how until the time `until`, or goes dark at once. */
  release(key, state = "off", until = 0) {
    const con = this.byKey.get(key);
    if (!con) return;
    this.byKey.delete(key);
    Object.assign(con, { key: null, unitId: null, state, until }, state === "off" ? { job: null } : {});
  }

  releaseUnit(id) {
    for (const con of this.ofUnit(id)) this.release(con.key);
  }

  /** The colours of the ends go out. */
  expire(t) {
    for (const c of this.all) if (!c.key && c.state !== "off" && t >= c.until) Object.assign(c, { state: "off", until: 0, job: null });
  }

  /** All go dark: the page jumps to another time. */
  reset() {
    this.byKey.clear();
    for (const c of this.all) Object.assign(c, { state: "off", since: 0, until: 0, key: null, unitId: null, job: null });
  }

  /** The live screens wait while a past day is shown. */
  save() { return this.all.filter(c => c.state !== "off").map(c => ({ ...c })); }

  restore(before) {
    this.reset();
    for (const { project, n, state, since, until, key, unitId, job } of before) {
      const con = this.mines.get(project)?.[n];
      if (!con) continue;
      Object.assign(con, { state, since, until, key, unitId, job });
      if (key) this.byKey.set(key, con);
    }
  }

  /** The world is built anew. Every command keeps its terminal. */
  rebuild(build) {
    const before = this.all;
    this._empty();
    build();
    this.restore(before);
  }
}

/** Past days and old recordings know only one job per dwarf. */
export function commandKey(u, job) {
  return job.j == null ? `u:${u.id}` : `c${job.j}`;
}

/** What runs now and what the dwarf still has to show. Other commands keep running without him. */
export function syncTerminals(sim, u, taken) {
  const terms = sim.world.terminals, wanted = new Map();
  const want = job => wanted.set(commandKey(u, job), job);
  for (const c of u.cmds) if (c.bg || u.status === "working") want(c);
  if (u.status === "working" && u.job?.k === "command") want(u.job);
  if (sim.stillWorks(u)) for (const act of u.acts) if (act.k === "command" && !act.stay) want(act);

  for (const con of terms.ofUnit(u.id)) if (con.project !== u.project || !wanted.has(con.key)) terms.release(con.key);   // also in the mine that he has left for another project
  const mine = terms.mines.get(u.project);
  if (!mine && !sim.world.projectInfo.has(u.project)) return;
  const near = mine?.find(con => u.x === con.standX && u.y === con.standY) || null;
  for (const [key, job] of wanted) {
    const { l, w, t } = job;
    const con = terms.claim(u.project, key, u.id, { near, taken, job: { l, w, t }, t: sim.simTime });
    if (con) con.state = job.s === "block" ? "fail" : "run";
  }
}
