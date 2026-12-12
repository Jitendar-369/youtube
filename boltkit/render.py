"""Drawing helpers shared by every Bolt Universe video: math and easing, colors, text, shapes, backgrounds.

Coordinates are pixels. Times are seconds. Every function draws on a cairo.Context and leaves its state as it found it.
"""
import functools
import math
import random

import cairo

TAU = math.tau

# ---------------------------------------------------------------- palette
WHITE = (1.0, 1.0, 1.0)
BLACK = (0.0, 0.0, 0.0)
YEL = (1.0, 0.82, 0.12)        # titles, Bolt's highlighted caption word, lightning emblem
CYAN = (0.30, 0.92, 1.0)       # YOU's color, Bolt's accent lights
RED = (0.93, 0.18, 0.18)
GRN = (0.30, 0.86, 0.42)
ORANGE = (1.0, 0.55, 0.15)
NAVY = (0.03, 0.05, 0.12)
SUB_RED = (0.87, 0.10, 0.12)   # subscribe button red


# ---------------------------------------------------------------- math and easing
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def lerp3(c0, c1, t):
    return tuple(lerp(x, y, t) for x, y in zip(c0, c1))


def seg(t, t0, t1):
    """Progress 0..1 of t through [t0, t1], clamped."""
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp((t - t0) / (t1 - t0))


def ss(x):
    """Smoothstep."""
    x = clamp(x)
    return x * x * (3 - 2 * x)


def eio(x):
    """Ease in-out (cubic)."""
    x = clamp(x)
    return 4 * x * x * x if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def eout(x):
    """Ease out (cubic)."""
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ein(x):
    x = clamp(x)
    return x * x * x


def back_out(x, s=1.7):
    """Ease out with a small overshoot (for pops)."""
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)


def win(t, t0, t1, fade=.25):
    """Alpha that fades in at t0 and out at t1."""
    return ss(seg(t, t0 - fade, t0)) * (1 - ss(seg(t, t1, t1 + fade)))


def pop_in(t, t0, d=.35):
    """(alpha, scale) for something that pops in at t0 with an overshoot."""
    a = ss(seg(t, t0 - .06, t0 + .1))
    s = 1 + .25 * (1 - eout(seg(t, t0 - .06, t0 + d))) if t < t0 + d else 1.0
    return a, s


def wobble(t, f=1.0, seed=0):
    """Smooth pseudo-random value in -1..1 (sum of sines), for idle motion."""
    return (math.sin(t * 1.7 * f + seed) * .6 + math.sin(t * 2.9 * f + seed * 2.3) * .3
            + math.sin(t * 5.3 * f + seed * 4.1) * .1)


# ---------------------------------------------------------------- text
WEIGHTS = {
    "regular": ("Inter", cairo.FONT_WEIGHT_NORMAL),
    "semibold": ("Inter SemiBold", cairo.FONT_WEIGHT_NORMAL),
    "bold": ("Inter", cairo.FONT_WEIGHT_BOLD),
    "extrabold": ("Inter ExtraBold", cairo.FONT_WEIGHT_NORMAL),
    "black": ("Inter Black", cairo.FONT_WEIGHT_NORMAL),
}
CAP = .727          # Inter cap height as a fraction of the font size


def font(ctx, size, weight="bold"):
    fam, w = WEIGHTS[weight]
    ctx.select_font_face(fam, cairo.FONT_SLANT_NORMAL, w)
    ctx.set_font_size(size)


@functools.lru_cache(maxsize=4096)
def _measure(s, size, weight):
    surf = cairo.ImageSurface(cairo.FORMAT_A8, 4, 4)
    c = cairo.Context(surf)
    font(c, size, weight)
    return c.text_extents(s).x_advance


def text_w(s, size, weight="bold"):
    """Width of a string in pixels."""
    return _measure(s, float(size), weight)


def text(ctx, s, x, y, size, weight="bold", align="c", a=1.0, col=WHITE, outline=0.0, ocol=BLACK,
         shadow=.45, scale=1.0, rot=0.0):
    """Draw text with its capital letters vertically centred on y.

    align: "c", "l" or "r" relative to x. outline: stroke width in px (0 = none).
    shadow: alpha of a soft drop shadow (0 = none). Returns the unscaled width.
    """
    if a <= 0 or not s:
        return 0.0
    w = text_w(s, size, weight)
    x0 = {"c": -w / 2, "l": 0.0, "r": -w}[align]
    y0 = size * CAP / 2
    ctx.save()
    ctx.translate(x, y)
    if rot:
        ctx.rotate(rot)
    if scale != 1:
        ctx.scale(scale, scale)
    font(ctx, size, weight)
    if shadow:
        for k, (dy, sa) in enumerate(((size * .07, .5), (size * .035, .5))):
            ctx.move_to(x0, y0 + dy)
            ctx.text_path(s)
            ctx.set_source_rgba(0, 0, 0, a * shadow * sa)
            if outline:
                ctx.set_line_width(outline * 2)
                ctx.set_line_join(cairo.LINE_JOIN_ROUND)
                ctx.stroke_preserve()
            ctx.fill()
    ctx.move_to(x0, y0)
    ctx.text_path(s)
    if outline:
        ctx.set_source_rgba(*ocol, a)
        ctx.set_line_width(outline * 2)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke_preserve()
    ctx.set_source_rgba(*col, a)
    ctx.fill()
    ctx.restore()
    return w


