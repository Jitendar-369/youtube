"""Bolt, the channel's robot narrator.

draw_bolt(ctx, x, y, s, t, expr=..., emote=...) draws him with his torso centre at (x, y).
At s=1 he is about 520 px wide (wing tip to wing tip) and 600 px tall (fin tips to flame tips).
Faces live on the visor: glowing eyes plus a small mouth light that moves when he talks.
"""
import math

import cairo

from .render import CYAN, TAU, YEL, circle, glow, lerp, otext, poly, rrect, seg, ss, text

EXPRESSIONS = ("neutral", "happy", "excited", "surprised", "worried", "laugh", "thinking", "scared",
               "sad", "sleepy", "dizzy", "angry", "wink")
EMOTES = ("!", "?", "!?", "zzz", "sweat", "heart", "music")

EYE = (0.40, 0.95, 1.0)          # visor light colour
DARK = (0.105, 0.118, 0.145)
MID = (0.20, 0.22, 0.26)
LIGHT = (0.33, 0.36, 0.42)


def _grad(y0, y1, c0, c1):
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgb(0, *c0)
    g.add_color_stop_rgb(1, *c1)
    return g


def _accent(ctx, pts, w=4.0, a=.9):
    """Cyan accent line with a soft glow."""
    for lw, la in ((w * 3.2, .18), (w * 1.8, .35), (w, 1.0)):
        ctx.move_to(*pts[0])
        for p in pts[1:]:
            ctx.line_to(*p)
        ctx.set_line_width(lw)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_source_rgba(*CYAN, a * la)
        ctx.stroke()


def _fill_edge(ctx, fill, edge=LIGHT, ew=3.0, ea=.55):
    ctx.set_source(fill)
    ctx.fill_preserve()
    ctx.set_source_rgba(*edge, ea)
    ctx.set_line_width(ew)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()


def _wings(ctx):
    for sgn in (-1, 1):
        up = [(-92, -104), (-170, -98), (-254, -46), (-206, -36), (-104, -50)]
        lo = [(-98, -48), (-196, -20), (-224, 34), (-180, 22), (-100, 0)]
        for pts, g0, g1 in ((lo, (.16, .18, .22), (.09, .10, .13)), (up, (.24, .27, .32), (.11, .12, .15))):
            poly(ctx, [(x * -sgn, y) for x, y in pts])         # pts describe the left wing
            _fill_edge(ctx, _grad(-110, 40, g0, g1), ew=2.5, ea=.45)
        _accent(ctx, [(sgn * 100, -100), (sgn * 172, -94), (sgn * 248, -48)], 4.0)
        _accent(ctx, [(sgn * 104, -44), (sgn * 196, -16), (sgn * 220, 28)], 3.4, .75)


def _arm(ctx, sgn, swing=0.0):
    sx, sy = sgn * 104, -70
    ex, ey = sgn * (124 + swing * 6), -8
    hx, hy = sgn * (116 + swing * 10), 52
    for (x0, y0, x1, y1, w) in ((sx, sy, ex, ey, 30), (ex, ey, hx, hy, 28)):
        ctx.move_to(x0, y0)
        ctx.line_to(x1, y1)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_width(w + 5)
        ctx.set_source_rgba(*LIGHT, .55)
        ctx.stroke_preserve()
        ctx.set_line_width(w)
        ctx.set_source_rgb(*MID)
        ctx.stroke()
    circle(ctx, ex, ey, 15)
    _fill_edge(ctx, _grad(ey - 15, ey + 15, LIGHT, DARK))
    rrect(ctx, hx - 20, hy - 6, 40, 38, 12)
    _fill_edge(ctx, _grad(hy - 6, hy + 32, LIGHT, DARK))
    _accent(ctx, [(sgn * 112, -30), (sgn * 120, -14)], 3.0, .7)


