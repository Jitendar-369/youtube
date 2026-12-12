"""Space objects used across videos: a spinning Earth with continents, the Moon, the Sun, generic planets.

All take the centre (x, y) and radius r in pixels. Earth uses an orthographic projection, so it can spin
(`lon0`, the longitude facing the viewer; a real spin means lon0 decreasing over time) and tilt toward the
viewer (`tilt`, radians: positive shows more of the north).
"""
import math

import cairo

from . import render as R

# ---------------------------------------------------------------- continent outlines (lon, lat), cartoon accuracy
LAND = {
    "eurasia": [(-9, 37), (-9, 43), (-2, 44), (-4, 48), (2, 51), (8, 54), (9, 57), (5, 62), (15, 69), (25, 71),
                (40, 67), (55, 69), (70, 73), (80, 73), (100, 77), (112, 74), (130, 72), (160, 70), (178, 68),
                (178, 64), (165, 60), (160, 55), (155, 59), (142, 59), (137, 54), (140, 48), (133, 43), (129, 40),
                (127, 35), (121, 37), (122, 31), (120, 25), (113, 22), (108, 21), (109, 12), (105, 9), (100, 13),
                (103, 2), (98, 8), (98, 16), (92, 22), (88, 22), (80, 15), (77, 8), (73, 17), (67, 24), (57, 26),
                (59, 22), (52, 16), (43, 13), (39, 21), (35, 28), (34, 31), (36, 36), (30, 36), (26, 40), (23, 37),
                (20, 40), (16, 38), (12, 42), (9, 44), (3, 43), (0, 39), (-2, 37), (-6, 36)],
    "africa": [(-17, 15), (-17, 21), (-13, 27), (-10, 30), (-6, 35), (10, 37), (11, 33), (20, 31), (25, 32), (32, 31),
               (34, 28), (38, 22), (43, 13), (51, 12), (48, 4), (40, -2), (40, -10), (36, -18), (35, -24), (32, -29),
               (27, -34), (20, -35), (18, -31), (12, -18), (12, -5), (9, -1), (9, 4), (-2, 5), (-8, 4), (-13, 8)],
    "madagascar": [(44, -25), (47, -25), (50, -15), (49, -12), (44, -17)],
    "namerica": [(-166, 68), (-156, 71), (-140, 70), (-120, 70), (-95, 72), (-85, 70), (-80, 63), (-94, 59), (-82, 55),
                 (-78, 60), (-65, 60), (-56, 52), (-60, 47), (-66, 44), (-70, 42), (-76, 35), (-81, 31), (-80, 26),
                 (-84, 30), (-89, 30), (-94, 29), (-97, 26), (-97, 21), (-91, 19), (-87, 21), (-88, 16), (-83, 10),
                 (-79, 9), (-83, 8), (-92, 14), (-105, 20), (-112, 29), (-117, 33), (-121, 35), (-124, 40), (-124, 48),
                 (-130, 54), (-140, 60), (-152, 59), (-160, 56), (-163, 60)],
    "greenland": [(-73, 78), (-60, 82), (-30, 83), (-20, 80), (-20, 70), (-30, 68), (-42, 60), (-50, 64), (-55, 70),
                  (-66, 76)],
    "iceland": [(-24, 64), (-22, 66), (-15, 67), (-13, 65), (-18, 63)],
    "samerica": [(-80, 9), (-72, 12), (-62, 11), (-52, 5), (-50, 0), (-44, -2), (-35, -6), (-39, -14), (-41, -22),
                 (-48, -26), (-54, -34), (-58, -38), (-62, -40), (-65, -46), (-68, -52), (-70, -55), (-74, -52),
                 (-75, -46), (-73, -38), (-71, -30), (-70, -18), (-76, -14), (-81, -6), (-80, 0), (-78, 4)],
    "britain": [(-5, 50), (1, 51), (2, 53), (-2, 56), (-3, 58), (-6, 58), (-5, 55), (-3, 54), (-5, 52)],
    "ireland": [(-10, 52), (-6, 52), (-6, 55), (-8, 55), (-10, 54)],
    "japan": [(130, 31), (132, 34), (135, 35), (140, 36), (141, 41), (145, 44), (142, 45), (140, 40), (136, 37),
              (131, 34)],
    "borneo": [(109, 1), (111, -3), (116, -4), (119, 1), (117, 7), (113, 3)],
    "sumatra": [(95, 5), (98, 4), (106, -6), (102, -4)],
    "newguinea": [(131, -1), (141, -3), (150, -10), (142, -9), (138, -8)],
    "australia": [(114, -22), (122, -17), (130, -12), (136, -12), (137, -16), (142, -11), (146, -19), (153, -26),
                  (151, -34), (146, -39), (140, -38), (135, -35), (131, -31), (124, -34), (115, -34)],
    "newzealand": [(172, -34), (178, -38), (174, -41), (171, -44), (167, -46), (170, -41)],
    "antarctica": [(lon, -70) for lon in range(-180, 181, 20)] + [(180, -90), (-180, -90)],
}
ICE = ("greenland", "antarctica")
DESERTS = [
    [(-12, 20), (-5, 28), (10, 30), (25, 30), (32, 26), (30, 18), (15, 16), (0, 16), (-12, 17)],     # Sahara
    [(38, 24), (45, 28), (50, 26), (55, 22), (52, 17), (45, 15), (40, 18)],                         # Arabia
    [(118, -24), (125, -20), (135, -20), (140, -26), (135, -31), (124, -30)],                       # Australia
]
OCEAN = (.10, .38, .78)
GREEN = (.27, .63, .31)
SAND = (.86, .74, .47)
SNOW = (.93, .96, 1.0)


