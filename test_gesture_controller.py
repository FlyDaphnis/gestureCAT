import unittest

from gesture_controller import is_pinch, normalized_to_screen


class Landmark:
    def __init__(self, x, y):
        self.x = x
        self.y = y


class GestureControllerTests(unittest.TestCase):
    def test_normalized_position_maps_to_screen_and_clamps(self):
        self.assertEqual(normalized_to_screen(0.5, 0.25, 1000, 800), (500, 200))
        self.assertEqual(normalized_to_screen(-1, 2, 1000, 800), (0, 799))

    def test_pinch_is_true_when_thumb_and_index_are_close(self):
        landmarks = [Landmark(0, 0) for _ in range(21)]
        landmarks[4] = Landmark(0.40, 0.40)
        landmarks[8] = Landmark(0.43, 0.44)
        self.assertTrue(is_pinch(landmarks, threshold=0.06))

    def test_pinch_is_false_when_thumb_and_index_are_far_apart(self):
        landmarks = [Landmark(0, 0) for _ in range(21)]
        landmarks[4] = Landmark(0.20, 0.20)
        landmarks[8] = Landmark(0.80, 0.80)
        self.assertFalse(is_pinch(landmarks, threshold=0.06))


if __name__ == "__main__":
    unittest.main()
