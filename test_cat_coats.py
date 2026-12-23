"""Pixel checks for both coats and the articulated poses they share."""

import sys
import unittest

from cat_model import HEADROOM, POSES, SIZE, Cat
from cat_motion import hanging_pose


def pixels(img):
    import Quartz as Q

    return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))


def count(data, color):
    return data.count(bytes((*color, 255)))


@unittest.skipUnless(sys.platform == "darwin", "native Quartz canvas")
class CoatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from cat_drawing import Canvas

        cls.black = Canvas()
        cls.tux = Canvas(coat="tuxedo")
        cls.tall = Canvas(SIZE + HEADROOM, coat="tuxedo")

    def test_distinct_face_bib_and_white_socks(self):
        cat = Cat(0, 0, right=True)
        data = pixels(self.tux.render(cat))
        self.assertTrue(data != pixels(self.black.render(cat)))
        from cat_coats import GOLD, IVORY, PINK

        self.assertGreater(count(data, GOLD), 7)
        self.assertGreaterEqual(count(data, PINK), 2)
        self.assertGreater(count(data[: 31 * 320], IVORY), 25)
        self.assertGreater(count(data[31 * 320 : 46 * 320], IVORY), 35)
        self.assertGreater(count(data[55 * 320 :], IVORY), 9)

    def test_eyes_blink_glare_and_follow_the_swing(self):
        from cat_coats import GOLD, IVORY

        cat = Cat(0, 0, right=True)
        normal = pixels(self.tux.render(cat))
        angry = pixels(self.tux.render(cat, angry=True))
        self.assertTrue(normal != angry)
        self.assertGreater(count(angry, GOLD), 0)
        cat.elapsed = 1.18
        self.assertEqual(count(pixels(self.tux.render(cat)), GOLD), 0)
        glances = []
        for d in (-1, 0, 1):
            cat.lift_pose = hanging_pose(0.5, gaze=d)
            img = pixels(self.tall.render(cat))
            self.assertGreater(count(img, IVORY), 100)
            glances.append(img)
        self.assertEqual(len(set(glances)), 3)

    def test_eye_pixels_match_original_for_every_expression(self):
        from cat_coats import FACE, GOLD
        from cat_drawing import SWATCH

        def eye_mask(image, *tones):
            raw = pixels(image)
            colors = {bytes((*tone, 255)) for tone in tones}
            return {i // 4 for i in range(0, len(raw), 4) if raw[i : i + 4] in colors}

        pairs = list(zip(self.black.faces, self.tux.faces))
        pairs.append((self.black.angry_face, self.tux.angry_face))
        for gaze in range(-2, 3):
            pairs.extend(zip(self.black.lowered_faces[gaze], self.tux.lowered_faces[gaze]))
        for i, (original, painted) in enumerate(pairs):
            self.assertEqual(eye_mask(original, SWATCH["W"]), eye_mask(painted, GOLD, FACE["y"]), i)

    def test_chest_is_behind_foreleg(self):
        import Quartz as Q

        from cat_coats import BLACK, IVORY, PEARL
        from cat_drawing import FUR, Canvas
        from cat_motion import pose

        # Compare the composited pose with a separately drawn foreground limb.
        leg = Canvas(coat="tuxedo")
        pale = {bytes((*tone, 255)) for tone in (IVORY, PEARL)}
        dark = bytes((*BLACK, 255))

        def check_frame(cat, frame):
            p = pose(cat)
            Q.CGContextClearRect(leg.ctx, ((0, 0), (120, 96)))
            if p.walk_weight == 1:
                leg.leg_shape(leg.leg_plan(p, 3), 3, FUR, 0)
            else:
                leg.limb(p, 3, foreground=True)
            # The head can cover the top of the raised shoulder.
            leg.face(p)
            mask = pixels(Q.CGBitmapContextCreateImage(leg.ctx))
            composite = pixels(self.tux.render(cat))
            self.assertEqual(composite[3::4], pixels(self.black.render(cat))[3::4], frame)
            overlaps = [
                k
                for k in range(0, len(mask), 4)
                if mask[k : k + 4] == dark and composite[k : k + 4] in pale
            ]
            self.assertEqual(overlaps, [], frame)

        cat = Cat(0, 0, right=True)
        check_frame(cat, "sit")
        for i in range(42):
            cat.greeting.update(cat, (100, 32), 1 / 30)
            check_frame(cat, ("highfive", i))
        cat = Cat(0, 0, state="walk", right=True)
        for i in range(48):
            cat.phase = i / 48
            check_frame(cat, ("walk", i))

    def test_walking_cache_isolated_and_all_paws_white(self):
        from cat_coats import IVORY, SHADOW

        cat = Cat(0, 0, state="walk")
        visible_bib = []
        for i in range(48):
            cat.phase = i / 48
            original = pixels(self.black.render(cat))
            painted = pixels(self.tux.render(cat))
            self.assertEqual(painted[3::4], original[3::4], i)
            self.assertGreater(count(painted[49 * 320 :], IVORY), 5)
            self.assertGreater(count(painted[49 * 320 :], SHADOW), 2)
            # Include the top of the bib, which stays visible even at full extension.
            throat = b"".join(painted[row * 320 + 50 * 4 : row * 320 + 60 * 4] for row in range(37, 44))
            visible_bib.append(count(throat, IVORY))
            self.assertEqual(pixels(self.black.render(cat)), original)
        self.assertGreater(min(visible_bib), 8)
        self.assertGreater(max(visible_bib) - min(visible_bib), 10)

    def test_all_actions_fit_and_have_white_markings(self):
        from cat_coats import IVORY
        from cat_model import DURATION

        for action in sorted(POSES):
            cat = Cat(0, 0, state=action)
            for i in range(22):
                cat.elapsed = i * min(2.7, DURATION[action]) / 22
                cat.phase = i / 22
                data = pixels(self.tux.render(cat))
                mask = data[3::4]
                self.assertTrue(mask == pixels(self.black.render(cat))[3::4], (action, i))
                self.assertFalse(any(mask[:80] + mask[-80:] + mask[::80] + mask[79::80]), (action, i))
                self.assertGreater(count(data, IVORY), 40, (action, i))

    def test_greetings_keep_paw_pads_heart_and_sparkles(self):
        from cat_coats import IVORY, PINK

        cat = Cat(0, 0, right=True)
        for _ in range(26):
            cat.greeting.update(cat, (100, 32), 1 / 30)
        slap = pixels(self.tux.render(cat))
        self.assertGreater(count(slap[36 * 320 :], PINK), 6)
        self.assertGreater(count(slap, (255, 195, 69)), 0)
        cat.greeting.clear()
        for _ in range(68):
            cat.greeting.update(cat, (95, 58), 1 / 30)
        cheek = pixels(self.tux.render(cat))
        self.assertGreater(count(cheek, (243, 83, 120)), 0)
        self.assertGreater(count(cheek, IVORY), 80)

    def test_lift_keeps_the_same_silhouette_during_swing(self):
        from cat_coats import IVORY
        from cat_drawing import Canvas

        plain = Canvas(SIZE + HEADROOM)
        cat = Cat(0, 0)
        for i in range(26):
            angle = (i - 13) / 30
            cat.lift_pose = hanging_pose(i / 12, angle, -angle, angle, fore_angle=angle, gaze=angle * 2)
            raw = pixels(self.tall.render(cat))
            self.assertTrue(raw[3::4] == pixels(plain.render(cat))[3::4], i)
            self.assertGreater(count(raw, IVORY), 105)
