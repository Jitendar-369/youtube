"""INTERNAL TEST of the rebuilt engine. Not for posting."""
import math

import cairo

from boltkit import render as R
from boltkit.engine import B, V, Line

SPEC = dict(
    file="TEST_saturn_bathtub.mp4",
    mood="fun",
    title=[("SATURN COULD", R.WHITE, 84), ("FLOAT IN A BATHTUB", R.YEL, 80)],
    lines=[
        Line("hook", B, "Saturn could float in a bathtub. A really, really big one.", emotion="excited",
             expr="surprised", emote="!"),
        Line("borrow", V, "Cool. Can I borrow the bathtub?", emotion="curious", expr="thinking"),
        Line("ring", B, "Sure. Just don't leave a ring.", emotion="funny", expr="laugh", punch=True),
        Line("why", B, "Saturn is mostly hydrogen and helium, the two lightest elements. "
                       "So on average, it's less dense than water.", emotion="excited", expr="excited"),
        Line("sub", B, "Want more space facts like this? Subscribe.", emotion="happy", expr="happy"),
    ],
    ending=dict(kind="sub"),
)

TUB_X, TUB_Y = 540, 905          # centre of the tub's opening
TUB_RX, TUB_RY = 440, 72
WATER = (.32, .68, .98)


def _ellipse(ctx, x, y, rx, ry, a0=0.0, a1=R.TAU, neg=False):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(rx, ry)
    (ctx.arc_negative if neg else ctx.arc)(0, 0, 1, a0, a1)
    ctx.restore()


def saturn(ctx, x, y, r, tilt=-.32):
    """Banded planet with rings (back half of the rings behind the planet, front half in front)."""
    def rings(front):
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(tilt)
        ctx.rectangle(-r * 3, 0 if front else -r * 3, r * 6, r * 3)
        ctx.clip()
        ctx.scale(1, .26)
        for rad, w, col, a in ((r * 1.55, r * .30, (.75, .64, .48), .85), (r * 1.95, r * .32, (.86, .76, .58), .9),
                               (r * 2.22, r * .10, (.9, .82, .66), .6)):
            ctx.new_path()
            ctx.arc(0, 0, rad, 0, R.TAU)
            ctx.set_line_width(w)
            ctx.set_source_rgba(*col, a)
            ctx.stroke()
        ctx.restore()

    rings(False)
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    ctx.save()
    ctx.translate(x, y)
    ctx.rotate(tilt)
    bands = [(.93, .80, .55), (.85, .66, .42), (.95, .86, .64), (.80, .60, .38), (.92, .78, .52), (.86, .70, .47)]
    n = 14
    for k in range(n):
        ctx.rectangle(-r * 1.5, -r * 1.5 + k * 3 * r / n, 3 * r, 3 * r / n + 1)
        ctx.set_source_rgb(*bands[k % len(bands)])
        ctx.fill()
    ctx.restore()
    g = cairo.RadialGradient(x - r * .35, y - r * .35, r * .1, x, y, r * 1.05)
    g.add_color_stop_rgba(0, 1, 1, 1, .22)
    g.add_color_stop_rgba(.6, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, .55)
    ctx.set_source(g)
    ctx.paint()
    ctx.restore()
    rings(True)


def duck(ctx, x, y, s, a=1.0):
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.save()
    ctx.scale(1, .62)
    R.circle(ctx, 0, 0, 46)
    ctx.restore()
    ctx.set_source_rgba(1, .84, .15, a)
    ctx.fill()
    R.circle(ctx, 24, -40, 26)
    ctx.fill()
    R.poly(ctx, [(44, -44), (70, -36), (44, -30)])
    ctx.set_source_rgba(1, .5, .1, a)
    ctx.fill()
    R.circle(ctx, 30, -46, 5)
    ctx.set_source_rgba(0, 0, 0, a)
    ctx.fill()
    R.poly(ctx, [(-46, -12), (-62, -30), (-36, -20)])
    ctx.set_source_rgba(1, .84, .15, a)
    ctx.fill()
    ctx.restore()


