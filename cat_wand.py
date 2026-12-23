"""Interactive teaser. All coordinates are in AppKit screen points."""

from math import dist, exp, hypot, sin

from cat_model import HEADROOM, HUNT_TIMES, SIZE, STRIDE, WIDTH
from cat_motion import between, pose

MISS_LIMIT = 3
CHASE_LIMIT = 15.0
ANGRY_SECONDS = 1.6
RETREAT_DISTANCE = 170


def clamp(value, low, high):
    return max(low, min(high, value))


def paw_positions(cat):
    """Use the animated paw joints for both hit testing and the held toy."""
    p = pose(cat)
    return [
        (cat.x + (WIDTH - x if cat.mirrored else x), cat.display_y + y)
        for x, y in (p.legs[j][4] for j in (1, 3))
    ]


class Wand:
    def __init__(self):
        self.lure = None
        self.previous = None
        self.interest = 0
        self.idle = 0
        self.missing = 0
        self.sway = 0
        self.takeoff = None
        self.caught = False
        self.misses = 0
        self.chase_time = 0.0
        self.retreat_x = None
        self.finished = False

    def reset(self, cat):
        if cat.state != "sit":
            cat.act("sit")
        self.__init__()

    def track(self, point, dt, area):
        left, bottom, width, height = area
        # Hang the feather below the fingertip, with a slight elastic lag.
        target = (
            clamp(point[0], left + 22, left + width - 22),
            clamp(point[1] - 30, bottom + 24, bottom + height - 26),
        )
        old = self.lure or target
        self.lure = between(old, target, 1 - exp(-19 * dt))
        self.sway += (clamp((old[0] - self.lure[0]) / 10, -1, 1) - self.sway) * (1 - exp(-12 * dt))
        if self.previous is None:
            self.previous = self.lure
        movement = dist(self.previous, self.lure)
        # Count deliberate movement, ignoring jitter inside a six-point radius.
        self.interest = max(0, self.interest - dt * 0.44)
        if movement >= 6:
            self.interest = min(1, self.interest + min(0.14, movement / 65))
            self.previous = self.lure
            self.idle = 0
        else:
            self.idle += dt

    def launch(self, cat, area):
        x, y = self.lure
        self.takeoff = cat.x, cat.y
        # Commit once. Moving the feather after takeoff can produce a real miss.
        cat.place(x - (104 if cat.right else WIDTH - 104), y - 14, area)
        cat.target = cat.x, cat.y
        cat.place(*self.takeoff, area)
        ceiling = area[1] + area[3] - SIZE - HEADROOM
        cat.jump_height = max(0, min(34, ceiling - max(cat.y, cat.target[1])))
        cat.act("spring")

    def leap(self, cat, area):
        u = min(1, cat.elapsed / HUNT_TIMES["spring"])
        cat.place(*between(self.takeoff, cat.target, u), area)
        # place() also updates the available headroom for ordinary jumps.
        ceiling = area[1] + area[3] - SIZE - HEADROOM
        cat.jump_height = max(0, min(34, ceiling - max(self.takeoff[1], cat.target[1])))
        if u > 0.45 and self.lure and not self.caught:
            self.caught = any(dist(p, self.lure) <= 25 for p in paw_positions(cat))
        if u >= 1:
            if self.caught:
                self.misses = 0
                self.chase_time = 0.0
            else:
                self.misses += 1
            cat.act("catch" if self.caught else "search")
            self.interest = 0

    def is_angry(self, cat):
        return self.retreat_x is not None and not self.finished and cat.state == "sit"

    def give_up(self, cat, area):
        # Face the feather for the outburst, then pick an escape route just once.
        cat.act("sit")
        cat.right = self.lure[0] >= cat.x + WIDTH / 2
        cat.focused = False
        left = area[0]
        right = left + area[2] - WIDTH
        direction = -1 if cat.right else 1
        if (cat.x - left if cat.right else right - cat.x) < STRIDE:
            direction *= -1
        self.retreat_x = clamp(cat.x + direction * RETREAT_DISTANCE, left, right)

    def leave(self, cat, dt, area):
        if cat.state == "sit":
            # A quick head shake, followed by an indignant pause.
            cat.gaze_x = 0.8 * sin(27 * cat.elapsed) * max(0, 1 - cat.elapsed)
            cat.gaze_y = 0.2
            if cat.elapsed < ANGRY_SECONDS:
                return
            cat.gaze_x = cat.gaze_y = 0
            cat.right = self.retreat_x > cat.x
            cat.act("walk")
        dx = self.retreat_x - cat.x
        step = dt * min(94, 28 + 240 * cat.elapsed)
        old = cat.x
        cat.place(old + clamp(dx, -step, step), cat.y, area)
        cat.phase = (cat.phase + abs(cat.x - old) / STRIDE) % 1
        if abs(dx) <= step or cat.x == old:
            cat.act("sit")
            self.finished = True
            self.lure = None

    def tick(self, cat, dt, area, point):
        if self.finished:
            return
        if self.retreat_x is not None:
            # Losing the hand or moving the toy cannot cancel a walk-off.
            if point is not None:
                self.track(point, dt, area)
            else:
                self.lure = None
            cat.elapsed += dt
            self.leave(cat, dt, area)
            return
        if point is None:
            self.missing += dt
            if self.missing >= 0.22 and self.lure is not None:
                self.lure = self.previous = None
                self.caught = False
                self.interest = 0
                cat.act("sit")
        else:
            self.missing = 0
            if not self.caught:
                self.track(point, dt, area)
        cat.elapsed += dt
        if self.lure is None:
            cat.look_at((cat.x + WIDTH / 2, cat.y + SIZE / 2), dt)
            cat.focused = False
            return
        # Only time spent actively pursuing counts. Let a jump land before judging it.
        if point is not None and cat.state in ("walk", "stalk", "spring"):
            self.chase_time += dt
        exhausted = self.misses >= MISS_LIMIT or self.chase_time >= CHASE_LIMIT
        if (
            exhausted
            and cat.state not in ("spring", "catch")
            and (cat.state != "search" or cat.elapsed >= 0.45)
        ):
            self.give_up(cat, area)
            return
        cat.look_at(self.lure, dt, tracking=True)
        if cat.state == "spring":
            self.leap(cat, area)
        elif cat.state in ("catch", "search"):
            if cat.elapsed >= HUNT_TIMES[cat.state]:
                cat.act("sit")
                self.lure = self.previous = None
                self.caught = False
                self.interest = 0
                return
        elif cat.state == "stalk":
            dx = self.lure[0] - cat.x - WIDTH / 2
            if abs(dx) > 22:
                cat.right = dx > 0
            if abs(dx) > 210 or abs(self.lure[1] - cat.y - 33) > 140:
                cat.act("sit")
            elif cat.elapsed >= HUNT_TIMES["stalk"]:
                self.launch(cat, area)
        else:
            self.approach(cat, dt, area)
        if self.caught:
            self.lure = between(*paw_positions(cat), 0.5)
            self.sway = 0.45 * sin(20 * cat.elapsed)

    def approach(self, cat, dt, area):
        x, y = self.lure
        dx, dy = x - cat.x - WIDTH / 2, y - cat.y - 33
        if abs(dx) > 14:
            cat.right = dx > 0
        close = abs(dx) <= 164 and abs(dy) <= 106
        if close and self.interest >= 0.34 and self.idle < 0.5:
            cat.act("stalk")
            return
        if close:
            if cat.state != "sit":
                cat.act("sit")
            return
        if cat.state != "walk":
            cat.act("walk")
        travel = min(1, dt * min(225, 85 + 250 * cat.elapsed) / max(hypot(dx, dy), 1))
        old = cat.x, cat.y
        cat.place(cat.x + travel * dx, cat.y + travel * dy, area)
        cat.phase = (cat.phase + dist(old, (cat.x, cat.y)) / STRIDE) % 1