def _legs(ctx):
    for sgn in (-1, 1):
        ctx.move_to(sgn * 32, 98)
        ctx.line_to(sgn * 36, 150)
        ctx.set_line_width(30)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgb(*MID)
        ctx.stroke()
        poly(ctx, [(sgn * 58, 144), (sgn * 14, 144), (sgn * 18, 186), (sgn * 54, 186)])
        _fill_edge(ctx, _grad(144, 186, LIGHT, DARK))
        _accent(ctx, [(sgn * 50, 160), (sgn * 22, 160)], 3.0, .8)
        poly(ctx, [(sgn * 50, 186), (sgn * 22, 186), (sgn * 26, 199), (sgn * 46, 199)])
        ctx.set_source_rgb(.06, .07, .09)
        ctx.fill()


def _flames(ctx, t, thrust):
    if thrust <= 0:
        return
    for sgn in (-1, 1):
        x = sgn * 36
        f = .5 + .5 * math.sin(t * 31 + sgn * 1.3) * math.sin(t * 17.3 + sgn)
        ln = (72 + 22 * f) * thrust
        glow(ctx, x, 206 + ln * .25, 70 * thrust, CYAN, .40 * thrust)
        for wid, ln_k, col, a in ((15, 1.0, (.25, .6, 1.0), .55), (10, .78, CYAN, .8), (5, .5, (.9, 1, 1), .95)):
            ctx.move_to(x - wid, 199)
            ctx.curve_to(x - wid * .8, 199 + ln * ln_k * .45, x - 2, 199 + ln * ln_k * .8, x, 199 + ln * ln_k)
            ctx.curve_to(x + 2, 199 + ln * ln_k * .8, x + wid * .8, 199 + ln * ln_k * .45, x + wid, 199)
            ctx.close_path()
            ctx.set_source_rgba(*col, a * min(1.0, thrust * 1.4))
            ctx.fill()


def _torso(ctx, t):
    poly(ctx, [(-98, -94), (98, -94), (72, 58), (-72, 58)])
    _fill_edge(ctx, _grad(-94, 58, (.27, .29, .34), (.12, .13, .16)), ew=3.5)
    _accent(ctx, [(-82, -80), (-56, -42)], 3.5, .85)
    _accent(ctx, [(82, -80), (56, -42)], 3.5, .85)
    # emblem
    pulse = .5 + .5 * math.sin(t * 2.4)
    glow(ctx, 0, -18, 78, CYAN, .22 + .12 * pulse)
    circle(ctx, 0, -18, 40)
    ctx.set_source_rgb(.05, .08, .17)
    ctx.fill_preserve()
    ctx.set_source_rgba(*CYAN, .95)
    ctx.set_line_width(4.5)
    ctx.stroke()
    ctx.save()
    ctx.translate(0, -18)
    ctx.scale(1.15, 1.15)
    poly(ctx, [(5, -28), (-14, 4), (-1, 4), (-6, 28), (15, -6), (2, -6), (9, -28)])
    ctx.set_source_rgb(*YEL)
    ctx.fill()
    ctx.restore()
    # belt and hips
    rrect(ctx, -74, 50, 148, 22, 8)
    ctx.set_source_rgb(.07, .08, .10)
    ctx.fill()
    for k in (-40, 0, 40):
        circle(ctx, k, 61, 3.5)
        ctx.set_source_rgba(*CYAN, .9)
        ctx.fill()
    rrect(ctx, -58, 68, 116, 36, 12)
    _fill_edge(ctx, _grad(68, 104, MID, DARK))
    for sgn in (-1, 1):
        circle(ctx, sgn * 100, -84, 30)
        _fill_edge(ctx, _grad(-114, -54, (.36, .39, .45), DARK))
        _accent(ctx, [(sgn * 84, -104), (sgn * 114, -98)], 3.0, .7)


