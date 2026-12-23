"""Side-view animation rig. AppKit coordinates, facing right before mirroring."""

from dataclasses import dataclass
from math import cos, pi, sin, tau

from cat_greeting import CONTACT, FIVE, NUZZLE, RELEASE
from cat_model import FLIGHT, HUNT_TIMES, STRIDE, TAKEOFF, WALK_FRAMES


def mix(a, b, t):
    return a + (b - a) * t


def ease(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def pulse(t, start, peak, release, end):
    return ease((t - start) / (peak - start)) * (1 - ease((t - release) / (end - release)))


def between(a, b, t):
    return mix(a[0], b[0], t), mix(a[1], b[1], t)


@dataclass
class Pose:
    hip: tuple
    shoulder: tuple
    head: tuple
    tail: tuple
    legs: list
    look: float
    tilt: float
    blink: float
    ear: float
    sitting: float
    ball: tuple | None
    walk_step: float = 0
    walk_weight: float = 0
    dangling: float = 0
    highfive: float = 0
    sparkle: float = 0
    heart: float = 0


def tail_curve(hip, t, phase, sit, low, alert):
    """Cubic Bézier. Root follows the pelvis, the bend and tip lag behind."""
    x, y = hip
    root = x - 6, y + 4
    wave = tau * phase
    upright = (
        (x - 16 + 2 * sin(wave), y + 15),
        (x - 17 + 5 * sin(wave - 0.6), y + 29),
        (x - 14 + 7 * sin(wave - 1.3) + 3 * sin(3 * t), y + 39 + 2 * cos(wave)),
    )
    trailing = ((x - 13, y + 2), (x - 21, y - 9 + 4 * sin(4 * t)), (6, y - 7 + 9 * sin(4 * t - 0.9)))
    # Lift slowly, tap down a little faster, then rest on the paw line.
    beat = t % 4
    tap = (
        pulse(beat, 0.16, 0.46, 0.50, 0.69)
        + 0.38 * pulse(beat, 0.71, 0.84, 0.86, 0.98)
        + 0.76 * pulse(beat, 2.17, 2.54, 2.59, 2.78)
    )
    resting = ((x - 14, 8.2), (20, 9.6 - 3 * tap), (8 + 3 * tap, 6.7 + (7.5 + 2 * alert) * tap))
    return (root,) + tuple(
        between(between(a, b, low), c, sit) for a, b, c in zip(upright, trailing, resting)
    )


# One cycle of the approved V3 side walk. Coordinates are in screen points.
# The far pair of legs follows the same tracks, half a cycle later.
_TAIL = (
    (22, 81),
    (21, 81),
    (19, 81),
    (17, 82),
    (14, 83),
    (12, 85),
    (12, 86),
    (12, 87),
    (12, 87),
    (13, 86),
    (15, 85),
    (19, 83),
)
_FRONT_X = (99, 93, 87, 81, 75, 69, 63, 57, 58, 68, 83, 95)
_FRONT_LIFT = (0, 0, 0, 0, 0, 0, 0, 2, 6, 8, 6, 2)
_WRIST_X = (92, 88, 84, 80, 75, 71, 66, 64, 68, 76, 82, 89)
_FOLD = (0, 0, 0, 0, 0, 0, 0, 1, 4, 5, 2, 0)


def track(samples, step):
    """Interpolate through the wrap from pose 12 to pose 1."""
    i = int(step)
    return mix(samples[i % WALK_FRAMES], samples[(i + 1) % WALK_FRAMES], step - i)


# In the side walk at 48.04–48.71 s the toes stay put while the hock
# opens. The other rear leg repeats this motion half a stride later.
HIND_RELEASE = 5.5
HIND_LAND = 10.0


def hind_leg(hip, step):
    k = step % WALK_FRAMES
    # One ground contact spans the 12 -> 0 seam. On the return, add a full
    # stride with zero correction velocity at both ends of the swing.
    swing = (k - HIND_RELEASE) / (HIND_LAND - HIND_RELEASE)
    x = 39 - STRIDE * (k / WALK_FRAMES - ease(swing))
    rise = 7.5 * pulse(k, HIND_RELEASE, 7.3, 7.65, HIND_LAND)
    dx = x - hip[0]
    # Open the thigh and ankle in sequence. After release the knee leads
    # the low, trailing paw forward, then the hock folds underneath it.
    drive = pulse(k, 3.45, HIND_RELEASE, 5.85, 7.6)
    fold = pulse(k, 5.8, 7.1, 7.45, 9.7)
    knee = (
        hip[0] + 2.7 + 0.5 * dx - 1.8 * drive + 6.0 * fold,
        29.8 + 0.61 * rise + 0.4 * (hip[1] - 42) - 2.5 * drive,
    )
    bend = max(0, 1 - abs(dx - 5) / 10) ** 2 * max(0, 1 - rise / 4)
    hock = (
        x - 4.2 + max(0, -dx) * 0.21 - 2.7 * bend + 8.0 * drive + 2.5 * fold,
        16.3 + 0.96 * rise + 0.03 * abs(dx) + 2.5 * drive + 1.5 * fold,
    )
    return hip, knee, hock, (x, 9 + rise), (x + 4.5, 9 + rise)


def walking_legs(a, b, step):
    for k in (step + WALK_FRAMES / 2, step):
        yield hind_leg(a, k)

        x, rise = track(_FRONT_X, k), track(_FRONT_LIFT, k)
        fold = track(_FOLD, k)
        elbow = (b[0] - 2 + 0.39 * (x - 76), 26 + rise * 0.55)
        wrist = (track(_WRIST_X, k), 15 + rise * 0.72 + fold)
        yield (b, elbow, wrist, (x, 9 + rise), (x + 4 - fold, 9 + rise + fold * 0.48))


def walk_pose(phase, blink, ear):
    phase %= 1
    step = phase * WALK_FRAMES
    w = tau * phase
    # The hip settles under load and rises into push-off. Keep the head level.
    support = (step - HIND_RELEASE + 2.0) % (WALK_FRAMES / 2)
    push = pulse(support, 0, 2.35, 2.5, 6)
    a = (34 + 0.6 * cos(2 * w) + 0.85 * push, 40.9 + 2.2 * push)
    b = (76 + 0.9 * sin(2 * w + 0.7), 41 + 1.4 * cos(2 * w + 0.9))
    head = (86 + 0.65 * sin(2 * w + 0.5), 53.2 + 0.94 * cos(2 * w + 1.06))
    i = int(step)
    tx, ty = between(_TAIL[i], _TAIL[(i + 1) % WALK_FRAMES], step - i)
    tail = (
        (a[0] - 6, a[1] + 5),
        (20 + 1.6 * cos(w), 65),
        (tx - 5 - 4 * cos(w), ty - 2 + 3 * cos(w)),
        (tx, ty),
    )
    return Pose(a, b, head, tail, list(walking_legs(a, b, step)), 1, 0, blink, ear, 0, None, step, 1)


def blend_walk(p, walk, amount):
    """Move the joints together when rising or settling from the actual last stride."""
    if amount >= 1:
        return walk

    def blend(a, b):
        return between(a, b, amount)

    def chain(a, b):
        return tuple(blend(x, y) for x, y in zip(a, b))

    return Pose(
        blend(p.hip, walk.hip),
        blend(p.shoulder, walk.shoulder),
        blend(p.head, walk.head),
        chain(p.tail, walk.tail),
        [chain(a, b) for a, b in zip(p.legs, walk.legs)],
        mix(p.look, 1, amount),
        mix(p.tilt, 0, amount),
        p.blink,
        p.ear,
        p.sitting * (1 - amount),
        p.ball,
        walk.walk_step,
        amount,
    )


def leg(front, near, anchor, sit, reach, leap, air):
    """Resting position and reaching motions outside the walk cycle."""
    stride = 1 if near else -4
    x, y = anchor
    if front:
        px = mix(76 + stride, 76 if near else 66, sit)
        px += (28 if near else 5) * reach + 2 * leap
        py = 9 + (9 if near else 0) * air
        elbow_x = mix(x - 4 + stride * 0.33 + 7 * reach, mix(x, px, 0.4) - 1.5, sit)
        elbow = (elbow_x, mix(y, py, 0.42))
        wrist = (mix(x, px, 0.8), py + 4 + 2 * air)
    else:
        px = mix(32 + stride, 53 if near else 43, sit) - 6 * leap
        py = 9 + 5 * air * leap
        elbow = (x + 7 + stride * 0.3, mix(y, py, 0.37))
        wrist = (mix(x, px, 0.72) - 5 - 5 * sit, py + 6 - 4 * sit)
    return (anchor, elbow, wrist, (px, py), (px + 4, py))


def greet(p, gesture):
    """Animate a seated greeting. All targets are in the unmirrored sprite."""
    x, y = gesture.target
    t = gesture.age
    live = 1 - ease(gesture.release / RELEASE)
    if gesture.phase == "highfive":
        # Settle onto the far foreleg, fold the wrist, then offer the pad.
        weight = live * pulse(t, 0, 0.24, 0.66, FIVE)
        reach = live * pulse(t, 0.10, 0.43, 0.61, 0.96)
        tuck = live * (pulse(t, 0.07, 0.22, 0.24, 0.43) + 0.65 * pulse(t, 0.61, 0.74, 0.76, 0.96))
        p.head = between(p.head, (70, 58 + 0.14 * (y - 30)), weight)
        p.shoulder = between(p.shoulder, (65 + 0.26 * (x - 96), 44), weight)
        p.tilt = mix(p.tilt, -0.9, weight)
        p.look = mix(p.look, 1, weight)
        p.blink = mix(p.blink, 0.65 * pulse(t, 0.45, 0.51, 0.56, 0.7), weight)
        p.ear = mix(p.ear, 0.6 * tuck, weight)
        root, elbow, wrist, foot, _ = leg(True, True, p.shoulder, 1, 0, 0, 0)
        elbow = between(elbow, (70 + 0.45 * (x - 96), 25 + 0.25 * (y - 30)), reach)
        # Touch the edge of the camera marker or the tip of the mouse arrow.
        offset = 10 if gesture.finger else 6
        fx, fy = between(foot, (x - offset, y - 1), reach)
        foot = fx + 2 * tuck, fy + 7 * tuck
        wrist = between(wrist, (foot[0] - 5, foot[1] - 3), max(reach, tuck))
        p.legs[3] = (root, elbow, wrist, foot, (foot[0] + 5, foot[1] + reach))
        p.highfive = reach
        if gesture.aligned and not gesture.release and not gesture.missing and CONTACT <= t < 0.64:
            p.sparkle = (t - 0.41) / 0.23
    else:
        rub = gesture.phase == "nuzzle"
        weight = live * (1 - ease((t - 0.94) / (NUZZLE - 0.94)) if rub else ease(t / 0.35))
        # Two quick nose movements, then slide the cheek under the fingertip.
        sniff = 0 if rub else pulse(t, 0.30, 0.42, 0.47, 0.60) + pulse(t, 0.64, 0.76, 0.81, 0.97)
        dip = pulse(t, 0, 0.32, 0.38, 0.72) if rub else 0
        sweep = ease(t / 0.70) if rub else 0
        # Keep the pink dot outside the eye, including at the top of the target.
        hx = x - 17.5 + 2.75 * sniff - 1.5 * sweep
        hy = min(67, y + 7 + 1.5 * sniff - 12 * dip)
        p.head = between(p.head, (hx, hy), weight)
        p.shoulder = between(p.shoulder, (68 + 0.62 * (hx - 72), 45 + 0.54 * (hy - 62)), weight)
        p.tilt = mix(p.tilt, -0.5 * dip + 0.9 * sweep, weight)
        p.look = mix(p.look, 1 - 0.85 * sweep, weight)
        p.blink = mix(p.blink, ease(t / 0.23) if rub else 0.31 * sniff, weight)
        p.ear = mix(p.ear, 0.44 * sniff + 0.8 * dip + 0.2 * sweep, weight)
        p.legs[3] = leg(True, True, p.shoulder, 1, 0, 0, 0)
        curl = live * (pulse(t, 0, 0.62, 0.88, NUZZLE) if rub else 0)
        flick = 0.25 * weight + 0.75 * curl
        tail = (p.tail[0], (17, 10), (-2, 61), (21 + 2 * sin(t * 5), 49))
        p.tail = tuple(between(a, b, flick) for a, b in zip(p.tail, tail))
        if rub and not gesture.release and 0.18 < t < 1.16:
            p.heart = (t - 0.18) / 0.98
    p.legs[1] = leg(True, False, p.shoulder, 1, 0, 0, 0)
    return p


def jump_pose(t):
    """Compress, extend, tuck, catch the landing with forelegs, then recover."""
    u = (t - TAKEOFF) / FLIGHT
    coil = pulse(t, 0.29, 0.62, 0.63, 0.76)
    launch = pulse(u, -0.15, 0.05, 0.13, 0.56)
    tuck = pulse(u, 0.10, 0.46, 0.58, 0.95)
    land = pulse(u, 0.53, 0.88, 1, 1.17)
    cushion = pulse(u, 1, 1.16, 1.25, 1.82)
    sit = 1 - pulse(u, -0.17, 0.05, 1.45, 2.45)
    hip = (48 - 6 * coil - 4 * launch, 22 - 4 * coil + 4 * launch + 13 * tuck + 20 * land + 2 * cushion)
    shoulder = (
        68 + 4 * coil + 4 * land,
        45 - 13 * coil + 9 * launch - 4 * tuck - 10 * land - 18 * cushion,
    )
    head = (
        71 + 14 * coil + 18 * land + 14 * cushion,
        65 - 18 * coil + 2 * launch - 7 * tuck - 19 * land - 26 * cushion,
    )
    legs = []
    for near in (False, True):
        dx = 0 if near else -7
        hind = (52 + dx - 19 * launch + 10 * tuck - 9 * land, 9 + 13 * tuck + 6 * land)
        front = (74 + dx + 20 * launch + 9 * tuck + 8 * land + 6 * coil, 9 + 49 * launch + 18 * tuck)
        legs.append(
            (hip, (hip[0] + 9, hip[1] - 3), (hind[0] - 7, hind[1] + 3), hind, (hind[0] + 4, hind[1]))
        )
        legs.append(
            (
                shoulder,
                between(shoulder, front, 0.43),
                (front[0] - 2, front[1] + 4 - 6 * launch),
                front,
                (front[0] + 3, front[1] + 3 * launch),
            )
        )
    tail = tail_curve(hip, t, 0, sit, 1, 0)
    # Tail trails on takeoff and counterbalances the forward landing.
    trailing = ((29, hip[1] - 2), (19, 14 + 32 * land), (9, 7 + 49 * land))
    tail = (tail[0],) + tuple(between(a, b, 1 - sit) for a, b in zip(tail[1:], trailing))
    return Pose(
        hip,
        shoulder,
        head,
        tail,
        legs,
        0.47 + 0.35 * land,
        0.83 - 1.32 * land - 1.15 * cushion,
        0.65 * cushion,
        cushion,
        sit,
        None,
    )


def hunt_pose(cat):
    """Load the hindquarters, reach with both paws, then pin or look around."""
    t, state = cat.elapsed, cat.state
    u = min(1, t/HUNT_TIMES[state])
    wiggle = kick = airborne = scan = blink = 0
    gx = cat.gaze_x * (1 if cat.right else -1)
    gy = cat.gaze_y
    if state == "stalk":
        sit = 1-ease(u/.43)
        wiggle = sin(t*26)*pulse(u,.12,.38,.84,1)
        coil = ease((u-.72)/.28)
        hip = between((48,20),(34+3.5*wiggle,39+2*wiggle-8*coil),1-sit)
        shoulder = between((68,45),(65-3*coil,25-3*coil),1-sit)
        head = between((71,62),(78+4*gx-3*coil,35+5*gy-3*coil),1-sit)
        front = (76+9*(1-sit),9)
        rear = (53-15*(1-sit),9)
    elif state == "spring":
        sit = 0
        airborne = 4*u*(1-u)
        reach = ease(u/.52)
        hip = (34-5*airborne,31+13*airborne)
        shoulder = (62+14*reach,22+20*airborne+3*reach)
        head = (79+9*reach,32+19*airborne+5*reach)
        front = (85+18*reach,9+12*airborne)
        rear = (38-15*airborne,9+11*airborne)
    elif state == "catch":
        sit = ease((u-.73)/.27)
        hold = pulse(u,0,.24,.71,.96)
        kick = sin(2*pi*3*u)*hold
        blink = pulse(u,.37,.48,.58,.71)
        hip = between((34+9*hold,31-7*hold+kick*2),(48,20),sit)
        shoulder = between((76-6*hold,25-4*hold),(68,45),sit)
        head = between((88-10*hold,37-4*hold),(71,62),sit)
        front = (103-19*hold-27*sit,9+5*hold)
        rear = (38+30*hold+10*kick+15*sit,9+5*hold)
    else:
        sit = ease(u/.55)
        scan = sin(2*pi*u)*pulse(u,0,.25,.78,1)
        hip = between((34,31),(48,20),sit)
        shoulder = between((76,25),(68,45),sit)
        head = between((88,37),(71+6*scan,62+4*gy),sit)
        front = (103-27*sit,9)
        rear = (38+15*sit,9)
    legs = []
    for near in (False, True):
        hind = rear if near else (rear[0]-8-15*kick,rear[1])
        paw = front if near else (front[0]-8,front[1]+4*airborne)
        legs.append((hip,(hip[0]+8,hip[1]-4),(hind[0]-6,hind[1]+5),hind,(hind[0]+4,hind[1])))
        legs.append((shoulder,between(shoulder,paw,.46),(paw[0]-4,paw[1]+5),paw,(paw[0]+3,paw[1])))
    tail = tail_curve(hip,t,0,sit,1,0)
    tip = (10+3*wiggle, max(10,hip[1]-6+5*sin(12*t)+6*wiggle))
    tail = (tail[0],tail[1],between((12,tip[1]-6),tail[2],sit),between(tip,tail[-1],sit))
    look = 1-sit+sit*(.65*gx+scan)
    return Pose(hip,shoulder,head,tail,legs,look,gy*.45,blink,.4*(1-sit),sit,None)


def blend_pose(a, b, u):
    """Interpolate all lift joints in local, unmirrored screen coordinates."""

    def chain(left, right):
        return tuple(between(i, j, u) for i, j in zip(left, right))

    return Pose(
        between(a.hip, b.hip, u),
        between(a.shoulder, b.shoulder, u),
        between(a.head, b.head, u),
        chain(a.tail, b.tail),
        [chain(i, j) for i, j in zip(a.legs, b.legs)],
        mix(a.look, b.look, u),
        mix(a.tilt, b.tilt, u),
        mix(a.blink, b.blink, u),
        mix(a.ear, b.ear, u),
        mix(a.sitting, b.sitting, u),
        None,
        dangling=mix(a.dangling, b.dangling, u),
    )


def paddle(t, near):
    """One hind paw folds toward the belly, flicks out and then relaxes."""
    # Short, unequal flurries separated by a long loose hang. Alternate the lead foot.
    beats = (1.03, 1.66, 5.47) if near else (1.35, 5.12)
    u = t % 8.9
    fold = thrust = 0.0
    for beat in beats:
        phase = u - beat
        strength = 0.7 if beat == 1.66 else 1.0
        fold += strength * pulse(phase, 0, 0.17, 0.21, 0.33)
        thrust += strength * pulse(phase, 0.21, 0.34, 0.37, 0.59)
    return fold, thrust


def hanging_tail(hip, t, drift, lag, free, weight):
    """The tail hangs behind both legs, with room for the tip to lag and flick."""
    x, y = hip
    u = t % 8.9
    flick = (
        pulse(u, 0.27, 0.57, 0.61, 1.08)
        - 0.78 * pulse(u, 0.68, 1.10, 1.13, 1.61)
        - 0.82 * pulse(u, 3.42, 3.81, 3.91, 4.25)
        + pulse(u, 3.91, 4.29, 4.35, 4.94)
        + 0.76 * pulse(u, 6.24, 6.67, 6.71, 7.12)
        - pulse(u, 6.79, 7.12, 7.17, 7.65)
    )
    # Pass through the gap at the ankles, then sweep sideways below the paws.
    # Bending lifts the tip along an arc, without moving the base of the tail.
    # While swinging, the curl is signed and centred on the stem. The idle
    # hook and small flicks return only as the movement settles.
    idle = 13 + 4.5 * flick
    bend = mix(idle, 48 * sin(lag), weight) * free
    lift = 0.021 * bend**2 + drift**2 / 65
    return (
        (x, y + 2),
        (x + 0.52 * drift, y - 10 - 8 * free),
        (x + 1.16 * drift - 0.24 * bend, y - 19 - 33 * free - 0.48 * abs(bend) + 0.48 * lift),
        (x + drift + bend, y - 25 - 29 * free + lift),
    )


def hanging_pose(
    t,
    angle=0,
    legs_angle=0,
    tail_angle=0,
    clearance=60,
    *,
    fore_angle=None,
    tail_weight=None,
    head_turn=0,
    gaze=0,
):
    """Fold the head over the supported chest, leaving the wrists loose."""
    shoulder = (68, 83)
    # Leave a small curve through the back, even when the pivot is at rest.
    spine = angle - 0.13
    x, y = hip = (68 + 41 * sin(spine), 83 - 41 * cos(spine))
    # Keep the chin tucked and slide the head in an arc across the shoulders.
    head = (
        shoulder[0] + 6.8 * head_turn - 1.5 * sin(angle),
        74 + 0.9 * sin(3 * t) - 1.2 * sin(1.8 * t) - 1.15 * head_turn**2,
    )
    free = ease(clearance / 24)
    if fore_angle is None:
        fore_angle = legs_angle
    # Thighs move less than the shins. Lift the feet along the swing arc.
    thigh = 0.55 * legs_angle * free
    shin = legs_angle * free
    knee_dx = 10 * sin(thigh)
    spread = 11.5 + 0.85 * abs(sin(shin))
    dx = knee_dx + 18 * sin(shin)
    lift = 10 * (1 - cos(thigh)) + 18 * (1 - cos(shin))
    slack = 4.4 + 0.65 * sin(3.2 * t)
    centre = shoulder[0] + 1 + 6 * sin(angle)
    sway = 16 * sin(fore_angle)
    py = 46 + sin(3 * t) + 16 * (1 - cos(fore_angle))
    legs = []
    for near in (False, True):
        side = 1 if near else -1
        fold, thrust = (v * free for v in paddle(t, near))
        fy = 9 + free * (y - 42 + slack) * (1 - thrust) + 11 * fold + lift
        fx = x + side * (spread + 7 * thrust + 3 * fold) + dx
        knee = (x + side * (spread + 4 * fold + 2 * thrust) + knee_dx, y - 10 * cos(thigh) + 5 * fold)
        hock = (fx + side * (3 * fold - 3 * thrust) - 7 * sin(shin), fy + 10 * cos(shin) - 3 * fold)
        rear = ((x + spread * side, y), knee, hock, (fx, fy), (fx - side * 2, fy + 3 * fold))
        # The cheeks hide the shoulders. The two relaxed wrists share one axis of sway.
        wrist = centre + 10.5 * side + sway
        front = (
            (centre + side * 5, 82),
            (centre + side * 10.5, 67),
            (wrist, py + 5),
            (wrist - 1.5 * side, py),
            (wrist - 5 * side, py - 1.5),
        )
        legs.extend((rear, front))
    if tail_weight is None:
        tail_weight = ease(abs(tail_angle) / 0.14)
    tail = hanging_tail(hip, t, dx, tail_angle, free, tail_weight)
    return Pose(
        hip,
        shoulder,
        head,
        tail,
        legs,
        gaze,
        -1.0,
        pulse(t % 3.4, 1, 1.09, 1.16, 1.3),
        0.6,
        0,
        None,
        dangling=1,
    )


def landing_pose(depth=0, tail_delay=0):
    """The four paw centres stay planted as elbows and hocks flex."""
    hip, shoulder = (37, 40 - 0.85 * depth), (76, 39 - depth)
    head = (86, 50 - depth)
    legs = []
    for near in (False, True):
        hx, fx = (41, 86) if near else (27, 70)
        rear = (hip, (hx + 7 + 0.55 * depth, 26 - 0.65 * depth), (hx - 5, 15), (hx, 9), (hx + 4, 9))
        front = (
            shoulder,
            (fx - 6 - 0.65 * depth, 25 - 0.46 * depth),
            (fx - 1, 14),
            (fx, 9),
            (fx + 4, 9),
        )
        legs.extend((rear, front))
    tail = ((31, hip[1] + 3), (15, hip[1] + 5), (14, 60 - tail_delay), (9, 62 - tail_delay))
    return Pose(hip, shoulder, head, tail, legs, 0.72, -0.18, ease(depth / 8), depth / 12, 0, None)


def pose(cat):
    if cat.lift_pose is not None:
        return cat.lift_pose
    if cat.state in HUNT_TIMES:
        return hunt_pose(cat)
    t, state, phase = cat.elapsed, cat.state, cat.phase
    if state == "jump":
        return jump_pose(t)
    blink = pulse(t, 1.06, 1.16, 1.2, 1.31) + pulse(t, 3.29, 3.4, 3.44, 3.58)
    ear = pulse(t, 0.72, 0.8, 0.84, 0.98) + 0.8 * pulse(t, 2.38, 2.48, 2.55, 2.67)
    if state == "walk":
        walk = walk_pose(phase, blink, ear)
        if cat.last_state != "sit" or t >= 0.26:
            return walk
    sitting = float(state in ("sit", "watch", "pet", "walk"))
    lower = pulse(t, 0.14, 0.6, 1.62, 2.18) if state == "probe" else 0
    reach = air = leap = 0
    ball = None
    if state == "probe":
        # 00:59–01:02. Inspect, lift the near paw, tap, then sit up.
        air = pulse(t, 0.48, 0.78, 0.88, 1.08) + 0.66 * pulse(t, 1.16, 1.32, 1.39, 1.55)
        reach = 0.93 * pulse(t, 0.46, 0.85, 1.52, 1.94)
        sitting = ease((t - 1.77) / 0.73)
    if state == "pounce":
        # 00:37–00:41. Crouch first, spring forward, then follow the rolling ball.
        lower = pulse(t, 0.1, 0.52, 1.37, 1.94)
        leap = pulse(t, 0.51, 0.8, 0.82, 1.24)
        reach = 0.66 * pulse(t, 0.6, 0.9, 1.09, 1.48)
        air = pulse(t, 0.49, 0.68, 0.76, 0.92)
        roll = ease((t - 0.88) / 0.58)
        ball = (102 + 9 * roll, 11 + 6 * sin(roll * pi))
        sitting = ease((t - 1.86) / 0.75)
    if state in ("probe", "pounce") and cat.last_state in ("watch", "sit", "pet"):
        sitting = max(sitting, 1 - ease(t / 0.38))
    alert = pulse(t, 0.28, 0.78, 2.65, 3.46) if state == "watch" else 0
    breath = sin(3.3 * t)
    hip = between((33 + 4 * leap, 42 + 5 * air * leap - 4 * lower), (48, 20), sitting)
    shoulder = between(
        (74 - 8 * lower + 9 * leap, 39 - 12 * lower + 6 * air * leap),
        (68, 45 + breath + 3 * alert),
        sitting,
    )
    gx = cat.gaze_x * (1 if cat.right else -1)
    gy = cat.gaze_y
    look = mix(1, 0.14 + 0.82 * gx, sitting)
    tilt = mix(-0.18 - 0.64 * lower, gy * 0.6 + alert * 0.76, sitting)
    head = between(
        (96 - 18 * lower + 8 * leap + 2 * reach, 44 - 11 * lower + 6 * air * leap),
        (71 + 5 * gx, 62 + breath + 3 * gy + 4 * alert),
        sitting,
    )
    if state == "watch" and not cat.focused:
        look += 0.52 * alert * sin(t * 2.25)
    if state in ("probe", "pounce"):
        blink = 0
        if state == "pounce":
            tracking = pulse(t, 0.03, 0.32, 2.28, 2.68)
            look = mix(look, 0.8, sitting * tracking)
            tilt = mix(tilt, -0.55, sitting * tracking)
    zone = cat.pet_zone if state == "pet" else None
    if zone:
        amount = pulse(t, 0, 0.28, 0.98, 1.48)
        hx, hy = head
        if zone == "head":
            blink = pulse(t, 0.03, 0.22, 1.02, 1.44)
            head = hx + 2 * sin(5 * t) * amount, hy - 5 * amount
            ear = max(ear, amount)
            tilt -= 0.45 * amount
        elif zone == "chin":
            blink = amount
            head = hx + 4 * amount, hy + (5 + sin(9 * t)) * amount
            tilt += 1.3 * amount
            shoulder = shoulder[0], shoulder[1] + 4 * amount
        elif zone == "back":
            # Straighten the hind legs, then lift the tail behind the pelvis.
            sitting = 1 - amount
            hip = between(hip, (35, 47), amount)
            shoulder = between(shoulder, (70, 40), amount)
            head = between(head, (84, 49), amount)
            blink = amount
        elif zone in ("tail", "annoyed"):
            look = mix(look, -1, amount)
            head = hx - 12 * amount, hy + amount * (2 + 2 * sin(20 * t))
            ear = amount
            blink = 0
    tail = tail_curve(hip, t, phase, sitting, lower, alert)
    if zone in ("tail", "annoyed"):
        flick = amount * (0.68 + 0.32 * sin(14 * t))
        target = (tail[0], (24, 28), (10, 44), (21 + 8 * sin(12 * t), 58))
        tail = tuple(between(a, b, flick) for a, b in zip(tail, target))
    legs = [
        leg(front, near, shoulder if front else hip, sitting, reach, leap, air)
        for near in (False, True)
        for front in (False, True)
    ]
    p = Pose(hip, shoulder, head, tail, legs, look, tilt, blink, ear, sitting, ball)
    if cat.greeting.phase:
        return greet(p, cat.greeting)
    if state == "walk":
        return blend_walk(p, walk, ease(t / 0.26))
    if cat.last_state == "walk" and state in ("sit", "watch", "pet", "probe", "pounce"):
        duration = 0.49 if sitting else 0.2
        if t < duration:
            return blend_walk(p, walk_pose(cat.last_walk_phase, blink, ear), 1 - ease(t / duration))
    return p
