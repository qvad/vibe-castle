// Same-origin GET-only JSON client with fast disconnect detection and auto-recovery

async function fetchJson(url, timeoutMs = 2500) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: ctrl.signal, cache: "no-store" });
    if (!res.ok) throw Object.assign(new Error(`HTTP ${res.status}`), { status: res.status });
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

export class FeedClient {
  constructor(handlers) {
    this.h = handlers; // { onState, onEvents, onCommands, onContext, onMachine, onConnection, held }
    this.env = new URLSearchParams(location.search).get("env");
    this.run = undefined;   // the start of the server that counted the cursor; an older server does not tell it
    this.cursor = 0;
    this.stale = true;      // what is shown does not go with the cursor, or is wanted anew: the next question is for the whole state
    this.first = true;      // nothing is shown yet
    this.connected = true;
    this.unread = false;    // the server answers, but it cannot read the data of T3 Code
    this._busy = false;
  }

  start() {
    this.poll();
    if (this.env !== null) {
      setInterval(() => { if (!this.h.held()) this.refresh(); }, 3000);
      return;
    }
    setInterval(() => this.poll(), 1000);
    setInterval(() => { if (!this.h.held()) this.stale = true; }, 30000);
  }

  /** The whole state anew, as soon as the question under way is answered. */
  refresh() {
    this.stale = true;
    this.poll();
  }

  /** Asks the server for what is new. Only one request runs at a time, so no answer overtakes another and nothing old comes back after something newer. */
  async poll() {
    if (this._busy) return;
    this._busy = true;
    try {
      if (this.env !== null) this.stale = true;
      else if (!this.stale) this._events(await fetchJson(`/api/events?after=${this.cursor}`, 1800));
      while (this.stale) {
        this.stale = false;
        const url = this.env === null ? "/api/state" : "/api/state?env=" + encodeURIComponent(this.env);
        const state = await fetchJson(url, 3000);
        if (this.env !== null && state.environment !== this.env) throw new Error("Wrong environment");
        this._state(state);
      }
    } catch (e) {
      this.stale = true;   // nobody knows what is missed until the server is back
      this._setConnected(false, e.status === 503);
    } finally {
      this._busy = false;
    }
  }

  _setConnected(ok, unread = false) {
    if (this.connected !== ok || this.unread !== unread) {
      this.connected = ok; this.unread = unread;
      this.h.onConnection(ok, unread);
    }
  }

  _state(data) {
    this._setConnected(true);
    this.h.onMachine(data.machine);
    this.run = data.run;
    this.cursor = data.cursor || 0;
    const initial = this.first;
    this.first = false;
    this.h.onState(data, initial);
  }

  _events(data) {
    this._setConnected(true);
    this.h.onMachine(data.machine);
    if (data.reset || data.run !== this.run) {   // a server that was started again counts anew
      this.stale = true;
      return;
    }
    if (typeof data.cursor === "number") this.cursor = data.cursor;
    if (data.events && data.events.length) this.h.onEvents(data.events);
    if (data.ctx) this.h.onContext(data.ctx);   // after the events, which tell who is still at work
    if (data.meta && this.h.onMeta) this.h.onMeta(data.meta);
    if (data.cmds) this.h.onCommands(data.cmds);
  }

  async fetchUnit(id) {
    if (this.env !== null) return {};
    return fetchJson(`/api/unit?id=${encodeURIComponent(id)}`, 3000);
  }

  async fetchConsole(ids, n = 6) {
    if (this.env !== null || !ids || !ids.length) return {};
    const q = ids.slice(0, 12).map(id => `id=${encodeURIComponent(id)}`).join("&");
    try {
      return await fetchJson(`/api/console?${q}&n=${n}`, 3500);
    } catch {
      return {};
    }
  }

  async fetchDays() {
    if (this.env !== null) return [];
    return fetchJson("/api/days", 4000);
  }

  async fetchHistory(day) {
    if (this.env !== null) throw new Error("No remote history");
    return fetchJson(`/api/history?day=${encodeURIComponent(day)}`, 60000);   // a day of 100,000 calls takes the server some seconds
  }
}
