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
XFADE = .5               # crossfade between scenes (long videos)
ENDINGS = ("sub", "full", "comment", "next", "endscreen")    # cues of ending lines
TEASER_MAX = 3.5                                              # s: the next-Short teaser line stays ~3 s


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
    chapter: str = None           # long videos: a YouTube chapter starts with this line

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


def fix_collapsed(heard, wav, sr, min_dur=.06, hop=.01, gap=.12):
    """Repair words the recognizer gave ~zero length (it stamps them at their END, often after a pause).

    The word's start moves back to where speech resumes after the last silence (>= `gap` s) before it,
    or, if there is no such silence, to an estimate from its length. Returns new [word, start, end] items.
    """
    n = len(wav) // int(hop * sr)
    if not heard or n < 3:
        return heard
    h = int(hop * sr)
    rms = np.sqrt(np.mean(np.asarray(wav[:n * h], np.float64).reshape(n, h) ** 2, axis=1))
    rms = np.convolve(rms, np.ones(5) / 5, mode="same")           # bridge short stop-consonant gaps
    quiet = rms < max(float(rms.max()) * .06, 1e-5)
    need = int(round(gap / hop))
    out = []
    for w, s, e in heard:
        if e - s < min_dur:
            prev = out[-1][2] if out else 0.0
            start = max(prev, e - .07 * len(w))                     # fallback: ~14 characters a second
            run = 0
            for j in range(min(n - 1, int(e / hop)), int(prev / hop) - 1, -1):
                run = run + 1 if quiet[j] else 0
                if run >= need:
                    start = min(max(prev, (j + need) * hop), e - min_dur)
                    break
            s = max(prev, start)
        out.append([w, s, e])
    return out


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

    def chapters(self):
        """[(start, title)] for YouTube chapters. The first chapter always starts at 0:00."""
        out = [(ln["start"], ln["chapter"]) for ln in self.lines if ln.get("chapter")]
        if out:
            out[0] = (0.0, out[0][1])
        return out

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


SHORT = Layout(1080, 1920, 1230, 82, 980, (178, 1517, .42), (918, 1560, 1.0), 250)   # Bolt where the old Shorts had him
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


def subscribe_overlay(ctx, L, T, t, y=505, cue="sub", size=1.0):
    """Subscribe button that pops at the word "subscribe" in the line with this cue, then gets clicked."""
    if cue not in T.by:
        return
    u = t - T.at(cue, "subscribe")
    if u < -.1:
        return
    a = R.ss(R.seg(u, -.1, .2))
    click = 1.1
    done = u > click
    bx, by = L.W / 2, y
    pop = 1 + .15 * (1 - R.eout(R.seg(u, -.1, .35))) - (.06 if abs(u - click) < .1 else 0)
    ctx.save()
    ctx.translate(bx, by)
    ctx.scale(pop * size, pop * size)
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
            R.glow(ctx, bx + math.cos(ang) * (330 * q + 40) * size, by + math.sin(ang) * (150 * q + 20) * size, 20,
                   R.YEL, a * (1 - q))
    cp = R.eio(R.seg(u, .2, click - .05))
    cx, cy = R.lerp(bx + 440 * size, bx + 150 * size, cp), R.lerp(by + 675 * size, by + 25 * size, cp)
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


def _bubble_icon(ctx, x, y, s, col, a):
    """Small speech-bubble icon (comments)."""
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    R.rrect(ctx, -22, -18, 44, 32, 10)
    R.poly(ctx, [(-10, 12), (-14, 24), (2, 13)])
    ctx.set_source_rgba(*col, a)
    ctx.fill()
    for k in (-10, 0, 10):
        R.circle(ctx, k, -2, 3.2)
        ctx.set_source_rgba(*R.CYAN, a)
        ctx.fill()
    ctx.restore()


