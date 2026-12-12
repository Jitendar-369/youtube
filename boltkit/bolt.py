"""Bolt, the channel's robot narrator.

draw_bolt(ctx, x, y, s, t, expr=..., emote=...) draws him with his torso centre at (x, y).
At s=1 he is about 530 px wide (fin tip to fin tip) and 540 px tall (horn tips to flame tip).
His shape copies the Bolt of the old Shorts (owner's request, Dec 12): V horns, a visor with a chin grille,
wing blades angled up with short fins, hanging arms (the right one ends in a light), no legs, and a single jet.
Faces live on the visor: glowing eyes plus a small mouth light that moves when he talks.
"""
import math

import cairo

from .render import CYAN, TAU, YEL, circle, glow, lerp, otext, poly, rrect, seg, ss, text

EXPRESSIONS = ("neutral", "happy", "excited", "surprised", "worried", "laugh", "thinking", "scared",
               "sad", "sleepy", "dizzy", "angry", "wink")
EMOTES = ("!", "?", "!?", "zzz", "sweat", "heart", "music")

EYE = (0.40, 0.95, 1.0)          # visor light glow
EYE_CORE = (0.80, 0.99, 1.0)     # visor light core (reads white-cyan, like the old Bolt)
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


def _rpoly(ctx, pts, r):
    """Closed polygon with its corners rounded by about r."""
    n = len(pts)
    ctx.new_sub_path()
    for i in range(n):
        (x0, y0), (x1, y1), (x2, y2) = pts[i - 1], pts[i], pts[(i + 1) % n]
        d0, d2 = math.hypot(x0 - x1, y0 - y1), math.hypot(x2 - x1, y2 - y1)
        k0, k2 = min(r, d0 / 2) / d0, min(r, d2 / 2) / d2
        ax, ay = x1 + (x0 - x1) * k0, y1 + (y0 - y1) * k0
        bx, by = x1 + (x2 - x1) * k2, y1 + (y2 - y1) * k2
        (ctx.move_to if i == 0 else ctx.line_to)(ax, ay)
        ctx.curve_to(ax + (x1 - ax) * .55, ay + (y1 - ay) * .55, bx + (x1 - bx) * .55, by + (y1 - by) * .55, bx, by)
    ctx.close_path()


def _mirror(pts, sgn):
    """Points drawn for the left side (negative x); sgn=1 mirrors them to the right."""
    return [(x * -sgn, y) for x, y in pts]


def _wings(ctx):
    """Behind each shoulder: a short fin pointing out and a long blade angled up, cyan on the outer edges."""
    for sgn in (-1, 1):
        _rpoly(ctx, _mirror([(-264, -55), (-160, -108), (-160, -2)], sgn), 4)
        _fill_edge(ctx, _grad(-108, -2, (.24, .27, .33), (.13, .15, .19)), ew=2.5, ea=.45)
        _rpoly(ctx, _mirror([(-251, -174), (-128, -64), (-169, -58), (-217, -84)], sgn), 4)
        _fill_edge(ctx, _grad(-174, -58, (.30, .33, .40), (.17, .19, .24)), ew=2.5, ea=.45)
        _accent(ctx, _mirror([(-249, -170), (-218, -86)], sgn), 4.2)
        ctx.move_to(*_mirror([(-214, -82)], sgn)[0])
        ctx.line_to(*_mirror([(-171, -60)], sgn)[0])
        ctx.set_source_rgba(.62, .66, .74, .55)
        ctx.set_line_width(3)
        ctx.stroke()


def _shoulders(ctx):
    for sgn in (-1, 1):
        _rpoly(ctx, _mirror([(-164, -70), (-90, -72), (-90, 4), (-171, 0)], sgn), 7)
        _fill_edge(ctx, _grad(-72, 4, (.31, .32, .38), (.16, .17, .21)), ew=2.5, ea=.5)
        _accent(ctx, _mirror([(-166, -58), (-171, -12)], sgn), 4.2)


def _arm(ctx, sgn, swing=0.0):
    """Arms hang straight down. Left: upper arm and a fist. Right: a long tapered forearm with a light."""
    ctx.save()
    ctx.translate(sgn * 120, -12)
    ctx.rotate(-sgn * swing * .05)
    ctx.translate(-sgn * 120, 12)
    _rpoly(ctx, _mirror([(-138, -12), (-102, -12), (-102, 68), (-138, 68)], sgn), 6)
    _fill_edge(ctx, _grad(-12, 68, (.27, .29, .35), (.14, .15, .19)))
    if sgn < 0:
        _rpoly(ctx, [(-138, 73), (-88, 73), (-88, 124), (-138, 124)], 10)
        _fill_edge(ctx, _grad(73, 124, (.27, .28, .33), (.13, .14, .17)))
        for k in (-124, -112, -100):
            ctx.move_to(k, 104)
            ctx.line_to(k, 120)
            ctx.set_source_rgba(.06, .07, .09, .7)
            ctx.set_line_width(3)
            ctx.stroke()
    else:
        _rpoly(ctx, [(90, 73), (137, 73), (117, 176), (94, 176)], 7)
        _fill_edge(ctx, _grad(73, 176, (.27, .29, .35), (.14, .15, .19)))
        _accent(ctx, [(135, 82), (117, 170)], 4.2)
        glow(ctx, 89, 194, 30, CYAN, .55)
        circle(ctx, 89, 194, 6.5)
        ctx.set_source_rgb(.9, 1, 1)
        ctx.fill()
    ctx.restore()


