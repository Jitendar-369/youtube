"""Thumbnails: 1280x720, under YouTube's 2 MB limit, plus a preview sheet showing each design at phone size.

A thumbnail is a function thumb(ctx, W, H) in a video's SPEC["thumbnails"]. Several designs become A/B/C for
YouTube's "Test & compare". Rules of thumb that held for the channel: one clear subject, 2-4 big words, high
contrast, Bolt reacting, and the thumbnail showing what the first 30 seconds actually deliver.
"""
import math
import os

import cairo
from PIL import Image, ImageDraw

from . import render as R

TW, TH = 1280, 720
MAX_BYTES = 2 * 1024 * 1024


def headline(ctx, s, x, y, size, col=R.YEL, align="l", a=1.0, rot=0.0):
    """Huge black-weight words with a thick outline and shadow: readable at phone size."""
    R.text(ctx, s, x, y, size, "black", align, a, col, outline=size * .1, shadow=.75, rot=rot)


def burst(ctx, x, y, r, col=R.RED, a=1.0, n=14, inner=.72):
    """Comic-style starburst behind a word or number."""
    pts = []
    for k in range(n * 2):
        ang = k * R.TAU / (n * 2) - R.TAU / 4
        rr = r if k % 2 == 0 else r * inner
        pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
    R.poly(ctx, pts)
    ctx.set_source_rgba(0, 0, 0, .5 * a)
    ctx.set_line_width(10)
    ctx.stroke_preserve()
    ctx.set_source_rgba(*col, a)
    ctx.fill()


def render(fn, path):
    """Draw fn(ctx, W, H) and save it. Falls back to JPEG if the PNG is over 2 MB. Returns the saved path."""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, TW, TH)
    ctx = cairo.Context(surf)
    ctx.set_source_rgb(0, 0, 0)
    ctx.paint()
    fn(ctx, TW, TH)
    surf.flush()
    surf.write_to_png(path)
    if os.path.getsize(path) > MAX_BYTES:
        jpg = path[:-4] + ".jpg"
        Image.open(path).convert("RGB").save(jpg, quality=92)
        os.remove(path)
        path = jpg
    return path


def sheet(paths, out):
    """Each design large (640x360) and at the size of a phone's home feed (~360x202) and search list (~168x94)."""
    big, mid, small = (640, 360), (360, 202), (168, 94)
    rows = len(paths)
    w = big[0] + mid[0] + small[0] + 80
    h = rows * (big[1] + 50) + 20
    im = Image.new("RGB", (w, h), (24, 24, 28))
    d = ImageDraw.Draw(im)
    for k, p in enumerate(paths):
        src = Image.open(p).convert("RGB")
        y = 20 + k * (big[1] + 50)
        x = 20
        for size in (big, mid, small):
            im.paste(src.resize(size, Image.LANCZOS), (x, y + 24))
            x += size[0] + 20
        d.text((20, y), f"{chr(65 + k)}: {os.path.basename(p)}   (large / phone feed / search)", fill=(230, 230, 230))
    im.save(out)
    return out


def bolt(ctx, x, y, s=.5, expr="excited", emote=None):
    """Bolt for thumbnails: backlit so the dark robot pops at small sizes."""
    from .bolt import draw_bolt
    R.glow(ctx, x, y, 380 * s, R.CYAN, .38)
    R.glow(ctx, x, y - 60 * s, 200 * s, R.WHITE, .12)
    draw_bolt(ctx, x, y, s, 0.0, expr=expr, emote=emote, t_emote=-.2 if emote else -9.0, hover=False, blink=False)
