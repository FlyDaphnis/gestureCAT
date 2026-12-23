"""Exercise the same screen-space holds as the desktop loop."""

import sys
import unittest
from itertools import pairwise
from math import dist

from cat_model import WIDTH, Cat
from cat_motion import pose


class GreetingTest(unittest.TestCase):
    def setUp(self):
        self.cat = Cat(210, 180, right=True)
        self.dt = 1 / 30

    def hold(self, point, seconds, finger=False):
        cat = self.cat
        phases = []
        for _ in range(round(seconds / self.dt)):
            screen = None
            if point is not None:
                screen = cat.x + point[0], cat.y + point[1]
                cat.look_at(screen, self.dt)
            cat.greeting.update(cat, screen, self.dt, finger=finger)
            cat.tick(self.dt, (0, 0, 1440, 900), hover=point is not None)
            if not phases or phases[-1] != cat.greeting.phase:
                phases.append(cat.greeting.phase)
        return phases

    def test_smell_rub_once_until_withdrawal(self):
        for fps in (15, 30, 60):
            self.dt = 1 / fps
            self.cat.elapsed = 3.4
            self.assertEqual(self.hold((93, 58), 6), [None, "sniff", "nuzzle", None])
            self.hold((131, 50), 0.3)
            self.assertIn("sniff", self.hold((93, 58), 0.6))
            self.hold(None, 0.6)

    def test_mirrored_paw_and_nose(self):
        self.cat.right = False
        self.assertEqual(self.hold((96, 30), 0.6), [None])
        self.assertEqual(self.hold((WIDTH - 96, 30), 2), [None, "highfive", None])
        self.assertIn("sniff", self.hold((WIDTH - 92, 58), 0.6))

    def test_fast_pass_or_shaky_hand(self):
        for x in range(70, 113, 3):
            self.assertEqual(self.hold((x, 58), self.dt), [None])
        seen = []
        for j in range(58):
            seen += self.hold((92 + (j % 3 - 1) * 4, 58 + (-1) ** j * 2), self.dt, finger=True)
        self.assertIn("nuzzle", seen)

    def test_leaving_or_losing_tracking_cancels_rub(self):
        for departure in ((160, 50), None):
            self.assertIn("sniff", self.hold((92, 58), 0.85))
            self.assertNotIn("nuzzle", self.hold(departure, 1.35))
            self.assertIsNone(self.cat.greeting.phase)

    def test_short_camera_dropout_pauses_without_scoring_or_repeating(self):
        self.hold((96, 30), 0.76, finger=True)
        self.hold(None, 0.066, finger=True)
        self.assertFalse(pose(self.cat).sparkle)
        self.hold((96, 30), 0.12, finger=True)
        self.assertTrue(pose(self.cat).sparkle)
        self.hold((96, 30), 1, finger=True)
        self.hold(None, 0.066, finger=True)
        self.assertEqual(self.hold((96, 30), 0.75, finger=True), [None])

    def test_camera_hold_needs_a_fresh_frame_to_trigger(self):
        self.hold((94, 58), 0.24, finger=True)
        cat = self.cat
        for _ in range(5):
            cat.greeting.update(cat, (cat.x + 94, cat.y + 58), self.dt, finger=True, sampled=False)
        self.assertIsNone(cat.greeting.phase)
        self.hold((94, 58), self.dt, finger=True)
        self.assertEqual(cat.greeting.phase, "sniff")
        self.hold((94, 58), 1.0, finger=True)
        for _ in range(5):
            cat.greeting.update(cat, (cat.x + 94, cat.y + 58), self.dt, finger=True, sampled=False)
        self.assertEqual(cat.greeting.phase, "sniff")
        self.hold((94, 58), self.dt, finger=True)
        self.assertEqual(cat.greeting.phase, "nuzzle")
        self.hold(None, 0.45, finger=True)
        self.hold((96, 30), 0.76, finger=True)
        for _ in range(4):
            cat.greeting.update(cat, (cat.x + 96, cat.y + 30), self.dt, finger=True, sampled=False)
            self.assertFalse(pose(cat).sparkle)
        self.hold((96, 30), self.dt, finger=True)
        self.assertTrue(pose(cat).sparkle)

    def test_busy_or_angry_cat_does_not_greet(self):
        for state in ("pounce", "jump", "pet", "stalk", "catch", "probe"):
            self.cat.act(state)
            self.assertEqual(self.hold((94, 59), 0.55), [None])
        self.cat.act("sit")
        self.hold((94, 59), 0.6)
        self.cat.act("pet")
        self.assertIsNone(self.cat.greeting.phase)

    def test_long_hold_keeps_natural_blinks_without_retriggering(self):
        self.hold((98, 30), 5)
        idle = list(self.frames((98, 30), 5))
        self.assertTrue(any(p.blink > 0.9 for p in idle))
        self.assertFalse(any(p.highfive for p in idle))
        self.hold(None, 2.5)
        self.assertEqual(self.cat.state, "walk")

    def frames(self, point, seconds):
        for _ in range(round(seconds / self.dt)):
            self.hold(point, self.dt)
            yield pose(self.cat)

    def test_two_distinct_sniffs_then_a_cheek_sweep(self):
        sniff, rub = [], []
        for p in self.frames((94, 58), 3):
            if self.cat.greeting.phase == "sniff":
                sniff.append(p.head[0])
            if self.cat.greeting.phase == "nuzzle":
                rub.append(p)
        peaks = sum(a < max(sniff) - 1 <= b for a, b in pairwise(sniff))
        self.assertEqual(peaks, 2)
        closed = [p for p in rub if p.blink > 0.95]
        self.assertGreater(len(closed), 14)
        self.assertGreater(max(p.head[1] for p in closed) - min(p.head[1] for p in closed), 5)
        self.assertGreater(max(p.tail[-1][1] for p in closed), 45)
        self.assertTrue(any(p.heart for p in closed))
        self.assertFalse(pose(self.cat).heart)

    def test_highfive_tracks_target_and_plants_other_paws(self):
        self.cat.roaming = False
        for point in ((96, 30), (86, 24), (105, 38), (96, 17)):
            self.hold(None, 0.4)
            before = pose(self.cat)
            frames = list(self.frames(point, 1.7))
            self.assertLess(min(dist(p.legs[3][-1], point) for p in frames), 2)
            self.assertTrue(any(p.sparkle for p in frames))
            self.assertTrue(all(p.legs[j][3] == before.legs[j][3] for p in frames for j in (0, 1, 2)))
            self.assertEqual(frames[-1].legs[3][3], before.legs[3][3])

    def test_no_contact_after_early_withdrawal(self):
        self.hold((98, 32), 0.65)
        raised = pose(self.cat).legs[3][3][1]
        self.assertGreater(raised, 15)
        missed = list(self.frames((160, 80), 0.5))
        self.assertFalse(any(p.sparkle for p in missed))
        self.assertGreater(missed[0].legs[3][3][1], 12)
        self.assertEqual(missed[-1].legs[3][3][1], 9)

    def test_no_star_before_paw_catches_a_small_movement(self):
        self.hold((91, 30), 0.76, finger=True)
        self.hold((105, 30), self.dt, finger=True)
        self.assertFalse(pose(self.cat).sparkle)
        self.hold((105, 30), 0.13, finger=True)
        self.assertTrue(pose(self.cat).sparkle)

    def test_leaving_the_edge_of_a_zone_cannot_score_a_hit(self):
        self.hold((107, 30), 0.66, finger=True)
        self.assertFalse(any(p.sparkle for p in self.frames((118, 30), 0.6)))
        self.hold(None, 0.5)
        self.hold((92, 48), 0.76, finger=True)
        self.assertNotIn("nuzzle", self.hold((92, 41), 0.85, finger=True))

    def test_smaller_marker_leaves_the_nose_visible(self):
        g = self.cat.greeting
        normal = g.marker_radius
        for p in self.frames((94, 58), 1.37):
            if g.phase == "sniff":
                nose_x = p.head[0] + 1.5 * p.look + 3.75
                self.assertLess(g.marker_radius, normal)
                self.assertLess(nose_x + 1, 94 - g.marker_radius)
        self.hold(None, 0.5)
        self.assertEqual(g.marker_radius, normal)

    @unittest.skipUnless(sys.platform == "darwin", "native canvas")
    def test_sniff_marker_does_not_cover_white_eye_pixels(self):
        import Quartz as Q

        from cat_drawing import PIXEL, SWATCH, Canvas

        canvas = Canvas()
        g = self.cat.greeting
        target = (95, 58)
        for p in self.frames(target, 1.4):
            if g.phase != "sniff":
                continue
            img = canvas.render(self.cat)
            pixels = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
            for i in range(0, len(pixels), 4):
                if pixels[i : i + 3] == bytes(SWATCH["W"]):
                    center = (i // 4 % 80 + 0.5) * PIXEL, (63.5 - i // 320) * PIXEL
                    self.assertGreaterEqual(dist(center, target), g.marker_radius, (p.head, center))

    @unittest.skipUnless(sys.platform == "darwin", "native canvas")
    def test_pixel_feedback_is_on_canvas(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()
        self.cat.roaming = False
        seen = set()
        for point in ((96, 30), (104, 59), (80, 58), (92, 68), (96, 44), (85, 32), (109, 30)):
            self.hold(None, 0.3)
            for p in self.frames(point, 3):
                frame = canvas.render(self.cat)
                data = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(frame)))
                alpha = data[3::4]
                self.assertFalse(any(alpha[:80] + alpha[-80:] + alpha[::80] + alpha[79::80]))
                if p.heart or p.sparkle:
                    seen.update(data[i : i + 3] for i in range(0, len(data), 4))
        self.assertIn(bytes((255, 195, 69)), seen)
        self.assertIn(bytes((243, 83, 120)), seen)