def sticker_overlay(ctx, L, T, t, sticker):
    """On-screen "COMMENT YOUR PICK" sticker (not spoken), from the line SPEC["sticker"] names until the ending.

    sticker: a cue, or dict(cue=..., prompt=...). Sits between the captions and Bolt/YOU, its tail pointing
    right towards YouTube's comment button.
    """
    cue, prompt = (sticker, "COMMENT YOUR PICK") if isinstance(sticker, str) else \
        (sticker["cue"], sticker.get("prompt", "COMMENT YOUR PICK"))
    if cue not in T.by:
        return
    t0 = T.st(cue) - .1
    t1 = min([T.st(c) for c in ENDINGS if c in T.by and T.st(c) > t0] + [T.total])
    if not t0 <= t <= t1:
        return
    a, p = R.pop_in(t, t0 + .06)
    a *= 1 - R.ss(R.seg(t, t1 - .25, t1))
    p *= 1 + .025 * math.sin((t - t0) * 4.5)
    size = 44 if L.W < L.H else 40
    tw = R.text_w(prompt, size, "black")
    w, h = tw + 130, 86
    x, y = L.W / 2, (1352 if L.W < L.H else L.H - 230)
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(p, p)
    ctx.set_source_rgba(0, 0, 0, .45 * a)
    R.rrect(ctx, -w / 2, -h / 2 + 8, w, h, h / 2)
    ctx.fill()
    ctx.set_source_rgba(*R.CYAN, .97 * a)
    R.rrect(ctx, -w / 2, -h / 2, w, h, h / 2)
    ctx.fill()
    R.poly(ctx, [(w / 2 - 34, -h / 2 + 16), (w / 2 + 34, -h / 2 - 22), (w / 2 - 8, h / 2 - 22)])
    ctx.fill()
    _bubble_icon(ctx, -w / 2 + 52, 2, 1.0, (0.02, 0.06, 0.12), a)
    R.text(ctx, prompt, -w / 2 + 92, 0, size, "black", "l", a, (0.02, 0.06, 0.12), shadow=0)
    ctx.restore()


def _side(spec, k):
    """A or B of the teaser: "MOON" or dict(label="MOON", art=fn(ctx, x, y, r, t), word="moon")."""
    s = spec.get(k) or {}
    s = dict(label=s) if isinstance(s, str) else dict(s)
    s.setdefault("label", "?")
    s.setdefault("word", s["label"].split()[0].lower())
    return s


def teaser_in(T, t):
    """0..1: how far the next-Short teaser has faded in (0 before its line)."""
    return R.ss(R.seg(t - (T.st("next") - .15), 0, .3)) if "next" in T.by else 0.0


