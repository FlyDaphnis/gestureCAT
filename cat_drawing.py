"""Render the articulated cat into a small, nearest-neighbour pixel canvas."""

from itertools import pairwise
from math import ceil, hypot

import Quartz as Q

import cat_coats as coats
from cat_model import SIZE, WALK_FRAMES, WIDTH
from cat_motion import HIND_RELEASE, between, pose, track, walk_pose

INK = (34, 32, 52)
FUR = (50, 43, 40)
PLUM = (58, 38, 52)
UNDER = (43, 36, 38)
WARM = (63, 51, 50)
LIGHT = (75, 59, 59)
CREAM = (255, 242, 209)
TUXEDO = {
    INK: coats.INK,
    FUR: coats.BLACK,
    UNDER: coats.LOW,
    WARM: coats.SHEEN,
    LIGHT: coats.GLINT,
    PLUM: (48, 40, 57),
}
PIXEL = SIZE / 64
SUSPENDED = 0.55

# One cell per native pixel. The pad faces the viewer as the wrist turns out.
PAD = (
    "...###...",
    ".##fff##.",
    "#ffpfpff#",
    "#ffpfpff#",
    "#fpfffpf#",
    "#fffffff#",
    "#ffpppff#",
    "#fpppppf#",
    ".#fffff#.",
    "..#####..",
)
HEART = (".hh.hh.", "hwhhhhh", "hhhhhhh", ".hhhhh.", "..hhh..", "...h...")
STAR = ("..g..", "..g..", "ggwgg", "..g..", "..g..")
ACCENTS = {"h": (243, 83, 120), "w": CREAM, "g": (255, 195, 69)}


def tail_room(p):
    """Use spare headroom for the curl. Whole sprite pixels keep the pose aligned."""
    if not p or not p.dangling:
        return 0
    bottom = min(p.tail[-1][1], p.tail[-2][1])
    return max(0, min(21, 3 * ceil((7 - bottom) / 3)))


# Each cell is a single native canvas pixel, including the ears and chin.
HEAD = [
    "..###............###..",
    ".#hhw#..........#whh#.",
    ".#wffw#........#wffw#.",
    "#wfppfw#......#wfppw#.",
    "#wfpppf#......#fpppf#.",
    "#wfpPPpf######fpPSpf#.",
    "#ffpPSsfwwhhwwfsSSpf#.",
    "#ffpsffwwwwwwwwfffpf#.",
    "#ffsfwffffwwffffwfff#.",
    "#ffwwfffffffffffffff#.",
    "#fffffffffffffffffff#.",
    "#fffffffffffffffffff#.",
    "#fffffffffffffffffff#.",
    "#fffffffffffffffffff#.",
    "#fffffffWWffffffWWff#.",
    ".#ffffffWWffffffWWff#.",
    ".#ffffffWWffffffWWff#.",
    "#fffffffWWffffffWWfff#",
    "##ffwwffWWffffffWWff##",
    ".#ffwwffWWffffffWWff#.",
    ".#ffffffffffbbbfffff#.",
    "..#ffffffffffnfffff#..",
    "...#ffffffffffffff#...",
    "....##dffffffffdd#....",
    "......##ddddddd##.....",
    "........#######.......",
]
assert len(HEAD) == 26 and all(len(row) == 22 for row in HEAD)
SWATCH = {
    "#": INK,
    "f": FUR,
    "d": UNDER,
    "w": WARM,
    "h": LIGHT,
    "W": (255, 252, 247),
    "p": (242, 127, 137),
    "P": (228, 107, 120),
    "s": (122, 66, 76),
    "S": (196, 83, 109),
    "n": (196, 77, 139),
    "b": (226, 103, 148),
}