def _densify(pts, step=3.0):
    out = []
    for (a0, b0), (a1, b1) in zip(pts, pts[1:] + pts[:1]):
        n = max(1, int(max(abs(a1 - a0), abs(b1 - b0)) / step))
        out += [(a0 + (a1 - a0) * k / n, b0 + (b1 - b0) * k / n) for k in range(n)]
    return out


_DENSE = {}


def _dense(key, pts):
    if key not in _DENSE:
        _DENSE[key] = _densify(pts)
    return _DENSE[key]


def _xyz(lon, lat, lon0, tilt):
    lo, la = math.radians(lon - lon0), math.radians(lat)
    x, y, z = math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)
    c, s = math.cos(tilt), math.sin(tilt)
    return x, y * c - z * s, y * s + z * c


def project(lon, lat, x, y, r, lon0=0.0, tilt=.35):
    """Screen position of (lon, lat) on a globe, and whether it's on the visible side."""
    px, py, pz = _xyz(lon, lat, lon0, tilt)
    return x + r * px, y - r * py, pz >= 0


def _clip(pts3):
    """Clip a polygon on the unit sphere to the visible hemisphere (z >= 0). Limb points are flagged."""
    out = []
    n = len(pts3)
    for i in range(n):
        p, q = pts3[i], pts3[(i + 1) % n]
        if p[2] >= 0:
            out.append((p, False))
        if (p[2] >= 0) != (q[2] >= 0):
            u = p[2] / (p[2] - q[2])
            m = [p[k] + (q[k] - p[k]) * u for k in range(2)]
            ln = math.hypot(*m) or 1.0
            out.append(((m[0] / ln, m[1] / ln, 0.0), True))
    return out


def _globe_path(ctx, pts, x, y, r, lon0, tilt):
    poly = _clip([_xyz(lo, la, lon0, tilt) for lo, la in pts])
    if len(poly) < 3:
        return False
    for i, ((px, py, _), limb) in enumerate(poly):
        sx, sy = x + r * px, y - r * py
        prev, prev_limb = poly[i - 1]
        if i == 0:
            ctx.move_to(sx, sy)
        elif limb and prev_limb:                      # both on the limb: follow the edge of the disk
            a0 = math.atan2(-prev[1], prev[0])
            a1 = math.atan2(-py, px)
            d = (a1 - a0) % R.TAU
            (ctx.arc if d <= math.pi else ctx.arc_negative)(x, y, r, a0, a1)
        else:
            ctx.line_to(sx, sy)
    ctx.close_path()
    return True


def sphere_shade(ctx, x, y, r, a=1.0, light=(-.45, -.45), dark=.62, night=0.0):
    """Highlight + shadow over a sphere that has already been drawn. `night` (0..1) darkens the far side."""
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    g = cairo.RadialGradient(x + light[0] * r, y + light[1] * r, r * .05, x, y, r * 1.2)
    for u, v in ((0, .26), (.1, .2), (.2, .12), (.3, .055), (.4, .015), (.48, 0)):      # soft highlight
        g.add_color_stop_rgba(u, 1, 1, 1, v * a)
    for u, v in ((.55, 0), (.68, .07), (.8, .22), (.9, .45), (1, 1)):                    # soft falloff to the edge
        g.add_color_stop_rgba(u, 0, 0, 0, v * dark * a)
    ctx.set_source(g)
    ctx.paint()
    if night > 0:
        lx, ly = -light[0], -light[1]
        ln = math.hypot(lx, ly) or 1
        lx, ly = lx / ln, ly / ln
        g = cairo.LinearGradient(x - lx * r * .15, y - ly * r * .15, x + lx * r * .55, y + ly * r * .55)
        g.add_color_stop_rgba(0, 0, .01, .04, 0)
        g.add_color_stop_rgba(1, 0, .01, .04, .85 * night * a)
        ctx.set_source(g)
        ctx.paint()
    ctx.restore()


