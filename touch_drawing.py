"""Click-through diagnostics for petting, greetings and pickup."""

from math import degrees, pi

import AppKit as A
import Quartz as Q

from cat_greeting import DWELL, TARGETS, ready
from cat_lift import HOLD, PHASES
from cat_touch import LABELS, zones

PAD = (32, 14)
PANEL_SIZE = (184, 164)
COLORS = {
    "head": (0.98, 0.26, 0.51),
    "chin": (0.98, 0.64, 0.10),
    "back": (0.02, 0.72, 0.59),
    "tail": (0.40, 0.44, 0.98),
    "sniff": (0.04, 0.58, 0.97),
    "highfive": (0.86, 0.30, 0.10),
}
GREETINGS = {"sniff": "闻手指", "nuzzle": "主动蹭手", "highfive": "指尖击掌"}


def draw_targets(ctx, cat):
    g = cat.greeting
    Q.CGContextSaveGState(ctx)
    for name, (cx, cy, rx, ry) in TARGETS.items():
        box = ((cat.facing_x(cx) - rx, cy - ry), (2 * rx, 2 * ry))
        active = name in (g.candidate, g.blocked)
        Q.CGContextSetRGBFillColor(ctx, *COLORS[name], 0.36 if active else 0.12)
        Q.CGContextFillEllipseInRect(ctx, box)
        Q.CGContextSetRGBStrokeColor(ctx, *COLORS[name], 1)
        Q.CGContextSetLineWidth(ctx, 2 if active else 1.5)
        Q.CGContextStrokeEllipseInRect(ctx, box)
    if g.candidate:
        x, y = g.target
        grip_ring(ctx, (cat.facing_x(x), y), min(1, g.dwell / DWELL))
    Q.CGContextRestoreGState(ctx)


def draw_regions(ctx, cat, touch):
    Q.CGContextSaveGState(ctx)
    Q.CGContextSetLineCap(ctx, Q.kCGLineCapRound)
    Q.CGContextSetLineJoin(ctx, Q.kCGLineJoinRound)
    for key, (r, path) in zones(cat).items():
        selected = key == touch.region
        for width, alpha in ((2 * r, 0.53 if selected else 0.23), (1.5, 0.95)):
            Q.CGContextSetRGBStrokeColor(ctx, *COLORS[key], alpha)
            Q.CGContextSetLineWidth(ctx, width)
            Q.CGContextBeginPath(ctx)
            Q.CGContextMoveToPoint(ctx, *path[0])
            for xy in path[1:]:
                Q.CGContextAddLineToPoint(ctx, *xy)
            Q.CGContextStrokePath(ctx)
    if touch.point:
        x, y = touch.point[0] - cat.x, touch.point[1] - cat.display_y
        for r, color in ((5, (1, 1, 1)), (3, (0.15, 0.11, 0.22))):
            Q.CGContextSetRGBFillColor(ctx, *color, 1)
            Q.CGContextFillEllipseInRect(ctx, ((x - r, y - r), (2 * r, 2 * r)))
    Q.CGContextRestoreGState(ctx)


def grip_ring(ctx, point, fraction):
    """Two-tone pickup affordance, independent of the optional diagnostic overlay."""
    Q.CGContextSaveGState(ctx)
    x, y = point
    for width, color, progress in ((3.5, (1, 1, 1), 1), (2, (0.05, 0.59, 0.51), max(0.08, fraction))):
        Q.CGContextSetRGBStrokeColor(ctx, *color, 0.95)
        Q.CGContextSetLineWidth(ctx, width)
        Q.CGContextBeginPath(ctx)
        Q.CGContextAddArc(ctx, x, y, 11, pi / 2, pi / 2 - 2 * pi * progress, True)
        Q.CGContextStrokePath(ctx)
    Q.CGContextRestoreGState(ctx)


class TouchView(A.NSView):
    def drawRect_(self, rect):
        owner = self.owner
        cat, touch = owner.cat, owner.touch
        ctx = A.NSGraphicsContext.currentContext().CGContext()
        Q.CGContextSaveGState(ctx)
        Q.CGContextTranslateCTM(ctx, *PAD)
        lift = owner.lift
        if lift.active:
            if lift.phase in ("pending", "lift", "hang"):
                grip_ring(
                    ctx, (lift.point[0] - cat.x, lift.point[1] - cat.display_y), min(1, lift.age / HOLD)
                )
        else:
            draw_regions(ctx, cat, touch)
            if owner.greeting_enabled and ready(cat):
                draw_targets(ctx, cat)
        Q.CGContextRestoreGState(ctx)
        source = "食指" if owner.camera else "鼠标"
        label = LABELS.get(touch.region, "移近小猫")
        if lift.active:
            source = "食指" if lift.source == "finger" else "鼠标"
            label = f"{PHASES[lift.phase]} {degrees(lift.angle) * lift.sign:+.0f}°"
        elif cat.state == "pet":
            label = "生气了" if cat.pet_zone == "annoyed" else "抚摸" + LABELS[cat.pet_zone]
        elif cat.greeting.engaged:
            current = cat.greeting.phase or cat.greeting.candidate
            label = GREETINGS.get(current, "移开后再试")
        elif not zones(cat):
            label = "动作中"
        title = A.NSString.stringWithString_(source + "  ·  " + label)
        style = {
            A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(12),
            A.NSForegroundColorAttributeName: A.NSColor.whiteColor(),
        }
        w, h = title.sizeWithAttributes_(style)
        x = round((PANEL_SIZE[0] - w) / 2)
        y = 135 if lift.active else 119
        A.NSColor.colorWithCalibratedWhite_alpha_(0.10, 0.90).setFill()
        A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            ((x - 10, y), (w + 20, h + 6)), 9, 9
        ).fill()
        title.drawAtPoint_withAttributes_((x, y + 3), style)
