"""Pixel feather and cord, shared by the floating panel and the preview."""

from math import cos, sin

import Quartz as Q

from cat_model import WIDTH
from cat_wand import ANGRY_SECONDS

TOY_SIZE = 96
# Draw at the feather's knot. Two vanes sway together around this point.
VANES = (
    "...kk...kk...",
    "..kcbkkkppk..",
    "..kccbkprpk..",
    ".kcccbkprrkk.",
    ".kctcbkprrpk.",
    ".ktctkkprprk.",
    ".kttk.kpprrk.",
    ".ktk..kprrpk.",
    ".kk...krrpk..",
    ".k...krrpk...",
    ".....krpk....",
    ".....kpk.....",
    ".....kk......",
)
COLORS = {
    "k": (46, 36, 61),
    "p": (226, 61, 101),
    "r": (255, 130, 127),
    "c": (83, 199, 191),
    "b": (205, 248, 218),
    "t": (32, 140, 149),
    "g": (255, 192, 68),
    "w": (255, 249, 196),
}


def draw_toy(ctx, center, wand, point, t):
    if not wand.lure:
        return
    Q.CGContextSaveGState(ctx)
    Q.CGContextTranslateCTM(ctx, *center)
    if not wand.caught and point:
        dx, dy = (max(-44, min(44, v - u)) for u, v in zip(wand.lure, point))
        for width, tone in ((3.2, (1, 0.96, 0.87)), (1.45, (0.29, 0.19, 0.32))):
            Q.CGContextSetRGBStrokeColor(ctx, *tone, 0.94)
            Q.CGContextSetLineWidth(ctx, width)
            Q.CGContextMoveToPoint(ctx, 0, 0)
            Q.CGContextAddQuadCurveToPoint(ctx, dx * 0.36 + 6 * wand.sway, dy * 0.34, dx, dy)
            Q.CGContextStrokePath(ctx)
    Q.CGContextSetShouldAntialias(ctx, False)

    def block(x, y, w, h, key):
        Q.CGContextSetRGBFillColor(ctx, *(v / 255 for v in COLORS[key]), 1)
        Q.CGContextFillRect(ctx, ((round(x), round(y)), (w, h)))

    if wand.caught:
        for a in (0.5, 2.3, 3.55):
            x, y = 18 * cos(a), 18 * sin(a) + 4 * sin(12 * t + a)
            block(x - 1, y - 4, 2, 8, "g")
            block(x - 4, y - 1, 8, 2, "g")
            block(x - 1, y - 1, 2, 2, "w")
    tilt = wand.sway * 0.65 + 0.12 * sin(t * 6)
    for i, row in enumerate(VANES):
        for j, key in enumerate(row):
            if key != ".":
                block((j - 6) * 2 - 1 + tilt * (i + 1) * 1.6, 2 - 2 * i, 2, 2, key)
    block(-4, 2, 8, 8, "k")
    block(-3, 3, 6, 6, "g")
    block(-2, 6, 2, 2, "w")
    block(-1, 3, 2, 2, "k")
    Q.CGContextRestoreGState(ctx)


# Pixel speech balloon with a four-pronged comic anger mark.
BALLOON = (
    "....#############....",
    "..##wwwwwwwwwwwww##..",
    ".#wwwwwwwwwwwwwwwww#.",
    ".#wwwwwrrwwwrrwwwww#.",
    "#wwwwwwwrrwrrwwwwwww#",
    "#wwwwwwwrrwrrwwwwwww#",
    "#wwwwrrrrwwwrrrrwwww#",
    "#wwwwrrwwwwwwwrrwwww#",
    "#wwwwwwwwwwwwwwwwwww#",
    "#wwwwrrwwwwwwwrrwwww#",
    "#wwwwrrrrwwwrrrrwwww#",
    "#wwwwwwwrrwrrwwwwwww#",
    ".#wwwwwrrwwwrrwwwww#.",
    ".#wwwwwwwwwwwwwwwww#.",
    "..##wwwwwwwwwwwww##..",
    "....#####www#####....",
    ".........#w#.........",
    "..........#..........",
)


def draw_frustration(ctx, cat, wand):
    if not wand.is_angry(cat):
        return
    draw_anger(ctx, cat)


def draw_anger(ctx, cat):
    t = cat.elapsed
    Q.CGContextSaveGState(ctx)
    Q.CGContextSetShouldAntialias(ctx, False)
    x = 71 if cat.right else WIDTH - 71
    Q.CGContextTranslateCTM(ctx, x + round(2.6 * sin(29 * t)), 86 + round(2 * sin(11 * t)))
    scale = min(1, (t + 0.04) / 0.14, max(0, ANGRY_SECONDS - t) / 0.12)
    Q.CGContextScaleCTM(ctx, scale, scale)
    for key, color in (("#", COLORS["k"]), ("w", (255, 251, 233)), ("r", (232, 55, 49))):
        Q.CGContextSetRGBFillColor(ctx, *(v / 255 for v in color), 1)
        for row, line in enumerate(BALLOON):
            for col, pixel in enumerate(line):
                if pixel == key:
                    Q.CGContextFillRect(ctx, ((2 * col - 21, 2 * (len(BALLOON) - 1 - row)), (2, 2)))
    if sin(16 * t) > -0.3:
        for side in (-1, 1):
            for i in range(3):
                Q.CGContextFillRect(ctx, ((side * (25 + 2 * i) - 1, 19 + 2 * i), (3, 3)))
            Q.CGContextFillRect(ctx, ((side * 28 - 3, 13), (7, 3)))
    Q.CGContextRestoreGState(ctx)