# A side-view paw spans only a few pixels. Define the weight-bearing edge
# explicitly, from the lowest scanline up. All offsets are relative to the
# moving paw, in sprite pixels. The last row meets the tapered wrist.
# Each tuple contains (left, right) inclusive. No separate circular toe cap.
PAWS = {
    "reach": [(0, 4), (-1, 5), (-2, 5), (-3, 3), (-4, 0)],
    "land": [(0, 4), (-1, 5), (-2, 5), (-2, 3), (-3, 1)],
    "bear": [(-1, 4), (-2, 5), (-2, 5), (-2, 3), (-2, 1)],
    "stance": [(-1, 3), (-2, 4), (-2, 4), (-2, 2), (-2, 1)],
    "rock": [(0, 3), (-1, 4), (-2, 4), (-2, 2), (-2, 1)],
    "push": [(1, 3), (0, 4), (0, 4), (0, 3), (0, 3)],
    "tip": [(2, 3), (1, 4), (1, 4), (1, 4), (1, 4)],
    "peel": [(2, 3), (1, 4), (1, 5), (2, 5), (2, 5)],
    "trail": [(1, 3), (0, 4), (0, 4), (0, 4), (0, 3)],
    "sweep": [(2, 4), (0, 5), (-2, 5), (-3, 2), (-4, 0)],
    "release": [(1, 3), (0, 4), (-1, 4), (-1, 3), (0, 3)],
    "curl": [(-1, 1), (-2, 2), (-1, 3), (0, 4), (1, 5)],
    "fold": [(0, 2), (-1, 3), (-2, 3), (-2, 4), (-1, 4)],
    "hang": [(0, 2), (-1, 3), (-1, 3), (-2, 2), (-2, 1)],
    # Bottom to top, measured from the wrist. Index 1 curls toward the right.
    "inward": [(1, 3), (0, 4), (-1, 4), (-2, 3), (-2, 2), (-2, 1)],
    "point": [(2, 3), (1, 4), (0, 4), (-2, 3), (-3, 1)],
}
# Start at forepaw contact. The opposite pair of limbs is six frames later.
FORE = (
    "reach",
    "land",
    "land",
    "bear",
    "bear",
    "stance",
    "rock",
    "release",
    "curl",
    "fold",
    "hang",
    "point",
)
REAR = (
    "reach",
    "land",
    "stance",
    "stance",
    "rock",
    "push",
    "peel",
    "trail",
    "sweep",
    "reach",
    "reach",
    "reach",
)
# Offset of the lowest digit from ground, in pixels.
FRONT_LIFT = (0, 0, 0, 0, 0, 0, 0, 1, 3, 4, 3, 1)


# The two white wedges slope down toward the nose. Keep the cheeks intact.
ANGRY_EYES = (
    "W..........W",
    "WW........WW",
    "WWWW....WWWW",
    ".WWW....WWW.",
)


def face_frame(height=6, *, angry=False, gaze=None, coat="black"):
    """Pre-render a native face. A suspended gaze runs from -2 to +2 pixels."""
    ctx = Q.CGBitmapContextCreate(
        None, 22, 26, 8, 88, Q.CGColorSpaceCreateDeviceRGB(), Q.kCGImageAlphaPremultipliedLast
    )
    lowered = gaze is not None
    markings = coats.tuxedo_face(HEAD, gaze) if coat == "tuxedo" else None
    for y, row in enumerate(HEAD):
        for x, key in enumerate(row):
            if key == ".":
                continue
            # Slide the eyes and nose across the face without flipping the
            # ears, highlights or outline when the gaze crosses the centre.
            sx = x
            if lowered:
                sx = x + 2 - gaze
                if key in "Wbn":
                    key = "f"
                if 15 <= y <= 22 and 7 <= sx <= 18:
                    key = HEAD[y - 1][sx]
            if angry:
                if key == "W":
                    key = "f"
                if 15 <= y < 19 and 7 <= x < 19 and ANGRY_EYES[y - 15][x - 7] == "W":
                    key = "W"
            elif key == "W" and not 17 + lowered - height // 2 <= y < 17 + lowered + height // 2:
                key = "f"
            if height == 0 and (
                (y == 17 + lowered and sx in (8, 9, 16, 17))
                or (y == 18 + lowered and sx in (7, 10, 15, 18))
            ):
                key = "W"
            # Use the same pixel mask for both coats, including glances and blinks.
            if markings is None:
                color = SWATCH[key]
            elif key == "W":
                color = coats.FACE["y" if height == 0 else "g"]
            else:
                color = coats.FACE[markings[y][x]]
            Q.CGContextSetRGBFillColor(ctx, *(v / 255 for v in color), 1)
            Q.CGContextFillRect(ctx, ((x, 25 - y), (1, 1)))
    return Q.CGBitmapContextCreateImage(ctx)