def next_overlay(ctx, L, T, t, end):
    """Teaser of the next pick-one Short (line with cue "next", ~3 s): UP NEXT, A vs B, subscribe button.

    A and B pop in as Bolt says their words, the OR badge at "or", the subscribe button at "subscribe".
    Drawn before Bolt so he stays bright and talks over it.
    """
    if "next" not in T.by or L.W > L.H:
        return
    t0 = T.st("next")
    a = teaser_in(T, t)
    if a <= 0:
        return
    ctx.set_source_rgba(.01, .02, .06, .9 * a)         # the Short's scene fades back (its title fades out)
    ctx.paint()
    ha, hp = R.pop_in(t, t0 + .1)
    hw = R.text_w("UP NEXT", 58, "black") + 80
    ctx.save()
    ctx.translate(L.W / 2, 330)
    ctx.scale(hp, hp)
    ctx.set_source_rgba(*R.SUB_RED, ha)
    R.rrect(ctx, -hw / 2, -48, hw, 96, 48)
    ctx.fill()
    R.text(ctx, "UP NEXT", 0, 0, 58, "black", "c", ha, R.WHITE, shadow=0)
    ctx.restore()
    pw, ph, top = 440, 560, 430
    for k, (key, cx, col) in enumerate((("a", L.W / 2 - 250, R.CYAN), ("b", L.W / 2 + 250, R.ORANGE))):
        side = _side(end, key)
        ts = T.at("next", side["word"])
        if ts == T.st("next"):                           # word not said: pop in one after the other
            ts = t0 + .2 + .35 * k
        pa, pp = R.pop_in(t, ts - .05)
        if pa <= 0:
            continue
        slide = (1 - R.eout(R.seg(t, ts - .05, ts + .3))) * (-120 if k == 0 else 120)
        ctx.save()
        ctx.translate(cx + slide, top + ph / 2)
        ctx.scale(pp, pp)
        ctx.set_source_rgba(0, 0, 0, .5 * pa)
        R.rrect(ctx, -pw / 2, -ph / 2 + 14, pw, ph, 36)
        ctx.fill()
        g = cairo.LinearGradient(0, -ph / 2, 0, ph / 2)
        g.add_color_stop_rgba(0, *[c * .30 for c in col], .96 * pa)
        g.add_color_stop_rgba(1, .02, .03, .08, .96 * pa)
        ctx.set_source(g)
        R.rrect(ctx, -pw / 2, -ph / 2, pw, ph, 36)
        ctx.fill_preserve()
        ctx.set_source_rgba(*col, pa)
        ctx.set_line_width(7)
        ctx.stroke()
        R.glow(ctx, 0, -60, 200, col, .22 * pa)
        if side.get("art"):
            ctx.save()
            ctx.translate(0, 6 * math.sin((t - ts) * 2.2 + k))
            side["art"](ctx, 0, -60, 150, t)
            ctx.restore()
        else:
            R.otext(ctx, "?", 0, -60, 220, col, pa)
        lsize = min(80, 380 / max(1.0, R.text_w(side["label"], 80, "black")) * 80)
        R.otext(ctx, side["label"], 0, ph / 2 - 90, lsize, R.WHITE, pa)
        ctx.restore()
    oa, op = R.pop_in(t, T.at("next", "or") if T.at("next", "or") != t0 else t0 + .5)
    if oa > 0:
        ctx.save()
        ctx.translate(L.W / 2, top + ph / 2 - 60)
        ctx.scale(op, op)
        R.glow(ctx, 0, 0, 120, R.YEL, .35 * oa)
        R.circle(ctx, 0, 0, 66)
        ctx.set_source_rgba(*R.YEL, oa)
        ctx.fill_preserve()
        ctx.set_source_rgba(0, 0, 0, oa)
        ctx.set_line_width(6)
        ctx.stroke()
        R.text(ctx, "OR", 0, 0, 56, "black", "c", oa, (0.05, 0.05, 0.08), shadow=0)
        ctx.restore()
    subscribe_overlay(ctx, L, T, t, y=1098, cue="next", size=.8)


def chapter_overlay(ctx, L, T, t, hold=3.2):
    """Chapter card at the top-left when a new chapter starts (long videos; none for the first chapter)."""
    for n, (st, title) in enumerate(T.chapters()):
        u = t - st
        if n == 0 or not 0 <= u <= hold + .4:
            continue
        a = R.ss(R.seg(u, 0, .35)) * (1 - R.ss(R.seg(u, hold, hold + .4)))
        x, y = 50 - 40 * (1 - R.eout(R.seg(u, 0, .45))), 50
        name = title.upper()
        w = max(R.text_w(name, 46, "black"), R.text_w(f"CHAPTER {n + 1}", 26, "bold")) + 72
        ctx.set_source_rgba(0, 0, 0, .62 * a)
        R.rrect(ctx, x, y, w, 124, 24)
        ctx.fill()
        ctx.set_source_rgba(*R.YEL, a)
        R.rrect(ctx, x, y, 12, 124, 6)
        ctx.fill()
        R.text(ctx, f"CHAPTER {n + 1}", x + 38, y + 36, 26, "bold", "l", a, R.CYAN, shadow=0)
        R.text(ctx, name, x + 38, y + 84, 46, "black", "l", a, R.WHITE, shadow=0)


