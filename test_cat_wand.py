"""Run the teaser with repeatable screen points. No camera or windows."""

import sys
import unittest
from math import dist

from cat_model import HEADROOM, SIZE, WIDTH, Cat, hand_point
from cat_wand import ANGRY_SECONDS, CHASE_LIMIT, MISS_LIMIT, Wand, paw_positions

AREA = (0, 0, 900, 600)
DT = 1 / 30


class WandTests(unittest.TestCase):
    def setUp(self):
        self.cat = Cat(300, 100, roaming=False)
        self.wand = Wand()

    def advance(self, point, frames=1):
        for _ in range(frames):
            self.wand.tick(self.cat, DT, AREA, point)
            self.assertTrue(0 <= self.cat.x <= AREA[2] - WIDTH)
            self.assertTrue(0 <= self.cat.display_y <= AREA[3] - SIZE - HEADROOM)
        return self.cat.state

    def spring(self, side=1):
        states = []
        for i in range(60):
            point = (360 + side * (55 + min(55, i * 5)), 160)
            states.append(self.advance(point))
            if self.cat.state == "spring":
                break
        self.assertIn("stalk", states)
        self.assertEqual(states[-1], "spring")
        self.assertEqual(self.cat.right, side > 0)
        return point

    def test_catches_both_directions_and_releases(self):
        for side in (1, -1):
            with self.subTest(side=side):
                self.setUp()
                point = self.spring(side)
                self.advance(point, 7)
                self.assertGreater(self.cat.display_y, self.cat.y)
                self.assertEqual(self.advance(point, 9), "catch")
                for _ in range(24):
                    self.advance(point)
                    a, b = paw_positions(self.cat)
                    self.assertLess(dist(a, self.wand.lure), 6)
                    self.assertLess(dist(b, self.wand.lure), 6)
                self.assertEqual(self.advance(point, 24), "sit")
                self.assertFalse(self.wand.caught)
                self.assertEqual(self.wand.lure, (point[0], point[1] - 30))

    def test_miss_does_not_redirect_in_midair(self):
        self.spring()
        landing = self.cat.target
        self.assertEqual(self.advance((220, 160), 15), "search")
        self.assertEqual((self.cat.x, self.cat.y), landing)
        self.assertFalse(self.wand.caught)
        self.assertEqual(self.advance((220, 160), 32), "walk")
        self.assertFalse(self.cat.right)
        self.assertEqual(self.advance((220, 160), 30), "sit")

    def test_jitter_only_tracks(self):
        for i in range(180):
            point = hand_point(0.3 + (-1) ** i * 0.002, 0.75, AREA)
            self.assertEqual(self.advance(point), "sit")
        self.assertFalse(self.cat.right)
        self.assertLess(self.cat.gaze_x, -0.8)
        self.assertEqual(self.wand.interest, 0)

    def test_distant_pointer_and_screen_edges(self):
        self.assertEqual(self.advance((899, 599)), "walk")
        self.assertTrue(self.cat.right)
        self.assertEqual(self.advance((899, 599), 150), "sit")
        self.assertGreater(self.cat.x, 600)
        self.assertEqual(self.advance((0, 0), 240), "sit")
        self.assertLess(self.cat.x, 150)
        self.assertLess(dist(self.wand.lure, (22, 24)), 1e-6)

    def test_hand_dropout_then_loss_and_reentry(self):
        self.spring()
        self.assertEqual(self.advance(None, 3), "spring")
        self.assertEqual(self.advance(None, 5), "sit")
        self.assertIsNone(self.wand.lure)
        self.assertFalse(self.cat.focused)
        self.assertEqual(self.advance((450, 170), 30), "sit")
        self.assertEqual(self.wand.lure, (450, 140))

    def test_exit_respects_roaming_setting(self):
        self.spring()
        self.wand.reset(self.cat)
        self.assertIsNone(self.wand.lure)
        self.assertFalse(self.cat.roaming)
        self.cat.tick(5, AREA)
        self.assertEqual(self.cat.state, "sit")
        self.cat.roaming = True
        self.wand.reset(self.cat)
        self.cat.tick(5, AREA)
        self.assertEqual(self.cat.state, "walk")

    def test_three_misses_then_ignores_the_feather_and_leaves(self):
        for n in range(MISS_LIMIT):
            side = 1 if n % 2 == 0 else -1
            self.spring(side)
            point = (360 - side * 100, 160)
            self.assertEqual(self.advance(point, 15), "search")
            self.assertEqual(self.wand.misses, n + 1)
            if n < MISS_LIMIT - 1:
                self.advance(point, 31)
                self.assertIsNone(self.wand.retreat_x)
        self.assertEqual(self.advance(point, 16), "sit")
        start = self.cat.x
        self.assertGreater(self.wand.retreat_x, start)
        self.advance(None, int(ANGRY_SECONDS / DT))
        self.assertEqual(self.cat.state, "walk")
        self.assertTrue(self.cat.right)
        for i in range(130):
            self.advance((200 if i % 2 else 710, 170))
        self.assertTrue(self.wand.finished)
        self.assertGreater(self.cat.x, start)
        self.assertEqual(self.cat.state, "sit")
        self.assertIsNone(self.wand.lure)
        self.wand.reset(self.cat)
        self.assertFalse(self.wand.finished)
        self.assertEqual(self.wand.misses, 0)
        self.assertEqual(self.wand.chase_time, 0)

    def test_chasing_without_a_jump_and_pause(self):
        self.advance((400, 160), 600)
        self.assertEqual(self.wand.chase_time, 0)
        self.advance((885, 160), 30)
        before = self.wand.chase_time
        self.advance(None, 600)
        self.assertEqual(self.wand.chase_time, before)
        self.assertIsNone(self.wand.retreat_x)
        for i in range(int((CHASE_LIMIT + 2) / DT)):
            if self.wand.retreat_x is not None:
                break
            self.advance((5 if (i // 12) % 2 else 895, 160))
        self.assertGreaterEqual(self.wand.chase_time, CHASE_LIMIT)
        self.assertIsNotNone(self.wand.retreat_x)
        self.assertEqual(self.wand.misses, 0)

    def test_last_second_catch_resets_both_counters(self):
        point = self.spring()
        self.wand.misses = MISS_LIMIT - 1
        self.wand.chase_time = CHASE_LIMIT - DT / 2
        self.assertEqual(self.advance(point, 17), "catch")
        self.assertEqual(self.wand.misses, 0)
        self.assertEqual(self.wand.chase_time, 0)
        self.assertIsNone(self.wand.retreat_x)

    def test_corner_exit_does_not_get_stuck(self):
        for start, feather in ((0, 130), (AREA[2] - WIDTH, 760)):
            with self.subTest(start=start):
                self.cat.x = start
                self.wand.reset(self.cat)
                self.wand.chase_time = CHASE_LIMIT
                self.advance((feather, 170), 140)
                self.assertTrue(self.wand.finished)
                self.assertGreater(abs(self.cat.x - start), 100)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_angry_eyes_only_during_outburst(self):
        import Quartz as Q

        from cat_drawing import SWATCH, Canvas

        canvas = Canvas()
        white = bytes((*SWATCH["W"], 255))

        def pixels(angry):
            image = canvas.render(self.cat, angry=angry)
            data = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(image)))
            return [data[i : i + 4] for i in range(0, len(data), 4)]

        self.assertFalse(self.wand.is_angry(self.cat))
        self.wand.chase_time = CHASE_LIMIT
        self.advance((440, 160), 5)
        self.assertTrue(self.wand.is_angry(self.cat))
        normal, angry = pixels(False), pixels(True)
        self.assertNotEqual(normal, angry)
        for a, b in zip(normal, angry):
            if a != b:
                self.assertIn(white, (a, b))
        eyes = [i for i, color in enumerate(angry) if color == white]
        self.assertEqual(eyes[1] - eyes[0], 11)
        self.assertEqual(eyes[-1] - eyes[-6], 9)
        self.advance((440, 160), int(ANGRY_SECONDS / DT))
        self.assertEqual(self.cat.state, "walk")
        self.assertFalse(self.wand.is_angry(self.cat))
        self.advance(None, 90)
        self.assertFalse(self.wand.is_angry(self.cat))
