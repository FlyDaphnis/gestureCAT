"""Shoulder pickup and release. All motion is in AppKit screen points and seconds."""

from collections import deque
from math import ceil, dist, exp, radians, sin, tanh, tau

from cat_model import HEADROOM, SIZE, WIDTH, Cat
from cat_motion import blend_pose, ease, hanging_pose, landing_pose, pose, pulse
from cat_touch import distance

HOLD = 0.22
RISE = 14
LOSS = 0.20
GRAB_MARGIN = 18
LIMIT = radians(25)
GRAVITY = 3000
FREQUENCY = 1.5 * tau
RECOVERY = 0.66
PHASES = {"pending": "捏住", "lift": "提起", "hang": "悬空", "fall": "下落", "land": "缓冲"}


def clamp(v, low, high):
    return min(high, max(low, v))


def limb_swing(angle, speed, target, frequency, h, damping=0.55):
    """Damped following motion in radians, stepped with the main pendulum."""
    speed += h * (frequency**2 * (target - angle) - 2 * damping * frequency * speed)
    angle += h * speed
    if abs(angle) > LIMIT:
        return clamp(angle, -LIMIT, LIMIT), 0.0
    return angle, speed


def lift_parts(cat):
    """Whole-body capsules plus a small surrounding margin in right-facing local points."""
    p = pose(cat)
    hx, hy = p.head
    tail = [
        tuple(
            (1 - u) ** 3 * a + 3 * u * (1 - u) ** 2 * b + 3 * u * u * (1 - u) * c + u**3 * d
            for a, b, c, d in zip(*p.tail)
        )
        for u in (i / 8 for i in range(9))
    ]
    return [
        (16 + GRAB_MARGIN, [(hx - 6, hy + 10), (hx + 6, hy + 10)]),
        (15 + GRAB_MARGIN, [p.hip, p.shoulder, p.head]),
        (7 + GRAB_MARGIN, tail),
        *((6 + GRAB_MARGIN, list(leg)) for leg in p.legs),
    ]


def can_lift(cat, point):
    if point is None or cat.state not in ("sit", "watch", "walk") or cat.walking_away:
        return False
    x, y = point[0] - cat.x, point[1] - cat.y
    pad = GRAB_MARGIN + 10
    if not (-pad <= x <= WIDTH + pad and -pad <= y <= SIZE + HEADROOM):
        return False
    local = (cat.facing_x(x), y)
    return any(distance(local, path) <= radius for radius, path in lift_parts(cat))


