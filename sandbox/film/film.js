// Runs in the page before the game: a clock that only film.py moves on, and answers from the recorded feed.
(() => {
  const R = window.__REC, Real = Date, first = R.start; let now = first, ids = 0, raf = [];
  const timers = new Map(), at = list => { let hit = list[0]; for (const e of list) { if (e[0] > now) break; hit = e; } return hit && hit[1]; };
  window.Date = class extends Real { constructor(...a) { if (a.length) super(...a); else super(now); } static now() { return now; } };
  performance.now = () => now - first;
  localStorage.setItem("castle-seen-hint", "1");   // the hint of the first visit would cover the map
  let seed = 437; Math.random = () => { seed = seed * 16807 % 2147483647; return (seed - 1) / 2147483646; };   // every showing is the same
  window.setTimeout = (f, d = 0, ...a) => (timers.set(++ids, { at: now + d, f, a }), ids);
  // Every 30 s the page asks for the whole state anew. A recorded one may be older than the events that the page already has, so here it gets the state only once.
  window.setInterval = (f, d, ...a) => (d < 30000 && timers.set(++ids, { at: now + d, f, a, every: d }), ids);
  window.clearTimeout = window.clearInterval = id => timers.delete(id);
  window.requestAnimationFrame = f => raf.push(f);
  window.fetch = async url => {
    const u = new URL(url, location.href), q = u.searchParams; let data = [];
    if (u.pathname === "/api/state") data = { ...structuredClone(at(R.states)), now, run: 1, machine: at(R.machines) };
    else if (u.pathname === "/api/events") {
      const after = +q.get("after"), events = R.events.filter(e => e[0] <= now && e[1].i > after).map(e => structuredClone(e[1]));
      data = { ...structuredClone(at(R.besides)), events, cursor: events.length ? events.at(-1).i : after, run: 1, machine: at(R.machines) };
    } else if (u.pathname === "/api/console") { const c = at(R.consoles) || {}; data = Object.fromEntries(q.getAll("id").filter(i => c[i]).map(i => [i, c[i].slice(-(+q.get("n") || 6))])); }
    else if (u.pathname === "/api/unit") data = at(R.units[q.get("id")] || []) || {};
    return { ok: true, status: 200, json: async () => data };
  };
  // The camera of a close-up: it stands at a tile (at), or follows agents (ids). It has weight: it sets off and stops softly, within about `ease` ms. With `down` an open screen is read to its end.
  const cam = { at: null, ids: [], x: { v: 0 }, y: { v: 0 }, row: { v: 0, at: 0 }, tile: 32, ease: 700, wide: false, down: false }; window.__cam = cam;
  const glide = (a, to, dt) => {
    if (a.at === undefined) a.at = to;
    const w = 2 / cam.ease, x = w * dt, e = 1 / (1 + x + 0.48 * x * x + 0.235 * x ** 3), off = a.at - to, s = (a.v + w * off) * dt;
    a.v = (a.v - w * s) * e; a.at = to + (off + s) * e; return a.at;
  };
  // What would be heard, and when: the sound track is made from it afterwards.
  let cues = []; window.__cues = () => cues.splice(0);
  window.__tick = async dt => {
    now += dt;
    for (const [id, t] of [...timers]) if (t.at <= now && timers.has(id)) { if (t.every) t.at += t.every; else timers.delete(id); t.f(...t.a); }
    for (let i = 0; i < 14; i++) await null;
    const g = window.__game;
    if (g && !g.sound.band) { g.sound.band = { ctx: { state: "running" } }; g.sound.mode = "all"; g.sound.play = c => cues.push({ ...c, at: now }); }
    if (g && !cam.wide) {
      let at = cam.at;
      if (at?.hall) {   // a place in the hall of a project, wherever that hall stands now
        const h = g.sim.world.halls.get(at.hall);
        at = h && [h.side === "right" ? h.bounds.x + h.bounds.w - 1 - at.c : h.bounds.x + at.c, h.bounds.y + at.r];
      }
      const us = at ? [{ x: at[0], y: at[1] }] : cam.ids.map(i => g.sim.activeUnits.get(i)).filter(Boolean);
      if (us.length) {
        const mid = k => us.reduce((s, u) => s + u[k], 0) / us.length;
        g.renderer.resize(); g.renderer.tile = cam.tile; g.renderer.centerOn(glide(cam.x, mid("x"), dt), glide(cam.y, mid("y"), dt));
      }
    }
    const page = cam.down && document.querySelector(".scr-body");
    if (page) page.scrollTop = glide(cam.row, page.scrollHeight - page.clientHeight, dt);
    const q = raf; raf = []; for (const f of q) f(now - first);
    return now;
  };
  window.__cap = (a, b) => { document.getElementById("cap1").textContent = a; document.getElementById("cap2").textContent = b; };
})();
