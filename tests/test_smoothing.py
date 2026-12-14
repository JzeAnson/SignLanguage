import unittest

from src.smoothing import DetectionSmoother


def sign(label, x=0):
    return {"label": label, "conf": 0.8, "bbox": (x, 0, x + 100, 100)}


class SmoothingTests(unittest.TestCase):
    def setUp(self):
        self.filter = DetectionSmoother(7)
        self.update = self.filter.update

    def test_ignore_single_flash(self):
        self.assertEqual(self.update([sign("A")]), [])
        self.assertEqual(self.update([]), [])

    def test_short_gaps_then_clear(self):
        self.update([sign("A")])
        stable = self.update([sign("A")])
        self.assertEqual(stable, [sign("A")])
        self.assertEqual(self.update([]), stable)
        self.assertEqual(self.update([]), stable)
        self.assertEqual(self.update([]), [])

    def test_label_change_and_jitter(self):
        for _ in range(7):
            self.update([sign("A")])
        result = self.update([sign("B", 10)])[0]
        self.assertEqual(result["label"], "A")
        self.assertTrue(0 < result["bbox"][0] < 10)
        for _ in range(3):
            result = self.update([sign("B", 10)])[0]
        self.assertEqual(result["label"], "B")

    def test_separate_boxes(self):
        hands = [sign("A"), sign("B", 200)]
        self.update(hands)
        self.assertEqual(self.update(hands[::-1]), hands)

    def test_disabled(self):
        self.assertEqual(DetectionSmoother(1).update([sign("B")]), [sign("B")])
