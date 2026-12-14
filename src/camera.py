import threading
import cv2


class WebcamStream:
    def __init__(self, src: int = 0, width: int = 640, height: int = 480):
        self.src = src
        self.width = width
        self.height = height
        self.cap = None
        self.frame = None
        self.ret = False
        self.running = False
        self._fresh = threading.Event()
        self._lock = threading.Lock()
        self._thread = None

    def start(self) -> tuple[bool, str]:
        self.cap = cv2.VideoCapture(self.src)
        if not self.cap.isOpened():
            return False, f"Could not open webcam (index {self.src}). Check camera permissions or close other apps using it."

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        self.ret, self.frame = self.cap.read()
        if not self.ret:
            self.cap.release()
            return False, "Webcam opened, but failed to read initial frame."

        self._fresh.set()
        self.running = True
        self._thread = threading.Thread(target=self._update, daemon=True)
        self._thread.start()
        return True, "Camera started."

    def _update(self) -> None:
        while self.running and self.cap is not None:
            ret, frame = self.cap.read()
            with self._lock:
                self.ret = ret
                if ret:
                    self.frame = frame
                    self._fresh.set()

    def read(self, mirror: bool = True):
        # Count each camera frame only once, even when the GPU is faster than the camera.
        if not self._fresh.wait(timeout=0.1):
            return False, None
        with self._lock:
            self._fresh.clear()
            if not self.running or not self.ret or self.frame is None:
                return False, None
            frame = self.frame.copy()

        if mirror:
            frame = cv2.flip(frame, 1)
        return True, frame

    def request_stop(self) -> None:
        # Wake a waiting reader without making the UI wait for the camera driver.
        self.running = False
        self._fresh.set()

    def stop(self) -> None:
        self.request_stop()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None
        self.frame = None
        self.ret = False
