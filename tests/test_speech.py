import unittest
from unittest.mock import patch

from src.speech import Speech


class SpeechTests(unittest.TestCase):
    @patch("src.speech.subprocess.Popen")
    def test_serial_playback_and_stop(self, launch):
        speech = Speech()
        speech.engine = "say"
        speech.pending.extend(["--help", "YES"])
        self.assertTrue(speech.poll())
        launch.assert_called_once_with(["say", "--", "--help"])
        launch.return_value.poll.side_effect = [None, 0, None]
        self.assertTrue(speech.poll())
        self.assertEqual(launch.call_count, 1)
        self.assertTrue(speech.poll())
        launch.assert_called_with(["say", "--", "YES"])
        speech.stop()
        launch.return_value.terminate.assert_called_once()
        self.assertFalse(speech.poll())

    def test_missing_engine(self):
        speech = Speech()
        speech.engine = None
        speech.pending.append("HELLO")
        with self.assertRaises(OSError):
            speech.poll()
