"""Region picking and stroke recognition in AppKit screen points."""

from itertools import pairwise
from math import dist, exp

from cat_model import WIDTH
from cat_motion import between, pose

LABELS = {"head": "头顶", "chin": "下巴", "back": "背部", "tail": "尾巴"}
TOUCHABLE = {"sit", "watch", "walk", "probe", "pet"}


def zones(cat):
    """Each region is a round-ended path in the same local coordinates as the window."""
    if cat.state not in TOUCHABLE or cat.walking_away:
        return {}
    p = pose(cat)
    x, y = p.head
    # Follow the face when the cat glances over its shoulder.
    side = -1 if p.look < -0.32 else 1
    a, b = p.hip, p.shoulder
    paths = {
        "head": (19, [(x - 7, y + 11), (x + 7, y + 11)]),
        "chin": (12, [(x + side, y - 11), (x + 13 * side, y - 10)]),
        "back": (15, [(a[0] - 4, a[1] + 8), (b[0] - 12, b[1] + 4)]),
        "tail": (
            11,
            [
                tuple(
                    (1 - u) ** 3 * a + 3 * u * (1 - u) ** 2 * b + 3 * u * u * (1 - u) * c + u**3 * d
                    for a, b, c, d in zip(*p.tail)
                )
                for u in (i / 12 for i in range(1, 13))
            ],
        ),
    }
    if cat.mirrored:
        return {k: (r, [(WIDTH - x, y) for x, y in path]) for k, (r, path) in paths.items()}
    return paths


def distance(point, path):
    def segment(a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        u = ((point[0] - a[0]) * dx + (point[1] - a[1]) * dy) / max(0.001, dx * dx + dy * dy)
        return dist(point, between(a, b, min(1, max(0, u))))

    return min(segment(a, b) for a, b in pairwise(path))


def pick(paths, point, previous=None):
    """Keep the current target across small boundary jitters."""
    if point is None:
        return None
    scores = {}
    for key, (radius, path) in paths.items():
        d = distance(point, path)
        margin = 5 if key == previous else 0
        if d <= radius + margin:
            scores[key] = d - margin
    return min(scores, key=scores.get) if scores else None


class Touch:
    def __init__(self):
        self.tail_count = 0
        self.tail_time = 0
        self.clear()

    def clear(self):
        self.point = self.region = self.start = self.peak = None
        self.age = 0

    def tap(self, cat, point):
        local = (point[0] - cat.x, point[1] - cat.display_y)
        if not (-25 < local[0] < WIDTH + 25 and -20 < local[1] < 118):
            return None
        return pick(zones(cat), local, self.region)

    def react(self, cat, region):
        if region == "tail":
            self.tail_count += 1
            self.tail_time = 8
            if self.tail_count >= 3:
                region = "annoyed"
                self.tail_count = 0
        else:
            self.tail_count = 0
        cat.act("pet")
        cat.pet_zone = region
        self.start = self.peak = None
        self.age = 0

    def update(self, cat, point, dt, finger=False):
        """Accept a deliberate out-and-back stroke, never a single pass or a stationary hold."""
        self.tail_time = max(0, self.tail_time - dt)
        if not self.tail_time:
            self.tail_count = 0
        if point is None or cat.state not in TOUCHABLE:
            self.clear()
            return None
        # Track motion in screen space so the cat cannot stroke itself by moving.
        if finger and self.point and self.region and dist(point, self.point) < 45:
            point = between(self.point, point, 1 - exp(-22 * dt))
        self.point = tuple(point)
        old = self.region
        self.region = self.tap(cat, self.point)
        if not self.region or cat.state == "pet":
            self.start = self.peak = None
            return None
        self.age += dt
        if self.region != old or self.start is None or self.age > 1.25:
            self.start = self.peak = self.point
            self.age = 0
            return None
        span = dist(self.start, self.peak)
        if dist(self.start, self.point) > span:
            self.peak = self.point
            return None
        # Project the return path onto the outgoing direction.
        reversal = sum((b - a) * (b - c) for a, b, c in zip(self.start, self.peak, self.point)) / max(
            span, 0.01
        )
        if span < (10 if finger else 9):
            # The first sample may have landed midway through the first sweep.
            if reversal >= 4:
                self.start, self.peak = self.peak, self.point
                self.age = 0
            return None
        if self.age >= 0.14 and reversal >= (7 if finger else 6):
            self.start = self.peak = None
            return self.region
        return None