def _flames(ctx, t, thrust):
    """One jet under the hips: a cyan cone, brightest at the nozzle, fading to blue at the tip."""
    if thrust <= 0:
        return
    f = .5 + .5 * math.sin(t * 31) * math.sin(t * 17.3 + .4)
    ln = (92 + 10 * f) * thrust
    y0, w = 170, 35
    glow(ctx, 0, y0 + ln * .3, 95 * thrust, CYAN, .36 * thrust)
    k = min(1.0, thrust * 1.4)
    for wk, lk, stops in ((1.0, 1.0, ((0, (.55, .93, 1.0), .95), (.55, (.22, .72, 1.0), .85), (1, (.10, .40, .95), .0))),
                          (.55, .7, ((0, (.80, .98, 1.0), .7), (1, (.55, .92, 1.0), .0)))):
        ww, ll = w * wk, ln * lk
        ctx.move_to(-ww, y0)
        ctx.curve_to(-ww * .9, y0 + ll * .45, -ww * .3, y0 + ll * .9, 0, y0 + ll)
        ctx.curve_to(ww * .3, y0 + ll * .9, ww * .9, y0 + ll * .45, ww, y0)
        ctx.close_path()
        g = cairo.LinearGradient(0, y0, 0, y0 + ll)
        for at, col, a in stops:
            g.add_color_stop_rgba(at, *col, a * k)
        ctx.set_source(g)
        ctx.fill()


def _hips(ctx):
    """Lower body block with a cyan belt line, then the dark jet nozzle."""
    _rpoly(ctx, [(-40, 156), (40, 156), (37, 175), (-37, 175)], 4)
    ctx.set_source_rgb(.05, .055, .07)
    ctx.fill()
    _rpoly(ctx, [(-65, 80), (65, 80), (46, 160), (-46, 160)], 7)
    _fill_edge(ctx, _grad(80, 160, (.28, .30, .35), (.12, .13, .17)), ew=3)
    _rpoly(ctx, [(-62, 82), (62, 82), (58, 98), (-58, 98)], 4)        # lit top face
    ctx.set_source_rgba(.42, .45, .52, .35)
    ctx.fill()
    _accent(ctx, [(-42, 112), (42, 112)], 4.6)


def _torso(ctx, t):
    _rpoly(ctx, [(-94, -76), (94, -76), (63, 81), (-63, 81)], 8)
    _fill_edge(ctx, _grad(-76, 81, (.33, .35, .41), (.12, .125, .15)), ew=3.5)
    _rpoly(ctx, [(-90, -73), (90, -73), (86, -56), (-86, -56)], 5)      # lit top face
    ctx.set_source_rgba(.45, .48, .55, .28)
    ctx.fill()
    # emblem: dark disc, silver ring, yellow lightning bolt
    ey = -6
    pulse = .5 + .5 * math.sin(t * 2.4)
    glow(ctx, 0, ey, 70, YEL, .10 + .06 * pulse)
    circle(ctx, 0, ey, 37)
    ctx.set_source_rgb(.045, .05, .07)
    ctx.fill_preserve()
    ctx.set_source_rgb(.70, .72, .78)
    ctx.set_line_width(4.5)
    ctx.stroke()
    ctx.save()
    ctx.translate(0, ey)
    ctx.scale(.86, .86)
    poly(ctx, [(5, -28), (-14, 4), (-1, 4), (-6, 28), (15, -6), (2, -6), (9, -28)])
    ctx.set_source(_grad(-28, 28, (1.0, .88, .30), (.98, .62, .10)))
    ctx.fill()
    ctx.restore()


