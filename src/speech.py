import base64
import queue
import shutil
import subprocess
import sys
import threading


# Each engine accepts one base64-encoded UTF-8 line and acknowledges playback.
# Only one line is in flight, so Stop can discard the rest immediately.
WINDOWS_SPEECH = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice.Rate = 2
try {
    while ($null -ne ($line = [Console]::ReadLine())) {
        $text = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line))
        $voice.Speak($text)
        [Console]::WriteLine('ok')
    }
} finally { $voice.Dispose() }
"""

MAC_SPEECH = """
ObjC.import("AppKit")
const voice = $.NSSpeechSynthesizer.alloc.initWithVoice($.NSSpeechSynthesizer.defaultVoice)
voice.rate = 215
const input = $.NSFileHandle.fileHandleWithStandardInput
const output = $.NSFileHandle.fileHandleWithStandardOutput
function speak(text) {
    if (!voice.startSpeakingString(text)) throw Error("Voice unavailable")
    while (voice.isSpeaking) {
        $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.01))
    }
}
let buffer = ""
while (true) {
    const chunk = input.availableData
    if (!chunk.length) break
    buffer += ObjC.unwrap($.NSString.alloc.initWithDataEncoding(chunk, $.NSUTF8StringEncoding))
    if (!buffer.endsWith("\\n")) continue
    const data = $.NSData.alloc.initWithBase64EncodedStringOptions(buffer.trim(), 0)
    const text = $.NSString.alloc.initWithDataEncoding(data, $.NSUTF8StringEncoding)
    speak(text)
    output.writeData($("ok\\n").dataUsingEncoding($.NSUTF8StringEncoding))
    buffer = ""
}
"""


class _Session:
    """Own the process and its queues so a cancelled session cannot affect a new one."""

    def __init__(self, engine, platform):
        self.requests = queue.SimpleQueue()
        self.completed = queue.SimpleQueue()
        self.cancelled = threading.Event()
        self.process = None
        self.thread = threading.Thread(target=self._run, args=(engine, platform), daemon=True)
        self.thread.start()

    def stop(self):
        self.cancelled.set()
        self.requests.put(None)
        process = self.process
        if process is not None and process.poll() is None:
            process.terminate()

    def _run(self, engine, platform):
        try:
            if platform == "win32":
                args = [engine, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_SPEECH]
                flags = subprocess.CREATE_NO_WINDOW
            elif platform == "darwin":
                args = [engine, "-l", "JavaScript", "-e", MAC_SPEECH]
                flags = 0
            else:
                self._run_espeak(engine)
                return
            with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  creationflags=flags) as process:
                self.process = process
                try:
                    while (text := self.requests.get()) is not None:
                        if self.cancelled.is_set():
                            break
                        process.stdin.write(base64.b64encode(text.encode("utf-8")) + b"\n")
                        process.stdin.flush()
                        if process.stdout.readline().strip() != b"ok":
                            raise OSError("Speech engine failed")
                        self.completed.put(True)
                finally:
                    if process.poll() is None:
                        process.terminate()
        except (OSError, ValueError):
            self.completed.put(False)

    def _run_espeak(self, engine):
        while (text := self.requests.get()) is not None:
            with subprocess.Popen([engine, "--", text]) as process:
                self.process = process
                if self.cancelled.is_set():
                    process.terminate()
                    return
                self.completed.put(process.wait() == 0)


class Speech:
    """Queue speech without blocking Tk on process startup, playback or pipe I/O."""

    def __init__(self):
        self.platform = sys.platform
        if self.platform == "win32":
            self.engine = shutil.which("powershell.exe")
        elif self.platform == "darwin":
            self.engine = shutil.which("osascript")
        else:
            self.engine = shutil.which("espeak-ng") or shutil.which("espeak")
        self.session = None
        self.pending = 0

    def warm_up(self):
        if not self.engine:
            raise OSError("No speech engine")
        if self.session is None:
            self.session = _Session(self.engine, self.platform)

    def speak(self, text):
        self.warm_up()
        self.pending += 1
        self.session.requests.put(text)

    def stop(self):
        if self.session is not None:
            self.session.stop()
            self.session = None
        self.pending = 0

    def poll(self):
        while self.pending:
            try:
                success = self.session.completed.get_nowait()
            except queue.Empty:
                return True
            if not success:
                self.stop()
                raise OSError("Speech engine failed")
            self.pending -= 1
        return False
