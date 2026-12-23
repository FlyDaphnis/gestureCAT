"""Checks for the gesturecat rig, without using the desktop or the camera."""

import sys
import unittest
from pathlib import Path

from cat_model import (
    DURATION,
    FLIGHT,
    HEADROOM,
    POSES,
    SIZE,
    STRIDE,
    TAKEOFF,
    WALK_FRAMES,
    WIDTH,
    Cat,
)
from cat_motion import HIND_LAND, HIND_RELEASE, pose


class MotionTests(unittest.TestCase):
    def test_walk_cycle_closes_and_head_stays_level(self):
        cat = Cat(0, 0, state="walk")
        frames = []
        for i in range(49):
            cat.phase = i / 48
            frames.append(pose(cat))
        self.assertEqual(frames[0].legs, frames[-1].legs)

        def excursion(points):
            return max(points) - min(points)

        self.assertAlmostEqual(excursion([p.head[1] for p in frames]), 1.88, delta=0.03)
        self.assertAlmostEqual(excursion([p.hip[1] for p in frames]), 2.2, delta=0.03)
        self.assertEqual(excursion([p.tail[-1][0] for p in frames]), 10)
        for p in frames:
            self.assertGreaterEqual(p.shoulder[0] - p.hip[0], 40)
            self.assertAlmostEqual(p.head[0] - p.shoulder[0], 10, delta=0.31)
            self.assertGreaterEqual(sum(leg[3][1] == 9 for leg in p.legs), 2)
            self.assertGreater(p.tail[-1][1], p.head[1])

    def test_probe_taps_then_sits(self):
        cat = Cat(0, 0, state="probe", elapsed=0.82)
        raised = pose(cat)
        self.assertLess(raised.head[1], raised.hip[1])
        self.assertGreater(raised.legs[3][-1][1], raised.legs[1][-1][1])
        cat.elapsed = 1.1
        self.assertEqual(pose(cat).legs[3][-1][1], 9)
        cat.elapsed = 2.8
        self.assertEqual(pose(cat).sitting, 1)

    def test_ball_waits_for_paw_then_rolls(self):
        cat = Cat(0, 0, state="pounce", elapsed=0.9)
        p = pose(cat)
        self.assertLess(abs(p.ball[0] - p.legs[3][-1][0]), 5)
        cat.elapsed = 1.4
        self.assertGreater(pose(cat).ball[0], p.ball[0])

    def test_seated_tail_flick_and_gaze_with_mirroring(self):
        for right in (True, False):
            cat = Cat(0, 0, right=right)
            cat.look_at((175, 150), 0.4)
            self.assertTrue(cat.focused)
            a = pose(cat)
            self.assertEqual(a.look > 0, right)
            self.assertGreater(a.tilt, 0)
            cat.elapsed = 0.47
            b = pose(cat)
            self.assertEqual(a.tail[0], b.tail[0])
            self.assertGreater(b.tail[-1][1], a.tail[-1][1] + 6)
            cat.look_at((500, 900), 0.9)
            self.assertFalse(cat.focused)
            self.assertAlmostEqual(cat.gaze_x, 0, places=2)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_seated_tail_contacts_the_paw_line_between_taps(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()
        for state in ("sit", "watch"):
            c = Cat(0, 0, state=state)
            heights = []
            for i in range(round(DURATION[state] * 30)):
                c.elapsed = i / 30
                image = canvas.render(c)
                alpha = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(image)))[3::4]
                width = Q.CGImageGetWidth(image)

                def bottom(left, right, alpha=alpha, width=width):
                    return max(j // width for j, v in enumerate(alpha) if v and left <= j % width < right)

                floor = bottom(48, 53)
                self.assertLessEqual(bottom(0, 19), floor)
                heights.append(floor - bottom(0, 9))
            self.assertGreater(heights.count(0), len(heights) / 2)
            self.assertGreaterEqual(max(heights[:20]), 2)
            self.assertEqual(heights[21], 0)
            self.assertGreater(max(heights[22:30]), 0)
            self.assertEqual(max(heights[31:63]), 0)
            self.assertGreater(max(heights[65:85]), 0)
            self.assertEqual(heights[-1], 0)

    def test_jump_stays_on_screen_and_moves_hitbox(self):
        area = (0, 0, 900, 700)
        for y in (20, 550, 568):
            cat = Cat(100, y)
            cat.place(100, y, area)
            cat.act("jump")
            cat.elapsed = TAKEOFF + FLIGHT / 2
            self.assertLessEqual(cat.display_y + SIZE + HEADROOM, 700)
            self.assertTrue(cat.contains(130, cat.display_y + 50))
            if y == 20:
                self.assertFalse(cat.contains(130, y + 10))
            cat.elapsed = TAKEOFF + FLIGHT + 0.01
            self.assertEqual(cat.display_y, y)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_v3_eyes_and_nose_on_whole_pixels(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()
        for action, t, eye_height in (("walk", 0, 6), ("sit", 0, 6), ("watch", 2.1, 6), ("pet", 0.5, 0)):
            img = canvas.render(Cat(0, 0, state=action, elapsed=t))
            w, h = Q.CGImageGetWidth(img), Q.CGImageGetHeight(img)
            self.assertEqual(w * SIZE, h * WIDTH)
            data = bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))
            pixels = [data[i : i + 4] for i in range(0, len(data), 4)]
            self.assertEqual(pixels.count(bytes.fromhex("e26794ff")), 3)
            self.assertEqual(pixels.count(bytes.fromhex("c44d8bff")), 1)
            eyes = [i for i, color in enumerate(pixels) if color == bytes.fromhex("fffcf7ff")]
            if eye_height:
                self.assertEqual(
                    eyes, [eyes[0] + row * w + dx for row in range(eye_height) for dx in (0, 1, 8, 9)]
                )
            else:
                self.assertEqual(
                    eyes, [eyes[0] + dx for dx in (0, 1, 8, 9, w - 1, w + 2, w + 7, w + 10)]
                )

    def test_planted_front_paw_stays_in_place_in_either_direction(self):
        for sign in (-1, 1):
            cat = Cat(300, 40, "walk", target=(300 + 200 * sign, 40))
            for _ in range(20):
                cat.tick(1 / 30, (0, 0, 900, 700))
                paw = pose(cat).legs[3][3]
                self.assertEqual(paw[1], 9)
                self.assertAlmostEqual(cat.x + sign * paw[0], 300 + sign * 99)
            self.assertAlmostEqual(cat.phase * STRIDE, abs(cat.x - 300))

    def test_hind_paws_plant_through_wrap_and_drive_in_both_directions(self):
        # Each stance crosses the cycle seam. Follow the same toe in screen points.
        for sign in (-1, 1):
            for j, offset in ((2, 0), (0, 6)):
                planted = []
                for sample in range(int((HIND_LAND - WALK_FRAMES) * 4), int(HIND_RELEASE * 4) + 1):
                    step = sample / 4
                    x = 300 + sign * step * STRIDE / WALK_FRAMES
                    cat = Cat(x, 40, "walk", right=sign > 0, phase=(step + offset) / WALK_FRAMES)
                    toe = pose(cat).legs[j][-1]
                    self.assertEqual(toe[1], 9)
                    planted.append(x + (WIDTH - toe[0] if cat.mirrored else toe[0]))
                self.assertAlmostEqual(min(planted), max(planted))

    def test_hock_opens_then_folds_after_toe_off(self):
        for j, offset in ((2, 0), (0, 6)):

            def rear(step, offset=offset, j=j):
                return pose(Cat(0, 0, "walk", phase=(step + offset) / WALK_FRAMES)).legs[j]

            load, push, swing = rear(3.5), rear(HIND_RELEASE), rear(7.25)
            # The hip rises as the hock opens and the toe stays behind the body.
            self.assertGreater(push[0][1], load[0][1] + 1.5)
            self.assertGreater(push[2][1], load[2][1] + 2)
            self.assertGreater(push[2][0], push[-1][0] + 4)
            self.assertGreater(push[0][0] - push[-1][0], 23)
            self.assertEqual(push[-1][1], 9)
            self.assertGreater(swing[-1][1], 15)
            self.assertGreater(swing[1][0] - swing[2][0], 11)
            self.assertEqual(rear(HIND_LAND)[-1][1], 9)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_rendered_rear_contact_narrows_around_fixed_toe(self):
        from cat_drawing import Canvas

        canvas = Canvas()
        for j, offset in ((2, 0), (0, 24)):
            contact = []
            for i in range(12, 23):
                p = pose(Cat(0, 0, "walk", phase=(i + offset) / 48))
                _, (x, bottom, rows, _) = canvas.leg_plan(p, j)
                self.assertEqual(bottom, 3)
                left, right = rows[0]
                contact.append(set(range(i + x + left, i + x + right + 1)))
            self.assertGreaterEqual(len(contact[0]), 5)
            self.assertEqual(len(contact[-1]), 2)
            self.assertTrue(all(contact[-1] <= planted for planted in contact))

    def test_rise_to_walk_and_settle_after_driving_off(self):
        cat = Cat(120, 40, "walk", phase=HIND_RELEASE / WALK_FRAMES)
        extended = pose(cat)
        cat.act("sit")
        self.assertEqual(pose(cat).legs, extended.legs)
        cat.elapsed = 0.5
        self.assertEqual(pose(cat).walk_weight, 0)
        self.assertEqual(pose(cat).sitting, 1)
        cat.act("walk")
        self.assertEqual(pose(cat).walk_weight, 0)
        cat.elapsed = 0.3
        self.assertEqual(pose(cat).walk_weight, 1)

    def test_stop_starts_from_last_stride(self):
        for state in ("sit", "watch", "probe", "pet"):
            cat = Cat(0, 0, state="walk", phase=0.72)
            before = pose(cat)
            cat.act(state)
            after = pose(cat)
            self.assertEqual(before.legs, after.legs)
            self.assertEqual(before.head, after.head)
            cat.elapsed = 0.5
            self.assertEqual(pose(cat).walk_weight, 0)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_walk_preserves_v4_outside_the_tapered_tail(self):
        import Quartz as Q

        from cat_drawing import PIXEL, Canvas

        path = bytes(Path(__file__).resolve().parent / "docs/walk-v4-sprites.png")
        url = Q.CFURLCreateFromFileSystemRepresentation(None, path, len(path), False)
        source = Q.CGImageSourceCreateWithURL(url, None)
        sheet = Q.CGImageSourceCreateImageAtIndex(source, 0, None)

        def rgba(img):
            return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))

        expected = rgba(sheet)
        self.assertEqual(len(expected), 320 * 192 * 4)
        canvas = Canvas()
        for i in range(WALK_FRAMES):
            cat = Cat(0, 0, state="walk", phase=i / WALK_FRAMES)
            actual = rgba(canvas.render(cat))
            ref = bytearray()
            for row in range(64):
                start = ((i // 4 * 64 + row) * 320 + i % 4 * 80) * 4
                ref.extend(expected[start : start + 80 * 4])
            # Only the upright tail occupies this corner of the walk canvas.
            for row in range(64):
                start = (row * 80 + (22 if row < 24 else 0)) * 4
                end = (row + 1) * 80 * 4
                self.assertEqual(actual[start:end], ref[start:end], (i, row))
            # Keep the tip at its animated anchor while removing the round cap.
            self.assertLess(sum(actual[3::4]), sum(ref[3::4]))
            x, y = pose(cat).tail[-1]
            tip = (63 - int(y / PIXEL)) * 80 + int(x / PIXEL)
            self.assertEqual(actual[4 * tip + 3], 255)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_walk_cache_keeps_expressions_live_and_feet_grounded(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()

        def pixels(phase, time):
            img = canvas.render(Cat(0, 0, state="walk", phase=phase, elapsed=time))
            return bytes(Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(img)))

        for i in range(48):
            alpha = pixels(i / 48, 0)[3::4]
            self.assertTrue(any(alpha[60 * 80 : 61 * 80]))
            self.assertFalse(any(alpha[61 * 80 :]))
        self.assertEqual(pixels(0, 0), pixels(1, 0))
        self.assertNotEqual(pixels(0, 0), pixels(0, 1.17))
        self.assertNotEqual(pixels(0, 0), pixels(0, 0.81))
        self.assertEqual(len(canvas.walk_frames), 48)

    @unittest.skipUnless(sys.platform == "darwin", "uses the native macOS canvas")
    def test_every_frame_fits_canvas(self):
        import Quartz as Q

        from cat_drawing import Canvas

        canvas = Canvas()
        for action in sorted(POSES):
            cat = Cat(0, 0, state=action)
            for i in range(int(DURATION[action] * 30)):
                cat.elapsed = i / 30
                cat.phase = cat.elapsed % 1
                image = canvas.render(cat)
                data = Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(image))
                alpha = bytes(data)[3::4]
                self.assertTrue(any(alpha))
                w = Q.CGImageGetWidth(image)
                edge = alpha[:w] + alpha[-w:] + alpha[::w] + alpha[w - 1 :: w]
                self.assertFalse(any(edge), (action, i))
