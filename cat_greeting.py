"""Stationary fingertip gestures in the seated cat's forward-facing coordinates."""

from math import dist, exp

# Ellipses in screen points. Keep the targets fixed as the cat leans forward.
TARGETS = {"sniff": (92, 58, 14, 11), "highfive": (96, 30, 13, 14)}
DWELL = 0.36
SNIFF, NUZZLE, FIVE = 1.08, 1.38, 1.02
CONTACT = 0.42
RELEASE = 0.20
GAP = 0.10


def ready(cat):
    return (
        cat.state in ("sit", "watch")
        and not cat.walking_away
        and cat.lift_pose is None
        and (cat.last_state != "walk" or cat.elapsed >= 0.49)
    )


def zone(point):
    if point:
        x, y = point
        for name, (cx, cy, rx, ry) in TARGETS.items():
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1:
                return name
    return None


class Greeting:
    def __init__(self):
        self.clear()

    def clear(self):
        self.phase = self.candidate = self.blocked = None
        self.anchor = self.target = None
        self.finger = False
        self.aligned = False
        self.dwell = self.age = self.release = self.missing = 0.0

    @property
    def engaged(self):
        return bool(self.phase or self.candidate or self.blocked)

    @property
    def marker_radius(self):
        """Shrink the camera marker near the nose so both eyes stay visible."""
        if self.candidate == "sniff" or self.blocked == "sniff":
            return 8 - 4 * min(1, self.dwell / DWELL)
        return 8

    def update(self, cat, point, dt, *, finger=False, sampled=True):
        """Require a stable hold, then latch that area until the pointer leaves."""
        if not ready(cat):
            self.clear()
            return
        if point is not None:
            point = cat.facing_x(point[0] - cat.x), point[1] - cat.y
        # Brief occlusion pauses a confirmed gesture. Never let missing samples
        # accumulate dwell time or carry a paw across the moment of contact.
        if finger and point is None and self.blocked and not self.release:
            self.missing += dt
            if self.missing < GAP:
                return
        else:
            self.missing = 0
        area = zone(point)
        tolerance = 16 if finger else 11
        if self.phase:
            # Let go smoothly, without chasing a departing hand or rewarding a miss.
            if (
                self.release
                or not point
                or dist(point, self.anchor) > tolerance
                or (area != self.blocked and dist(point, self.target) > 5)
            ):
                self.release += dt
                if self.release >= RELEASE:
                    self.clear()
                return
            if area == self.blocked:
                self.follow(point, dt)
            self.aligned = dist(point, self.target) <= (4 if finger else 2)
            # The display timer can outrun the camera. Confirm each new
            # interaction with a fresh frame before showing it.
            if not sampled and self.phase == "highfive" and self.age < CONTACT <= self.age + dt:
                return
            self.age += dt
            if self.phase == "sniff" and self.age >= SNIFF and sampled:
                self.phase, self.age = "nuzzle", self.age - SNIFF
            elif self.age >= (FIVE if self.phase == "highfive" else NUZZLE):
                self.phase = None
            return
        if self.blocked:
            if self.blocked == area or (point and dist(point, self.anchor) < tolerance):
                return
            self.clear()
        if not area:
            self.clear()
            return
        if self.candidate != area or dist(point, self.anchor) > (10 if finger else 5):
            self.candidate = area
            self.anchor = self.target = point
            self.dwell = 0
        self.follow(point, dt)
        self.dwell += dt
        if self.dwell >= DWELL and sampled:
            self.finger = finger
            self.phase = self.blocked = area
            self.anchor = self.target
            self.candidate = None
            self.age = 0

    def follow(self, point, dt):
        rate = 1 - exp(-18 * dt)
        self.target = tuple(a + (b - a) * rate for a, b in zip(self.target, point))
