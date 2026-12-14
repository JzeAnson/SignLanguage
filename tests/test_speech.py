import unittest
from unittest.mock import patch

from src.speech import Speech


class SpeechTests(unittest.TestCase):
    @patch("src.speech.subprocess.Popen")
    def test_serial_playback_and_stop(self, launch):
        speech = Speech()
        speech.engine = "say"
        speech.windows = False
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

    @patch("src.speech.sys.platform", "win32")
    @patch("src.speech.shutil.which", return_value="powershell.exe")
    @patch("src.speech.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True)
    @patch("src.speech.subprocess.Popen")
    def test_windows_reads_unicode_as_data(self, launch, which):
        text = "Hello ' $name 你好"
        def check(args, stdin, creationflags):
            self.assertEqual(args[0], "powershell.exe")
            self.assertNotIn(text, args[-1])
            self.assertEqual(stdin.read().decode("utf-8"), text)
            self.assertEqual(creationflags, 0x08000000)

        launch.side_effect = check
        speech = Speech()
        speech.pending.append(text)
        self.assertTrue(speech.poll())
        which.assert_called_once_with("powershell.exe")
