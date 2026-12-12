"""INTERNAL TEST of the long-video features (scenes, chapters, end screen, thumbnails). Not for posting."""
import math

import cairo

from boltkit import render as R
from boltkit import space as S
from boltkit import thumb as TH
from boltkit.bolt import draw_bolt
from boltkit.engine import B, V, Line

EARTH = (520, 460, 230)


def moon_x(t, T):
    """The Moon drifts away: slowly all the time, faster while it 'runs away' in the hook."""
    run = R.eio(R.seg(t, T.at("hook", "running") - .2, T.at("hook", "Earth") + .4))
    return 1290 + 190 * run + 6 * t


def speed_lines(ctx, x, y, r, a):
    for k, dy in enumerate((-.5, 0, .5)):
        R.line(ctx, x - r - 40 - 30 * k, y + dy * r, x - r - 150 - 30 * k, y + dy * r, 10, R.WHITE, .55 * a)


def sunglasses(ctx, x, y, r, a):
    ctx.save()
    ctx.translate(x, y)
    for sx in (-1, 1):
        R.rrect(ctx, sx * r * .42 - r * .32, -r * .3, r * .64, r * .4, r * .14)
        ctx.set_source_rgba(.05, .05, .08, a)
        ctx.fill()
    R.line(ctx, -r * .1, -r * .2, r * .1, -r * .2, r * .07, (.05, .05, .08), a)
    ctx.restore()


def scene_leaving(ctx, t, T, L):
    R.space_bg(ctx, L.W, L.H, t)
    ex, ey, er = EARTH
    S.earth(ctx, ex, ey, er, lon0=20 - t * 4, clouds=.8, t=t)
    mx = moon_x(t, T)
    run = R.seg(t, T.at("hook", "running") - .2, T.at("hook", "Earth") + .4)
    R.line(ctx, ex + er + 30, ey + 300, mx, ey + 300, 6, R.CYAN, .8)
    for x0 in (ex + er + 30, mx):
        R.line(ctx, x0, ey + 280, x0, ey + 320, 6, R.CYAN, .8)
    R.label(ctx, "384,400 km", (ex + er + mx) / 2, ey + 300, 40, col=R.CYAN)
    if 0 < run < 1:
        speed_lines(ctx, mx, ey, 95, math.sin(run * math.pi))
    S.moon(ctx, mx, ey, 95)
    tp = T.at("joke", "space")                    # punchline payoff: the Moon puts on sunglasses
    g = R.eout(R.seg(t, tp - .05, tp + .25))
    if g > 0:
        sunglasses(ctx, mx, ey - 160 * (1 - g), 95, g)


def scene_why(ctx, t, T, L):
    R.space_bg(ctx, L.W, L.H, t, seed=11)
    ex, ey, er = 620, 470, 210
    mx, my = 1450, 330
    ang = math.atan2(my - ey, mx - ex)
    lead = R.ss(R.seg(t, T.at("why", "ahead") - .3, T.at("why", "ahead") + .5)) * .45
    a_b = R.ss(R.seg(t, T.at("why", "bulge") - .2, T.at("why", "bulge") + .2))
    ctx.save()                                    # the tidal bulge, running ahead of the Moon
    ctx.translate(ex, ey)
    ctx.rotate(ang - lead)
    ctx.scale(1.35, 1)
    R.circle(ctx, 0, 0, er * 1.05)
    ctx.restore()
    ctx.set_source_rgba(.35, .7, 1, .45 * a_b)
    ctx.fill()
    S.earth(ctx, ex, ey, er, lon0=-30 - t * 4, t=t)
    S.moon(ctx, mx, my, 80)
    if a_b > 0:
        bx = ex + math.cos(ang - lead) * er * 1.42
        by = ey + math.sin(ang - lead) * er * 1.42
        R.label(ctx, "OCEAN BULGE", bx, by - 90, 38, a_b, col=R.CYAN)
    a_t = R.ss(R.seg(t, T.at("why", "tugs") - .2, T.at("why", "tugs") + .2))
    if a_t > 0:
        R.arrow(ctx, mx - 40, my + 120, mx + 60, my - 20, w=22, col=R.YEL, a=a_t)
        R.otext(ctx, "TUG!", mx + 140, my + 110, 60, R.YEL, a_t)
    a_c, p_c = R.pop_in(t, T.at("drift", "four") - .1)
    if a_c > 0:
        R.otext(ctx, "+3.8 cm / year", 960, 120, 80, R.YEL, a_c * (1 - R.ss(R.seg(t, T.st("why"), T.st("why") + .4))),
                scale=p_c)


