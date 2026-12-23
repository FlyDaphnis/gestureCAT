"""Translate between the fixed animation grid and native AppKit screen points."""

from cat_model import HEADROOM, SIZE, WIDTH

MIN_SCALE, MAX_SCALE = 1.0, 3.0
FEET = 4.5


class DisplayScale:
    def __init__(self, value=1):
        self.value = round(max(MIN_SCALE, min(value, MAX_SCALE)), 2)

    def logical(self, point):
        x, y = point
        return x / self.value, y / self.value

    def screen(self, point):
        x, y = point
        return x * self.value, y * self.value

    def origin(self, point):
        x, y = self.screen(point)
        return round(x), round(y)

    def bounds(self, rect):
        return tuple(v / self.value for v in rect)

    def reframe(self, old, cat, rect, wand=None):
        """Keep the paw line and horizontal centre fixed until a screen edge intervenes."""
        area = self.bounds(rect)
        left, bottom, width, height = area
        right, top = left + width - WIDTH, bottom + height - SIZE - HEADROOM
        ratio = old.value / self.value

        def anchored(point):
            x, y = point
            x = (x + WIDTH / 2) * ratio - WIDTH / 2
            y = (y + FEET) * ratio - FEET
            return max(left, min(right, x)), max(bottom, min(top, y))

        cat.place(*anchored((cat.x, cat.y)), area)
        cat.greeting.clear()
        if cat.state in ("walk", "spring"):
            cat.target = anchored(cat.target)
        if wand is None:
            return
        if wand.retreat_x is not None:
            wand.retreat_x = anchored((wand.retreat_x, 0))[0]
        if cat.state == "spring" and wand.takeoff:
            wand.takeoff = anchored(wand.takeoff)
            cat.jump_height = max(0, min(34, top - max(wand.takeoff[1], cat.target[1])))
        for key in ("lure", "previous"):
            point = getattr(wand, key)
            if point is not None:
                setattr(wand, key, self.logical(old.screen(point)))
