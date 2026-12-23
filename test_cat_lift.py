"""Deterministic pickup, pendulum, contact and screen-edge regressions."""

import sys
import unittest
from itertools import pairwise
from math import degrees, dist
from types import SimpleNamespace

from cat_lift import HOLD, LIMIT, Lift, can_lift
from cat_model import HEADROOM, SIZE, WIDTH, Cat
from cat_motion import hanging_pose, pose
from pet_gestures import Finger

AREA = (10, 25, 1170, 720)
DT = 1 / 30


def pickup(right=True, source="mouse", height=190):
    cat = Cat(370, 54, right=right, roaming=False)
    lift = Lift()
    x = cat.x + (49 if right else WIDTH - 49)
    assert lift.begin(cat, (x, cat.y + 40), source, 0)
    for i in range(1, 31):
        t = i * DT
        lift.move(cat, (x, 94 + height), t)
        lift.tick(cat, DT, AREA, t)
    return cat, lift


class LiftTests(unittest.TestCase):
    def test_head_tracks_drag_through_centre_then_relaxes(self):
        for right in (True, False):
            for fps in (15, 30, 60):
                cat, lift = pickup(right)
                x, y = lift.point
                offsets = []
                for i in range(1, 3 * fps + 1):
                    t = i / fps
                    dx = -min(t, 0.6) * 250 + min(max(t - 0.6, 0), 1.2) * 250
                    lift.move(cat, (x + dx, y), 1 + t)
                    lift.tick(cat, 1 / fps, AREA, 1 + t)
                    p = pose(cat)
                    offset = lift.sign * (p.head[0] - p.shoulder[0])
                    offsets.append(offset)
                    self.assertEqual(cat.right, right)
                    self.assertTrue(p.legs[1][1][0] < p.head[0] < p.legs[3][1][0])
                    if 0.36 <= t <= 0.6 or 1.0 <= t <= 1.8:
                        direction = -1 if t <= 0.6 else 1
                        self.assertGreater(direction * offset, 4)
                        self.assertGreater(direction * lift.sign * p.look, 0.5)
                self.assertLess(max(abs(a - b) for a, b in pairwise(offsets)) * fps, 115)
                self.assertLess(min(map(abs, offsets[round(0.6 * fps) : fps])), 3)
                self.assertLess(max(map(abs, offsets[-fps // 2 :])), 0.5)
                self.assertAlmostEqual(p.look, 0, delta=0.02)

    @unittest.skipUnless(sys.platform == "darwin", "requires native drawing")
    def test_suspended_gaze_moves_on_pixel_grid_without_flipping_ears(self):
        import Quartz as Q

        from cat_drawing import Canvas

        cat = Cat(0, 0, right=True)
        canvas = Canvas(SIZE + HEADROOM)
        for t in (2.4, 1.12):  # open eyes, then a blink
            noses, ears = [], []
            for gaze in (-1, -0.5, 0, 0.5, 1):
                cat.lift_pose = hanging_pose(t, gaze=gaze)
                img = canvas.render(cat)
                pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
                width = Q.CGImageGetWidth(img)
                nose = bytes((226, 103, 148, 255))
                self.assertEqual(pixels.count(nose), 3)
                noses.append(pixels.index(nose) // 4 % width)
                ears.append(pixels[: 4 * width * 13])
            self.assertEqual(noses, list(range(noses[0], noses[0] + 5)))
            self.assertEqual(len(set(ears)), 1)

    def test_feet_swing_past_neutral_and_settle_in_sequence(self):
        for right in (True, False):
            for fps in (15, 30, 60):
                cat, lift = pickup(right)
                x, y = lift.point
                # Use the quiet interval between kicks to isolate inertial motion.
                for i in range(1, 2 * fps + 1):
                    lift.tick(cat, 1 / fps, AREA, 1 + i / fps)
                front, hind = [], []
                for i in range(1, 2 * fps + 1):
                    t = i / fps
                    lift.move(cat, (x + min(210, t * 500), y), 3 + t)
                    lift.tick(cat, 1 / fps, AREA, 3 + t)
                    p = pose(cat)
                    wrists = (p.legs[1][2][0] + p.legs[3][2][0]) / 2
                    feet = (p.legs[0][3][0] + p.legs[2][3][0]) / 2
                    front.append(lift.sign * (wrists - p.shoulder[0] - 1))
                    hind.append(lift.sign * (feet - p.hip[0]))
                for trajectory in (front, hind):
                    self.assertLess(min(trajectory), -5)
                    self.assertGreater(max(trajectory), 5)
                    self.assertLess(max(map(abs, trajectory[-(fps // 2) :])), 0.5)
                for peak in (min, max):
                    delay = (hind.index(peak(hind)) - front.index(peak(front))) / fps
                    self.assertTrue(0 < delay < 0.15, (right, fps, delay))

    def test_tail_passes_between_hind_paws_before_curling_below_them(self):
        for angle in (-LIMIT, 0, LIMIT):
            for lag in (-LIMIT, LIMIT):
                for i in range(267):
                    p = hanging_pose(i / 30, angle, lag, -lag)
                    self.assertEqual(p.tail[0][0], p.hip[0])
                    # The midpoint of the cubic is at ankle height. Only the
                    # portion below the paws is free to cross the toe line.
                    a, b, c, d = (pt[0] for pt in p.tail)
                    stem = (a + 3 * b + 3 * c + d) / 8
                    self.assertLess(p.legs[0][4][0] + 4, stem)
                    self.assertLess(stem, p.legs[2][4][0] - 4)
                    self.assertLess(p.tail[-1][1], min(leg[3][1] for leg in p.legs))

    def test_tail_follows_the_swing_past_the_feet_then_settles(self):
        cat, lift = pickup()
        x, y = lift.point
        for i in range(60):
            lift.tick(cat, DT, AREA, 1 + (i + 1) * DT)
        tips, feet = [], []
        for i in range(1, 61):
            t = i * DT
            lift.move(cat, (x + min(210, 500 * t), y), 3 + t)
            lift.tick(cat, DT, AREA, 3 + t)
            p = pose(cat)
            tips.append(p.tail[-1][0] - p.hip[0])
            feet.append((p.legs[0][3][0] + p.legs[2][3][0]) / 2 - p.hip[0])
        self.assertLess(min(tips), min(feet))
        self.assertGreater(max(tips) - min(tips), 2 * (max(feet) - min(feet)))
        self.assertGreater(tips.index(min(tips)), feet.index(min(feet)))
        self.assertAlmostEqual(tips[-1], tips[0], delta=1)

    def test_tail_tip_itself_curls_in_both_directions_during_gentle_swings(self):
        from math import sin, tau

        for right in (True, False):
            for fps in (15, 30, 60):
                cat, lift = pickup(right)
                x, y = lift.point
                curls = []
                for i in range(1, 4 * fps + 1):
                    t = i / fps
                    lift.move(cat, (x + 65 * sin(0.65 * tau * t), y), 1 + t)
                    lift.tick(cat, 1 / fps, AREA, 1 + t)
                    # Measure the end tangent in screen space. Moving the whole
                    # tail left and right with a fixed hook must not pass.
                    control, tip = pose(cat).tail[-2:]
                    curls.append((tip[0] - control[0]) * lift.sign)
                for start in (fps, 5 * fps // 2):
                    cycle = curls[start : start + 3 * fps // 2]
                    self.assertGreater(sum(dx < -10 for dx in cycle), fps // 4)
                    self.assertGreater(sum(dx > 10 for dx in cycle), fps // 4)

    def test_relaxed_pairs_match_in_length_even_when_swinging(self):
        for lag in (-LIMIT, 0, LIMIT):
            for t in (0, 0.6, 2.4, 3.9, 6.4, 8.6):
                p = hanging_pose(t, lag, lag, lag)
                for left, right in zip(p.legs[:2], p.legs[2:]):
                    for (a, b), (c, d) in zip(pairwise(left), pairwise(right)):
                        self.assertAlmostEqual(dist(a, b), dist(c, d))
                        self.assertAlmostEqual(b[1], d[1])
                left, right = p.legs[1], p.legs[3]
                self.assertLess(right[0][0] - left[0][0], right[1][0] - left[1][0])
                self.assertTrue(left[2][0] < left[3][0] < left[4][0])
                self.assertTrue(right[2][0] > right[3][0] > right[4][0])

    def test_tail_extends_below_paws_and_curves_to_one_side(self):
        rest = hanging_pose(2.4).tail
        self.assertGreater(rest[0][1] - rest[-1][1], 48)
        self.assertGreater(rest[-1][0] - rest[0][0], 10)
        self.assertGreater(rest[-1][1], rest[-2][1])
        self.assertEqual(rest, hanging_pose(3).tail)
        left, right = hanging_pose(1.12).tail, hanging_pose(0.58).tail
        self.assertEqual(left[:2], rest[:2])
        self.assertEqual(right[:2], rest[:2])
        self.assertLess(left[-1][0], rest[-1][0] - 3)
        self.assertGreater(right[-1][0], rest[-1][0] + 3)
        self.assertEqual(hanging_pose(0.58, clearance=0).tail, hanging_pose(3, clearance=0).tail)

    @unittest.skipUnless(sys.platform == "darwin", "requires native drawing")
    def test_both_forepaws_visible_and_curled_toward_chest(self):
        import Quartz as Q

        from cat_drawing import LIGHT, PIXEL, Canvas, tail_room

        c = Cat(0, 0, right=True)
        canvas = Canvas(SIZE + HEADROOM)
        for angle in (-LIMIT, 0, LIMIT):
            c.lift_pose = p = hanging_pose(2.4, angle, angle, angle)
            img = canvas.render(c)
            pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
            width = Q.CGImageGetWidth(img)
            height = Q.CGImageGetHeight(img)
            _, (x1, y1, left, _) = canvas.leg_plan(p, 1)
            _, (x2, y2, right, _) = canvas.leg_plan(p, 3)
            self.assertEqual(y1, y2)
            self.assertEqual(left, [(-b - 1, -a - 1) for a, b in right])
            self.assertGreater(left[0][0], left[-1][0])
            # The highlights on both inner toes must survive torso compositing.
            for x in (x1 + 1, x2 - 2):
                row = y1 + 2 + round(tail_room(p) / PIXEL)
                start = 4 * ((height - 1 - row) * width + x)
                self.assertEqual(tuple(pixels[start : start + 3]), LIGHT)

    def test_head_below_shoulder_and_wrists_drape_along_cheeks(self):
        for a in (-LIMIT, 0, LIMIT):
            for i in range(90):
                p = hanging_pose(i / 15, a, a, a)
                self.assertGreater(p.shoulder[1] - p.head[1], 6)
                self.assertLess(p.legs[1][1][0], p.head[0])
                self.assertGreater(p.legs[3][1][0], p.head[0])
                for j in (1, 3):
                    root, elbow, wrist, paw, _ = p.legs[j]
                    self.assertTrue(root[1] > elbow[1] > wrist[1] > paw[1])
                    self.assertLess(abs(elbow[0] - wrist[0]), 7)
                    self.assertLess(paw[1], p.head[1] - 18)

    def test_alternating_hind_paws_pause_then_switch_lead(self):
        def feet(t):
            p = hanging_pose(t)
            return [p.legs[j][3] for j in (0, 2)]

        for j, lift_time, kick_time in (
            (1, 1.23, 1.38),
            (0, 1.54, 1.7),
            (1, 1.85, 2.01),
            (0, 5.31, 5.47),
            (1, 5.66, 5.82),
        ):
            folded = feet(lift_time)[j]
            extended = feet(kick_time)[j]
            self.assertGreater(folded[1] - extended[1], 9)
            self.assertGreater(abs(extended[0] - 63), 12)
        for j in (0, 1):
            ys = [feet(i / 30)[j][1] for i in range(72, 150)]
            self.assertLess(max(ys) - min(ys), 3)

    def test_kicks_diminish_near_ground_and_release_mid_kick(self):
        low = hanging_pose(1.21, clearance=0)
        self.assertEqual([low.legs[i][3][1] for i in (0, 2)], [9, 9])
        c, l = pickup()
        for _ in range(13):
            l.tick(c, DT, AREA, 1 + l.clock)
        self.assertGreater(pose(c).legs[2][3][1], 20)
        l.release(1.45)
        for i in range(45):
            l.tick(c, DT, AREA, 1.45 + i * DT)
            self.assertGreaterEqual(min(c.y - 54 + leg[3][1] for leg in pose(c).legs), 8.99)
        self.assertFalse(l.active)
        self.assertEqual(c.y, 54)

    def test_pinch_edges_and_hold_hysteresis(self):
        f = Finger()
        hand = [SimpleNamespace(x=0.5, y=0.5) for _ in range(21)]

        def sample(gap):
            hand[4].x = 0.5 + gap
            return f.sample(hand, 13)[1:]

        self.assertEqual(sample(0.02), (False, True, 13))
        self.assertEqual(sample(0.11), (False, False, 13))
        self.assertEqual(sample(0.055), (True, True, 13))
        self.assertEqual(sample(0.07), (False, True, 13))
        self.assertEqual(f.sample(None, 14)[:2], (None, False))
        self.assertEqual(sample(0.04), (False, True, 13))
        self.assertEqual(sample(0.09), (False, False, 13))
        self.assertEqual(sample(0.02), (True, True, 13))

    def test_lift_covers_whole_body_and_small_margin_only(self):
        for right in (True, False):
            cat = Cat(170, 64, right=right)
            for x, y, expected in (
                # Whole body: back, head, chin, belly, paw, tail
                (48, 37, True),
                (72, 76, True),
                (78, 50, True),
                (60, 22, True),
                (76, 9, True),
                (22, 11, True),
                # Small surrounding margin: above ears, front of face, behind back, below paws, past tail
                (71, 100, True),
                (98, 62, True),
                (24, 38, True),
                (60, -8, True),
                (-5, 10, True),
                # Outside the small surrounding margin
                (71, 125, False),
                (130, 62, False),
                (60, -25, False),
                (5, 85, False),
                (-40, 40, False),
            ):
                self.assertEqual(
                    can_lift(cat, (170 + (x if right else WIDTH - x), 64 + y)),
                    expected,
                    (right, x, y),
                )
            cat.act("walk")
            cat.elapsed = 0.5
            cat.phase = 0.25
            self.assertTrue(can_lift(cat, (170 + (115 if right else WIDTH - 115), 64 + 50)))
            self.assertFalse(can_lift(cat, (170 + (145 if right else WIDTH - 145), 64 + 50)))
            for state in ("pet", "jump", "catch", "stalk", "spring", "pounce", "probe"):
                cat.act(state)
                self.assertFalse(can_lift(cat, (220, 104)))
            cat.act("walk")
            cat.walking_away = True
            self.assertFalse(can_lift(cat, (220, 104)))

    def test_pickup_from_head_and_surrounding_margin(self):
        for offset in ((72, 76), (98, 62), (24, 38), (60, -8)):
            cat = Cat(370, 54, right=True, roaming=False)
            lift = Lift()
            gx, gy = cat.x + offset[0], cat.y + offset[1]
            self.assertTrue(lift.begin(cat, (gx, gy), "finger", 0), offset)
            for i in range(1, 31):
                t = i * DT
                lift.move(cat, (gx, gy + 160), t)
                lift.tick(cat, DT, AREA, t)
            self.assertEqual(lift.phase, "hang")
            self.assertGreater(cat.y, 120)
            lift.release(1.0)
            for i in range(1, 70):
                lift.tick(cat, DT, AREA, 1.0 + i * DT)
            self.assertFalse(lift.active)
            self.assertEqual(cat.y, 54)

    def test_short_tap_long_hold_and_early_motion(self):
        cat = Cat(300, 100, right=True)
        lift = Lift()
        for end, expected in ((0.12, True), (0.31, False)):
            self.assertTrue(lift.begin(cat, (347, 135), "mouse", 0))
            lift.move(cat, (347, 138), end)
            self.assertEqual(lift.phase, "pending")
            self.assertEqual(lift.release(end), expected)
            self.assertFalse(lift.release(end))
        self.assertTrue(lift.begin(cat, (347, 135), "mouse", 0))
        lift.move(cat, (347, 175), 0.10)
        self.assertEqual(lift.phase, "pending")
        lift.move(cat, (347, 175), HOLD)
        self.assertEqual(lift.phase, "lift")
        self.assertFalse(lift.begin(cat, (347, 135), "finger", 0.25))
        lift.tick(cat, DT, AREA, 0.26)
        self.assertEqual(cat.y, 100)
        self.assertAlmostEqual(min(l[3][1] for l in pose(cat).legs), 9)
        lift.release(0.27)
        for i in range(40):
            lift.tick(cat, DT, AREA, 0.27 + DT * i)
        self.assertFalse(lift.active)
        self.assertIsNone(cat.lift_pose)

    def test_swing_in_world_coordinates_both_facings_and_fps(self):
        for right in (True, False):
            for fps in (15, 30, 60):
                cat, lift = pickup(right)
                x, y = lift.point
                angles = []
                for i in range(1, 2 * fps + 1):
                    t = i / fps
                    lift.move(cat, (x + min(210, t * 500), y), 1 + t)
                    lift.tick(cat, 1 / fps, AREA, 1 + t)
                    angles.append(degrees(lift.angle) * lift.sign)
                    self.assertLessEqual(abs(lift.angle), LIMIT)
                    p = pose(cat)
                    self.assertAlmostEqual(dist(p.hip, p.shoulder), 41)
                    self.assertEqual(cat.right, right)
                self.assertLess(min(angles[: fps // 3]), -10)
                self.assertGreater(max(angles[fps // 2 :]), 10)
                self.assertLess(max(abs(a) for a in angles[int(1.43 * fps) :]), 3)

    def test_loss_short_reacquire_and_safe_release(self):
        cat, lift = pickup(source="finger")
        x, y = lift.point
        lift.move(cat, None, 1.04)
        lift.tick(cat, 0.10, AREA, 1.10)
        lift.move(cat, (x + 8, y), 1.12)
        self.assertEqual(lift.phase, "hang")
        lift.tick(cat, 0.04, AREA, 1.16)
        lift.tick(cat, 0.05, AREA, 1.34)
        self.assertEqual(lift.phase, "fall")
        self.assertEqual(lift.vx, 0)
        for i in range(70):
            lift.tick(cat, DT, AREA, 1.34 + i * DT)
        self.assertFalse(lift.active)
        self.assertEqual(cat.y, 54)
        self.assertFalse(cat.roaming)
        cat, lift = pickup(source="finger")
        lift.move(cat, None, 1.05)
        lift.move(cat, (x + 400, y), 1.11)
        self.assertEqual(lift.phase, "fall")
        self.assertTrue(lift.safe)

    def test_loss_cancels_candidate_without_pet(self):
        c, l = Cat(200, 50, right=True), Lift()
        self.assertTrue(l.begin(c, (249, 90), "finger", 0))
        l.move(c, None, 0.03)
        self.assertFalse(l.active)
        self.assertEqual(c.state, "sit")

    def test_floor_contact_at_different_heights(self):
        depths = []
        for height in (5, 80, 300):
            times = []
            for fps in (15, 30, 60):
                c, l = pickup(height=height + 38)
                self.assertAlmostEqual(l.height, height, delta=0.05)
                l.release(1)
                contact = None
                for i in range(1, 2 * fps):
                    l.tick(c, 1 / fps, AREA, 1 + i / fps)
                    self.assertGreaterEqual(c.y, 54)
                    p = pose(c)
                    self.assertGreaterEqual(min(c.y - 54 + leg[3][1] for leg in p.legs), 8.99)
                    if l.phase == "land":
                        if contact is None:
                            contact = i / fps
                        self.assertEqual(c.y, 54)
                        if 0.10 < l.age < 0.32:
                            self.assertTrue(all(abs(leg[3][1] - 9) < 0.01 for leg in p.legs))
                self.assertIsNotNone(contact)
                times.append(contact)
                self.assertFalse(l.active)
                self.assertIsNone(c.lift_pose)
                self.assertEqual(c.y, 54)
            depths.append(l.depth)
            self.assertLessEqual(max(times) - min(times), 1 / 15 + 0.001)
        self.assertTrue(depths[0] < depths[1] < depths[2])

    def test_clamped_at_each_edge_and_screen_resize(self):
        for x, y in ((-500, -500), (2200, -500), (-500, 2200), (2200, 2200)):
            cat, lift = pickup()
            for i in range(42):
                lift.move(cat, (x, y), 1 + i * DT)
                lift.tick(cat, DT, AREA, 1 + i * DT)
                self.assertTrue(10 <= cat.x <= 1180 - WIDTH)
                self.assertTrue(54 <= cat.y <= 745 - SIZE - HEADROOM)
            lift.release(2.5)
            for i in range(60):
                lift.tick(cat, DT, (0, 70, 450, 350), 2.5 + i * DT)
            self.assertEqual(cat.y, 70)
            self.assertTrue(0 <= cat.x <= 450 - WIDTH)
            self.assertFalse(lift.active)

    @unittest.skipUnless(sys.platform == "darwin", "requires native drawing")
    def test_no_clipping_at_extreme_swings(self):
        import Quartz as Q

        from cat_drawing import Canvas

        c = Cat(0, 0)
        canvas = Canvas(SIZE + HEADROOM)
        for angle in (-LIMIT, 0, LIMIT):
            for lag in (-LIMIT, LIMIT):
                for i in range(45):
                    c.lift_pose = hanging_pose(i / 12, angle, lag, -lag, fore_angle=-lag)
                    img = canvas.render(c)
                    pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))[3::4]
                    self.assertEqual(len(pixels), 80 * 88)
                    self.assertFalse(
                        any(pixels[:80] + pixels[-80:] + pixels[::80] + pixels[79::80]), (angle, lag, i)
                    )