# YouTube end screen (long videos): where to place the elements in Studio, in 1920x1080 pixels
ENDSCREEN_VIDEOS = [(200, 235, 720, 405), (1000, 235, 720, 405)]     # x, y, w, h of the two video elements
ENDSCREEN_SUB = (960, 790, 95)                                        # subscribe element: centre and radius


def endscreen_overlay(ctx, L, T, t):
    """Backdrop for YouTube's end-screen elements, from the line with cue "endscreen"."""
    if "endscreen" not in T.by:
        return
    u = t - T.st("endscreen")
    if u < 0:
        return
    a = R.ss(R.seg(u, 0, .6))
    ctx.set_source_rgba(.01, .02, .06, .74 * a)          # the scene stays faintly visible behind
    ctx.paint()
    a2, p2 = R.pop_in(t, T.st("endscreen") + .1)
    R.otext(ctx, "WATCH NEXT", L.W / 2, 150, 70, R.YEL, a * a2, scale=p2)
    for k, (x, y, w, h) in enumerate(ENDSCREEN_VIDEOS):
        q = R.eout(R.seg(u, .2 + .15 * k, .7 + .15 * k))
        if q <= 0:
            continue
        ctx.save()
        ctx.translate(x + w / 2, y + h / 2)
        ctx.scale(.9 + .1 * q, .9 + .1 * q)
        R.glow(ctx, 0, 0, w * .62, R.CYAN, .18 * q)
        R.rrect(ctx, -w / 2, -h / 2, w, h, 22)
        ctx.set_source_rgba(.02, .04, .1, .85 * q)
        ctx.fill_preserve()
        ctx.set_line_width(6)
        ctx.set_source_rgba(*R.CYAN, .9 * q)
        ctx.stroke()
        ctx.restore()
    cx, cy, cr = ENDSCREEN_SUB
    q = R.eout(R.seg(u, .5, 1.0))
    if q > 0:
        R.glow(ctx, cx, cy, cr * 1.8, R.SUB_RED, .3 * q)
        R.circle(ctx, cx, cy, cr * (.9 + .1 * q))
        ctx.set_line_width(7)
        ctx.set_source_rgba(1, 1, 1, .9 * q)
        ctx.stroke()


def _fmt(sec):
    sec = int(sec)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def _norm_text(s):
    return " ".join(norm_tok(w) for w in s.split() if norm_tok(w))


def other_endings(name):
    """(module, ending line) of every other Short in shorts/, to catch reused ending lines."""
    import glob
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "shorts", "*.py"))):
        mod = os.path.basename(f)[:-3]
        if mod in (name, "__init__") or mod.startswith("test"):
            continue
        try:
            spec = importlib.import_module(f"shorts.{mod}").SPEC
        except Exception as e:  # a broken script shouldn't stop this one
            print(f"  (could not read shorts/{mod}.py: {e})")
            continue
        out += [(mod, ln.caption) for ln in spec.get("lines", []) if ln.cue in ENDINGS]
    return out


