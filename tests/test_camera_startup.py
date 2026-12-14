import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np

from src.camera import WebcamStream

from src.ui import ASLTranslatorApp


class CameraStartupTests(unittest.TestCase):
    def test_slow_open_can_be_cancelled_and_retried(self):
        # Use fake widgets and a blocked camera so this test needs no display or webcam.
        app = Mock()
        app._switching = False
        app._worker_thread = None
        app._stop_requested = threading.Event()
        app._run_camera.side_effect = lambda: ASLTranslatorApp._run_camera(app)
        app.camera.is_closing.return_value = False
        app._finish_camera.side_effect = lambda: ASLTranslatorApp._finish_camera(app)
        opening = threading.Event()
        resume = threading.Event()

        def slow_open():
            opening.set()
            resume.wait(timeout=2)
            return True, "Camera started"

        app.camera.start.side_effect = slow_open
        try:
            ASLTranslatorApp.toggle_camera(app)
            self.assertTrue(opening.wait(timeout=1))
            self.assertTrue(app._worker_thread.is_alive())
            self.assertEqual(app.toggle_btn.configure.call_args.kwargs["text"], "Stop Camera")
            ASLTranslatorApp.toggle_camera(app)
            app.camera.start.assert_called_once()
            self.assertTrue(app._stop_requested.is_set())
        finally:
            resume.set()
            app._worker_thread.join(timeout=1)

        ASLTranslatorApp._poll_ui(app)
        self.assertIsNone(app._worker_thread)
        app.camera.stop.assert_called_once()
        self.assertEqual(app.toggle_btn.configure.call_args.kwargs["state"], "normal")
        app._inference_loop.assert_not_called()
        self.assertEqual(app.status_label.configure.call_args.kwargs["text"], "Camera off")

    def test_stop_clears_preview_before_camera_release(self):
        app = Mock()
        app._switching = False
        app._starting = False
        app._stop_requested = threading.Event()
        app._clear_preview.side_effect = lambda message: ASLTranslatorApp._clear_preview(app, message)
        app.camera.is_closing.return_value = False
        app._finish_camera.side_effect = lambda: ASLTranslatorApp._finish_camera(app)
        app._worker_thread.is_alive.return_value = True

        ASLTranslatorApp.toggle_camera(app)
        self.assertTrue(app._stop_requested.is_set())
        self.assertIsNone(app._preview)
        app.video_label.configure.assert_called_once_with(image="", text="Closing camera…")
        app.letter_label.configure.assert_called_once_with(text="-", font=app._font_letter)
        ASLTranslatorApp.toggle_camera(app)
        app.camera.request_stop.assert_called_once()
        ASLTranslatorApp._poll_ui(app)
        app._frame_queue.get_nowait.assert_not_called()
        app.toggle_btn.configure.assert_called_once_with(text="Stopping…", state="disabled")

        app._worker_thread.is_alive.return_value = False
        ASLTranslatorApp._poll_ui(app)
        self.assertEqual(app.toggle_btn.configure.call_args.kwargs["state"], "normal")
        self.assertIsNone(app._worker_thread)

    def test_stop_during_read_skips_prediction(self):
        app = Mock()
        app._switching = False
        app._stop_requested = threading.Event()
        app.detector.get_mode_config.return_value = {}

        def final_read(mirror):
            app._stop_requested.set()
            return True, object()

        app.camera.read.side_effect = final_read
        ASLTranslatorApp._inference_loop(app)
        app.detector.predict.assert_not_called()

    def test_failed_mode_change_restores_selection(self):
        app = Mock()
        app._switching = False
        app.MODE_MAP = ASLTranslatorApp.MODE_MAP
        app.detector.current_mode = "alphabet"
        app.detector.set_mode.side_effect = RuntimeError("Missing weights")
        ASLTranslatorApp._on_mode_change(app, "Words (8 Signs)")
        result = app.after.call_args.args[-1]
        self.assertTrue(app._switching)
        app.after.reset_mock()
        # Wait for the loader, without running Tk.
        result.put(result.get(timeout=1))
        ASLTranslatorApp._finish_switch(app, result)
        self.assertFalse(app._switching)
        app.mode_switch.set.assert_called_with("Alphabet (A-Z)")
        self.assertEqual(app.status_label.configure.call_args.kwargs["text"], "Missing weights")

    @patch("src.camera.cv2.VideoCapture")
    def test_camera_released_while_first_prediction_is_blocked(self, video):
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        released = threading.Event()
        predicting = threading.Event()
        resume = threading.Event()
        reader = video.return_value
        reader.read.return_value = True, frame
        reader.release.side_effect = released.set
        app = Mock()
        app.camera = WebcamStream()
        app._stop_requested = threading.Event()
        app._worker_thread = threading.Thread(target=ASLTranslatorApp._run_camera, args=(app,))
        app._inference_loop.side_effect = lambda: ASLTranslatorApp._inference_loop(app)
        app.detector.get_mode_config.return_value = {}
        app._mirror_enabled = False
        app._starting = True

        def predict(*args, **kwargs):
            predicting.set()
            resume.wait(timeout=3)
            return [], 20

        app.detector.predict.side_effect = predict
        app._worker_thread.start()
        try:
            self.assertTrue(predicting.wait(timeout=1))
            ASLTranslatorApp.toggle_camera(app)
            self.assertTrue(released.wait(timeout=1))
            self.assertTrue(app._worker_thread.is_alive())
            app._clear_preview.assert_called_once()
        finally:
            resume.set()
            app._worker_thread.join(timeout=2)
        self.assertFalse(app._worker_thread.is_alive())
        reader.release.assert_called_once()
        app.detector.draw_detections.assert_not_called()

    def test_preview_fits_window_and_converts_color(self):
        app = Mock()
        app._preview_size = (300, 400)
        frame = np.zeros((48, 64, 3), dtype=np.uint8)
        frame[:, :, 0] = 255
        image = ASLTranslatorApp._prepare_preview(app, frame)
        self.assertEqual(image.size, (300, 225))
        self.assertEqual(image.getpixel((0, 0)), (0, 0, 255))

    @patch("src.camera.cv2.VideoCapture")
    def test_stalled_reader_keeps_ownership_until_it_exits(self, video):
        stream = WebcamStream()
        stream._thread = Mock()
        stream._thread.is_alive.return_value = True
        stream.cap = Mock()
        stream.stop()
        stream.cap.release.assert_not_called()
        self.assertFalse(stream.start()[0])
        video.assert_not_called()