def tub_back(ctx, ring):
    """Inside of the tub: back lip, the water, and the grime ring (the punchline payoff)."""
    _ellipse(ctx, TUB_X, TUB_Y, TUB_RX, TUB_RY)
    ctx.set_source_rgb(.86, .9, .96)
    ctx.fill()
    _ellipse(ctx, TUB_X, TUB_Y + 12, TUB_RX - 22, TUB_RY - 12)
    g = cairo.LinearGradient(0, TUB_Y - TUB_RY, 0, TUB_Y + TUB_RY)
    g.add_color_stop_rgb(0, .42, .76, 1)
    g.add_color_stop_rgb(1, .2, .55, .92)
    ctx.set_source(g)
    ctx.fill()
    grime(ctx, ring, back=True)
    _ellipse(ctx, TUB_X, TUB_Y, TUB_RX, TUB_RY, math.pi, R.TAU)
    ctx.set_line_width(26)
    ctx.set_source_rgb(1, 1, 1)
    ctx.stroke()


def grime(ctx, ring, back):
    """A thick brown bathtub ring along the water's edge: the punchline's visual payoff."""
    if ring <= 0:
        return
    k = 1 + .08 * (1 - ring)
    a0, a1 = (math.pi, R.TAU) if back else (0, math.pi)
    for w, col, a in ((24, (.25, .15, .05), .55), (15, (.58, .38, .17), .95)):
        _ellipse(ctx, TUB_X, TUB_Y + 10, (TUB_RX - 24) * k, (TUB_RY - 13) * k, a0, a1)
        ctx.set_line_width(w)
        ctx.set_source_rgba(*col, a * ring)
        ctx.stroke()


def density_bars(ctx, t, T, fade):
    """WATER 1.00 vs SATURN 0.69 g/cm3 bars, each growing at the word that names it."""
    t_sat, t_wat = T.at("why", "dense") - .1, T.at("why", "water") - .05
    a_panel = R.ss(R.seg(t, t_sat - .15, t_sat + .1)) * fade
    if a_panel <= 0:
        return
    ctx.set_source_rgba(0, 0, 0, .55 * a_panel)
    R.rrect(ctx, 50, 395, 980, 190, 30)
    ctx.fill()
    x0, full = 290, 430
    for name, val, col, t0, y in (("WATER", 1.00, R.CYAN, t_wat, 445), ("SATURN", .69, R.YEL, t_sat, 535)):
        a = R.ss(R.seg(t, t0 - .1, t0 + .1)) * fade
        if a <= 0:
            continue
        g = R.eout(R.seg(t, t0, t0 + .45))
        R.text(ctx, name, x0 - 24, y, 46, "black", "r", a, col)
        R.rrect(ctx, x0, y - 30, max(8.0, full * val * g), 60, 14)
        ctx.set_source_rgba(*col, a)
        ctx.fill()
        R.text(ctx, f"{val:.2f} g/cm³", x0 + full * val * g + 22, y, 42, "bold", "l", a * R.seg(g, .6, 1), R.WHITE)


def tub_front(ctx):
    cx, cy, rx, ry = TUB_X, TUB_Y, TUB_RX, TUB_RY
    for sx in (-1, 1):                                    # claw feet
        R.circle(ctx, cx + sx * 300, cy + 228, 30)
        ctx.set_source_rgb(.88, .7, .22)
        ctx.fill()
    _ellipse(ctx, cx, cy, rx, ry, math.pi, 0, neg=True)
    ctx.curve_to(cx + rx - 6, cy + 130, cx + rx - 80, cy + 205, cx + rx - 170, cy + 210)
    ctx.line_to(cx - rx + 170, cy + 210)
    ctx.curve_to(cx - rx + 80, cy + 205, cx - rx + 6, cy + 130, cx - rx, cy)
    ctx.close_path()
    g = cairo.LinearGradient(0, cy, 0, cy + 210)
    g.add_color_stop_rgb(0, .99, .99, 1)
    g.add_color_stop_rgb(1, .74, .79, .88)
    ctx.set_source(g)
    ctx.fill()
    _ellipse(ctx, cx - 120, cy + 120, 190, 22)            # soft highlight
    ctx.set_source_rgba(1, 1, 1, .5)
    ctx.fill()
    _ellipse(ctx, cx, cy, rx, ry, 0, math.pi)             # front lip
    ctx.set_line_width(26)
    ctx.set_source_rgb(1, 1, 1)
    ctx.stroke()