def _head(ctx):
    for sgn in (-1, 1):
        poly(ctx, [(sgn * 66, -230), (sgn * 34, -246), (sgn * 118, -324)])
        _fill_edge(ctx, _grad(-324, -230, (.26, .29, .35), (.12, .13, .16)), ew=2.5)
        _accent(ctx, [(sgn * 52, -238), (sgn * 106, -306)], 4.0)
    rrect(ctx, -24, -114, 48, 24, 6)
    ctx.set_source_rgb(.08, .09, .11)
    ctx.fill()
    rrect(ctx, -80, -252, 160, 142, 44)
    _fill_edge(ctx, _grad(-252, -110, (.33, .36, .42), (.14, .15, .19)), ew=3.5)
    ctx.save()                                          # sheen
    ctx.translate(-34, -226)
    ctx.scale(1.6, .55)
    circle(ctx, 0, 0, 22)
    ctx.restore()
    ctx.set_source_rgba(1, 1, 1, .08)
    ctx.fill()
    rrect(ctx, -64, -208, 128, 70, 24)                 # visor
    g = cairo.LinearGradient(0, -208, 0, -138)
    g.add_color_stop_rgb(0, .02, .03, .05)
    g.add_color_stop_rgb(1, .05, .07, .11)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.set_source_rgba(*CYAN, .35)
    ctx.set_line_width(2.5)
    ctx.stroke()


def _eye_stroke(ctx, w=7.0, a=1.0):
    for lw, la in ((w * 2.6, .2), (w * 1.6, .4), (w, 1.0)):
        ctx.set_line_width(lw)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_source_rgba(*EYE, a * la)
        ctx.stroke_preserve()
    ctx.new_path()


def _eye_fill(ctx, a=1.0):
    ctx.save()
    path = ctx.copy_path()
    for lw, la in ((10, .2), (5, .4)):
        ctx.new_path()
        ctx.append_path(path)
        ctx.set_line_width(lw)
        ctx.set_source_rgba(*EYE, a * la)
        ctx.stroke()
    ctx.new_path()
    ctx.append_path(path)
    ctx.set_source_rgba(*EYE, a)
    ctx.fill()
    ctx.restore()