def scene_slow(ctx, t, T, L):
    R.space_bg(ctx, L.W, L.H, t, seed=5)
    ex, ey, er = 960, 430, 250
    spin = 4 * (1 - .7 * R.ss(R.seg(t, T.at("slow", "slows") - .3, T.at("slow", "slows") + 1.5)))
    S.earth(ctx, ex, ey, er, lon0=60 - t * spin, clouds=.6, t=t)
    ctx.save()                                    # spin arrow around the Earth
    ctx.translate(ex, ey)
    ctx.scale(1, .28)
    ctx.arc(0, 0, er * 1.25, math.pi * .15, math.pi * .85)
    ctx.restore()
    ctx.set_line_width(10)
    ctx.set_source_rgba(*R.YEL, .9)
    ctx.stroke()
    a, p = R.pop_in(t, T.at("slow", "two") - .1)
    if a > 0:
        R.otext(ctx, "+2 ms per century", ex, ey + er + 110, 70, R.YEL, a, scale=p)


def thumb_a(ctx, W, H):
    R.space_bg(ctx, W, H, 0, seed=3)
    S.earth(ctx, 300, 420, 250, lon0=15, clouds=.7)
    S.moon(ctx, 1010, 300, 120)
    speed_lines(ctx, 1010, 300, 120, 1)
    R.arrow(ctx, 640, 470, 900, 360, w=34, col=R.RED, head=2.2)
    TH.headline(ctx, "THE MOON IS", 640, 90, 96, R.WHITE, "c")
    TH.headline(ctx, "LEAVING!", 640, 200, 130, R.YEL, "c")
    TH.bolt(ctx, 1120, 560, .5, expr="scared")


def thumb_b(ctx, W, H):
    R.space_bg(ctx, W, H, 0, seed=9)
    S.moon(ctx, 820, 360, 230)
    sunglasses(ctx, 820, 360, 230, 1)
    TH.burst(ctx, 280, 250, 190, R.RED)
    TH.headline(ctx, "BYE", 280, 250, 120, R.WHITE, "c", rot=-.08)
    TH.headline(ctx, "EARTH!", 280, 560, 130, R.YEL, "c")


SPEC = dict(
    file="TEST_moon_leaving.mp4",
    promise="hook",
    music=[("hook", "wonder"), ("drift", "fun"), ("slow", "tense")],
    lines=[
        Line("hook", B, "The Moon is running away from Earth. Right now.", emotion="excited", expr="surprised",
             emote="!", chapter="The Moon is leaving"),
        Line("intro", B, "Hey guys, Bolt here! First, thanks for clicking. I promise this will be worth your time.",
             emotion="happy"),
        Line("ask", V, "Wait, is the Moon mad at us?", emotion="worried", expr="thinking"),
        Line("joke", B, "No. It just needs some space.", emotion="funny", expr="laugh", punch=True),
        Line("drift", B, "It moves about four centimetres farther away every year. "
                         "That's about as fast as your fingernails grow.", emotion="excited", expr="excited",
             chapter="Why it drifts"),
        Line("why", B, "The Moon's gravity pulls Earth's oceans into a bulge. Earth spins faster than the Moon "
                       "orbits, so the bulge runs ahead and tugs the Moon forward, into a wider orbit.",
             emotion="excited", expr="thinking"),
        Line("slow", B, "And Earth pays for it. Our spin slows down, so days get longer, by about two milliseconds "
                        "per century.", emotion="mystery", expr="worried", chapter="What happens next"),
        Line("endscreen", B, "That's all for today. Pick a video on screen, and I'll see you there!",
             emotion="happy", expr="happy"),
    ],
    scenes=[("hook", scene_leaving), ("drift", scene_why), ("slow", scene_slow)],
    ending=dict(kind="endscreen", hold=15),
    thumbnails=[thumb_a, thumb_b],
)