def earth(ctx, x, y, r, lon0=10.0, tilt=.35, a=1.0, atmo=True, night=0.0, clouds=0.0, t=0.0):
    """Cartoon Earth with continents. lon0 = longitude facing the viewer (Europe/Africa ~ 15, Americas ~ -80)."""
    ctx.save()
    if a < 1:
        ctx.push_group()
    if atmo:
        R.glow(ctx, x, y, r * 1.28, (.35, .7, 1.0), .55)
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    g = cairo.RadialGradient(x - r * .3, y - r * .3, r * .1, x, y, r)
    g.add_color_stop_rgb(0, OCEAN[0] * 1.35, OCEAN[1] * 1.3, min(1, OCEAN[2] * 1.2))
    g.add_color_stop_rgb(1, *OCEAN)
    ctx.set_source(g)
    ctx.paint()
    for name, pts in LAND.items():
        if _globe_path(ctx, _dense(name, pts), x, y, r, lon0, tilt):
            ctx.set_source_rgb(*(SNOW if name in ICE else GREEN))
            ctx.fill_preserve()
            ctx.set_line_width(max(1.0, r * .008))
            ctx.set_source_rgba(0, .15, .05, .35)
            ctx.stroke()
    for k, pts in enumerate(DESERTS):
        if _globe_path(ctx, _dense(f"desert{k}", pts), x, y, r, lon0, tilt):
            ctx.set_source_rgba(*SAND, .9)
            ctx.fill()
    if clouds > 0:
        for k in range(14):
            lon = (k * 77 + t * 6) % 360 - 180
            lat = ((k * 53) % 120) - 60
            cx, cy, cz = _xyz(lon, lat, lon0, tilt)
            if cz > .05:
                cr = r * (.13 + .05 * (k % 3))
                ctx.save()
                ctx.translate(x + r * cx, y - r * cy)
                ctx.rotate(math.atan2(-cy, cx))
                ctx.scale(max(cz, .15), .55)                  # squashed toward the limb, like on a sphere
                g = cairo.RadialGradient(0, 0, 0, 0, 0, cr)
                g.add_color_stop_rgba(0, 1, 1, 1, .5 * clouds)
                g.add_color_stop_rgba(.6, 1, 1, 1, .3 * clouds)
                g.add_color_stop_rgba(1, 1, 1, 1, 0)
                ctx.set_source(g)
                R.circle(ctx, 0, 0, cr)
                ctx.fill()
                ctx.restore()
    ctx.restore()
    sphere_shade(ctx, x, y, r, 1.0, night=night)
    R.circle(ctx, x, y, r)                               # thin bright rim of atmosphere
    ctx.set_line_width(max(2.0, r * .025))
    ctx.set_source_rgba(.55, .85, 1, .55)
    ctx.stroke()
    if a < 1:
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
    ctx.restore()


_CRATERS = [(-.35, -.2, .18), (.3, -.38, .12), (.1, .25, .22), (-.4, .4, .1), (.48, .12, .09), (-.05, -.55, .08),
            (.55, -.1, .07), (-.6, .05, .08)]


def moon(ctx, x, y, r, a=1.0, night=0.0):
    ctx.save()
    if a < 1:
        ctx.push_group()
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    ctx.set_source_rgb(.72, .72, .74)
    ctx.paint()
    for mx, my, mr in ((-.2, -.15, .35), (.25, .2, .28), (-.35, .35, .2)):     # darker "seas"
        R.circle(ctx, x + mx * r, y + my * r, mr * r)
        ctx.set_source_rgba(.5, .5, .53, .6)
        ctx.fill()
    for cx, cy, cr in _CRATERS:
        R.circle(ctx, x + cx * r, y + cy * r, cr * r)
        ctx.set_source_rgba(.48, .48, .5, .8)
        ctx.fill()
        R.circle(ctx, x + (cx + .02) * r, y + (cy + .025) * r, cr * r * .8)
        ctx.set_source_rgba(.62, .62, .64, .9)
        ctx.fill()
    ctx.restore()
    sphere_shade(ctx, x, y, r, 1.0, night=night)
    if a < 1:
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
    ctx.restore()


def sun(ctx, x, y, r, t=0.0, a=1.0):
    p = 1 + .03 * math.sin(t * 2.3)
    R.glow(ctx, x, y, r * 2.6 * p, (1, .6, .1), .55 * a)
    R.glow(ctx, x, y, r * 1.6 * p, (1, .85, .3), .8 * a)
    g = cairo.RadialGradient(x - r * .25, y - r * .25, r * .1, x, y, r)
    g.add_color_stop_rgba(0, 1, 1, .85, a)
    g.add_color_stop_rgba(.7, 1, .82, .25, a)
    g.add_color_stop_rgba(1, 1, .55, .1, a)
    R.circle(ctx, x, y, r)
    ctx.set_source(g)
    ctx.fill()


def planet(ctx, x, y, r, col, a=1.0, bands=(), atmo=None, night=0.0, tilt=0.0):
    """Shaded planet: base colour, optional bands [(y_frac, h_frac, colour, alpha)] (-1..1 of the radius),
    optional atmosphere glow colour."""
    if atmo:
        R.glow(ctx, x, y, r * 1.3, atmo, .5 * a)
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    ctx.set_source_rgba(*col, a)
    ctx.paint()
    if bands:
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(tilt)
        for yf, hf, c, ba in bands:
            ctx.rectangle(-r * 1.5, yf * r, 3 * r, hf * r)
            ctx.set_source_rgba(*c, ba * a)
            ctx.fill()
        ctx.restore()
    ctx.restore()
    sphere_shade(ctx, x, y, r, a, night=night)