def _face(ctx, t, expr, talk, look, blink):
    ex, ey = 27, -180
    lx, ly = look[0] * 5, look[1] * 4
    open_ = 1.0
    if blink and expr not in ("happy", "excited", "laugh", "sleepy", "dizzy"):
        ph = (t + .7) % 3.4
        if ph < .13:
            open_ = max(.08, abs(ph - .065) / .065)
    for side in (-1, 1):
        cx, cy = side * ex + lx, ey + ly
        e = expr
        if e == "wink" and side == 1:
            e = "happy"
        elif e == "wink":
            e = "neutral"
        if e in ("happy", "excited", "laugh"):
            r = 16 if e == "excited" else 14
            k = 1.15 if e == "laugh" else 1.0
            ctx.move_to(cx - r, cy + 5 * k)
            ctx.curve_to(cx - r * .5, cy - 9 * k, cx + r * .5, cy - 9 * k, cx + r, cy + 5 * k)
            _eye_stroke(ctx, 8 if e == "laugh" else 7)
        elif e in ("surprised", "scared"):
            r = 12 if e == "surprised" else 8
            ctx.save()
            ctx.translate(cx, cy - (2 if e == "surprised" else 0))
            ctx.scale(1, open_)
            circle(ctx, 0, 0, r)
            ctx.restore()
            _eye_fill(ctx)
        elif e == "worried":
            ctx.move_to(cx - 13 * side, cy + 3)
            ctx.line_to(cx + 13 * side, cy - 4)
            _eye_stroke(ctx, 7)
        elif e == "angry":
            ctx.move_to(cx - 13 * side, cy - 5)
            ctx.line_to(cx + 13 * side, cy + 3)
            _eye_stroke(ctx, 7)
        elif e == "sad":
            ctx.move_to(cx - 13, cy - 3)
            ctx.curve_to(cx - 6, cy + 5, cx + 6, cy + 5, cx + 13, cy - 3)
            ctx.new_path()
            ctx.move_to(cx - 13 * side, cy - 4)
            ctx.line_to(cx + 13 * side, cy + 2)
            _eye_stroke(ctx, 6)
        elif e == "sleepy":
            ctx.move_to(cx - 13, cy + 4)
            ctx.line_to(cx + 13, cy + 4)
            _eye_stroke(ctx, 5, .8)
        elif e == "dizzy":
            ctx.save()
            ctx.translate(cx, cy)
            ctx.rotate(t * 6 * side)
            for k in range(40):
                ang, rr = k * .45, 1.0 + k * .32
                (ctx.move_to if k == 0 else ctx.line_to)(math.cos(ang) * rr, math.sin(ang) * rr)
            ctx.restore()
            _eye_stroke(ctx, 3.2)
        elif e == "thinking":
            if side == -1:
                ctx.move_to(cx - 12, cy + 1)
                ctx.line_to(cx + 12, cy - 1)
                _eye_stroke(ctx, 6)
            else:
                rrect(ctx, cx - 13 + 3, cy - 6 * open_ - 3, 26, 12 * open_, 6 * open_)
                _eye_fill(ctx)
        else:                                            # neutral
            h = 13 * open_
            rrect(ctx, cx - 14, cy - h / 2, 28, max(1.5, h), min(6.0, h / 2))
            _eye_fill(ctx)
    # mouth light
    mx, my = lx * .6, -153
    tk = max(0.0, min(1.0, talk))
    if expr in ("laugh",):
        h = 9 + 7 * tk + 3 * abs(math.sin(t * 14))
        ctx.move_to(mx - 16, my - 2)
        ctx.curve_to(mx - 12, my + h, mx + 12, my + h, mx + 16, my - 2)
        ctx.close_path()
        _eye_fill(ctx, .95)
    elif expr in ("surprised", "scared") and tk < .2:
        circle(ctx, mx, my + 1, 5 if expr == "surprised" else 3.5)
        _eye_fill(ctx, .9)
    elif tk > .05:
        h = 2 + 11 * tk
        w = 22 - 6 * tk
        rrect(ctx, mx - w / 2, my - h / 2 + 1, w, h, min(h / 2, 5))
        _eye_fill(ctx, .95)
    elif expr in ("happy", "excited", "wink"):
        ctx.move_to(mx - 11, my - 2)
        ctx.curve_to(mx - 5, my + 5, mx + 5, my + 5, mx + 11, my - 2)
        _eye_stroke(ctx, 4, .9)
    elif expr in ("sad", "worried"):
        ctx.move_to(mx - 10, my + 3)
        ctx.curve_to(mx - 4, my - 3, mx + 4, my - 3, mx + 10, my + 3)
        _eye_stroke(ctx, 4, .9)
    elif expr == "scared":
        for k in range(5):
            (ctx.move_to if k == 0 else ctx.line_to)(mx - 12 + k * 6, my + (2 if k % 2 else -2))
        _eye_stroke(ctx, 3, .9)
    elif expr != "sleepy":
        ctx.move_to(mx - 8, my)
        ctx.line_to(mx + 8, my)
        _eye_stroke(ctx, 4, .8)


