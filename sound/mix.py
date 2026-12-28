#!/usr/bin/env python3
"""Renders the game's own sounds (web/sound.js) into a file, without a sound card and faster than they play. Needs Playwright with Chromium, and ffmpeg.
The film makes its sound track with it (sandbox/film).
  mix.py [out.mp3]            all sounds, one after the other, with their times and levels: for listening after a change
  mix.py piece FILE NAME      makes web/music/NAME.mp3 from a recording, for the game to play: its silent end cut off, its loudest notes at the level that suits the sounds"""
import base64, json, mimetypes, re, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WEB, RATE = ROOT / "web", 48000
RENDER = """async ([cues, s, pieces, cave, slots, rate]) => {
  const { Band } = await import('/sound.js'), ctx = new OfflineAudioContext(2, Math.ceil(s * rate), rate), band = new Band(ctx);
  if (cave) band.cave();
  for (const p of pieces) band.piece(await ctx.decodeAudioData(await (await fetch(p.file)).arrayBuffer()), p.at, p.how);
  for (const c of cues) band.play(c);
  const b = await ctx.startRendering(), l = b.getChannelData(0), r = b.getChannelData(1), pcm = new Int16Array(l.length * 2);
  const db = v => +(20 * Math.log10(v + 1e-9)).toFixed(1);
  const level = ([from, to]) => { let peak = 0, sum = 0; const i0 = Math.floor(from * rate), i1 = Math.min(l.length, Math.floor(to * rate));
    for (let i = i0; i < i1; i++) { peak = Math.max(peak, Math.abs(l[i]), Math.abs(r[i])); sum += l[i] * l[i] + r[i] * r[i]; } return [db(peak), db(Math.sqrt(sum / 2 / (i1 - i0)))]; };
  for (let i = 0; i < l.length; i++) { pcm[2 * i] = Math.max(-1, Math.min(1, l[i])) * 32767; pcm[2 * i + 1] = Math.max(-1, Math.min(1, r[i])) * 32767; }
  const bytes = new Uint8Array(pcm.buffer); let text = '';
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return { pcm: btoa(text), levels: slots.map(level), all: level([0, s]) };
}"""


def serve(route):
    name = route.request.url.split("/", 3)[3].split("?")[0]
    if not name:
        return route.fulfill(body="<!doctype html>", content_type="text/html")
    if not (WEB / name).is_file():
        return route.fulfill(status=404, body="")
    route.fulfill(body=(WEB / name).read_bytes(), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


def render(cues, seconds, out, pieces=(), cave=True, slots=(), after="anull"):
    """cues: what Band.play takes, `at` in seconds. pieces: [{file: /music/one.mp3, at, how: {from, s, rise, fall}}]. after: ffmpeg's filter for the whole.
    Returns the levels (peak and mean, in dB) of the slots [from, to] and of the whole."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.route("**/*", serve)
        page.goto("http://fort.test/")
        got = page.evaluate(RENDER, [list(cues), seconds, list(pieces), cave, list(slots), RATE])
        browser.close()
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af", after, str(out)], input=base64.b64decode(got["pcm"]), check=True)
    return got["levels"], got["all"]


def loudness(path):
    """How loud a file is as a whole, in LUFS, and its peak in dB."""
    said = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", said)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", said)[-1])


def track(cues, seconds, out, piece=None, first=0, lufs=-16):
    """The sound of a film: the sounds, and with them a piece of music from its second `first` on, if there is one. As loud as videos usually are; the balance stays that of the game."""
    out = Path(out)
    raw = out.with_name(f"{out.stem}-raw.wav")
    render(cues, seconds, raw, [{"file": piece, "at": 0, "how": {"from": first, "s": seconds, "rise": 1.5, "fall": 6}}] if piece else [])
    more = lufs - loudness(raw)[0]
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(raw), "-af", f"volume={more:.2f}dB,alimiter=limit=0.8:level=false,afade=t=out:st={seconds - 3.5}:d=3.5", str(out)], check=True)
    print(f"{out.stem}: {more:+.1f} dB, now %.1f LUFS, peak %.1f dB" % loudness(out))


def loudest(path):
    """How loud the loudest 0.4 s of a file are, in LUFS. The mean says little about music with long pauses."""
    said = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-af", "ebur128=metadata=1,ametadata=mode=print:key=lavfi.r128.M:file=-", "-f", "null", "-"],
                          capture_output=True, text=True, check=True).stdout
    return max(map(float, re.findall(r"r128\.M=(-?[\d.]+)", said)))


def piece(wav, name, lufs=-11):
    out = WEB / "music" / f"{name}.mp3"
    out.parent.mkdir(exist_ok=True)
    end = "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(wav), "-map_metadata", "-1", "-af", f"{end},volume={lufs - loudest(wav):.2f}dB,alimiter=limit=0.8:level=false,apad=pad_dur=1",
                    "-c:a", "libmp3lame", "-b:a", "128k", str(out)], check=True)
    seconds = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout.strip()
    print(f"{name}: {float(seconds):.0f} s, {out.stat().st_size / 1e6:.1f} MB, loudest notes {loudest(out):.1f} LUFS, as a whole %.1f LUFS, peak %.1f dB" % loudness(out))


def names():
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.route("**/*", serve)
        page.goto("http://fort.test/")
        found = page.evaluate("async () => { const S = (await import('/sound.js')).SOUNDS, all = Object.keys(S); return all.filter((n, i) => all.findIndex(o => S[o] === S[n]) === i); }")
        browser.close()
    return found


if __name__ == "__main__":
    if sys.argv[1:2] == ["piece"]:
        sys.exit(piece(sys.argv[2], sys.argv[3]))
    out = Path(sys.argv[1]) if sys.argv[1:] else ROOT / "out/sounds.mp3"
    out.parent.mkdir(parents=True, exist_ok=True)
    every, step = names(), 4.0
    cues = [dict(name=n, at=0.5 + i * step + again * 1.2, who=f"dwarf {again}", seed=7 * i + again + 1) for i, n in enumerate(every) for again in range(2 if n in ("edit", "command", "read") else 1)]
    levels, whole = render(cues, len(every) * step + 1, out, cave=False, slots=[[0.45 + i * step, 0.45 + (i + 1) * step - 0.1] for i in range(len(every))])
    for i, (n, (peak, mean)) in enumerate(zip(every, levels)):
        print(f"{int(i * step) // 60}:{int(i * step) % 60:02d}  {n:9} peak {peak:6.1f} dB  mean {mean:6.1f} dB")
    print(json.dumps({"file": str(out), "whole": whole}))
