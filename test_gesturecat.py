import unittest
from types import SimpleNamespace
from unittest.mock import patch

from cat_model import (
    DURATION,
    HEADROOM,
    POSES,
    SIZE,
    STRIDE,
    WIDTH,
    Cat,
    hand_point,
    paw,
)
from pet_gestures import Finger


class CatTests(unittest.TestCase):
    area = (0, 40, 1000, 700)

    def test_walk_faces_motion_even_if_target_changes(self):
        cat = Cat(400, 200)
        cat.act("walk")
        for target in (700, 100):
            cat.target = target, 200
            old_x = cat.x
            cat.tick(.05, self.area)
            self.assertEqual(cat.mirrored, cat.x < old_x)

    def test_paw_stays_on_ground_during_stance_and_lifts_on_return(self):
        a, b = paw(.1), paw(.5)
        self.assertAlmostEqual(a[0] - b[0], .4 * STRIDE)
        self.assertEqual(a[1], 0)
        self.assertEqual(b[1], 0)
        self.assertGreater(paw(.8)[1], 0)
        self.assertEqual(paw(0), paw(1))

    def test_gait_tracks_displacement_and_stops_on_hover(self):
        cat = Cat(400, 200, target=(800, 240))
        cat.act("walk")
        for _ in range(12):
            cat.tick(.033, self.area)
            self.assertAlmostEqual(cat.phase * STRIDE, cat.x - 400)
        cat.tick(.1, self.area, hover=True)
        self.assertEqual(cat.phase, 0)
        self.assertEqual(cat.state, "sit")

    def test_auto_paths_are_shallow_and_end_inside_screen(self):
        for x in (0, 450, 1000-WIDTH):
            cat = Cat(x, 300)
            cat.tick(4, self.area)
            tx, ty = cat.target
            self.assertLessEqual(abs(ty - 300), abs(tx - x) * .25)
            self.assertTrue(0 <= tx <= 1000-WIDTH)
            for _ in range(200):
                cat.tick(.033, self.area)
                if cat.state == "sit":
                    break
            self.assertEqual((cat.x, cat.y), (tx, ty))

    def test_drag_stays_inside_visible_desktop(self):
        cat = Cat(0, 0)
        cat.place(-50, 1000, self.area)
        self.assertEqual((cat.x, cat.y), (0, 740 - SIZE - HEADROOM))
        cat.place(1200, -10, self.area)
        self.assertEqual((cat.x, cat.y), (1000 - WIDTH, 40))

    def test_hover_stops_walking_and_pet_expires(self):
        cat = Cat(100, 100)
        with patch("cat_model.random.random", return_value=.75):
            cat.tick(4, self.area)
        self.assertEqual(cat.state, "walk")
        pos = cat.x, cat.y
        cat.tick(.1, self.area, hover=True)
        self.assertEqual((cat.x, cat.y, cat.state), (*pos, "sit"))
        cat.act("pet")
        cat.tick(1.6, self.area)
        self.assertEqual(cat.state, "sit")

    def test_finger_maps_to_cat_only_inside_hitbox(self):
        cat = Cat(500, 350)
        self.assertTrue(cat.contains(*hand_point(.55, .5, (0, 0, 1001, 801))))
        self.assertFalse(cat.contains(*hand_point(.55, .1, (0, 0, 1001, 801))))
        self.assertEqual(hand_point(0, 0, (-10, 50, 100, 100)), (-10, 149))

    def test_every_action_has_an_articulated_pose(self):
        self.assertEqual(DURATION.keys(), POSES)
        self.assertFalse({"feed", "sleep", "play"} & POSES)
        self.assertIn("pounce", POSES)

    def test_one_pinch_per_release_even_after_tracking_loss(self):
        finger = Finger()
        hand = [SimpleNamespace(x=.5, y=.5) for _ in range(21)]
        def pinch(distance):
            hand[4].x = .5 + distance
            return finger.update(hand)[1]
        self.assertFalse(pinch(.02))
        self.assertFalse(pinch(.1))
        self.assertTrue(pinch(.02))
        self.assertFalse(pinch(.07))
        self.assertFalse(pinch(.03))
        self.assertEqual(finger.update(None), (None, False))
        self.assertFalse(pinch(.01))
        self.assertFalse(pinch(.2))
        self.assertTrue(pinch(.01))
