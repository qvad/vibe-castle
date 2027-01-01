// What the castle sounds like. Every sound is made here from tones and a little noise. The game has no music, but it plays the MP3 files that you put into web/music.
// All notes are A, C, D, E or G, so that whatever happens at the same time sounds well together, also with music in C major, G major or A minor. Thuds and wood have no note.
// The film uses the same sounds: it writes down what the game would play, and renders it afterwards (sandbox/film).
import { hashStr, mulberry32 } from "./names.js";

const QUIET_MS = 75000;          // between two pieces only the cave is heard, so that the music does not wear out
export const MIX = { all: 1.5, music: 0.42, work: 1.6, cave: 0.6, echo: 0.5 };
const MODES = ["off", "all", "work"];
const KEY = "vibe-castle-sound";

const hz = n => 440 * 2 ** ((n - 69) / 12);   // from the number of a piano key: 45 A, 48 C, 50 D, 52 E, 55 G, 57 A, 60 C …
const OWN = [67, 69, 72, 74, 76];             // every dwarf has his own hammer
const PAIRS = [[57, 64], [60, 67], [62, 69], [64, 69], [55, 62]];

// A stroke: [after s, "tone" or "hiss", Hz, loudness, length s, { up: s until it is loudest, to: Hz at the end, q: how narrow a hiss is }]
const iron = (at, f, loud, s) => [[1, 1, 1], [1.58, 0.55, 0.7], [2.37, 0.3, 0.45], [3.46, 0.12, 0.25]].map(([k, v, l]) => [at, "tone", f * k, loud * v, s * l]).concat([[at, "hiss", f * 4, loud * 0.5, 0.012, { up: 0.001, q: 0.8 }]]);
const mallet = (at, n, loud, s) => [[at, "tone", hz(n), loud, s, { up: 0.006 }], [at, "tone", hz(n) * 4, loud * 0.06, s * 0.22, { up: 0.004 }], [at, "hiss", 700, loud * 0.35, 0.03, { q: 0.9 }]];
const breath = (at, n, loud, s) => [[at, "tone", hz(n), loud, s, { up: 0.3 }]];
const wood = (at, f, loud, s = 0.09) => [[at, "tone", f, loud, s, { up: 0.007, to: f * 0.68 }], [at, "tone", f * 2.3, loud * 0.3, s * 0.6, { up: 0.007, to: f * 1.9 }]];
const step = (at, f, loud) => [[at, "tone", f, loud, 0.07, { up: 0.006, to: f * 0.66 }], [at, "hiss", f * 5, loud * 0.5, 0.06, { up: 0.012, q: 0.8 }]];
const count = (n, make) => Array.from({ length: n }, (_, i) => make(i)).flat();