class Canvas:
    def __init__(self, height=SIZE, *, coat="black"):
        self.coat = coat
        self.tuxedo = coat == "tuxedo"
        self.palette = TUXEDO if self.tuxedo else {}
        self.height = height
        # 1.5 screen points per pixel. Aliasing is deliberate at the final scale.
        self.faces = [face_frame(h, coat=coat) for h in (6, 4, 2, 0)]
        self.lowered_faces = {
            gaze: [face_frame(h, gaze=gaze, coat=coat) for h in (6, 4, 2, 0)] for gaze in range(-2, 3)
        }
        self.angry_face = face_frame(angry=True, coat=coat)
        self.walk_frames = {}
        width = round(WIDTH / PIXEL)
        self.ctx = c = Q.CGBitmapContextCreate(
            None,
            width,
            round(height / PIXEL),
            8,
            width * 4,
            Q.CGColorSpaceCreateDeviceRGB(),
            Q.kCGImageAlphaPremultipliedLast,
        )
        Q.CGContextScaleCTM(c, 1 / PIXEL, 1 / PIXEL)
        Q.CGContextSetInterpolationQuality(c, Q.kCGInterpolationNone)
        Q.CGContextSetShouldAntialias(c, False)
        Q.CGContextSetLineCap(c, Q.kCGLineCapRound)
        Q.CGContextSetLineJoin(c, Q.kCGLineJoinRound)

    def fill(self, color):
        color = self.palette.get(color, color)
        Q.CGContextSetRGBFillColor(self.ctx, *(v / 255 for v in color), 1)

    def oval(self, color, center, rx, ry):
        self.fill(color)
        x, y = center
        Q.CGContextFillEllipseInRect(self.ctx, ((x - rx, y - ry), (rx * 2, ry * 2)))

    def path(self, points, color, width=0, curve=False):
        c = self.ctx
        Q.CGContextBeginPath(c)
        Q.CGContextMoveToPoint(c, *points[0])
        if curve:
            Q.CGContextAddCurveToPoint(c, *points[1], *points[2], *points[3])
        else:
            for p in points[1:]:
                Q.CGContextAddLineToPoint(c, *p)
        if width:
            color = self.palette.get(color, color)
            Q.CGContextSetRGBStrokeColor(c, *(v / 255 for v in color), 1)
            Q.CGContextSetLineWidth(c, width)
            Q.CGContextStrokePath(c)
        else:
            self.fill(color)
            Q.CGContextFillPath(c)

    def area(self, start, segments, color, border=0):
        ctx = self.ctx
        self.fill(color)
        Q.CGContextBeginPath(ctx)
        Q.CGContextMoveToPoint(ctx, *start)
        for curve in segments:
            Q.CGContextAddCurveToPoint(ctx, *curve)
        Q.CGContextClosePath(ctx)
        if border:
            color = self.palette.get(color, color)
            Q.CGContextSetRGBStrokeColor(ctx, *(v / 255 for v in color), 1)
            Q.CGContextSetLineWidth(ctx, 2 * border)
            Q.CGContextDrawPath(ctx, Q.kCGPathFillStroke)
        else:
            Q.CGContextFillPath(ctx)

    def core(self, p, color, border=0):
        a, b = p.hip, p.shoulder
        u, v = a[1] - 42, b[1] - 41
        m = (u + v) * 0.5
        self.area(
            (20, 40 + u),
            [
                (20, 51 + u, 24, 56 + u, 34, 56 + u),
                (44, 56 + u, 51, 53.5 + m, 63, 54 + m),
                (72, 54 + v, 79, 56 + v, 84, 54 + v),
                (91, 50 + v, 92, 42 + v, 89, 36 + v),
                (87, 30 + v, 83, 25.5 + v, 77, 24.8 + v),
                (70, 24 + v, 65, 25.8 + m, 59, 24 + m),
                (51, 22 + m, 42, 21.9 + u, 35, 24 + u),
                (24, 26 + u, 19.5, 29 + u, 20, 40 + u),
            ],
            color,
            border,
        )

    def sweep(self, pts, color, border):
        # Interpolate the contour width along each leg, from hip to ankle.
        for (x1, y1, r1), (x2, y2, r2) in pairwise(pts):
            count = int(max(abs(x1 - x2), abs(y1 - y2)) * 1.7) + 2
            for n in range(count + 1):
                t = n / count
                r = r1 + (r2 - r1) * t + border
                self.oval(color, (x1 + t * (x2 - x1), y1 + t * (y2 - y1)), r, r)

    def tail(self, points, width, inner_width, tone=FUR):
        """Narrow the last curl while keeping the original tail path and timing."""
        a, _, c, tip = points
        # Split the cubic so the unmodified stem and the taper share a tangent.
        t = 0.69
        ab, bc, cd = (between(p, q, t) for p, q in pairwise(points))
        abc, bcd = between(ab, bc, t), between(bc, cd, t)
        joint = between(abc, bcd, t)
        stem = (a, ab, abc, joint)
        # A short extension along the tangent replaces the former round cap.
        dx, dy = tip[0] - c[0], tip[1] - c[1]
        scale = 2.35 / max(hypot(dx, dy), 1)
        end = (tip[0] + dx * scale, tip[1] + dy * scale)
        mid = tuple((p + 3 * q + 3 * r + s) / 8 for p, q, r, s in zip(joint, bcd, cd, tip))
        for color, diameter, r1, r2 in ((INK, width, 3.0, 1.95), (tone, inner_width, 1.65, 0.72)):
            self.path(stem, color, diameter, curve=True)
            section = [(*joint, diameter / 2), (*mid, r1), (*tip, r2)]
            if color == INK:
                section.append((*end, 1.05))
            self.sweep(section, color, 0)
        self.oval(LIGHT, mid, 1.2, 1.2)

    def leg_plan(self, p, j):
        root, knee, hock, foot, toe = p.legs[j]
        front = j % 2
        x = int(round(foot[0] / PIXEL, 8))
        if p.walk_weight >= 0.5:
            step = p.walk_step + (WALK_FRAMES / 2 if j < 2 else 0)
            k = step % WALK_FRAMES
            frame = int(k + 0.5) % WALK_FRAMES
            if front:
                key = FORE[frame]
                rise = track(FRONT_LIFT, step) * p.walk_weight
            else:
                key = "tip" if HIND_RELEASE - 0.5 <= k < HIND_RELEASE else REAR[frame]
                rise = (foot[1] - 9) / PIXEL
        else:
            rise = (foot[1] - 9) / PIXEL
            key = "stance"
            if rise > 1 or p.dangling > SUSPENDED:
                key = "fold" if toe[1] > foot[1] + 1 else "hang"
            elif foot[0] - root[0] > 12:
                key = "reach"
        suspended = p.dangling > SUSPENDED
        if suspended:
            if front:
                key = "inward"
            x = round((hock if front else foot)[0] / PIXEL)
        rows = PAWS[key]
        if suspended and j >= 2:
            # Reflect the pixel cells about the wrist, including their width.
            rows = [(-right - 1, -left - 1) for left, right in rows]
        bottom = 3 + round(rise)
        # The narrowing wrist terminates at the top of the toe outline.
        left, right = rows[-1]
        wrist = ((x + (left + right + 1) * 0.5) * PIXEL, (bottom + len(rows) - 0.5) * PIXEL, 1.32)
        if suspended:
            # Taper continuously from the shoulder or hip to the hanging paw.
            r1, r2, r3 = (4.7, 3.85, 2.55) if front else (4.35, 5.05, 2.65)
            pts = [(*root, r1), (*knee, r2), (*hock, r3), wrist]
            return pts, (x, bottom, rows, key)
        hx, hy = hock
        if p.walk_weight >= 0.5:
            hy = max(hy, wrist[1] + 3)
            if key in ("reach", "sweep") and not front:
                hx = min(hx, wrist[0] - 3.25)
        if front:
            pts = [(*root, 8.7), (knee[0], knee[1] + 1.3, 4.15)]
        else:
            pts = [
                (*root, 12.8),
                (root[0] + 0.38 * (knee[0] - root[0]), root[1] - 6, 11.45),
                (*knee, 7.55),
                (*between(knee, hock, 0.56), 4.35),
            ]
        pts.extend([(hx, hy, 1.9 if front else 1.83), wrist])
        return pts, (x, bottom, rows, key)

    def paw(self, plan, j, color, border):
        x, y, rows, key = plan

        def ink(left, level, length, tone):
            self.fill(tone)
            Q.CGContextFillRect(
                self.ctx, (((x + left) * PIXEL, (y + level) * PIXEL), (length * PIXEL, PIXEL))
            )

        for level, (left, right) in enumerate(rows):
            if border:
                ink(left, level, right - left + 1, color)
            elif level:
                tone = color
                if self.tuxedo:
                    tone = coats.SHADOW if j < 2 and key != "inward" else coats.IVORY
                    if level == 1 and tone == coats.IVORY:
                        tone = coats.PEARL
                ink(left + 1, level, right - left - 1, tone)
        if self.tuxedo:
            if not border and j >= 2 and key in ("reach", "land", "bear", "stance", "sweep", "rock"):
                ink(rows[1][1] - 2, 1, 1, coats.SHADOW)
            return
        if not border and key in ("reach", "land", "bear", "stance", "sweep", "rock"):
            # One muted light on the toe ridge and one narrow crease at the pad.
            ink(rows[2][1] - 3, 2, 2, LIGHT if j >= 2 else (73, 47, 57))
            ink(rows[1][1] - 2, 1, 1, INK if j >= 2 else (42, 32, 46))
        if not border and key == "inward":
            ink(1 if j == 1 else -3, 2, 2, LIGHT)

    def sock(self, pts, j, plan):
        # Paint the ankle in the same moving frame as the paw, inside its outline.
        x, y, r = pts[-2]
        a, b, r1 = pts[-1]
        d = max(1, hypot(x - a, y - b))
        amount = min(1, (5 if j % 2 == 0 else 3.5) / d)
        if j % 2 == 0 and (d < 3 or y <= b):
            return
        tone = coats.PEARL if j >= 2 or plan[-1] == "inward" else coats.SHADOW
        self.sweep(
            [(a, b, r1), (a + (x - a) * amount, b + (y - b) * amount, r1 + (r - r1) * amount)], tone, 0
        )

    def leg_shape(self, leg, j, color, border):
        pts, plan = leg
        if self.tuxedo and j == 3 and not border and plan[-1] != "inward":
            # The walking shoulder blends into the torso. Only its outer
            # muscle crosses the bib; keep the full root for the silhouette.
            x, y, _ = pts[0]
            pts = [(x - 3, y + 1, 6), *pts[1:]]
        self.sweep(pts[:-1], color, border)
        self.sweep(pts[-2:], color, 1.46 if border else 0)
        if self.tuxedo and not border:
            self.sock(pts, j, plan)
        self.paw(plan, j, color, border)

    def stamp(self, rows, center, colors):
        x = round(center[0] / PIXEL - len(rows[0]) / 2)
        top = round(center[1] / PIXEL + len(rows) / 2)
        for j, row in enumerate(rows):
            for i, key in enumerate(row):
                if key != ".":
                    self.fill(colors[key])
                    Q.CGContextFillRect(
                        self.ctx, (((x + i) * PIXEL, (top - j - 1) * PIXEL), (PIXEL, PIXEL))
                    )

    def limb(self, p, j, *, foreground=False):
        # The seated and interactive poses keep their own joint positions.
        a, b, c, foot, _ = p.legs[j]
        if foreground:
            # The visible shoulder sits back from the neck. Shade its seam
            # softly without moving the elbow, wrist or original silhouette.
            inset = 4.5 * p.sitting
            a = (a[0] - inset, a[1] - inset)
            self.path((a, b), UNDER, 11.5)
        raised = j == 3 and p.highfive > 0.27
        tone = FUR if j >= 2 else PLUM
        layers = [(0, tone)]
        if not foreground:
            layers.insert(0, (1.6 if raised else 1.64, INK))
        if raised:
            for border, color in layers:
                self.sweep([(*a, 4.5), (*b, 3.8), (*c, 2.6), (*foot, 2.5)], color, border)
            self.stamp(
                PAD, foot, {**SWATCH, "f": coats.IVORY, "p": coats.PINK} if self.tuxedo else SWATCH
            )
            return
        pts, plan = self.leg_plan(p, j)
        if p.dangling > SUSPENDED:
            self.leg_shape((pts, plan), j, INK, 1.64)
            self.leg_shape((pts, plan), j, WARM if j % 2 else FUR, 0)
            return
        for border, color in layers:
            self.path((a, b), color, (9 if j % 2 else 12) + 2 * border)
            self.path((b, c), color, 5.2 + 2 * border)
            self.sweep(pts[-2:], color, 1.46 if border else 0)
            if self.tuxedo and not border:
                self.sock(pts, j, plan)
            self.paw(plan, j, color, border)

    def bib(self, p):
        """Place the shirtfront in a moving frame along the spine, under the forelegs."""
        ax, ay = p.hip
        bx, by = p.shoulder
        hx, hy = p.head
        length = max(1, hypot(bx - ax, by - ay))
        dx, dy = (bx - ax) / length, (by - ay) / length

        def chest(t, offset):
            return bx - dx * t + dy * offset, by - dy * t - dx * offset

        Q.CGContextSaveGState(self.ctx)
        Q.CGContextSetBlendMode(self.ctx, Q.kCGBlendModeSourceAtop)
        if p.dangling > SUSPENDED:
            # Seen from the front, the white bib runs down the midline.
            self.path(
                [
                    chest(12, -8),
                    chest(12, 8),
                    chest(25, 9),
                    chest(34, 8),
                    chest(43, 0),
                    chest(37, -6),
                    chest(28, -9),
                ],
                coats.PEARL,
            )
            self.path(
                [
                    chest(12, -7),
                    chest(12, 7),
                    chest(25, 8),
                    chest(32, 7),
                    chest(41, 0),
                    chest(37, -2),
                    chest(38, -3),
                    chest(32, -6),
                    chest(26, -7),
                ],
                coats.IVORY,
            )
        else:
            # Fan out from the white jaw, narrowing under the chest and belly.
            seated = p.sitting
            start = (hx - 7, hy)
            outer = (hx + 7, hy - 2)
            tip = chest(21 - 8 * seated, 9)
            left = chest(3, 2 - 4 * seated)
            self.path(
                [
                    start,
                    outer,
                    chest(-6, 9),
                    chest(0, 10),
                    chest(11, 10),
                    tip,
                    chest(13 - 3 * seated, 5),
                    chest(10, 5),
                    chest(11, 3),
                    chest(7, 0),
                    left,
                ],
                coats.PEARL,
            )
            self.path(
                [
                    start,
                    outer,
                    chest(-5, 8.5),
                    chest(1, 9.5),
                    chest(10, 9.5),
                    chest(14 - 2 * seated, 8),
                    chest(11, 4),
                    chest(8, 5),
                    chest(8, 2),
                    chest(3, 2 - 3 * seated),
                    (bx - 3, by + 3),
                ],
                coats.IVORY,
            )
            # Keep the arm above the shirtfront, clipped to the same silhouette.
            self.limb(p, 3, foreground=True)
        Q.CGContextRestoreGState(self.ctx)

    def walk_body(self, p):
        legs = [self.leg_plan(p, j) for j in range(4)]
        u, v = p.hip[1] - 42, p.shoulder[1] - 41
        # The tail tip uncurls a little as the second forepaw takes over.
        self.tail(p.tail, 7.7, 4.65)
        for j in (0, 1):
            self.leg_shape(legs[j], j, INK, 1.64)
            self.leg_shape(legs[j], j, PLUM, 0)
        # A single outer edge around the near leg and pelvis avoids a hard hip seam.
        self.oval(INK, (25, 50 + u), 5.3, 5.5)
        self.core(p, INK, 1.64)
        for j in (2, 3):
            self.leg_shape(legs[j], j, INK, 1.64)
        self.oval(FUR, (25, 50 + u), 3.6, 3.9)
        self.core(p, FUR)
        # Low-contrast reflected shade under the stomach and inside the knees.
        self.area(
            (30, 29 + u),
            [
                (50, 23.7 + u, 60, 27 + v, 81, 27 + v),
                (78, 24.8 + v, 68, 26 + v, 59, 24.4 + (u + v) / 2),
                (47, 22.2 + u, 36, 22.8 + u, 30, 29 + u),
            ],
            UNDER,
        )
        if self.tuxedo:
            # The belly marking passes behind the near leg.
            self.area(
                (45, 25 + u),
                [
                    (58, 25 + u, 62, 29 + v, 74, 30 + v),
                    (76, 29 + v, 78, 27 + v, 76, 25.5 + v),
                    (63, 26 + v, 53, 22 + u, 45, 25 + u),
                ],
                coats.PEARL,
            )
            self.walk_bib(v)
        for j in (2, 3):
            pts = legs[j][0]
            x, y, r = pts[2 if j == 2 else 1]
            if j == 2:
                self.path(
                    [(x + r - 0.8, y + 6), (x + r + 1.25, y + 1), (x + r - 0.5, y - 3)], UNDER, 2.45
                )
            else:
                self.path([(x - 5.4, y + 5), (x - 4.55, y + 0.5), (x - 3, y - 3)], UNDER, 2.3)
            self.leg_shape(legs[j], j, FUR, 0)
        self.area(
            (23.4, 46 + u),
            [(24, 52 + u, 32, 56 + u, 43, 53.4 + u), (34, 53 + u, 29, 51 + u, 23.4, 46 + u)],
            WARM,
        )
        self.path([(26, 50 + u), (30, 52.8 + u), (34, 53 + u)], LIGHT, 1.45)
        self.path([(62, 51.4 + v), (67, 51.3 + v), (73, 52 + v)], WARM, 1.7)

    def walk_bib(self, v):
        # Paint on the torso before the near shoulder sweeps over it.
        self.area(
            (73, 46 + v),
            [
                (77, 45 + v, 84, 44 + v, 89, 44 + v),
                (89, 36 + v, 84, 29 + v, 79, 28 + v),
                (81, 36 + v, 74, 35 + v, 73, 46 + v),
            ],
            coats.PEARL,
        )
        self.area(
            (75, 45 + v),
            [
                (79, 45 + v, 85, 44 + v, 89, 44 + v),
                (89, 38 + v, 85, 31 + v, 80, 30 + v),
                (82, 36 + v, 76, 37 + v, 75, 45 + v),
            ],
            coats.IVORY,
        )

    def face(self, p, *, angry=False):
        # Keep the source texels square, even while the neck and gaze move.
        c = self.ctx
        x, y = p.head
        suspended = p.dangling > 0.68
        cx = round(x / PIXEL) if suspended else round((x + 1.5 * p.look) / PIXEL)
        bottom = min(round(self.height / PIXEL) - 27, round((y + 1.5 * p.tilt) / PIXEL) - 9)
        faces = self.lowered_faces[round(2 * p.look)] if suspended else self.faces
        face = self.angry_face if angry else faces[round(3 * p.blink)]
        Q.CGContextSaveGState(c)
        Q.CGContextTranslateCTM(c, cx * PIXEL, bottom * PIXEL)
        Q.CGContextScaleCTM(c, -PIXEL if not suspended and p.look < -0.32 else PIXEL, PIXEL)
        # The ear tips dip by up to two grid cells. The eyes stay in place.
        dip = round(2 * p.ear)
        if dip:
            Q.CGContextSaveGState(c)
            Q.CGContextClipToRect(c, ((-11, 18), (22, 8)))
            Q.CGContextDrawImage(c, ((-11, -dip), (22, 26)), face)
            Q.CGContextRestoreGState(c)
            Q.CGContextClipToRect(c, ((-11, 0), (22, 18)))
        Q.CGContextDrawImage(c, ((-11, 0), (22, 26)), face)
        Q.CGContextRestoreGState(c)

    def walking_frame(self, index):
        # Four samples per pose correspond to one native pixel of travel each.
        # Cache only the body so a blink never has to wait for a new stride.
        if index not in self.walk_frames:
            Q.CGContextClearRect(self.ctx, ((0, 0), (WIDTH, SIZE)))
            self.walk_body(walk_pose(index / (WALK_FRAMES * 4), 0, 0))
            self.walk_frames[index] = Q.CGBitmapContextCreateImage(self.ctx)
        return self.walk_frames[index]

    def render(self, cat, *, angry=False):
        p = pose(cat)
        offset = tail_room(p)
        if p.walk_weight == 1:
            index = round(p.walk_step * 4) % (WALK_FRAMES * 4)
            image = self.walking_frame(index)
            Q.CGContextClearRect(self.ctx, ((0, 0), (WIDTH, SIZE)))
            Q.CGContextDrawImage(self.ctx, ((0, 0), (WIDTH, SIZE)), image)
        else:
            Q.CGContextClearRect(self.ctx, ((0, 0), (WIDTH, self.height)))
            if offset:
                Q.CGContextSaveGState(self.ctx)
                Q.CGContextTranslateCTM(self.ctx, 0, offset)
            if p.walk_weight >= 0.8:
                self.walk_body(p)
            else:
                self.action_body(p)
        self.face(p, angry=angry)
        if p.heart:
            self.stamp(HEART, (p.head[0] - 24, 68 + 17 * p.heart), ACCENTS)
        if p.sparkle:
            x, y = p.legs[3][-1]
            star_x = min(x + 6, WIDTH - 5 * PIXEL)
            self.stamp(STAR, (star_x, y + 9 + 6 * p.sparkle), ACCENTS)
            if 0.15 < p.sparkle < 0.85:
                self.stamp(
                    (".g.", "gwg", ".g."),
                    (min(x + 13, WIDTH - 3 * PIXEL), y - 5 - 4 * p.sparkle),
                    ACCENTS,
                )
        if p.ball:
            x, y = p.ball
            self.oval(INK, p.ball, 6, 6)
            self.oval((76, 164, 241), p.ball, 4.5, 4.5)
            self.oval(CREAM, (x - 1, y + 2), 1.2, 1.2)
        if offset:
            Q.CGContextRestoreGState(self.ctx)
        return Q.CGBitmapContextCreateImage(self.ctx)

    def action_body(self, p):
        suspended = p.dangling > SUSPENDED
        if suspended:
            # Seen through the gap between the thighs, behind both paws.
            self.tail(p.tail, 6.3, 3.35, PLUM)
        else:
            self.tail(p.tail, 8, 4.8)
            self.limb(p, 0)
            self.limb(p, 1)
        # Round the back as the cat folds into a seated pose.
        a, b = p.hip, p.shoulder
        mid = between(a, b, 0.5)
        mid = (mid[0] - 3.5 * p.dangling, mid[1] - 1.8 * (1 - p.sitting))
        # The upper neck follows the turn a little, keeping the shoulder
        # contour below the ears without moving the hand's pivot.
        b = between(b, p.head, 0.38 * p.dangling)
        for extra, color in ((3.5, INK), (0, FUR)):
            self.path((a, mid, b), color, 23 + 3 * p.dangling + extra)
            self.path((b, p.head), color, 18 + extra)
            self.oval(color, a, 13 + extra / 2, 13 + extra / 2)
            self.oval(color, b, 11 + extra / 2, 12 + extra / 2)
        if not suspended:
            self.limb(p, 2)
            self.limb(p, 3)
        self.oval(FUR, a, 12, 12)
        self.oval(FUR, b, 10, 11)
        self.path((b, p.head), FUR, 16)
        if self.tuxedo and not suspended:
            self.bib(p)
        if suspended:
            # Both thighs sit in front of the abdomen. Blend the roots into the pelvis.
            for j in (0, 2):
                self.limb(p, j)
            self.oval(FUR, a, 12, 10)
            if self.tuxedo:
                self.bib(p)
            for j in (1, 3):
                self.limb(p, j)
        else:
            self.path([(a[0] - 7, a[1] + 7), (a[0] - 3, a[1] + 10), (a[0] + 2, a[1] + 10)], LIGHT, 1.8)