def _head(ctx):
    for sgn in (-1, 1):                                  # horns in a V
        poly(ctx, _mirror([(-113, -278), (-34, -232), (-58, -207)], sgn))
        _fill_edge(ctx, _grad(-278, -190, (.28, .31, .37), (.14, .15, .19)), ew=2.5)
        _accent(ctx, _mirror([(-111, -275), (-44, -229)], sgn), 4.2)
    rrect(ctx, -18, -118, 36, 44, 6)                    # neck
    ctx.set_source_rgb(.17, .18, .22)
    ctx.fill()
    _rpoly(ctx, [(-35, -235), (35, -235), (61, -206), (61, -140), (38, -112), (-38, -112), (-61, -140),
                 (-61, -206)], 10)
    _fill_edge(ctx, _grad(-235, -112, (.34, .37, .43), (.13, .14, .18)), ew=3.5)
    ctx.save()                                          # sheen
    ctx.translate(-26, -220)
    ctx.scale(1.5, .5)
    circle(ctx, 0, 0, 18)
    ctx.restore()
    ctx.set_source_rgba(1, 1, 1, .07)
    ctx.fill()
    for k in (-15, 0, 15):                              # chin grille
        rrect(ctx, k - 3, -140, 6, 21, 3)
        ctx.set_source_rgba(.05, .06, .08, .85)
        ctx.fill()
    rrect(ctx, -47, -197, 94, 49, 12)                   # visor
    g = cairo.LinearGradient(0, -197, 0, -148)
    g.add_color_stop_rgb(0, .015, .025, .045)
    g.add_color_stop_rgb(1, .04, .06, .10)
    ctx.set_source(g)
    ctx.fill_preserve()
    ctx.set_source_rgba(*CYAN, .30)
    ctx.set_line_width(2.5)
    ctx.stroke()


def _eye_stroke(ctx, w=5.5, a=1.0):
    for lw, la, col in ((w * 2.6, .2, EYE), (w * 1.6, .4, EYE), (w, 1.0, EYE_CORE)):
        ctx.set_line_width(lw)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.set_source_rgba(*col, a * la)
        ctx.stroke_preserve()
    ctx.new_path()


def _eye_fill(ctx, a=1.0):
    ctx.save()
    path = ctx.copy_path()
    for lw, la in ((10, .22), (5, .45)):
        ctx.new_path()
        ctx.append_path(path)
        ctx.set_line_width(lw)
        ctx.set_source_rgba(*EYE, a * la)
        ctx.stroke()
    ctx.new_path()
    ctx.append_path(path)
    ctx.set_source_rgba(*EYE_CORE, a)
    ctx.fill()
    ctx.restore()


def _face(ctx, t, expr, talk, look, blink):
    ex, ey = 22, -170
    lx, ly = look[0] * 4, look[1] * 3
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
        if e in ("happy", "excited", "laugh"):           # ^ ^
            r = 12 if e == "excited" else 10.5
            k = 1.15 if e == "laugh" else 1.0
            ctx.move_to(cx - r, cy + 4 * k)
            ctx.curve_to(cx - r * .5, cy - 7 * k, cx + r * .5, cy - 7 * k, cx + r, cy + 4 * k)
            _eye_stroke(ctx, 6 if e == "laugh" else 5.5)
        elif e in ("surprised", "scared"):
            r = 9.5 if e == "surprised" else 6
            ctx.save()
            ctx.translate(cx, cy - (2 if e == "surprised" else 0))
            ctx.scale(1, open_)
            circle(ctx, 0, 0, r)
            ctx.restore()
            _eye_fill(ctx)
        elif e == "worried":
            ctx.move_to(cx - 10 * side, cy + 2)
            ctx.line_to(cx + 10 * side, cy - 3)
            _eye_stroke(ctx, 5.5)
        elif e == "angry":
            ctx.move_to(cx - 10 * side, cy - 4)
            ctx.line_to(cx + 10 * side, cy + 2)
            _eye_stroke(ctx, 5.5)
        elif e == "sad":
            ctx.move_to(cx - 10 * side, cy - 3)
            ctx.line_to(cx + 10 * side, cy + 2)
            _eye_stroke(ctx, 5)
        elif e == "sleepy":                              # - -
            ctx.move_to(cx - 10, cy + 2)
            ctx.line_to(cx + 10, cy + 2)
            _eye_stroke(ctx, 4.5, .85)
        elif e == "dizzy":
            ctx.save()
            ctx.translate(cx, cy)
            ctx.rotate(t * 6 * side)
            for k in range(36):
                ang, rr = k * .45, .8 + k * .26
                (ctx.move_to if k == 0 else ctx.line_to)(math.cos(ang) * rr, math.sin(ang) * rr)
            ctx.restore()
            _eye_stroke(ctx, 2.6)
        elif e == "thinking":
            if side == -1:
                ctx.move_to(cx - 9, cy + 1)
                ctx.line_to(cx + 9, cy - 1)
                _eye_stroke(ctx, 5)
            else:
                ctx.save()
                ctx.translate(cx + 2, cy - 3)
                ctx.scale(1, open_)
                circle(ctx, 0, 0, 7.5)
                ctx.restore()
                _eye_fill(ctx)
        else:                                            # neutral: round glowing dots
            ctx.save()
            ctx.translate(cx, cy)
            ctx.scale(1, max(.12, open_))
            circle(ctx, 0, 0, 8)
            ctx.restore()
            _eye_fill(ctx)
    # mouth light
    mx, my = lx * .6, -156
    tk = max(0.0, min(1.0, talk))
    if expr in ("laugh",):
        h = 6 + 4 * tk + 2 * abs(math.sin(t * 14))
        ctx.move_to(mx - 12, my - 3)
        ctx.curve_to(mx - 9, my - 3 + h, mx + 9, my - 3 + h, mx + 12, my - 3)
        ctx.close_path()
        _eye_fill(ctx, .95)
    elif expr == "surprised" and tk < .2:
        pass
    elif tk > .05:
        h = 2 + 7 * tk
        w = 17 - 5 * tk
        rrect(ctx, mx - w / 2, my - h / 2, w, h, min(h / 2, 4))
        _eye_fill(ctx, .95)
    elif expr in ("happy", "excited", "wink"):
        ctx.move_to(mx - 9, my - 2)
        ctx.curve_to(mx - 4, my + 4, mx + 4, my + 4, mx + 9, my - 2)
        _eye_stroke(ctx, 3.6, .9)
    elif expr in ("sad", "worried"):
        ctx.move_to(mx - 8, my + 2)
        ctx.curve_to(mx - 3, my - 3, mx + 3, my - 3, mx + 8, my + 2)
        _eye_stroke(ctx, 3.4, .9)
    elif expr == "scared":
        for k in range(5):
            (ctx.move_to if k == 0 else ctx.line_to)(mx - 10 + k * 5, my + (2 if k % 2 else -2))
        _eye_stroke(ctx, 2.6, .9)
    elif expr != "sleepy":
        ctx.move_to(mx - 6, my)
        ctx.line_to(mx + 6, my)
        _eye_stroke(ctx, 3.4, .8)