// What happens: [at least so many ms between two of them, how loud it stays far away, its strokes]. The rest is silent.
export const SOUNDS = {
  // a hammer on the anvil of a smithy far away: a dull stroke, and the iron hums a little
  edit: [1000, 0.12, (d, r) => { const f = hz(d.own - 12), v = 0.022 + 0.008 * r(); return [[0, "tone", 105, v * 1.7, 0.1, { up: 0.006, to: 70 }], [0, "tone", f, v * 0.8, 0.35, { up: 0.008 }], [0, "tone", f * 4, v * 0.03, 0.08, { up: 0.005 }]]; }],
  // the keys of a console
  command: [1100, 0.1, (d, r) => count(2 + Math.floor(2 * r()), i => [[0.15 * i + 0.03 * r(), "tone", 185 + 30 * r(), 0.05 * (0.7 + 0.3 * r()), 0.075, { up: 0.012, to: 130 }]])],
  // a heavy book is opened, and he hums over it; he looks here and there. No rustling of paper: noise is what wears an ear out
  read: [900, 0.12, d => [[0, "tone", 140, 0.032, 0.08, { up: 0.012, to: 95 }], ...breath(0.05, d.own - 12, 0.015, 0.9), ...breath(0.05, d.own, 0.005, 0.7)]],
  search: [1200, 0.15, () => [57, 60, 62].flatMap((n, i) => [[0.26 * i, "tone", hz(n), 0.014, 0.42, { up: 0.1 }]])],
  // a lever: the wood goes over, the latch falls in
  tool: [700, 0.15, (d, r) => { const at = 0.24 + 0.05 * r(); return [[0, "tone", 96, 0.055, 0.1, { up: 0.01, to: 66 }], [0, "tone", 200, 0.03, 0.08, { up: 0.012, to: 140 }], [at, "tone", 260, 0.026, 0.08, { up: 0.01, to: 190 }], ...breath(at, 57, 0.004, 0.4)]; }],
  // a block of stone is put down
  store: [900, 0.15, () => [[0, "tone", 92, 0.1, 0.13, { up: 0.005, to: 58 }], [0, "hiss", 380, 0.06, 0.09, { q: 0.7 }], [0.07, "hiss", 750, 0.024, 0.2, { up: 0.03, to: 350, q: 0.8 }]]],
  // somebody breathes out
  sleep: [3000, 0.2, () => [[0, "hiss", 300, 0.02, 1.5, { up: 0.6, to: 200, q: 0.7 }], ...breath(0.1, 57, 0.014, 1.5), ...breath(0.8, 52, 0.016, 1.9)]],
  // the bell of the hall
  recruit: [2500, 0.35, () => count(2, i => [[57, 0.018, 2.6], [69, 0.034, 2], [72, 0.011, 1.4], [81, 0.008, 0.7]].map(([n, v, s]) => [0.7 * i, "tone", hz(n), v * (i ? 0.5 : 1), s]))],
  // bars of wood
  ok: [900, 0.15, d => [...mallet(0, d.pair[0], 0.03, 0.32), ...mallet(0.14, d.pair[1], 0.027, 0.42)]],
  // rock comes down: a rumble, and three stones roll after it
  fail: [1500, 0.25, (d, r) => [[0, "tone", 74, 0.055, 0.75, { up: 0.09, to: 44 }], [0, "hiss", 150, 0.014, 0.7, { up: 0.12, q: 0.7 }],
    ...count(3, i => wood(0.2 + 0.27 * i + 0.08 * r(), 200 + 80 * r() - 22 * i, 0.034 - 0.009 * i))]],
  // steps, and two notes up; or down, and steps that go away
  arrive: [2500, 0.4, d => d.small ? [...step(0, 150, 0.03), ...step(0.17, 160, 0.035), ...mallet(0.3, 64, 0.02, 0.35), ...mallet(0.43, 69, 0.018, 0.4)]
    : [...step(0, 105, 0.05), ...step(0.25, 98, 0.06), ...step(0.5, 105, 0.07), ...mallet(0.56, 57, 0.026, 0.45), ...mallet(0.74, 64, 0.022, 0.55)]],
  leave: [2500, 0.3, d => d.small ? [...mallet(0, 69, 0.014, 0.35), ...mallet(0.14, 64, 0.014, 0.4), ...step(0.2, 160, 0.025), ...step(0.37, 150, 0.015)]
    : [...mallet(0, 64, 0.018, 0.45), ...mallet(0.2, 57, 0.02, 0.55), ...step(0.2, 105, 0.05), ...step(0.46, 98, 0.035), ...step(0.72, 105, 0.02)]],
  // the only one that asks for you: he knocks at the door, and two notes ask
  waiting: [1500, 0.75, () => [...wood(0, 165, 0.075), ...wood(0.21, 150, 0.085), ...mallet(0.62, 57, 0.034, 0.7), ...mallet(0.88, 64, 0.03, 0.9), ...breath(0.7, 57, 0.014, 1.6)]],
  // the bars go up and rest against the wood, and two notes answer
  go: [1500, 0.5, () => [[0, "tone", 98, 0.03, 0.8, { up: 0.35, to: 147 }], ...wood(0.72, 110, 0.05), ...mallet(0.86, 55, 0.026, 0.55), ...mallet(1.04, 60, 0.024, 0.7)]],
  // the shield of a guard
  block: [900, 0.4, () => [...iron(0, 330, 0.032, 0.6), [0, "tone", 98, 0.045, 0.12, { to: 70 }]]],
  // his work is done: after the sound of the last job
  done: [4000, 0.6, () => [...[55, 60, 64].flatMap((n, i) => mallet(0.5 + 0.17 * i, n, 0.034, 0.65)), ...breath(0.7, 48, 0.02, 1.8)]],
  failed: [4000, 0.6, () => [[0, "tone", 72, 0.08, 0.5, { up: 0.012, to: 45 }], ...[64, 60, 57].flatMap((n, i) => mallet(0.2 + 0.42 * i, n, 0.034, 0.7))]],
  // mason builders hammering timber and stone into place
  build: [300, 0.22, (d, r) => [...wood(0, 145 + 30 * r(), 0.06, 0.08), ...wood(0.14, 190 + 25 * r(), 0.045, 0.07), [0.06, "tone", hz(OWN[Math.floor(r() * OWN.length)]), 0.016, 0.22, { up: 0.005 }]]],
  // pull request merged: ascending celebratory chime
  merge: [2500, 0.55, () => [...[55, 60, 64, 67].flatMap((n, i) => mallet(0.13 * i, n, 0.032, 0.65)), ...breath(0.2, 60, 0.018, 1.4)]],
  // context handoff: warm passing fifth
  handoff: [1500, 0.35, () => [...mallet(0, 62, 0.026, 0.55), ...mallet(0.18, 69, 0.026, 0.7), ...breath(0.1, 57, 0.014, 1.1)]],
  // scheduled caravan arrives at the depot
  caravan: [3000, 0.45, () => [...breath(0, 60, 0.026, 0.85), ...breath(0.25, 67, 0.024, 1.1), ...wood(0.55, 130, 0.045, 0.09)]],
};
SOUNDS.allowed = SOUNDS.answered = SOUNDS.go;

