"""The video engine shared by Shorts and long videos.

A video is a list of Lines plus a scene function. The engine voices the lines (tools/voice.py), lays them out on
a timeline with the comedy-timing rules from CLAUDE.md, mixes voice + effects + music, draws every frame
(scene, title, narrator Bolt, YOU, captions, ending) and encodes an MP4.

Workflow for a video NAME (see boltkit/cli.py):
    voice     write lines.json and run the voice tool (only new or changed lines are voiced)
    assemble  build the timeline, the voice track and the mouth-light envelope
    preview   render a few frames to PNG
    build     render everything, mix audio, encode, report length and loudness
"""
import dataclasses
import difflib
import importlib
import json
import math
import os
import re
import subprocess
import sys
import time

import cairo
import numpy as np

from . import audio as A
from . import render as R
from .bolt import draw_bolt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B, V = "B", "V"          # speakers: Bolt, YOU
FPS = 30
LEAD_IN = .22            # silence before the first line
TAIL = .35               # silence after the last line's pause

# comedy timing (CLAUDE.md): beat before a punchline, laugh room after it
SETUP_PAUSE = .75
PUNCH_PAUSE = 1.4
DEFAULT_PAUSE = .1


@dataclasses.dataclass
class Line:
    cue: str                      # short unique name for the line (used by scenes: T.st("cue"))
    who: str                      # B (Bolt) or V (YOU)
    caption: str                  # what appears on screen
    spoken: str = None            # what is said, if different (numbers spelled out etc.)
    emotion: str = "calm"         # voice style: calm happy curious excited funny mystery scared sad worried surprised
    expr: str = "happy"           # Bolt's face while this line is active (also while YOU talks)
    emote: str = None             # ! ? !? zzz sweat heart music, popping over Bolt at the line's start
    pause: float = None           # silence after the line (None = automatic)
    punch: bool = False           # punchline: beat before, laugh room after, rimshot, no whoosh before

    @property
    def text(self):
        return self.spoken or self.caption


def plan_pauses(lines):
    """Fill in automatic pauses, applying the comedy-timing rules."""
    out = []
    for i, ln in enumerate(lines):
        p = ln.pause
        if p is None:
            if ln.punch:
                p = PUNCH_PAUSE
            elif i + 1 < len(lines) and lines[i + 1].punch:
                p = SETUP_PAUSE
            elif i == len(lines) - 1:
                p = .9
            else:
                p = DEFAULT_PAUSE
        out.append(p)
    return out


# ---------------------------------------------------------------- words and captions
def norm_tok(w):
    w = w.lower().replace("’", "'")
    w = re.sub(r"(?<=\d),(?=\d)", "", w)
    return re.sub(r"[^a-z0-9']+", "", w).strip("'")