def _emote(ctx, t, emote, t_emote):
    if not emote:
        return
    u = t - t_emote
    a = ss(seg(u, 0, .15))
    pop = 1 + .35 * (1 - ss(seg(u, 0, .35)))
    bob = math.sin(t * 3.2) * 6
    x, y = 72, -282 + bob
    if emote in ("!", "?", "!?"):
        col, edge = ((.75, .97, 1.0), (.05, .45, .7)) if emote == "?" else ((1.0, .97, .82), (.95, .62, .08))
        text(ctx, emote, x, y + 6, 76, "bold", "c", a, edge, outline=8, ocol=(.04, .05, .08), shadow=.5, scale=pop)
        text(ctx, emote, x, y + 6, 76, "bold", "c", a, col, outline=2.2, ocol=edge, shadow=0, scale=pop)
    elif emote == "zzz":
        for k in range(3):
            q = ((t * .45 + k / 3) % 1.0)
            text(ctx, "z", x + 10 + q * 50 + k * 4, y + 30 - q * 90, 34 + q * 34, "black", "c",
                 a * ss(seg(q, 0, .15)) * (1 - ss(seg(q, .75, 1))), (.8, .85, 1.0), outline=4)
    elif emote == "sweat":
        ctx.save()
        ctx.translate(76, -228 + (u * 40) % 30)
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
    elif emote == "music":                               # two beamed notes, drawn (the font has no note glyph)
        ctx.save()
        ctx.translate(x, y + 4)
        ctx.scale(pop, pop)
        ctx.rotate(-.12)
        for k, (hx, hy) in enumerate(((-16, 22), (16, 14))):
            ctx.save()
            ctx.translate(hx, hy)
            ctx.rotate(-.35)
            ctx.scale(1, .72)
            ctx.arc(0, 0, 11, 0, TAU)
            ctx.restore()
            ctx.rectangle(hx + 6.5, hy - 42, 5, 42)
        ctx.move_to(-9.5, -24)
        ctx.line_to(27.5, -32)
        ctx.line_to(27.5, -20)
        ctx.line_to(-9.5, -12)
        ctx.close_path()
        path = ctx.copy_path()
        ctx.set_source_rgba(.04, .05, .08, a)
        ctx.set_line_width(9)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke()
        ctx.append_path(path)
        ctx.set_source_rgba(*CYAN, a)
        ctx.fill()
        ctx.restore()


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
    _shoulders(ctx)
    _hips(ctx)
    _torso(ctx, t)
    _head(ctx)
    _face(ctx, t, expr, talk, look, blink)
    if expr == "dizzy":
        for k in range(3):
            ang = t * 3 + k * TAU / 3
            text(ctx, "★", math.cos(ang) * 82, -250 + math.sin(ang) * 18, 30, "black", "c", .9, YEL, shadow=0)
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
    return (-268 * s, -350 * s, 268 * s, 275 * s)


__all__ = ["draw_bolt", "bolt_bounds", "EXPRESSIONS", "EMOTES", "lerp"]