/** Makes the sounds in any audio context: in the running game, or in the film's, which renders them into a file. */
export class Band {
  constructor(ctx) {
    this.ctx = ctx;
    this.out = this._gain(MIX.all, ctx.destination);
    this.music = this._gain(MIX.music, this.out);
    this.work = this._gain(MIX.work, this.out);
    // TV WebAppMgr runs FFT ConvolverNode on its ARM CPU (~69% CPU continuously); use a lightweight warm stereo delay echo on TV instead.
    const isTV = typeof location !== "undefined" && (new URLSearchParams(location.search).has("tv") || /SmartTV|Web0S/i.test(globalThis.navigator?.userAgent || ""));
    if (isTV) {
      const echoIn = this._gain(1, this.out);
      echoIn.disconnect();
      const wet = this._gain(MIX.echo * 0.45, this.out);
      const damp = ctx.createBiquadFilter();
      damp.type = "lowpass";
      damp.frequency.value = 950;
      const d1 = ctx.createDelay(0.5), d2 = ctx.createDelay(0.5), fb = this._gain(0.38, damp);
      d1.delayTime.value = 0.13;
      d2.delayTime.value = 0.21;
      echoIn.connect(damp);
      damp.connect(d1);
      d1.connect(d2);
      d1.connect(wet);
      d2.connect(wet);
      d2.connect(fb);
      this.echo = echoIn;
    } else {
      const hall = ctx.createConvolver();
      hall.buffer = this._noise(2.6, (t, white, low) => low * (1 - t) ** 3.4, t => 0.4 - 0.34 * t);   // an echo that grows darker
      hall.connect(this._gain(MIX.echo, this.out));
      this.echo = hall;
    }
    this.work.connect(this.echo);
    this.hiss = this._noise(2, (t, white) => white);
  }

  _gain(v, to) {
    const g = this.ctx.createGain();
    g.gain.value = v;
    g.connect(to);
    return g;
  }

  /** Two channels of noise; `low` is the noise after a low pass that lets `open` of it through. */
  _noise(s, make, open = () => 1) {
    const sr = this.ctx.sampleRate, n = Math.round(sr * s), b = this.ctx.createBuffer(2, n, sr);
    for (let c = 0; c < 2; c++) {
      const d = b.getChannelData(c), r = mulberry32(71 + c);
      for (let i = 0, low = 0; i < n; i++) {
        const white = r() * 2 - 1;
        low += (white - low) * open(i / n);
        d[i] = make(i / n, white, low);
      }
    }
    return b;
  }

  /** One sound: { name, at: time of the context, loud, pan, who: the dwarf's id, small: a subagent, seed }. */
  play({ name, at, loud = 1, pan = 0, who = "", small = false, seed = 1 }) {
    const h = hashStr(who), side = this.ctx.createStereoPanner(), bus = this._gain(loud, side);
    side.pan.value = pan;
    side.connect(this.work);
    const strokes = SOUNDS[name][2]({ own: OWN[h % OWN.length], pair: PAIRS[h % PAIRS.length], small }, mulberry32(seed));
    const ends = strokes.map(s => this._stroke(bus, at, seed, ...s));
    ends.reduce((a, b) => (b.end > a.end ? b : a)).src.onended = () => side.disconnect();
  }