def align_words(caption, heard, t0, t1):
    """Give every caption word a (start, end) using the recognizer's timed words `heard`.

    Words that don't match (e.g. "1,670" said as "one thousand six hundred seventy") get times spread
    between their matched neighbours.
    """
    cap = caption.split()
    times = [None] * len(cap)
    hn = [norm_tok(w[0]) for w in heard]
    cn = [norm_tok(w) for w in cap]
    sm = difflib.SequenceMatcher(None, cn, hn, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for k in range(i2 - i1):
                w = heard[j1 + k]
                times[i1 + k] = (w[1], w[2])
        elif tag == "replace" and j2 > j1:
            s, e = heard[j1][1], heard[j2 - 1][2]
            n = i2 - i1
            for k in range(n):
                times[i1 + k] = (s + (e - s) * k / n, s + (e - s) * (k + 1) / n)
    # fill gaps by interpolation
    known = [i for i, x in enumerate(times) if x is not None]
    if not known:
        n = len(cap)
        return [(c, t0 + (t1 - t0) * k / n, t0 + (t1 - t0) * (k + 1) / n) for k, c in enumerate(cap)]
    for i in range(len(cap)):
        if times[i] is None:
            prev = max([k for k in known if k < i], default=None)
            nxt = min([k for k in known if k > i], default=None)
            a = times[prev][1] if prev is not None else 0.0
            b = times[nxt][0] if nxt is not None else max(a, t1 - t0)
            lo = prev if prev is not None else -1
            hi = nxt if nxt is not None else len(cap)
            n = hi - lo - 1
            k = i - lo - 1
            times[i] = (a + (b - a) * k / n, a + (b - a) * (k + 1) / n)
    return [(c, t0 + s, t0 + e) for c, (s, e) in zip(cap, times)]


def paginate(words):
    """Split timed words into caption pages: at most 3 words / 17 characters, breaking after punctuation."""
    pages, cur = [], []
    for w in words:
        if cur:
            chars = sum(len(x[0]) + 1 for x in cur) + len(w[0])
            prev = cur[-1][0]
            if len(cur) >= 3 or chars > 17 or prev[-1:] in ".?!:" or (prev[-1:] == "," and len(cur) >= 2):
                pages.append(cur)
                cur = []
        cur.append(w)
    if cur:
        pages.append(cur)
    return pages


class Timeline:
    """Line timing for scenes: T.st("cue"), T.en("cue"), T.at("cue", "word"), T.active(t)."""

    def __init__(self, data):
        self.lines = data["lines"]
        self.total = data["total"]
        self.by = {}
        for ln in self.lines:
            self.by.setdefault(ln["cue"], ln)

    def st(self, c):
        return self.by[c]["start"] if c in self.by else 1e9

    def en(self, c):
        return self.by[c]["end"] if c in self.by else 1e9

    def at(self, c, word, k=0):
        """Time the k-th occurrence of `word` starts in line `c` (the line's start if not found)."""
        if c not in self.by:
            return 1e9
        ln = self.by[c]
        tk = norm_tok(word)
        hits = [w for w in ln["words"] if norm_tok(w[0]) == tk]
        return hits[k][1] if len(hits) > k else ln["start"]

    def active(self, t):
        cur = self.lines[0]
        for ln in self.lines:
            if t >= ln["start"] - .12:
                cur = ln
        return cur

    def cur(self, t):
        return self.active(t)["cue"]

    def index(self, ln):
        return self.lines.index(ln)


# ---------------------------------------------------------------- layout
@dataclasses.dataclass
class Layout:
    W: int
    H: int
    cap_y: float          # caption centre
    cap_size: float
    cap_max_w: float
    narr: tuple           # (x, y, scale) for narrator Bolt
    you: tuple            # (x, y, scale) for YOU's avatar
    title_y: float        # centre of the first title line


SHORT = Layout(1080, 1920, 1230, 82, 980, (170, 1535, .42), (918, 1560, 1.0), 250)
LONG = Layout(1920, 1080, 930, 64, 1500, (1730, 840, .36), (190, 880, .85), 90)


# ---------------------------------------------------------------- drawing pieces
def draw_title(ctx, L, title, a=1.0):
    """Two-line title band at the top: [(text, colour, size), ...]."""
    if not title or a <= 0:
        return
    g = cairo.LinearGradient(0, 0, 0, L.title_y + 220)
    g.add_color_stop_rgba(0, 0, 0, 0, .55 * a)
    g.add_color_stop_rgba(1, 0, 0, 0, 0)
    ctx.save()
    ctx.set_source(g)
    ctx.rectangle(0, 0, L.W, L.title_y + 220)
    ctx.fill()
    ctx.restore()
    y = L.title_y
    for k, (s, col, size) in enumerate(title):
        if k:
            y += (title[k - 1][2] + size) * .5 + 8
        R.text(ctx, s, L.W / 2, y, size, "bold", "c", a, col, outline=size * .05, shadow=.55)


def draw_captions(ctx, L, T, t):
    ln = T.active(t)
    if t < ln["start"] - .12 or t > ln["end"] + .45:
        return
    pages = ln["pages"]
    idx = 0
    for k, p in enumerate(pages):
        if t >= p[0][1] - .06:
            idx = k
    p = pages[idx]
    a = R.ss(R.seg(t, p[0][1] - .14, p[0][1] - .02)) if idx == 0 else 1.0
    if idx == len(pages) - 1:
        a *= 1 - R.ss(R.seg(t, ln["end"] + .25, ln["end"] + .45))
    if a <= 0:
        return
    hi_col = R.CYAN if ln["who"] == V else R.YEL
    size = L.cap_size
    sp = size * .28
    ws = [R.text_w(w[0], size, "bold") for w in p]
    total = sum(ws) + sp * (len(p) - 1)
    k = min(1.0, L.cap_max_w / max(1.0, total))
    pop = 1 + .06 * (1 - R.eout(R.seg(t, p[0][1] - .06, p[0][1] + .12)))
    cur = max([i for i, w in enumerate(p) if t >= w[1] - .03], default=-1)
    ctx.save()
    ctx.translate(L.W / 2, L.cap_y)
    ctx.scale(k * pop, k * pop)
    x = -total / 2
    for i, (w, wd) in enumerate(zip(p, ws)):
        col = hi_col if i == cur else R.WHITE
        R.text(ctx, w[0], x, 0, size, "bold", "l", a, col, outline=size * .085, shadow=.5)
        x += wd + sp
    ctx.restore()


def draw_you(ctx, L, T, t, env_you):
    """YOU's avatar: a cyan person icon that lights up while YOU talks."""
    if not any(ln["who"] == V for ln in T.lines):
        return
    ln = T.active(t)
    talking = ln["who"] == V and ln["start"] - .1 <= t <= ln["end"] + .2
    a = .35 + .65 * R.ss(R.seg(t, ln["start"] - .2, ln["start"])) if talking else .35
    lvl = env_you if talking else 0.0
    x, y, s = L.you
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    R.glow(ctx, 0, 0, 95 + 25 * lvl, R.CYAN, .25 * a + .3 * lvl * a)
    R.circle(ctx, 0, 0, 58)
    ctx.set_source_rgba(.04, .08, .14, .9 * a)
    ctx.fill_preserve()
    ctx.set_line_width(5 + 3 * lvl)
    ctx.set_source_rgba(*R.CYAN, a)
    ctx.stroke()
    R.circle(ctx, 0, -14, 17)
    ctx.set_source_rgba(*R.CYAN, a)
    ctx.fill()
    ctx.save()
    R.circle(ctx, 0, 0, 56)
    ctx.clip()
    ctx.save()
    ctx.translate(0, 34)
    ctx.scale(1, .72)
    R.circle(ctx, 0, 0, 32)
    ctx.restore()
    ctx.fill()
    ctx.restore()
    R.text(ctx, "YOU", 0, -84, 34, "black", "c", a, R.CYAN, outline=3, shadow=.4)
    ctx.restore()


def subscribe_overlay(ctx, L, T, t, y=505):
    """Subscribe button that pops at the word "subscribe" in the line with cue "sub", then gets clicked."""
    if "sub" not in T.by:
        return
    u = t - T.at("sub", "subscribe")
    if u < -.1:
        return
    a = R.ss(R.seg(u, -.1, .2))
    click = 1.1
    done = u > click
    bx, by = L.W / 2, y
    pop = 1 + .15 * (1 - R.eout(R.seg(u, -.1, .35))) - (.06 if abs(u - click) < .1 else 0)
    ctx.save()
    ctx.translate(bx, by)
    ctx.scale(pop, pop)
    ctx.set_source_rgba(0, 0, 0, .5 * a)
    R.rrect(ctx, -310, -62, 620, 150, 75)
    ctx.fill()
    ctx.set_source_rgba(*((.3, .3, .33) if done else R.SUB_RED), a)
    R.rrect(ctx, -310, -75, 620, 150, 75)
    ctx.fill()
    R.text(ctx, "SUBSCRIBED ✓" if done else "SUBSCRIBE", 0, 0, 64, "bold", "c", a, R.WHITE, shadow=0)
    ctx.restore()
    if done:
        for j in range(10):
            q = R.clamp((u - click) / .6)
            ang = j * R.TAU / 10
            R.glow(ctx, bx + math.cos(ang) * (330 * q + 40), by + math.sin(ang) * (150 * q + 20), 20, R.YEL, a * (1 - q))
    cp = R.eio(R.seg(u, .2, click - .05))
    cx, cy = R.lerp(bx + 440, bx + 150, cp), R.lerp(by + 675, by + 25, cp)
    ca = a * (1 - R.ss(R.seg(u, click + .6, click + 1.0)))
    if ca > 0:
        ctx.save()
        ctx.translate(cx, cy)
        sc = 1.4 * (.85 if abs(u - click) < .1 else 1)
        ctx.scale(sc, sc)
        R.poly(ctx, [(0, 0), (0, 46), (12, 35), (22, 56), (30, 52), (20, 32), (36, 32)])
        ctx.set_source_rgba(0, 0, 0, ca)
        ctx.set_line_width(5)
        ctx.stroke_preserve()
        ctx.set_source_rgba(1, 1, 1, ca)
        ctx.fill()
        ctx.restore()


def full_video_overlay(ctx, L, T, t, thumb, y=600):
    """Card of the long video plus an arrow, for Shorts that end with "...the full video, linked below"."""
    if "full" not in T.by or not thumb:
        return
    u = t - (T.at("full", "full") - .1)
    if u < 0:
        return
    img = R.image_surface(os.path.join(ROOT, thumb))
    a = R.ss(R.seg(u, 0, .2))
    pop = 1 + .18 * (1 - R.eout(R.seg(u, 0, .4)))
    cw, ch, cx, cy = 640, 360, L.W / 2, y
    R.glow(ctx, cx, cy, 520, (0, 0, 0), .55 * a)
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(pop, pop)
    ctx.set_source_rgba(0, 0, 0, .5 * a)
    R.rrect(ctx, -cw / 2, -ch / 2 + 14, cw, ch, 28)
    ctx.fill()
    R.paint_image(ctx, img, -cw / 2, -ch / 2, cw, ch, a, 28)
    R.rrect(ctx, -cw / 2, -ch / 2, cw, ch, 28)
    ctx.set_source_rgba(1, 1, 1, a)
    ctx.set_line_width(7)
    ctx.stroke()
    pb = 1 + .08 * math.sin(u * 5)
    ctx.scale(pb, pb)
    ctx.set_source_rgba(*R.SUB_RED, .95 * a)
    R.rrect(ctx, -62, -44, 124, 88, 26)
    ctx.fill()
    R.poly(ctx, [(-18, -24), (28, 0), (-18, 24)])
    ctx.set_source_rgba(1, 1, 1, a)
    ctx.fill()
    ctx.restore()
    a2, p2 = R.pop_in(t, T.at("full", "full"))
    R.otext(ctx, "FULL VIDEO", cx, cy + ch / 2 + 92, 70, R.YEL, a * a2, scale=p2)
    tb = T.at("full", "below")
    a3 = R.ss(R.seg(t, tb - .15, tb + .1))
    if a3 > 0:
        by = cy + ch / 2 + 150 + 14 * abs(math.sin(u * 5))
        R.arrow(ctx, cx, by, cx, by + 96, w=56, col=R.WHITE, a=a3, head=2.0)


def comment_overlay(ctx, L, T, t, prompt="COMMENT YOUR PICK", y=None):
    """Speech-bubble prompt that points at the comment button, for lines with cue "comment"."""
    if "comment" not in T.by:
        return
    u = t - T.st("comment")
    if u < 0:
        return
    a, p = R.pop_in(t, T.st("comment") + .1)
    y = y or (L.H * .62)
    w = R.text_w(prompt, 54, "black") + 80
    x = L.W - 60 - w
    ctx.save()
    ctx.translate(x + w / 2, y)
    ctx.scale(p, p)
    ctx.set_source_rgba(*R.CYAN, .95 * a)
    R.rrect(ctx, -w / 2, -55, w, 110, 40)
    ctx.fill()
    R.poly(ctx, [(w / 2 - 70, 40), (w / 2 - 10, 40), (w / 2 + 20, 90)])
    ctx.fill()
    R.text(ctx, prompt, 0, 0, 54, "black", "c", a, (0.02, 0.06, 0.12), shadow=0)
    ctx.restore()


# ---------------------------------------------------------------- the video
class Video:
    """A video defined by a module in shorts/ or videos/ exposing SPEC = dict(...).

    SPEC keys: file, lines, title, mood, scene(ctx, t, T, L) [optional], events(T) [optional],
    ending: None | dict(kind="sub") | dict(kind="full", thumb=path) | dict(kind="comment", prompt=...)
    """

    def __init__(self, kind, name):
        self.kind, self.name = kind, name
        mod = importlib.import_module(f"{'shorts' if kind == 'short' else 'videos'}.{name}")
        self.spec = dict(mod.SPEC)
        for k in ("scene", "events"):           # module-level functions work as well as SPEC entries
            if k not in self.spec and callable(getattr(mod, k, None)):
                self.spec[k] = getattr(mod, k)
        self.L = SHORT if kind == "short" else LONG
        self.dir = os.path.join(ROOT, "output", f"{kind}_{name}")
        os.makedirs(self.dir, exist_ok=True)
        self.lines = self.spec["lines"]
        cues = [ln.cue for ln in self.lines]
        dup = {c for c in cues if cues.count(c) > 1}
        if dup:
            raise ValueError(f"duplicate cues: {dup}")
        self.T = None
        self.env = None

    # ---- voice
    def export(self):
        data = [dict(key=ln.cue, who=ln.who, text=ln.text, emotion=ln.emotion) for ln in self.lines]
        with open(os.path.join(self.dir, "lines.json"), "w") as f:
            json.dump(data, f, indent=1)

    def voice(self):
        self.export()
        py = os.path.join(ROOT, ".venv-tts", "bin", "python")
        subprocess.run([py, os.path.join(ROOT, "tools", "voice.py"), self.dir], check=True)

    # ---- timeline and voice track
    def assemble(self):
        with open(os.path.join(self.dir, "takes.json")) as f:
            takes = {x["key"]: x["take"] for x in json.load(f)}
        pauses = plan_pauses(self.lines)
        cur = LEAD_IN
        out, tracks = [], []
        for ln, pause in zip(self.lines, pauses):
            if ln.cue not in takes:
                raise SystemExit(f"line '{ln.cue}' has no voice take: run voice first")
            base = os.path.join(ROOT, "cache", "voices", takes[ln.cue])
            with open(base + ".json") as f:
                meta = json.load(f)
            if meta["text"] != ln.text:
                raise SystemExit(f"line '{ln.cue}' changed since it was voiced: run voice again")
            wav = A.read_wav(base + ".wav")
            dur = len(wav) / A.SR
            words = align_words(ln.caption, meta["words"], cur, cur + dur)
            out.append(dict(cue=ln.cue, who=ln.who, start=round(cur, 3), end=round(cur + dur, 3), pause=pause,
                            expr=ln.expr, emote=ln.emote, punch=ln.punch, words=words, pages=paginate(words),
                            score=meta.get("score")))
            tracks.append((cur, wav, ln.who))
            cur += dur + pause
        total = round(cur + TAIL, 3)
        n = int(total * A.SR) + 1
        voice = np.zeros(n, np.float32)
        you = np.zeros(n, np.float32)
        for st, wav, who in tracks:
            i = int(st * A.SR)
            m = min(len(wav), n - i)
            voice[i:i + m] += wav[:m]
            if who == V:
                you[i:i + m] += wav[:m]
        A.write_wav(os.path.join(self.dir, "voice.wav"), voice)
        np.savez(os.path.join(self.dir, "env.npz"), bolt=A.envelope(voice - you, FPS), you=A.envelope(you, FPS))
        with open(os.path.join(self.dir, "timing.json"), "w") as f:
            json.dump(dict(lines=out, total=total), f, indent=1)
        low = [f"{x['cue']} ({x['score']})" for x in out if x["score"] is not None and x["score"] < .9]
        print(f"total {total:.2f}s, {len(out)} lines" + (f"; check these takes: {', '.join(low)}" if low else ""))

    def load(self):
        with open(os.path.join(self.dir, "timing.json")) as f:
            self.T = Timeline(json.load(f))
        e = np.load(os.path.join(self.dir, "env.npz"))
        self.env = dict(bolt=e["bolt"], you=e["you"])

    # ---- frames
    def env_at(self, who, t):
        arr = self.env[who]
        i = int(t * FPS)
        return float(arr[i]) if 0 <= i < len(arr) else 0.0

    def narrator_state(self, t):
        T = self.T
        ln = T.active(t)
        talking = ln["who"] == B and ln["start"] - .05 <= t <= ln["end"] + .05
        emote_ln = ln if ln["emote"] else None
        return dict(expr=ln["expr"], talk=self.env_at("bolt", t) if talking else 0.0,
                    emote=emote_ln["emote"] if emote_ln and t < ln["end"] + ln["pause"] else None,
                    t_emote=ln["start"])

    def frame(self, t):
        L, T = self.L, self.T
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, L.W, L.H)
        ctx = cairo.Context(surf)
        scene = self.spec.get("scene")
        narr = True
        if scene:
            r = scene(ctx, t, T, L)
            narr = r is not False
        else:
            R.space_bg(ctx, L.W, L.H, t)
        R.vignette(ctx, L.W, L.H, .4)
        draw_title(ctx, L, self.spec.get("title"))
        if narr:
            x, y, s = L.narr
            st = self.narrator_state(t)
            R.glow(ctx, x, y - 20 * s, 330 * s, R.CYAN, .16)     # backlight so the dark robot stands out
            draw_bolt(ctx, x, y, s, t, expr=st["expr"], emote=st["emote"], t_emote=st["t_emote"], talk=st["talk"])
        draw_you(ctx, L, T, t, self.env_at("you", t))
        end = self.spec.get("ending") or {}
        if end.get("kind") == "sub":
            subscribe_overlay(ctx, L, T, t)
        elif end.get("kind") == "full":
            full_video_overlay(ctx, L, T, t, end.get("thumb"))
        elif end.get("kind") == "comment":
            comment_overlay(ctx, L, T, t, end.get("prompt", "COMMENT YOUR PICK"))
        draw_captions(ctx, L, T, t)
        surf.flush()
        return surf

    def preview(self, times):
        self.load()
        paths = []
        for t in times:
            p = os.path.join(self.dir, f"prev_{t:05.1f}.png")
            self.frame(t).write_to_png(p)
            paths.append(p)
        return paths

    # ---- sound
    def events(self):
        T = self.T
        ev = [(.05, "boom", .9), (.05, "whoosh", .6)]
        for i, ln in enumerate(T.lines):
            if ln["who"] == B and i > 0 and not ln["punch"] and ln["cue"] not in ("sub", "full", "comment"):
                ev.append((ln["start"] - .1, "whoosh", .35))
            if ln["punch"]:
                ev.append((ln["end"] + .05, "rimshot", .9))
            if ln["emote"] in ("!", "!?"):
                ev.append((ln["start"], "pop", .5))
        if "sub" in T.by:
            t0 = T.at("sub", "subscribe")
            ev += [(t0 - .05, "pop", .7), (t0 + 1.1, "tick", 1.0), (t0 + 1.15, "chime", .5)]
        if "full" in T.by:
            ev += [(T.at("full", "full") - .15, "pop", .7), (T.at("full", "below") - .05, "chime", .4)]
        if "comment" in T.by:
            ev += [(T.st("comment") + .1, "pop", .6)]
        extra = self.spec.get("events")
        if extra:
            ev += list(extra(T))
        return ev

    def mixdown(self):
        T = self.T
        voice = A.read_wav(os.path.join(self.dir, "voice.wav"))
        mus = A.music(T.total, self.spec.get("mood", "fun"), seed=sum(map(ord, self.name)))
        out = A.mix(T.total, voice, self.events(), mus)
        path = os.path.join(self.dir, "mix.wav")
        A.write_wav(path, out)
        return path, A.loudness(out)

    # ---- build
    def build(self, workers=None):
        from multiprocessing import get_context
        self.load()
        t0 = time.time()
        wav, lufs = self.mixdown()
        out = os.path.join(self.dir, self.spec["file"])
        n = int(self.T.total * FPS)
        cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{self.L.W}x{self.L.H}",
               "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "19",
               "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", out]
        ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        ctx = get_context("fork")
        with ctx.Pool(workers or os.cpu_count(), initializer=_init_worker, initargs=(self.kind, self.name)) as pool:
            for k, data in enumerate(pool.imap(_render, range(n), chunksize=4)):
                ff.stdin.write(data)
                if k % (FPS * 5) == 0:
                    print(f"\r  frame {k}/{n}", end="", flush=True)
        ff.stdin.close()
        ff.wait()
        print(f"\rwrote {out}  {self.T.total:.1f}s  {lufs:.1f} LUFS  ({time.time() - t0:.0f}s)")
        return out


_W = None


def _init_worker(kind, name):
    global _W
    _W = Video(kind, name)
    _W.load()


def _render(i):
    return bytes(_W.frame(i / FPS).get_data())
