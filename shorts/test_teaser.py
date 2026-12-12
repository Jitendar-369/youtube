"""INTERNAL TEST of the next-Short teaser ending and the on-screen pick sticker. Not for posting.

Reuses the Saturn test Short (same lines, same voice takes) and swaps its subscribe ending for a teaser.
"""
from boltkit import render as R
from boltkit import space as SP
from boltkit.engine import B, Line
from shorts import test_saturn as base


def mars(ctx, x, y, r, t):
    """Rusty planet with dark dusty patches and a white polar cap."""
    R.glow(ctx, x, y, r * 1.3, (1.0, .5, .3), .35)
    ctx.save()
    R.circle(ctx, x, y, r)
    ctx.clip()
    ctx.set_source_rgb(.84, .40, .21)
    ctx.paint()
    for dx, dy, rx, ry, rot, al in ((-.35, -.05, .42, .17, .35, .55), (.30, .28, .34, .13, -.4, .5),
                                    (.05, -.42, .26, .09, .1, .4), (-.05, .58, .48, .12, 0, .45)):
        ctx.save()
        ctx.translate(x + dx * r, y + dy * r)
        ctx.rotate(rot)
        ctx.scale(rx * r, ry * r)
        ctx.arc(0, 0, 1, 0, R.TAU)
        ctx.restore()
        ctx.set_source_rgba(.52, .2, .1, al)
        ctx.fill()
    ctx.save()
    ctx.translate(x - .05 * r, y - .9 * r)
    ctx.scale(.42 * r, .16 * r)
    ctx.arc(0, 0, 1, 0, R.TAU)
    ctx.restore()
    ctx.set_source_rgba(.97, .97, 1.0, .9)
    ctx.fill()
    ctx.restore()
    SP.sphere_shade(ctx, x, y, r)


def moon(ctx, x, y, r, t):
    SP.moon(ctx, x, y, r)


SPEC = dict(base.SPEC)
SPEC.update(
    file="TEST_teaser_ending.mp4",
    lines=[ln for ln in base.SPEC["lines"] if ln.cue != "sub"] + [
        Line("next", B, "Next: Moon or Mars? Subscribe so you don't miss it!", emotion="surprised", expr="excited",
             emote="?"),
    ],
    ending=dict(kind="next", short="moon_or_mars",
                a=dict(label="MOON", art=moon), b=dict(label="MARS", art=mars)),
    sticker="why",
)
scene = base.scene