  _stroke(bus, at, seed, after, kind, f, loud, s, { up = 0.003, to = f, q = 1 } = {}) {
    const ctx = this.ctx, t = at + after, g = this._gain(0, bus);
    let src;
    if (kind === "tone") {
      src = ctx.createOscillator();
      src.frequency.setValueAtTime(f, t);
      src.frequency.exponentialRampToValueAtTime(to, t + s);
      src.connect(g);
      src.start(t);
    } else {
      const band = ctx.createBiquadFilter(), dull = ctx.createBiquadFilter();
      band.type = "bandpass";
      band.Q.value = q;
      band.frequency.setValueAtTime(f, t);
      band.frequency.exponentialRampToValueAtTime(to, t + s);
      dull.type = "lowpass";   // like cloth, not like sand
      dull.frequency.value = 2.5 * Math.max(f, to);
      src = ctx.createBufferSource();
      src.buffer = this.hiss;
      src.connect(band).connect(dull).connect(g);
      src.start(t, (seed * 0.37 + after) % 0.4);
    }
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(loud, t + up);
    g.gain.exponentialRampToValueAtTime(0.0001, t + Math.max(s, up + 0.01));
    src.stop(t + s + 0.03);
    return { src, end: t + s };
  }

  /** The cave itself: still air, a fire that crackles, now and then a drop of water. It goes round without a seam. */
  cave(at = 0) {
    const ctx = this.ctx, sr = 24000, n = sr * 24, b = ctx.createBuffer(2, n, sr), r = mulberry32(437);
    for (let c = 0; c < 2; c++) {
      const d = b.getChannelData(c), white = Float32Array.from({ length: n }, () => r() * 2 - 1);
      for (let i = -n, air = 0, still = 0; i < n; i++) {   // the first round only brings the end and the start together
        air += (white[(i + n) % n] - air) * 0.018;
        still += (air - still) * 0.03;
        if (i >= 0) d[i] = still * 0.15 * (1 + 0.35 * Math.sin((i / n) * Math.PI * 4 + c));
      }
    }
    const put = (from, len, side, f) => { for (let i = 0; i < len; i++) for (let c = 0; c < 2; c++) b.getChannelData(c)[(from + i) % n] += f(i) * (c ? side : 1 - side); };
    for (let k = 0; k < 24 * 2.5; k++) {
      const v = 0.07 * r() ** 4, len = 90 + Math.floor(260 * r());
      put(Math.floor(r() * n), len, 0.25 + 0.5 * r(), i => v * (r() * 2 - 1) * Math.exp((-5 * i) / len) * Math.min(1, i / 14));
    }
    for (const s of [3.1, 11.4, 12.1, 19.8]) {
      const f = 620 + 380 * r();
      put(Math.floor(s * sr), 2600, 0.15 + 0.7 * r(), i => 0.02 * Math.sin((2 * Math.PI * f * i * (1 + i / 5200)) / sr) * Math.exp(-i / 420) * Math.min(1, i / 40));
    }
    const src = ctx.createBufferSource(), g = this._gain(MIX.cave, this.out);
    src.buffer = b;
    src.loop = true;
    src.connect(g).connect(this.echo);
    src.start(at);
    return g;
  }

  /** A piece of music, which comes and goes softly. */
  piece(buffer, at, { from = 0, s = buffer.duration - from, rise = 2, fall = 5 } = {}) {
    const src = this.ctx.createBufferSource(), g = this._gain(0, this.music);
    src.buffer = buffer;
    src.connect(g);
    g.gain.setValueAtTime(0, at);
    g.gain.linearRampToValueAtTime(1, at + rise);
    g.gain.setValueAtTime(1, at + s - fall);
    g.gain.linearRampToValueAtTime(0, at + s);
    src.start(at, from, s + 0.1);
    return src;
  }
}

/** The sound of the running game. It is off until somebody switches it on; key m goes on to the next of: everything, sounds only, off. Without music there is no "sounds only". */
export class Sound {
  constructor(renderer, sim, initial = "off", quiet = false) {
    this.renderer = renderer;
    this.sim = sim;
    this.music = [];     // the names of the files in web/music
    this.mode = initial;
    this.quiet = quiet;
    try { const m = localStorage.getItem(KEY); if (MODES.includes(m)) this.mode = m; } catch {}
    if (quiet) this.mode = "off";
    this.last = {}; this.busy = 0; this.busyAt = 0; this.count = 0; this.nextPiece = 0;
    // A browser lets a page be heard only after a key, a tap or a click. Key m and the buttons decide for themselves what comes next.
    window.addEventListener("keydown", e => { if (e.key.toLowerCase() !== "m") this.wake(); });
    window.addEventListener("pointerup", e => { if (!e.target.closest?.("button")) this.wake(); });
    window.addEventListener("click", () => this.wake());
    document.addEventListener("visibilitychange", () => this._level());
  }

