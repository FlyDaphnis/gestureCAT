"""Screen mapping, noise rejection, feedback and action lifecycle."""

import sys
import unittest
from math import sin
from types import SimpleNamespace

from cat_model import WIDTH, Cat, hand_point
from cat_motion import pose
from cat_touch import Touch, pick, zones
from pet_gestures import Finger

CENTRES = {"head": (72, 76), "chin": (78, 50), "back": (46, 34), "tail": (22, 11)}
DT = 1 / 30
AREA = (0, 0, 1470, 956)


class TouchTests(unittest.TestCase):
    def test_four_strokes_both_directions_and_inputs(self):
        for right in (True, False):
            for camera in (True, False):
                for zone, (x, y) in CENTRES.items():
                    with self.subTest(right=right, camera=camera, zone=zone):
                        cat = Cat(230, 120, right=right)
                        touch = Touch()
                        finger = Finger()
                        hand = [SimpleNamespace(x=0, y=0) for _ in range(21)]
                        for i in range(40):
                            xx = x + 10 * sin(0.32 * i)
                            point = (cat.x + (xx if right else WIDTH - xx), cat.y + y)
                            if camera:
                                hand[8].x, hand[8].y = point[0] / 1469, 1 - point[1] / 955
                                pos, click = finger.update(hand)
                                self.assertFalse(click)
                                point = hand_point(*pos, AREA)
                            cat.look_at(point, DT)
                            hit = touch.update(cat, point, DT, finger=camera)
                            if hit:
                                break
                            cat.tick(DT, AREA, True)
                        self.assertEqual(hit, zone)

    def test_rest_pass_and_dropout_do_not_stroke(self):
        t, c = Touch(), Cat(0, 0, right=True)
        for x in [72 + 3 * sin(i) for i in range(120)]:
            self.assertIsNone(t.update(c, (x, 74), DT, True))
        t.clear()
        for x in range(120):
            self.assertIsNone(t.update(c, (x, 74), DT))
        for x in [60, 64, 68, 72, 76, 78, None, 78, 74, 70, 66, 62]:
            self.assertIsNone(t.update(c, None if x is None else (x, 74), DT))
        t.update(c, None, DT)
        self.assertIsNone(t.region)

    def test_near_boundary_and_deliberate_switch(self):
        paths = zones(Cat(0, 0, right=True))
        self.assertEqual(pick(paths, (76, 61), "head"), "head")
        self.assertEqual(pick(paths, (76, 61), "chin"), "chin")
        self.assertEqual(pick(paths, (76, 49), "head"), "chin")
        self.assertIsNone(pick(paths, (119, 94)))

    def test_paths_move_and_pause_for_sprite_actions(self):
        c = Cat(50, 50, right=True)
        seated = zones(c)
        c.act("walk")
        c.elapsed = 1
        self.assertNotEqual(seated["tail"], zones(c)["tail"])
        self.assertEqual(pick(zones(c), pose(c).tail[-1]), "tail")
        c.act("jump")
        self.assertFalse(zones(c))

    def test_tail_reset_and_walk_off_at_edge(self):
        c, t = Cat(1349, 100, right=True, roaming=False), Touch()
        t.react(c, "tail")
        t.update(c, None, 9)
        self.assertEqual(t.tail_count, 0)
        t.react(c, "tail")
        t.react(c, "chin")
        self.assertEqual(t.tail_count, 0)
        for n in range(3):
            t.react(c, "tail")
            self.assertEqual(c.pet_zone, "tail" if n < 2 else "annoyed")
            c.tick(1.51, AREA, True)
        self.assertTrue(c.walking_away)
        self.assertFalse(zones(c))
        for _ in range(100):
            c.tick(DT, AREA, True)
        self.assertEqual(c.state, "sit")
        self.assertFalse(c.walking_away)
        self.assertFalse(c.roaming)
        self.assertLess(c.x, 1250)

    @unittest.skipUnless(sys.platform == "darwin", "native canvas")
    def test_reactions_stay_inside_canvas(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()
        for z in (*CENTRES, "annoyed"):
            c = Cat(0, 0, state="pet", pet_zone=z)
            for i in range(45):
                c.elapsed = i * DT
                img = canvas.render(c, angry=z == "annoyed")
                alpha = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))[3::4]
                self.assertFalse(any(alpha[:80] + alpha[-80:] + alpha[::80] + alpha[79::80]), (z, i))
