import shutil
import subprocess
from collections import deque


class Speech:
    """Run one local speech process at a time, polled by Tk."""

    def __init__(self):
        self.engine = shutil.which("say") or shutil.which("espeak-ng") or shutil.which("espeak")
        self.pending = deque()
        self.process = None

    def stop(self):
        self.pending.clear()
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
            self.process = None

    def poll(self):
        if self.process is not None:
            result = self.process.poll()
            if result is None:
                return True
            self.process = None
            if result:
                raise OSError("Speech engine failed")
        if not self.pending:
            return False
        if not self.engine:
            raise OSError("No speech engine")
        self.process = subprocess.Popen([self.engine, "--", self.pending.popleft()])
        return True