  /** What next() leads to. What is on since the last visit but not heard yet is started first. */
  get then() {
    if (!this.band && this.mode !== "off") return this.mode;
    return this.mode === "all" && !this.music.length ? "off" : MODES[(MODES.indexOf(this.mode) + 1) % MODES.length];
  }

  /** The server has told which files there are. The first ones start to play if everything is on. */
  setMusic(names = []) {
    const first = names.length && !this.music.length;
    this.music = names;
    if (first) this._level();
  }

  next() {
    if (this.quiet) return;
    this.mode = this.then;
    try { localStorage.setItem(KEY, this.mode); } catch {}
    if (this.band) this._level();
    else if (this.mode !== "off") this._start();
  }

  /** Starts what is on since the last visit, or goes on after the browser has stopped it. */
  wake() {
    if (this.mode === "off") return;
    if (!this.band) this._start();
    else if (this.band.ctx.state !== "running") this._level();
  }

  _start() {
    const Context = window.AudioContext || window.webkitAudioContext;
    if (!Context) return;
    this.band = new Band(new Context({ latencyHint: "playback" }));
    this.band.out.gain.value = 0;
    this.band.cave();
    this._level();
  }

  /** Brings music and sounds to where the mode wants them. A page that is not seen is not heard. */
  _level() {
    if (!this.band) return;
    const { ctx, out, music } = this.band, on = this.mode !== "off" && !document.hidden, t = ctx.currentTime;
    clearTimeout(this.sleep);
    if (on) ctx.resume();
    else this.sleep = setTimeout(() => ctx.suspend(), 1200);
    for (const [g, v] of [[out.gain, on ? MIX.all : 0], [music.gain, this.mode === "all" ? MIX.music : 0]]) {
      g.cancelScheduledValues(t);
      g.setTargetAtTime(v, t, 0.3);
    }
    if (on && this.mode === "all" && this.music.length && !this.playing) this._playMusic();
  }

  async _playMusic() {
    this.playing = true;
    const { band } = this, name = this.music[this.nextPiece++ % this.music.length], later = () => setTimeout(() => { this.playing = false; this._level(); }, QUIET_MS);
    try {
      const file = await fetch(`./music/${encodeURIComponent(name)}`, { signal: AbortSignal.timeout?.(60000) });
      if (!file.ok) throw new Error(`${name}: ${file.status}`);
      const src = band.piece(await band.ctx.decodeAudioData(await file.arrayBuffer()), band.ctx.currentTime + 0.1);
      src.onended = () => { src.disconnect(); later(); };
    } catch (e) {
      console.warn("No music:", e.message);   // the sounds go on without it
      later();
    }
  }

  /** Something happened to a dwarf. Only so many are heard, of one kind and of all; the busier it is the softer they are, and what is out of sight is heard from afar. */
  cue(name, u, loud = 1) {
    const kind = SOUNDS[name], now = performance.now();
    if (!kind || !(this.band && this.mode !== "off") || document.hidden || now - (this.last[name] ?? -1e9) < kind[0]) return;
    this.busy *= Math.exp((this.busyAt - now) / 1500);
    this.busyAt = now;
    if (this.busy > 3 && name !== "waiting") return;   // enough at once
    this.busy++;
    this.last[name] = now;
    const v = this.renderer, x = ((u.x + 0.5) * v.tile - v.camX) / v.viewW * 2 - 1, y = ((u.y + 0.5) * v.tile - v.camY) / v.viewH * 2 - 1;
    const away = Math.hypot(Math.max(0, Math.abs(x) - 1), Math.max(0, Math.abs(y) - 1));
    this.play({
      name, loud: loud * Math.max(kind[1], 1 / (1 + 3 * away)) * Math.min(1, 1.6 / Math.sqrt(this.busy)) * (this.sim.mode === "replay" ? 0.6 : 1),
      pan: Math.max(-0.7, Math.min(0.7, x * 0.6)), who: u.id, small: Boolean(u.parent), seed: ++this.count,
    });
  }

  play(c) { this.band.play({ ...c, at: this.band.ctx.currentTime + 0.02 }); }
}
