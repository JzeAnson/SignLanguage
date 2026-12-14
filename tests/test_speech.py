import base64
import io
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from src.speech import Speech


class SpeechTests(unittest.TestCase):
    def setUp(self):
        self.process = MagicMock()
        self.process.__enter__.return_value = self.process
        self.process.poll.return_value = None
        self.process.stdin = io.BytesIO()
        self.process.stdout = io.BytesIO(b"ok\nok\n")
        popen = patch("src.speech.subprocess.Popen", return_value=self.process)
        self.launch = popen.start()
        self.addCleanup(popen.stop)
        self.speech = Speech()
        self.speech.engine = "osascript"
        self.speech.platform = "darwin"
        self.addCleanup(self.shutdown)

    def shutdown(self):
        session = self.speech.session
        self.speech.stop()
        if session:
            session.thread.join(timeout=1)
            self.assertFalse(session.thread.is_alive())

    def wait_until_idle(self):
        deadline = time.monotonic() + 1
        while self.speech.poll():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.005)

    def test_warm_engine_plays_next_sign_without_waiting_for_tk(self):
        self.speech.warm_up()
        session = self.speech.session
        self.speech.speak("YES")
        self.speech.speak("HELP")
        self.wait_until_idle()
        self.assertIs(self.speech.session, session)
        self.assertEqual(self.process.stdin.getvalue(), b"WUVT\nSEVMUA==\n")
        self.launch.assert_called_once()
        self.assertEqual(self.launch.call_args.args[0][0], "osascript")

    @patch("src.speech.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True)
    def test_windows_reads_multiline_unicode_as_data(self):
        self.speech.platform = "win32"
        self.speech.engine = "powershell.exe"
        text = "Hello ' $name\n你好"
        self.speech.speak(text)
        self.wait_until_idle()
        args = self.launch.call_args.args[0]
        self.assertEqual(args[0], "powershell.exe")
        self.assertNotIn(text, args[-1])
        self.assertEqual(self.process.stdin.getvalue(), base64.b64encode(text.encode()) + b"\n")
        self.assertEqual(self.launch.call_args.kwargs["creationflags"], 0x08000000)

    def test_stop_cancels_blocked_playback_and_discards_pending(self):
        reading = threading.Event()
        stopped = threading.Event()
        self.process.terminate.side_effect = stopped.set

        def blocked():
            reading.set()
            stopped.wait(timeout=2)
            return b""

        self.process.stdout = MagicMock()
        self.process.stdout.readline.side_effect = blocked
        self.speech.speak("A")
        self.speech.speak("B")
        self.assertTrue(reading.wait(timeout=1))
        self.assertTrue(self.speech.poll())
        self.shutdown()
        self.assertTrue(stopped.is_set())
        self.assertFalse(self.speech.poll())
        self.assertEqual(self.process.stdin.getvalue(), b"QQ==\n")

    def test_failed_engine_reports_error_and_can_restart(self):
        self.process.stdout = io.BytesIO()
        self.speech.speak("A")
        self.speech.session.thread.join(timeout=1)
        with self.assertRaises(OSError):
            self.speech.poll()
        self.assertIsNone(self.speech.session)
        self.process.stdout = io.BytesIO(b"ok\n")
        self.speech.speak("B")
        self.wait_until_idle()
        self.assertEqual(self.launch.call_count, 2)

    def test_missing_engine(self):
        self.speech.engine = None
        with self.assertRaises(OSError):
            self.speech.speak("HELLO")