class Lift:
    def __init__(self):
        self.phase = None
        self.source = None
        self.press = self.point = None
        self.angle = self.omega = 0.0
        self.gaze = self.head_turn = 0.0
        self.tail = self.tail_speed = self.tail_weight = 0.0
        self.fore = self.fore_speed = self.hind = self.hind_speed = 0.0
        self.clock = self.age = self.height = self.depth = 0.0
        self.missing = False
        self.history = deque()

    @property
    def active(self):
        return self.phase is not None

    def begin(self, cat, point, source, now):
        if self.active or not can_lift(cat, point):
            return False
        self.__init__()
        self.phase = "pending"
        self.source = source
        self.press = self.point = tuple(point)
        self.start = self.last_seen = now
        self.floor = cat.y
        self.base_x = cat.x
        self.original = pose(cat)
        self.sign = 1 if cat.right else -1
        self.extend = 83 - self.original.shoulder[1]
        self.rise = 0.0
        self.vx = self.vy = 0.0
        return True

    def move(self, cat, point, now):
        if self.phase not in ("pending", "lift", "hang"):
            return
        if self.source == "finger" and (
            now - self.last_seen >= LOSS
            or (self.missing and point is not None and dist(point, self.point) > 85)
        ):
            self.release(now, lost=True)
            return
        if point is None:
            self.missing = True
            if self.phase == "pending":
                self.release(now, lost=True)
            return
        self.point = tuple(point)
        self.missing = False
        self.last_seen = now
        if self.phase == "pending" and now - self.start >= HOLD and point[1] - self.press[1] >= RISE:
            cat.act("sit")
            cat.lift_pose = self.original
            self.phase = "lift"
            self.history.append((0.0, cat.x, cat.y))

    def release(self, now, lost=False):
        """Return True only when a short, visible pinch should become a single pet."""
        if self.phase == "pending":
            tap = not lost and now - self.start < HOLD
            self.phase = self.source = None
            return tap
        if self.phase not in ("lift", "hang"):
            return False
        self.phase = "fall"
        self.age = 0.0
        self.safe = lost
        self.drop_height = self.height
        self.drop_pose = None
        t0, x0, y0 = self.history[0]
        t1, x1, y1 = self.history[-1]
        span = max(0.03, t1 - t0)
        self.vx = 0 if lost else clamp((x1 - x0) / span * 0.25, -140, 140)
        self.vy = 0 if lost or self.height < 6 else clamp((y1 - y0) / span, -320, 100)
        return False

    def tick(self, cat, dt, area, now):
        if not self.active:
            return
        if self.source == "finger" and now - self.last_seen >= LOSS:
            self.release(now, lost=True)
        if self.phase == "pending":
            self.age = max(0.0, now - self.start)
            cat.place(cat.x, cat.y, area)
            return
        dt = clamp(dt, 0, 0.1)
        steps = max(1, ceil(dt * 120))
        for _ in range(steps):
            if not self.active:
                break
            h = dt / steps
            self.clock += h
            self.age += h
            top = max(area[1], area[1] + area[3] - SIZE - HEADROOM)
            self.floor = clamp(self.floor, area[1], top)
            if self.phase in ("lift", "hang"):
                self._carry(cat, h, area, top)
            elif self.phase == "fall":
                self._drop(cat, h, area)
            else:
                self._settle(cat, area)

    def _carry(self, cat, h, area, top):
        # Follow the pinch displacement. Shoulder offset is preserved in either facing.
        follow = 1 - exp(-23 * h)
        previous = cat.x
        if not self.missing:
            dy = clamp(self.point[1] - self.press[1], 0, top - self.floor + self.extend)
            self.rise += clamp((dy - self.rise) * follow, -950 * h, 950 * h)
            self.rise = min(
                self.rise, self.extend * self.clock / 0.185 + max(0, self.clock - 0.185) * 950
            )
        self.rise = min(self.rise, top - self.floor + self.extend)
        amount = min(1, self.rise / self.extend)
        self.height = max(0, self.rise - self.extend)
        self.phase = "hang" if self.height > 0.5 else "lift"
        shift = self.sign * (68 - self.original.shoulder[0]) * amount
        target = self.base_x + self.point[0] - self.press[0] - shift
        # Limit the pivot's actual acceleration, not just the force applied to
        # the pendulum. Clipping only the latter biases the swing at low FPS.
        drive = clamp(30**2 * (target - cat.x) - 60 * self.vx, -8500, 8500)
        dx = 0 if self.missing else clamp(self.vx + drive * h, -1100, 1100) * h
        cat.place(cat.x + dx, self.floor + self.height, area)
        velocity = (cat.x - previous) / h if h else 0
        accel = clamp((velocity - self.vx) / max(h, 0.001), -8500, 8500)
        if self.missing:
            accel = 0
        self.vx = velocity
        # Track the grip's travel, even when the pendulum swings back. The
        # gaze leads the heavier head. Filter tiny pointer movements at rest.
        speed = max(0, abs(velocity) - 18)
        direction = self.sign if velocity > 0 else -self.sign
        target_gaze = direction * tanh(speed / 155) * amount
        self.gaze += (target_gaze - self.gaze) * (1 - exp(-h / 0.055))
        self.head_turn += (self.gaze - self.head_turn) * (1 - exp(-h / 0.095))
        # A moving pivot drives the damped pendulum. Velocity survives direction changes.
        self.omega += h * (
            -(FREQUENCY**2) * sin(self.angle)
            - 0.90 * FREQUENCY * self.omega
            - self.sign * accel * amount / 83
        )
        self.angle += h * self.omega
        if abs(self.angle) > LIMIT:
            self.angle = clamp(self.angle, -LIMIT, LIMIT)
            self.omega = 0.0
        # The short forelegs catch up first. The hind feet keep moving through a reversal.
        self.fore, self.fore_speed = limb_swing(self.fore, self.fore_speed, self.angle, 21, h)
        self.hind, self.hind_speed = limb_swing(self.hind, self.hind_speed, self.angle, 14, h)
        # Carry the tip's velocity through a reversal, after the feet have turned.
        target_curl = LIMIT * tanh(7.7 * self.hind)
        self.tail, self.tail_speed = limb_swing(
            self.tail, self.tail_speed, target_curl, 14, h, damping=0.75
        )
        # Fade the resting hook back in slowly so it cannot tug the tip to one
        # side on every crossing of the vertical.
        activity = ease(abs(self.hind) / radians(5.5))
        decay = 0.06 if activity > self.tail_weight else 0.29
        self.tail_weight += (activity - self.tail_weight) * (1 - exp(-h / decay))
        hanging = hanging_pose(
            self.clock,
            self.angle,
            self.hind,
            self.tail,
            self.height,
            fore_angle=self.fore,
            tail_weight=self.tail_weight,
            head_turn=self.head_turn,
            gaze=self.gaze,
        )
        cat.lift_pose = blend_pose(self.original, hanging, amount)
        self.history.append((self.clock, cat.x, cat.y))
        while len(self.history) > 2 and self.clock - self.history[1][0] >= 0.10:
            self.history.popleft()

    def _drop(self, cat, h, area):
        if self.drop_pose is None:
            self.drop_pose = cat.lift_pose
        self.vy = max(-420 if self.safe else -950, self.vy - h * GRAVITY * (0.52 if self.safe else 1))
        self.height = max(0, self.height + h * self.vy)
        cat.place(cat.x + self.vx * h, self.floor + self.height, area)
        self.height = max(0, cat.y - self.floor)
        # Unfold toward a planted stance before impact. For low releases finish on the spot.
        progress = 1 - self.height / max(self.drop_height, 1)
        prepare = ease(progress) * ease(self.age / 0.15)
        cat.lift_pose = blend_pose(self.drop_pose, landing_pose(), prepare)
        if self.height <= 0:
            self.phase = "land"
            self.age = 0.0
            self.angle = self.omega = 0.0
            self.depth = 2 + 7 * clamp(-self.vy / 900, 0, 1)
            self.contact = cat.lift_pose
            self.rest = pose(Cat(0, 0, right=cat.right))
            self.full_landing = ease((self.rise / self.extend - 0.1) / 0.9)

    def _settle(self, cat, area):
        cat.place(cat.x, self.floor, area)
        t = self.age
        bend = self.depth * pulse(t, 0, 0.095, 0.11, 0.32)
        stance = blend_pose(
            self.rest, landing_pose(bend, 12 * pulse(t, 0.03, 0.17, 0.21, 0.40)), self.full_landing
        )
        p = blend_pose(self.contact, stance, ease(t / 0.095))
        cat.lift_pose = blend_pose(p, self.rest, ease((t - 0.32) / (RECOVERY - 0.32)))
        if t >= RECOVERY:
            cat.act("sit")
            cat.gaze_x = cat.gaze_y = 0.0
            self.phase = self.source = None
