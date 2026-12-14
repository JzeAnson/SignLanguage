import shutil
import subprocess
import sys
import tempfile
from collections import deque


WINDOWS_SPEECH = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
[Console]::InputEncoding = [Text.Encoding]::UTF8
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try { $voice.Speak([Console]::In.ReadToEnd()) } finally { $voice.Dispose() }
"""


class Speech:
    """Run one local speech process at a time, polled by Tk."""

    def __init__(self):
        self.windows = sys.platform == "win32"
        if self.windows:
            self.engine = shutil.which("powershell.exe")
        elif sys.platform == "darwin":
            self.engine = shutil.which("say")
        else:
            self.engine = shutil.which("espeak-ng") or shutil.which("espeak")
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
        text = self.pending.popleft()
        if self.windows:
            # Pass user text as data, never as part of the PowerShell script.
            with tempfile.TemporaryFile() as source:
                source.write(text.encode("utf-8"))
                source.seek(0)
                self.process = subprocess.Popen(
                    [self.engine, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SPEECH],
                    stdin=source, creationflags=subprocess.CREATE_NO_WINDOW,
                )
        else:
            self.process = subprocess.Popen([self.engine, "--", text])
        return True