def wrap(s, size, max_w, weight="bold"):
    """Split text into lines no wider than max_w."""
    lines, cur = [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if cur and text_w(trial, size, weight) > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- shapes
def rrect(ctx, x, y, w, h, r):
    """Rounded-rectangle path (top-left corner x, y)."""
    r = max(0.0, min(r, w / 2, h / 2))
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -TAU / 4, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, TAU / 4)
    ctx.arc(x + r, y + h - r, r, TAU / 4, TAU / 2)
    ctx.arc(x + r, y + r, r, TAU / 2, TAU * 3 / 4)
    ctx.close_path()


def poly(ctx, pts):
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.close_path()


def circle(ctx, x, y, r):
    ctx.new_sub_path()
    ctx.arc(x, y, r, 0, TAU)


def glow(ctx, x, y, r, col, a=1.0):
    """Soft radial glow."""
    if a <= 0 or r <= 0:
        return
    g = cairo.RadialGradient(x, y, 0, x, y, r)
    g.add_color_stop_rgba(0, *col, a)
    g.add_color_stop_rgba(.35, *col, a * .45)
    g.add_color_stop_rgba(1, *col, 0)
    ctx.save()
    ctx.set_source(g)
    circle(ctx, x, y, r)
    ctx.fill()
    ctx.restore()


def line(ctx, x0, y0, x1, y1, w, col, a=1.0, cap=cairo.LINE_CAP_ROUND):
    ctx.save()
    ctx.move_to(x0, y0)
    ctx.line_to(x1, y1)
    ctx.set_line_width(w)
    ctx.set_line_cap(cap)
    ctx.set_source_rgba(*col, a)
    ctx.stroke()
    ctx.restore()


def arrow(ctx, x0, y0, x1, y1, w=26, col=WHITE, a=1.0, head=2.4, outline=8):
    """Chunky arrow from (x0, y0) to (x1, y1) with a dark outline."""
    if a <= 0:
        return
    ang = math.atan2(y1 - y0, x1 - x0)
    ln = math.hypot(x1 - x0, y1 - y0)
    hl, hw = w * head * .9, w * head / 2 * 1.2
    body = max(0.0, ln - hl)
    pts = [(0, -w / 2), (body, -w / 2), (body, -hw), (ln, 0), (body, hw), (body, w / 2), (0, w / 2)]
    ctx.save()
    ctx.translate(x0, y0)
    ctx.rotate(ang)
    poly(ctx, pts)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_source_rgba(0, 0, 0, .75 * a)
    ctx.set_line_width(outline)
    ctx.stroke_preserve()
    ctx.set_source_rgba(*col, a)
    ctx.fill()
    ctx.restore()


def label(ctx, s, x, y, size=34, a=1.0, col=WHITE, bg=(0, 0, 0), bga=.62, pad=(18, 10), weight="bold", align="c"):
    """Text on a dark rounded tag (map labels like LONDON)."""
    if a <= 0:
        return
    w = text_w(s, size, weight)
    bw, bh = w + pad[0] * 2, size * CAP + pad[1] * 2 + 6
    bx = {"c": x - bw / 2, "l": x, "r": x - bw}[align]
    ctx.save()
    ctx.set_source_rgba(*bg, bga * a)
    rrect(ctx, bx, y - bh / 2, bw, bh, min(14, bh / 2))
    ctx.fill()
    ctx.restore()
    text(ctx, s, bx + bw / 2, y, size, weight, "c", a, col, shadow=0)


def pin(ctx, x, y, s=1.0, col=RED, a=1.0):
    """Map pin whose tip touches (x, y)."""
    if a <= 0:
        return
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.move_to(0, 0)
    ctx.curve_to(-8, -18, -22, -30, -22, -48)
    ctx.arc(0, -48, 22, TAU / 2, TAU)
    ctx.curve_to(22, -30, 8, -18, 0, 0)
    ctx.close_path()
    ctx.set_source_rgba(0, 0, 0, .35 * a)
    ctx.set_line_width(4)
    ctx.stroke_preserve()
    ctx.set_source_rgba(*col, a)
    ctx.fill()
    circle(ctx, 0, -48, 8)
    ctx.set_source_rgba(1, 1, 1, a)
    ctx.fill()
    ctx.restore()