def _emote(ctx, t, emote, t_emote):
    if not emote:
        return
    u = t - t_emote
    a = ss(seg(u, 0, .15))
    pop = 1 + .35 * (1 - ss(seg(u, 0, .35)))
    bob = math.sin(t * 3.2) * 6
    x, y = 70, -350 + bob
    if emote in ("!", "?", "!?"):
        col = CYAN if emote == "?" else YEL
        otext(ctx, emote, x, y, 96, col, a, scale=pop)
    elif emote == "zzz":
        for k in range(3):
            q = ((t * .45 + k / 3) % 1.0)
            text(ctx, "z", x + 10 + q * 50 + k * 4, y + 30 - q * 90, 34 + q * 34, "black", "c",
                 a * ss(seg(q, 0, .15)) * (1 - ss(seg(q, .75, 1))), (.8, .85, 1.0), outline=4)
    elif emote == "sweat":
        ctx.save()
        ctx.translate(96, -232 + (u * 40) % 30)
        ctx.scale(pop, pop)
        ctx.move_to(0, -22)
        ctx.curve_to(10, -6, 14, 4, 0, 14)
        ctx.curve_to(-14, 4, -10, -6, 0, -22)
        ctx.set_source_rgba(.45, .8, 1, a)
        ctx.fill_preserve()
        ctx.set_source_rgba(1, 1, 1, .7 * a)
        ctx.set_line_width(3)
        ctx.stroke()
        ctx.restore()
    elif emote == "heart":
        ctx.save()
        ctx.translate(x, y)
        ctx.scale(pop * 2.2, pop * 2.2)
        ctx.move_to(0, 8)
        ctx.curve_to(-18, -4, -10, -18, 0, -8)
        ctx.curve_to(10, -18, 18, -4, 0, 8)
        ctx.set_source_rgba(1, .3, .45, a)
        ctx.fill()
        ctx.restore()
    elif emote == "music":
        text(ctx, "♪", x, y, 80, "black", "c", a, CYAN, outline=5, scale=pop)


def draw_bolt(ctx, x, y, s=1.0, t=0.0, expr="happy", emote=None, t_emote=-9.0, talk=0.0, thrust=1.0,
              rot=0.0, sx=1.0, sy=1.0, look=(0.0, 0.0), blink=True, hover=True, a=1.0):
    """Draw Bolt with his torso centre at (x, y).

    expr: one of EXPRESSIONS. emote: one of EMOTES (or None); t_emote is when it appeared (for its pop).
    talk: 0..1 voice level for the mouth light. thrust: 0..1 jet flames. rot: tilt in radians.
    sx, sy: stretch (e.g. spaghettification). look: eye direction, each -1..1.
    """
    if a <= 0:
        return
    dy = math.sin(t * 2.1) * 6 if hover else 0.0
    dx = 0.0
    if expr == "laugh":
        dy -= abs(math.sin(t * 13)) * 7
        rot += math.sin(t * 13) * .03
    elif expr == "scared":
        dx += math.sin(t * 47) * 2.5
    elif expr == "excited":
        dy -= abs(math.sin(t * 8)) * 5
    ctx.save()
    if a < 1:
        ctx.push_group()
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.translate(dx, dy)
    ctx.rotate(rot)
    ctx.scale(sx, sy)
    _flames(ctx, t, thrust)
    _wings(ctx)
    swing = math.sin(t * 2.1 + .6) * .5
    _arm(ctx, -1, swing)
    _arm(ctx, 1, -swing)
    _legs(ctx)
    _torso(ctx, t)
    _head(ctx)
    _face(ctx, t, expr, talk, look, blink)
    if expr == "dizzy":
        for k in range(3):
            ang = t * 3 + k * TAU / 3
            text(ctx, "★", math.cos(ang) * 95, -270 + math.sin(ang) * 22, 30, "black", "c", .9, YEL, shadow=0)
    ctx.restore()
    ctx.save()                                          # emotes stay upright and unstretched
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.translate(dx, dy)
    _emote(ctx, t, emote, t_emote)
    ctx.restore()
    if a < 1:
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
    ctx.restore()


def bolt_bounds(s=1.0):
    """Approximate (left, top, right, bottom) of Bolt around his origin at scale s, flames included."""
    return (-262 * s, -400 * s, 262 * s, 300 * s)


__all__ = ["draw_bolt", "bolt_bounds", "EXPRESSIONS", "EMOTES", "lerp"]
