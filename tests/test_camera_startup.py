import threading
import unittest
from unittest.mock import Mock

from src.ui import ASLTranslatorApp


class CameraStartupTests(unittest.TestCase):
    def test_slow_open_ignores_duplicate_clicks_and_allows_retry(self):
        # Use fake widgets and a blocked camera so this test needs no display or webcam.
        app = Mock()
        app._worker_thread = None
        app._stop_requested = threading.Event()
        app._run_camera.side_effect = lambda: ASLTranslatorApp._run_camera(app)
        app._finish_camera.side_effect = lambda: ASLTranslatorApp._finish_camera(app)
        opening = threading.Event()
        resume = threading.Event()

        def slow_open():
            opening.set()
            resume.wait(timeout=2)
            return False, "Camera busy"

        app.camera.start.side_effect = slow_open
        try:
            ASLTranslatorApp.toggle_camera(app)
            self.assertTrue(opening.wait(timeout=1))
            self.assertTrue(app._worker_thread.is_alive())
            app.toggle_btn.configure.assert_called_with(text="Starting…", state="disabled")
            ASLTranslatorApp.toggle_camera(app)
            app.camera.start.assert_called_once()
            self.assertFalse(app._stop_requested.is_set())
        finally:
            resume.set()
            app._worker_thread.join(timeout=1)

        ASLTranslatorApp._poll_ui(app)
        self.assertIsNone(app._worker_thread)
        app.camera.stop.assert_called_once()
        self.assertEqual(app.toggle_btn.configure.call_args.kwargs["state"], "normal")
        self.assertEqual(app.status_label.configure.call_args.kwargs["text"], "Camera busy")