def otext(ctx, s, x, y, size, col=WHITE, a=1.0, scale=1.0, weight="black", align="c"):
    """Big outlined pop text (on-screen callouts like SPAGHETTI?)."""
    return text(ctx, s, x, y, size, weight, align, a, col, outline=size * .09, shadow=.5, scale=scale)


# ---------------------------------------------------------------- images
@functools.lru_cache(maxsize=64)
def image_surface(path):
    """Load any image file as a cairo surface (cached)."""
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.open(path).convert("RGBA").save(b, "PNG")
    b.seek(0)
    return cairo.ImageSurface.create_from_png(b)


def paint_image(ctx, surf, x, y, w, h, a=1.0, radius=0.0):
    """Draw a surface stretched into the box (x, y, w, h)."""
    ctx.save()
    if radius:
        rrect(ctx, x, y, w, h, radius)
        ctx.clip()
    ctx.translate(x, y)
    ctx.scale(w / surf.get_width(), h / surf.get_height())
    ctx.set_source_surface(surf, 0, 0)
    ctx.get_source().set_filter(cairo.FILTER_GOOD)
    ctx.paint_with_alpha(a)
    ctx.restore()


# ---------------------------------------------------------------- backgrounds
@functools.lru_cache(maxsize=8)
def _space_base(W, H, seed):
    """Static deep-space layer: gradient, faint nebulae, fixed stars."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    c = cairo.Context(surf)
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, .035, .045, .10)
    g.add_color_stop_rgb(.55, .025, .03, .075)
    g.add_color_stop_rgb(1, .045, .035, .09)
    c.set_source(g)
    c.paint()
    rnd = random.Random(seed)
    for _ in range(5):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        col = rnd.choice(((.25, .2, .55), (.1, .25, .5), (.35, .15, .4)))
        glow(c, x, y, rnd.uniform(.25, .5) * max(W, H), col, .10)
    for _ in range(int(W * H / 2600)):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        r = rnd.choice((.6, .8, .8, 1.0, 1.3))
        circle(c, x, y, r)
        c.set_source_rgba(1, 1, 1, rnd.uniform(.25, .8))
        c.fill()
    return surf


@functools.lru_cache(maxsize=8)
def _twinkle_stars(W, H, seed, n):
    rnd = random.Random(seed + 1)
    return [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(1.2, 2.4), rnd.uniform(0, TAU), rnd.uniform(.6, 1.6))
            for _ in range(n)]


def space_bg(ctx, W, H, t, a=1.0, seed=7, drift=(0.0, 0.0)):
    """Deep-space background with twinkling stars. drift: px/s parallax for slow camera motion."""
    ctx.save()
    ox, oy = (drift[0] * t) % W, (drift[1] * t) % H
    base = _space_base(W, H, seed)
    for dx in ((0,) if not ox else (-W, 0)):
        for dy in ((0,) if not oy else (-H, 0)):
            ctx.set_source_surface(base, ox + dx, oy + dy)
            ctx.paint_with_alpha(a)
    for x, y, r, ph, f in _twinkle_stars(W, H, seed, int(W * H / 30000)):
        k = .5 + .5 * math.sin(t * f * 2 + ph)
        xx, yy = (x + ox) % W, (y + oy) % H
        glow(ctx, xx, yy, r * 4, (.8, .9, 1), .35 * k * a)
        circle(ctx, xx, yy, r * (.6 + .4 * k))
        ctx.set_source_rgba(1, 1, 1, (.5 + .5 * k) * a)
        ctx.fill()
    ctx.restore()


def vignette(ctx, W, H, a=.4):
    g = cairo.RadialGradient(W / 2, H / 2, min(W, H) * .42, W / 2, H / 2, max(W, H) * .75)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, a)
    ctx.save()
    ctx.set_source(g)
    ctx.paint()
    ctx.restore()


def fade_mask(ctx, y0, y1, edge=90):
    """Mask the current group so it fades out at the top (y0) and bottom (y1)."""
    g = cairo.LinearGradient(0, y0, 0, y1)
    e = edge / max(1.0, y1 - y0)
    for o, a in ((0, 0), (e, 1), (1 - e, 1), (1, 0)):
        g.add_color_stop_rgba(clamp(o), 0, 0, 0, a)
    ctx.mask(g)
