"""GestureCat animation and hit testing, in macOS screen points."""
import math
import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from cat_greeting import Greeting

if TYPE_CHECKING:
    from cat_motion import Pose

SIZE = 96
WIDTH = 120  # wider stance, with the original 96-point sprite centered
HEADROOM = 36
WALK_FRAMES = 12
STRIDE = WALK_FRAMES * 6  # V3 advances four sprite pixels per key pose
WALK_SPEED = 48
STANCE = .58
HUNT_TIMES = {"stalk": 0.65, "spring": 0.46, "catch": 1.26, "search": 1.05}
POSES = set(HUNT_TIMES) | {"walk", "sit", "watch", "probe", "pounce", "pet", "jump"}
TAKEOFF, FLIGHT = .72, .66


def paw(phase):
    """Forward offset and lift. A planted paw travels back exactly as fast as the body."""
    phase %= 1
    offset = STRIDE * (STANCE / 2 - phase)
    if phase < STANCE:
        return offset, 0
    swing = (phase - STANCE) / (1 - STANCE)
    # Ease in and out of the swing without sliding at take-off or touchdown.
    offset += STRIDE * (swing - math.sin(math.tau * swing) / math.tau)
    return offset, 7 * math.sin(math.pi * swing) ** 2


DURATION = {**HUNT_TIMES, "sit": 4, "walk": 7, "pet": 1.5,
            "watch": 3.6, "probe": 3.1, "pounce": 2.7, "jump": 2.45}


@dataclass
class Cat:
    x: float
    y: float
    state: str = "sit"
    elapsed: float = 0
    right: bool = False
    target: tuple = (0, 0)
    roaming: bool = True
    phase: float = 0
    gaze_x: float = 0
    gaze_y: float = 0
    focused: bool = False
    walks: int = 0
    last_state: str = ""
    jump_height: float = 0
    last_walk_phase: float = 0
    pet_zone: str = "head"
    walking_away: bool = False
    lift_pose: "Pose | None" = None
    greeting: Greeting = field(default_factory=Greeting)

    @property
    def mirrored(self):
        return not self.right

    def facing_x(self, x):
        """Mirror between window-local and right-facing pose coordinates."""
        return WIDTH - x if self.mirrored else x

    def contains(self, x, y):
        margin = 0 if self.state in ("walk", "probe", "pounce", "jump", *HUNT_TIMES) else (WIDTH-SIZE)/2
        return (self.x + margin <= x < self.x + WIDTH - margin
                and self.display_y <= y < self.display_y + SIZE)

    @property
    def display_y(self):
        if self.state == "spring":
            u = self.elapsed / HUNT_TIMES["spring"]
            return self.y + self.jump_height * max(0, 4*u*(1-u))
        if self.state != "jump":
            return self.y
        u = (self.elapsed - TAKEOFF) / FLIGHT
        return self.y + self.jump_height * max(0, 4*u*(1-u))

    def place(self, x, y, bounds):
        left, bottom, width, height = bounds
        self.x = max(left, min(x, left + width - WIDTH))
        self.y = max(bottom, min(y, bottom + height - SIZE - HEADROOM))
        self.jump_height = max(0, min(128, bottom + height - SIZE - HEADROOM - self.y))

    def act(self, state):
        self.greeting.clear()
        self.lift_pose = None
        self.pet_zone = "head"
        self.walking_away = False
        if self.state == "walk":
            self.last_walk_phase = self.phase
        self.last_state = self.state
        self.state, self.elapsed = state, 0
        self.phase = 0

    def look_at(self, point, dt, *, tracking=False):
        """Ease the gaze toward nearby targets and relax when they leave."""
        dx = point[0] - self.x - WIDTH/2
        dy = point[1] - self.display_y - SIZE/2
        self.focused = tracking or dx*dx + dy*dy < 210**2
        rate = 1 - math.exp(-8 * dt)
        x = math.tanh(dx / 55) if self.focused else 0
        y = math.tanh(dy / 60) if self.focused else 0
        self.gaze_x += rate * (x - self.gaze_x)
        self.gaze_y += rate * (y - self.gaze_y)

    def wander(self, bounds):
        left, bottom, width, height = bounds
        right = left + width - WIDTH
        # Side-view artwork reads as sliding when travelling almost vertically.
        direction = random.choice((-1, 1))
        if self.x - left < SIZE:
            direction = 1
        if right - self.x < SIZE:
            direction = -1
        tx = min(right, max(left, self.x + direction * random.uniform(132, 270)))
        ty = self.y + abs(tx - self.x) * random.uniform(-.13, .13)
        self.target = tx, max(bottom, min(ty, bottom + height - SIZE - HEADROOM))
        self.act("walk")

    def tick(self, dt, bounds, hover=False):
        self.elapsed += dt
        if self.state == "walk" and not self.walking_away and (hover or not self.roaming):
            self.act("sit")
        if self.elapsed >= DURATION[self.state]:
            if self.greeting.engaged:
                # Loop idle breathing and blinks without rearming the pointer.
                self.elapsed %= DURATION[self.state]
                self.last_state, self.state = self.state, "sit"
            elif self.pet_zone == "annoyed":
                left = bounds[0]
                right = left + bounds[2] - WIDTH
                direction = 1 if self.right else -1
                if (right-self.x if self.right else self.x-left) < STRIDE:
                    direction *= -1
                self.target = max(left, min(right, self.x + direction * 125)), self.y
                self.act("walk")
                self.walking_away = True
            elif self.state == "sit" and self.roaming and not hover:
                self.wander(bounds)
                dt = 0
            else:
                self.act("sit")
        if self.state == "walk":
            dx, dy = self.target[0] - self.x, self.target[1] - self.y
            distance = math.hypot(dx, dy)
            self.right = dx > 0
            speed = min(WALK_SPEED, 18 + 240 * self.elapsed, math.sqrt(480 * distance))
            step = dt * speed
            if distance <= step:
                self.x, self.y = self.target
                if self.walking_away:
                    self.act("sit")
                    return
                self.walks += 1
                self.act(("sit", "probe", "watch")[self.walks % 3])
            else:
                old_x = self.x
                self.place(self.x + dx / distance * step, self.y + dy / distance * step, bounds)
                self.phase = (self.phase + abs(self.x - old_x) / STRIDE) % 1
                return
        self.place(self.x, self.y, bounds)


def hand_point(x, y, screen):
    """MediaPipe has a top-left origin. AppKit uses bottom-left."""
    left, bottom, width, height = screen
    return left + x * (width - 1), bottom + (1 - y) * (height - 1)