# ---------------------------------------------------------------- the video
class Video:
    """A video defined by a module in shorts/ or videos/ exposing SPEC = dict(...).

    SPEC keys:
      file       output file name
      lines      [Line, ...]
      title      Shorts: [(text, colour, size), ...] title band at the top
      mood       music mood (fun, wonder, dark, tense), or music=[(cue, mood), ...] to change it per section
      scene      scene(ctx, t, T, L) drawing the background (may also be a module-level function), or
      scenes     [(cue, scene), ...] for long videos: each scene starts at its line, crossfading from the last
      events     events(T) -> extra sound effects [(time, name, gain)]
      ending     None | dict(kind="sub") | dict(kind="full", thumb=path) | dict(kind="comment", prompt=...)
                 | dict(kind="next", a=..., b=..., short="next_module")   (pick-one Shorts: ~3 s teaser of the
                   next pick-one Short, from the "next" line; a/b are "LABEL" or dict(label, art, word) where
                   art(ctx, x, y, r, t) draws the picture and word is the spoken word that pops it in)
                 | dict(kind="endscreen", hold=15)   (long videos: YouTube end screen from the "endscreen" line)
      sticker    cue (or dict(cue=..., prompt=...)): on-screen "COMMENT YOUR PICK" from that line to the ending
      promise    long videos: cue of the line that shows what the title/thumbnail promise (must be < 30 s)
      thumbnails [thumb(ctx, W, H), ...] long videos: thumbnail designs (A/B/C for YouTube's Test & compare)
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
            words = align_words(ln.caption, fix_collapsed(meta["words"], wav, A.SR), cur, cur + dur)
            out.append(dict(cue=ln.cue, who=ln.who, start=round(cur, 3), end=round(cur + dur, 3), pause=pause,
                            expr=ln.expr, emote=ln.emote, punch=ln.punch, chapter=ln.chapter, words=words,
                            pages=paginate(words), score=meta.get("score")))
            tracks.append((cur, wav, ln.who))
            cur += dur + pause
        total = round(cur + TAIL, 3)
        end = self.spec.get("ending") or {}
        es = [x for x in out if x["cue"] == "endscreen"]
        if end.get("kind") == "endscreen" and es:          # hold the end screen long enough for its elements
            total = max(total, round(es[0]["start"] + end.get("hold", 15.0), 3))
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
        self.load()
        self.check()

    def ending_text(self):
        return next((ln.caption for ln in self.lines if ln.cue in ENDINGS), None)

    def check(self):
        """Print warnings for channel rules (CLAUDE.md) this video breaks. Returns them as a list."""
        T, spec, warn = self.T, self.spec, []
        lines = T.lines
        punches = [i for i, ln in enumerate(lines) if ln["punch"]]
        if not punches:
            warn.append("no punchline: every video and Short needs a joke (Line(..., punch=True))")
        if punches and punches[0] == 0:
            warn.append("the first line is a punchline: a joke needs a setup line before it")
        if self.kind == "short":
            if T.total > 40:
                warn.append(f"{T.total:.0f} s long: keep Shorts around 30 s")
            you = [ln for ln in lines if ln["who"] == V]
            if not you:
                warn.append("YOU never speaks: the joke is YOU asking a silly question and Bolt answering")
            elif you[0]["start"] > 6:
                warn.append(f"YOU's first line starts at {you[0]['start']:.1f} s: the joke should come within ~5 s")
            if lines[0]["who"] != B:
                warn.append("the first line should be Bolt saying the shocking fact")
            mine = self.ending_text()
            for mod, text in other_endings(self.name) if mine else []:
                if _norm_text(text) == _norm_text(mine):
                    warn.append(f"ending line also used in shorts/{mod}.py: never the same ending twice")
            if len([ln for ln in lines if ln["cue"] in ENDINGS]) > 1:
                warn.append("more than one ending line: end with ONE ending, or none")
            end = spec.get("ending") or {}
            if end.get("kind") == "next":
                warn += self.check_teaser(end)
            sticker = spec.get("sticker")
            if sticker:
                cue = sticker if isinstance(sticker, str) else sticker.get("cue")
                if cue not in T.by:
                    warn.append(f"sticker cue '{cue}' is not a line")
        else:
            if (spec.get("ending") or {}).get("kind") == "next":
                warn.append('the "next" teaser is for pick-one Shorts; long videos end with the end screen')
            intro = [ln for ln in lines if "bolt here" in " ".join(w[0] for w in ln["words"]).lower()]
            if not intro or intro[0]["start"] > 8:
                warn.append('the "Hey guys, Bolt here! ..." intro should follow a 0-5 s hook')
            p = spec.get("promise")
            if not p:
                warn.append("set SPEC['promise'] to the cue that shows what the title and thumbnail promise")
            elif p not in T.by:
                warn.append(f"promise cue '{p}' is not a line")
            elif T.st(p) > 30:
                warn.append(f"the promised moment ('{p}') starts at {T.st(p):.0f} s: show it within 30 s")
            chs = T.chapters()
            if chs and len(chs) < 3:
                warn.append("YouTube needs at least 3 chapters")
            for (a, name), (b, _) in zip(chs, chs[1:] + [(T.total, None)]):
                if b - a < 10:
                    warn.append(f"chapter '{name}' is {b - a:.0f} s: YouTube needs 10 s or more")
            if "endscreen" in T.by:
                d = T.total - T.st("endscreen")
                if not 5 <= d <= 20:
                    warn.append(f"end screen lasts {d:.0f} s: YouTube allows 5-20 s")
        last = -1.0
        for cue, _ in (spec.get("scenes") or [])[1:]:
            if cue not in T.by:
                warn.append(f"scene cue '{cue}' is not a line")
            elif T.st(cue) <= last:
                warn.append(f"scene '{cue}' starts before the previous scene")
            else:
                last = T.st(cue)
        for w in warn:
            print("  ! " + w)
        if not warn:
            print("  rules check: OK")
        return warn

    def check_teaser(self, end):
        """Rules for the next-Short teaser ending (CLAUDE.md, "Endings and calls to action")."""
        T, warn = self.T, []
        if "next" not in T.by:
            return ['ending kind "next" needs a line with cue "next" ("Next: A or B? Subscribe so you don\'t miss it.")']
        ln = T.by["next"]
        if T.lines[-1]["cue"] != "next":
            warn.append("the teaser must be the last line")
        if ln["end"] - ln["start"] > TEASER_MAX:
            warn.append(f"the teaser line is {ln['end'] - ln['start']:.1f} s: keep it to about 3 s")
        said = {norm_tok(w[0]) for w in ln["words"]}
        if "subscribe" not in said:
            warn.append('say "subscribe" in the teaser line: the subscribe button pops at that word')
        for key in ("a", "b"):
            word = _side(end, key)["word"]
            if norm_tok(word) not in said:
                warn.append(f'the teaser never says "{word}" ({key.upper()}): its card pops in at that word')
        if any("comment" in " ".join(w[0] for w in x["words"]).lower() for x in T.lines):
            warn.append('with the teaser, "comment your pick" is on screen only (SPEC["sticker"]): one spoken ask')
        nxt = end.get("short")
        if not nxt:
            warn.append('name the teased Short: ending=dict(kind="next", short="module_name")')
        elif not self.name.startswith("test") and not os.path.exists(os.path.join(ROOT, "shorts", f"{nxt}.py")):
            warn.append(f"the teased Short shorts/{nxt}.py doesn't exist: make it in this batch and post it next "
                        "(never tease a Short that won't be made)")
        return warn

    def upload_notes(self):
        """Reminders for YouTube Studio that the video itself can't do."""
        end = self.spec.get("ending") or {}
        if end.get("kind") == "next":
            print(f"\nupload: post shorts/{end.get('short')}.py next; once it's live, set it as this Short's "
                  "Related video")
        elif end.get("kind") == "full":
            print("\nupload: set the full video as this Short's Related video")

    def info(self):
        self.load()
        T = self.T
        for ln in T.lines:
            print(f"{ln['cue']:>10} {ln['who']} {ln['start']:6.2f}-{ln['end']:6.2f} +{ln['pause']:.2f}  "
                  f"{' '.join(w[0] for w in ln['words'])}")
        print(f"total {T.total:.2f}s")
        if T.chapters():
            print("\nchapters (paste into the description):")
            for st, name in T.chapters():
                print(f"{_fmt(st)} {name}")
        if "endscreen" in T.by:
            print(f"\nend screen from {_fmt(T.st('endscreen'))}: two video elements and a subscribe element, placed on")
            for x, y, w, h in ENDSCREEN_VIDEOS:
                print(f"  video box: left {x / self.L.W:.0%}, top {y / self.L.H:.0%}, width {w / self.L.W:.0%}")
            cx, cy, cr = ENDSCREEN_SUB
            print(f"  subscribe circle: centre {cx / self.L.W:.0%} across, {cy / self.L.H:.0%} down")
        self.upload_notes()
        self.check()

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
        narr = self.draw_scene(ctx, t)
        R.vignette(ctx, L.W, L.H, .4)
        end = self.spec.get("ending") or {}
        draw_title(ctx, L, self.spec.get("title"), 1 - (teaser_in(T, t) if end.get("kind") == "next" else 0))
        if self.kind == "long":
            chapter_overlay(ctx, L, T, t)
            if end.get("kind") == "endscreen":
                endscreen_overlay(ctx, L, T, t)
        elif end.get("kind") == "next":
            next_overlay(ctx, L, T, t, end)
        if narr:
            x, y, s = L.narr
            st = self.narrator_state(t)
            R.glow(ctx, x, y - 20 * s, 330 * s, R.CYAN, .16)     # backlight so the dark robot stands out
            draw_bolt(ctx, x, y, s, t, expr=st["expr"], emote=st["emote"], t_emote=st["t_emote"], talk=st["talk"])
        draw_you(ctx, L, T, t, self.env_at("you", t))
        if end.get("kind") == "sub":
            subscribe_overlay(ctx, L, T, t)
        elif end.get("kind") == "full":
            full_video_overlay(ctx, L, T, t, end.get("thumb"))
        elif end.get("kind") == "comment":
            comment_overlay(ctx, L, T, t, end.get("prompt", "COMMENT YOUR PICK"))
        if self.spec.get("sticker"):
            sticker_overlay(ctx, L, T, t, self.spec["sticker"])
        draw_captions(ctx, L, T, t)
        surf.flush()
        return surf

    def draw_scene(self, ctx, t):
        """Draw the background; returns False if the scene asked to hide narrator Bolt."""
        L, T = self.L, self.T
        scenes = self.spec.get("scenes")
        if not scenes:
            fn = self.spec.get("scene")
            if not fn:
                R.space_bg(ctx, L.W, L.H, t)
                return True
            return fn(ctx, t, T, L) is not False
        starts = [0.0] + [T.st(cue) - XFADE for cue, _ in scenes[1:]]
        k = max(i for i, st in enumerate(starts) if i == 0 or t >= st)
        fn = scenes[k][1]
        u = (t - starts[k]) / XFADE
        if k > 0 and u < 1:
            scenes[k - 1][1](ctx, t, T, L)
            ctx.push_group()
            r = fn(ctx, t, T, L)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(R.ss(u))
        else:
            r = fn(ctx, t, T, L)
        return r is not False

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
        scenes = self.spec.get("scenes")
        for i, ln in enumerate(T.lines):
            if not scenes and ln["who"] == B and i > 0 and not ln["punch"] and ln["cue"] not in ENDINGS:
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
        if "next" in T.by:
            end = self.spec.get("ending") or {}
            t0 = T.st("next")
            ev.append((t0 - .3, "whoosh", .45))
            for key in ("a", "b"):
                ts = T.at("next", _side(end, key)["word"])
                if ts != t0:
                    ev.append((ts - .08, "pop", .55))
            t1 = T.at("next", "subscribe")
            if t1 != t0:
                ev += [(t1 - .05, "pop", .6), (t1 + 1.1, "tick", 1.0), (t1 + 1.15, "chime", .5)]
        sticker = self.spec.get("sticker")
        if sticker:
            cue = sticker if isinstance(sticker, str) else sticker["cue"]
            if cue in T.by:
                ev.append((T.st(cue) - .05, "pop", .45))
        if "endscreen" in T.by:
            ev += [(T.st("endscreen"), "swell", .5)]
        punch_cues = {ln["cue"] for ln in T.lines if ln["punch"]}
        for cue, _ in (scenes or [])[1:]:
            if cue not in punch_cues:                        # never a whoosh on top of a punchline
                ev.append((T.st(cue) - XFADE, "whoosh", .4))
        extra = self.spec.get("events")
        if extra:
            ev += list(extra(T))
        return ev

    def mixdown(self, peak_db=A.PEAK_DB):
        T = self.T
        voice = A.read_wav(os.path.join(self.dir, "voice.wav"))
        seed = sum(map(ord, self.name))
        if self.spec.get("music"):
            mus = self.section_music(self.spec["music"], seed)
        else:
            mus = A.music(T.total, self.spec.get("mood", "fun"), seed=seed)
        out = A.mix(T.total, voice, self.events(), mus, peak_db=peak_db)
        path = os.path.join(self.dir, "mix.wav")
        A.write_wav(path, out)
        return path, A.loudness(out)

    def section_music(self, sections, seed, fade=1.5):
        """Music that changes mood per section: [(cue, mood), ...], crossfading at each cue ("none" = silence)."""
        T = self.T
        cuts = [(0.0 if i == 0 else T.st(cue), mood) for i, (cue, mood) in enumerate(sections)]
        n = int(T.total * A.SR) + 1
        out = np.zeros(n, np.float32)
        f = int(fade * A.SR)
        for k, (st, mood) in enumerate(cuts):
            en = cuts[k + 1][0] if k + 1 < len(cuts) else T.total
            a, b = max(0.0, st - fade / 2), min(T.total, en + fade / 2)
            if mood == "none" or b <= a:
                continue
            seg = A.music(b - a, mood, seed=seed + k)[:int((b - a) * A.SR)]
            w = np.ones(len(seg), np.float32)
            if k > 0:
                m = min(f, len(w))
                w[:m] = np.linspace(0, 1, m)
            if k + 1 < len(cuts):
                m = min(f, len(w))
                w[len(w) - m:] *= np.linspace(1, 0, m)
            i = int(a * A.SR)
            m = min(len(seg), n - i)
            out[i:i + m] += (seg * w)[:m]
        return out

    # ---- thumbnails
    def thumbnails(self):
        from . import thumb
        fns = self.spec.get("thumbnails") or []
        if not fns:
            print("no thumbnails in SPEC")
            return []
        paths = [thumb.render(fn, os.path.join(self.dir, f"thumb_{chr(65 + k)}.png")) for k, fn in enumerate(fns)]
        sheet = thumb.sheet(paths, os.path.join(self.dir, "thumbs_preview.png"))
        for p in paths + [sheet]:
            print(p)
        return paths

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
        lufs, tp = measure(out)
        ceiling = A.PEAK_DB
        for _ in range(2):                             # AAC overshot -1 dBTP: limit harder, re-encode the audio
            if tp <= -1.0:
                break
            ceiling -= tp + 1.0 + .3
            wav, _ = self.mixdown(ceiling)
            tmp = out[:-4] + ".tmp.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out, "-i", wav, "-map", "0:v", "-map", "1:a",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", tmp],
                           check=True)
            os.replace(tmp, out)
            lufs, tp = measure(out)
        print(f"\rwrote {out}  {self.T.total:.1f}s  {lufs:.1f} LUFS  {tp:.1f} dBTP  ({time.time() - t0:.0f}s)")
        self.upload_notes()
        return out


def measure(path):
    """Integrated loudness (LUFS) and true peak (dBTP) of a finished file, as ffmpeg measures them."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128=peak=true",
                        "-f", "null", "-"], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary:"):]
    lufs = float(re.search(r"I:\s*(-?[\d.]+) LUFS", tail).group(1))
    tp = float(re.search(r"Peak:\s*(-?[\d.]+|-inf) dBFS", tail).group(1))
    return lufs, tp


_W = None


def _init_worker(kind, name):
    global _W
    _W = Video(kind, name)
    _W.load()


def _render(i):
    return bytes(_W.frame(i / FPS).get_data())
