import unittest

from src.transcript import SignCapture, format_sign


class TranscriptTests(unittest.TestCase):
    def test_hold_dropout_release_and_repeat(self):
        capture = SignCapture()
        samples = [(0, "A"), (.2, "B"), (.3, "A"), (1, "A"), (2, "A"),
                   (3, None), (3.1, "A"), (4, "A"), (5, None), (5.5, None),
                   (6, "A"), (7, "A"), (8, "B"), (9, "B")]
        results = [capture.update(sign, now) for now, sign in samples]
        self.assertEqual([x for x in results if x], ["A", "A", "B"])
        self.assertIsNone(results[2])

    def test_spacing(self):
        self.assertEqual(format_sign("A", "alphabet", "B"), "A")
        self.assertEqual(format_sign("I", "words", ""), "I")
        self.assertEqual(format_sign("HELP", "words", "I"), " HELP")
        self.assertEqual(format_sign("HELP", "words", "\n"), "HELP")
