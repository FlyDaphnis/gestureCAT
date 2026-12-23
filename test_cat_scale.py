"""Coordinate and interaction checks for the desktop size control."""

import unittest

from cat_lift import can_lift
from cat_model import WIDTH, Cat
from cat_scale import DisplayScale
from cat_touch import Touch
from cat_wand import Wand


class ScaleTests(unittest.TestCase):
    screen = (-160, 42, 1440, 820)

    def test_limits_and_default(self):
        self.assertEqual(DisplayScale().value, 1)
        self.assertEqual(DisplayScale(0.25).value, 1)
        self.assertEqual(DisplayScale(3.9).value, 3)
        self.assertEqual(DisplayScale(1.783).value, 1.78)

    def test_round_trip_and_bounds_with_offset_origin(self):
        for k in (1, 1.13, 2.45, 3):
            scale = DisplayScale(k)
            for xy in ((-160, 42), (239, 402), (1120, 788)):
                result = scale.screen(scale.logical(xy))
                for a, b in zip(result, xy):
                    self.assertAlmostEqual(a, b)
            self.assertEqual(scale.bounds(self.screen), tuple(v / k for v in self.screen))
            self.assertEqual(scale.screen((120, 132)), (120 * k, 132 * k))

    def test_resize_keeps_center_and_paws(self):
        cat = Cat(450, 210)
        old = DisplayScale()
        for k in (2, 1.37, 3, 1):
            new = DisplayScale(k)
            new.reframe(old, cat, self.screen)
            x, y = new.screen((cat.x + WIDTH / 2, cat.y + 4.5))
            self.assertAlmostEqual(x, 510)
            self.assertAlmostEqual(y, 214.5)
            old = new

    def test_walking_target_and_body_are_clamped(self):
        cat = Cat(1160, 730, state="walk", target=(-160, 710))
        new = DisplayScale(3)
        new.reframe(DisplayScale(), cat, self.screen)
        self.assertEqual(new.origin((cat.x, cat.y)), (920, 466))
        self.assertEqual(new.origin(cat.target), (-160, 466))
        self.assertEqual(cat.jump_height, 0)
        self.assertEqual(cat.state, "walk")

    def test_scaled_hit_regions_both_directions(self):
        for k in (1.5, 2, 3):
            scale = DisplayScale(k)
            for right in (True, False):
                cat = Cat(80, 40, right=right)

                def point(x, y, scale=scale, cat=cat, k=k):
                    return scale.logical(((80 + cat.facing_x(x)) * k, (40 + y) * k))

                self.assertEqual(Touch().tap(cat, point(72, 76)), "head")
                self.assertTrue(can_lift(cat, point(48, 39)))
                self.assertTrue(can_lift(cat, point(72, 76)))
                self.assertTrue(can_lift(cat, point(98, 62)))
                self.assertFalse(can_lift(cat, point(135, 62)))
                for xy, phase in [((95, 58), "sniff"), ((96, 30), "highfive")]:
                    cat.greeting.clear()
                    for _ in range(14):
                        cat.greeting.update(cat, point(*xy), 1 / 30)
                    self.assertEqual(cat.greeting.phase, phase)

    def test_wand_and_jump_remain_in_bounds(self):
        cat = Cat(100, 500, state="spring", target=(770, 650), elapsed=0.24)
        wand = Wand()
        wand.takeoff = (110, 530)
        wand.lure = wand.previous = (690, 380)
        scale = DisplayScale(3)
        scale.reframe(DisplayScale(), cat, self.screen, wand)
        self.assertEqual(scale.origin(wand.lure), (690, 380))
        self.assertEqual(wand.previous, wand.lure)
        self.assertLessEqual(cat.display_y + 132, (42 + 820) / 3)
        self.assertLessEqual(wand.takeoff[1] + 132, (42 + 820) / 3)
        self.assertLessEqual(cat.target[1] + 132, (42 + 820) / 3)

    def test_fixed_pointer_does_not_move_when_resizing(self):
        cat = Cat(330, 120, right=True)
        cat.greeting.update(cat, (424, 178), 0.1)
        scale = DisplayScale(3)
        scale.reframe(DisplayScale(), cat, self.screen)
        self.assertFalse(cat.greeting.engaged)
        # The original nose position is now behind the larger face.
        self.assertIsNone(Touch().tap(cat, scale.logical((424, 178))))
        self.assertEqual(Touch().tap(cat, (cat.x + 72, cat.y + 76)), "head")