def bubble(ctx, x, y, r, a):
    if a <= 0:
        return
    R.circle(ctx, x, y, r)
    ctx.set_source_rgba(1, 1, 1, .18 * a)
    ctx.fill_preserve()
    ctx.set_line_width(3)
    ctx.set_source_rgba(1, 1, 1, .8 * a)
    ctx.stroke()
    R.circle(ctx, x - r * .35, y - r * .35, r * .22)
    ctx.set_source_rgba(1, 1, 1, .9 * a)
    ctx.fill()


def element(ctx, sym, x, y, a, p, col):
    """Element bubble (H, He) that pops out of Saturn."""
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(p, p)
    R.glow(ctx, 0, 0, 120, col, .35 * a)
    R.circle(ctx, 0, 0, 62)
    ctx.set_source_rgba(.04, .07, .14, .92 * a)
    ctx.fill_preserve()
    ctx.set_line_width(7)
    ctx.set_source_rgba(*col, a)
    ctx.stroke()
    R.text(ctx, sym, 0, 0, 64, "black", "c", a, col, shadow=0)
    ctx.restore()


def scene(ctx, t, T, L):
    R.space_bg(ctx, L.W, L.H, t)
    fade_why = 1 - R.ss(R.seg(t, T.st("sub") - .2, T.st("sub") + .2))

    # the punchline payoff: a grime ring appears on the tub at the word "ring"
    tr = T.at("ring", "ring")
    ring = R.ss(R.seg(t, tr - .04, tr + .18))
    tub_back(ctx, ring)
    if ring > 0:
        R.glow(ctx, TUB_X - 330, TUB_Y, 170 * (1 + R.eout(R.seg(t, tr, tr + .4))), R.YEL,
               .6 * (1 - R.seg(t, tr, tr + .5)))

    # Saturn floats, bobbing; ripples spread from it
    bob = math.sin(t * 2.1) * 9
    px, py, pr = TUB_X - 20, 790 + bob, 165
    for k in range(3):
        q = (t * .7 + k / 3) % 1
        _ellipse(ctx, px, TUB_Y + 10, pr + 40 + 170 * q, 16 + 30 * q)
        ctx.set_line_width(4)
        ctx.set_source_rgba(1, 1, 1, .45 * (1 - q))
        ctx.stroke()
    saturn(ctx, px, py, pr)
    ctx.save()                                            # the planet's lower part is under water
    _ellipse(ctx, TUB_X, TUB_Y + 12, TUB_RX - 22, TUB_RY - 12)
    ctx.clip()
    ctx.rectangle(0, TUB_Y + 4 + bob * .3, L.W, 400)
    ctx.set_source_rgba(*WATER, .62)
    ctx.fill()
    ctx.restore()
    _ellipse(ctx, px, TUB_Y + 4 + bob * .3, pr * 1.02, 12)
    ctx.set_line_width(5)
    ctx.set_source_rgba(1, 1, 1, .7)
    ctx.stroke()
    grime(ctx, ring, back=False)
    duck(ctx, TUB_X + 300, TUB_Y - 12 + math.sin(t * 2.6 + 1) * 6, .9)
    for k in range(6):                                    # bubbles rising and popping
        q = (t * .45 + k * .37) % 1
        bx = TUB_X - 330 + (k * 137) % 660
        bubble(ctx, bx + math.sin(t * 2 + k) * 10, TUB_Y - 10 - 230 * q, 10 + 6 * (k % 3), (1 - q) * R.seg(q, 0, .1))
    tub_front(ctx)

    # the WHY: hydrogen and helium pop out of Saturn, then the density comparison
    t_dense = T.at("why", "dense")
    for word, sym, x1, col in (("hydrogen", "H", 300, R.CYAN), ("helium", "He", 780, R.CYAN)):
        tw = T.at("why", word)
        a, p = R.pop_in(t, tw - .05)
        if a > 0:
            m = R.eout(R.seg(t, tw - .05, tw + .5))
            fade = 1 - R.ss(R.seg(t, t_dense - .4, t_dense - .1))
            if fade > 0:
                element(ctx, sym, R.lerp(px, x1, m), R.lerp(py, 540, m), a * fade, p, col)
    density_bars(ctx, t, T, fade_why)
