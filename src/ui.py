from __future__ import annotations

import queue
import threading
import time
import tkinter as tk

import cv2
import customtkinter as ctk
from PIL import Image, ImageTk

from src.speech import Speech
from src.transcript import SignCapture, format_sign
from src.camera import WebcamStream
from src.detector import SignDetector
from src.smoothing import DetectionSmoother


class ASLTranslatorApp(ctk.CTk):
    MODE_MAP = {
        "Alphabet (A-Z)": "alphabet",
        "Words (8 Signs)": "words",
    }

    def __init__(self, models_dir: str = "models"):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("ASL Real-Time Sign Language Translator")
        self.geometry("1140x660")
        self.minsize(720, 520)

        self.camera = WebcamStream(src=0, width=640, height=480)
        self.detector = SignDetector(models_dir=models_dir, default_mode="alphabet")

        self._stop_requested = threading.Event()
        self._camera_error = None
        self._starting = False
        self._worker_thread = None
        self._frame_queue = queue.Queue(maxsize=1)
        self._preview = None
        self._preview_size = (640, 480)
        self._poll_id = None
        self.capture = SignCapture()
        self._switching = False
        self._revision = 0
        self._next_stats = 0.0

        default_conf = float(self.detector.get_mode_config().get("confidence_threshold", 0.50))
        self._conf_value = default_conf
        self._mirror_enabled = True
        self.speech = Speech()
        self._speech_timer = None
        self._tts_enabled = False

        self.conf_threshold = ctk.DoubleVar(value=default_conf)
        self.mirror_var = ctk.BooleanVar(value=True)
        self.tts_var = ctk.BooleanVar(value=False)

        self._font_letter = ctk.CTkFont(size=44, weight="bold")
        self._font_word = ctk.CTkFont(size=28, weight="bold")

        self._build_layout()
        self._refresh_mode_hint()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_layout(self) -> None:
        self.configure(fg_color="#10151e")
        self.grid_columnconfigure(0, weight=4)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        panel = "#1b2432"
        muted = "#b5c4d8"
        heading = ctk.CTkFont(size=17, weight="bold")
        secondary = dict(fg_color="#33445c", hover_color="#425978", height=34)

        video = ctk.CTkFrame(self, width=320, fg_color=panel)
        video.grid(row=0, column=0, sticky="nsew", padx=(14, 6), pady=14)
        video.grid_propagate(False)
        video.grid_columnconfigure(0, weight=1)
        video.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(video, text="Camera", font=heading).grid(
            row=0, column=0, sticky="w", padx=16, pady=12)
        self.fps_badge = ctk.CTkLabel(video, text="FPS: —", text_color=muted)
        self.fps_badge.grid(row=0, column=1, sticky="e", padx=16)
        self.video_label = tk.Label(
            video, text="Start the camera to sign", background="#0b1019",
            foreground="#c4d2e5", font="TkDefaultFont", borderwidth=0, highlightthickness=0,
        )
        self.video_label.bind("<Configure>", self._resize_preview)
        self.video_label.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=14)
        self.status_label = ctk.CTkLabel(
            video, text="Camera off", text_color=muted, justify="left", wraplength=280)
        self.status_label.grid(row=2, column=0, columnspan=2, sticky="w", padx=16, pady=6)
        self.toggle_btn = ctk.CTkButton(
            video, text="Start Camera", height=40, font=ctk.CTkFont(size=14, weight="bold"),
            command=self.toggle_camera)
        self.toggle_btn.grid(row=3, column=0, sticky="ew", padx=14, pady=(0, 14))
        ctk.CTkSwitch(video, text="Mirror", width=84, variable=self.mirror_var,
                      command=self._on_toggle_change).grid(row=3, column=1, padx=(0, 14), pady=(0, 14))

        side = ctk.CTkFrame(self, width=358, fg_color=panel)
        side.grid(row=0, column=1, sticky="nsew", padx=(6, 14), pady=14)
        side.grid_propagate(False)
        side.grid_columnconfigure(0, weight=1)
        side.grid_rowconfigure(7, weight=1)
        ctk.CTkLabel(side, text="Recognition", font=heading).grid(
            row=0, column=0, sticky="w", padx=16, pady=12)
        self.mode_switch = ctk.CTkSegmentedButton(
            side, values=list(self.MODE_MAP), command=self._on_mode_change, height=34,
            fg_color="#303e52", unselected_color="#303e52", selected_color="#1765a1")
        self.mode_switch.set("Alphabet (A-Z)")
        self.mode_switch.grid(row=1, column=0, sticky="ew", padx=16)
        self.mode_hint_label = ctk.CTkLabel(
            side, text="", font=ctk.CTkFont(size=12), text_color=muted,
            wraplength=320, justify="left", height=20)
        self.mode_hint_label.grid(row=2, column=0, sticky="w", padx=16, pady=(6, 10))

        result = ctk.CTkFrame(side, fg_color="#101927")
        result.grid(row=3, column=0, sticky="ew", padx=16)
        self.letter_label = ctk.CTkLabel(
            result, text="-", font=self._font_letter, text_color="#70d5ff", height=58)
        self.letter_label.pack(side="left", padx=14, pady=6)
        self.conf_label = ctk.CTkLabel(result, text="Confidence: --", text_color=muted)
        self.conf_label.pack(side="right", padx=14)
        self.progress = ctk.CTkProgressBar(side, height=4, progress_color="#70d5ff", fg_color="#36465b")
        self.progress.grid(row=4, column=0, sticky="ew", padx=16)
        self.progress.set(0)

        title = ctk.CTkFrame(side, fg_color="transparent")
        title.grid(row=5, column=0, sticky="ew", padx=16, pady=(14, 0))
        ctk.CTkLabel(title, text="Transcript", font=heading).pack(side="left")
        ctk.CTkSwitch(title, text="Auto-speak", variable=self.tts_var,
                      command=self._on_toggle_change).pack(side="right")
        ctk.CTkLabel(
            side, text=f"Hold for {SignCapture.HOLD_SECONDS} s to add. Lower your hand to repeat.\nYou can edit the text before speaking.",
            justify="left", text_color=muted, font=ctk.CTkFont(size=12)
        ).grid(row=6, column=0, sticky="w", padx=16, pady=(3, 8))
        self.output_box = ctk.CTkTextbox(
            side, height=60, wrap="word", font=ctk.CTkFont(size=18), fg_color="#0b1019",
            border_width=1, border_color="#41516a", border_spacing=8)
        self.output_box.grid(row=7, column=0, sticky="nsew", padx=16)
        self.output_box.bind("<FocusIn>", lambda _: self.output_box.configure(border_color="#70d5ff"))
        self.output_box.bind("<FocusOut>", lambda _: self.output_box.configure(border_color="#41516a"))
        actions = ctk.CTkFrame(side, fg_color="transparent")
        actions.grid(row=8, column=0, sticky="ew", padx=16, pady=(10, 12))
        actions.grid_columnconfigure(0, weight=1)
        self.speak_btn = ctk.CTkButton(actions, text="Speak", width=80, height=34, command=self._read_text)
        self.speak_btn.grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(actions, text="Space", width=76, command=lambda: self._append_text(" "),
                      **secondary).grid(row=0, column=1, padx=8)
        ctk.CTkButton(actions, text="Clear", width=72, command=self.clear_text,
                      **secondary).grid(row=0, column=2)

        self.slider_label = ctk.CTkLabel(side, text="", text_color=muted, height=22)
        self.slider_label.grid(row=9, column=0, sticky="w", padx=16)
        self._on_slider_change(self._conf_value)
        ctk.CTkSlider(side, from_=0.15, to=0.90, variable=self.conf_threshold,
                      command=self._on_slider_change).grid(
            row=10, column=0, sticky="ew", padx=14, pady=(4, 14))

    def _on_mode_change(self, selected_label: str) -> None:
        mode_key = self.MODE_MAP[selected_label]
        if mode_key == self.detector.current_mode or self._switching:
            return
        self._switching = True
        self.mode_switch.configure(state="disabled")
        if self._worker_thread is None:
            self.toggle_btn.configure(state="disabled")
        self.status_label.configure(text=f"Loading {mode_key}…", text_color="#7dd3fc")
        result = queue.Queue()

        def load():
            try:
                result.put(self.detector.set_mode(mode_key))
            except Exception as exc:
                result.put((False, str(exc)))

        threading.Thread(target=load, daemon=True).start()
        self.after(25, self._finish_switch, result)

    def _finish_switch(self, result) -> None:
        try:
            ok, msg = result.get_nowait()
        except queue.Empty:
            self.after(25, self._finish_switch, result)
            return
        self._switching = False
        stopping = self._worker_thread is not None and self._stop_requested.is_set()
        if not stopping:
            self.mode_switch.configure(state="normal")
            self.toggle_btn.configure(state="normal")
        if not ok:
            current = self.detector.current_mode
            self.mode_switch.set(next(k for k, v in self.MODE_MAP.items() if v == current))
            self.status_label.configure(text=msg, text_color="#fda4af")
            return
        if not stopping:
            self.status_label.configure(text="Camera live" if self._worker_thread else "Camera off",
                                        text_color="#b5c4d8")
        cfg_conf = float(self.detector.get_mode_config().get("confidence_threshold", 0.50))
        self._conf_value = cfg_conf
        self.conf_threshold.set(cfg_conf)
        self.slider_label.configure(text=f"Minimum confidence: {cfg_conf:.0%}")
        self.progress.set(0)
        self.letter_label.configure(text="-", font=self._font_letter)
        self.conf_label.configure(text="Confidence: --")
        self._refresh_mode_hint()
        self.capture = SignCapture()
        self._revision += 1

    def _refresh_mode_hint(self) -> None:
        mode = self.detector.current_mode
        if mode == "alphabet":
            self.mode_hint_label.configure(text="Spell a word one letter at a time.")
        else:
            words = ", ".join(self.detector.get_supported_labels("words"))
            self.mode_hint_label.configure(text=f"{words}")

    def _on_slider_change(self, value: float) -> None:
        self._conf_value = float(value)
        self.slider_label.configure(text=f"Minimum confidence: {self._conf_value:.0%}")

    def _on_toggle_change(self) -> None:
        if self._mirror_enabled != self.mirror_var.get():
            self._mirror_enabled = bool(self.mirror_var.get())
            self.capture = SignCapture()
            self._revision += 1
        if self._tts_enabled and not self.tts_var.get():
            self._stop_speech()
        self._tts_enabled = bool(self.tts_var.get())
        if self._tts_enabled:
            try:
                self.speech.warm_up()
            except OSError:
                self._speech_error()

    def _speech_error(self):
        self._stop_speech()
        self.tts_var.set(False)
        self._tts_enabled = False
        self.status_label.configure(text="Speech unavailable. Check your system voice settings.",
                                    text_color="#fda4af")

    def _stop_speech(self):
        if self._speech_timer is not None:
            self.after_cancel(self._speech_timer)
            self._speech_timer = None
        self.speech.stop()
        self.speak_btn.configure(text="Speak")

    def _read_text(self):
        if self._speech_timer is not None:
            self._stop_speech()
            return
        text = self.output_box.get("1.0", "end-1c").strip()
        if text:
            self._speak(text)
        else:
            self.output_box.focus_set()
            self.speak_btn.configure(text="Add text")
            self.after(1400, self._restore_speak_label)

    def _restore_speak_label(self):
        if self._speech_timer is None:
            self.speak_btn.configure(text="Speak")

    def _speak(self, text):
        try:
            self.speech.speak(text)
        except OSError:
            self._speech_error()
            return
        if self._speech_timer is None:
            self.speak_btn.configure(text="Stop")
            self._poll_speech()

    def _poll_speech(self):
        self._speech_timer = None
        try:
            if self.speech.poll():
                self._speech_timer = self.after(30, self._poll_speech)
            else:
                self.speak_btn.configure(text="Speak")
        except (OSError, ValueError):
            self._speech_error()


    def toggle_camera(self) -> None:
        if self._worker_thread is not None:
            if not self._stop_requested.is_set():
                self._stop_requested.set()
                self.camera.request_stop()
                self._clear_preview("Closing camera…")
                self.mode_switch.configure(state="disabled")
                self.toggle_btn.configure(text="Stopping…", state="disabled")
                self.status_label.configure(text="Stopping camera…", text_color="#94a3b8")
            return

        self.capture = SignCapture()
        self._starting = True
        self._stop_requested.clear()
        self._camera_error = None
        self._frame_queue = queue.Queue(maxsize=1)
        self.toggle_btn.configure(text="Stop Camera", state="normal", fg_color="#b42332", hover_color="#941b29")
        self.mode_switch.configure(state="disabled")
        self.video_label.configure(text="Opening camera…")
        self.status_label.configure(text="Opening camera…", text_color="#38bdf8")
        self._worker_thread = threading.Thread(target=self._run_camera, daemon=True)
        self._worker_thread.start()
        self._poll_ui()

    def _run_camera(self) -> None:
        # Opening the camera and reading its first frame can take several seconds.
        # Keep all hardware work here and let the UI thread handle the widgets.
        try:
            ok, message = self.camera.start()
            if self._stop_requested.is_set():
                return
            if not ok:
                self._camera_error = message
                return
            self._inference_loop()
        except Exception as exc:
            self._camera_error = f"Camera or detection failed: {exc}"
        finally:
            self.camera.stop()

    def _clear_preview(self, message: str) -> None:
        self.video_label.configure(image="", text=message)
        self._preview = None
        self._next_stats = 0.0
        self.fps_badge.configure(text="FPS: —")
        self.progress.set(0)
        self.letter_label.configure(text="-", font=self._font_letter)
        self.conf_label.configure(text="Confidence: --")

    def _finish_camera(self) -> None:
        self._worker_thread = None
        self._poll_id = None
        self._starting = False
        self._frame_queue = queue.Queue(maxsize=1)
        state = "disabled" if self._switching else "normal"
        self.mode_switch.configure(state=state)
        self.toggle_btn.configure(text="Start Camera", state=state, fg_color="#1f6aa5", hover_color="#144870")
        if self._camera_error:
            self._clear_preview("Camera unavailable. Try again.")
            self.status_label.configure(text=self._camera_error, text_color="#ef4444")
        else:
            self.video_label.configure(text="Start the camera to sign")
            self.status_label.configure(text="Camera off", text_color="#94a3b8")

    def _resize_preview(self, event) -> None:
        # Only the Tk thread reads widget geometry.
        self._preview_size = (event.width, event.height)

    def _prepare_preview(self, frame):
        width, height = self._preview_size
        rows, cols = frame.shape[:2]
        scale = min(width / cols, height / rows)
        size = max(1, round(cols * scale)), max(1, round(rows * scale))
        if size != (cols, rows):
            frame = cv2.resize(frame, size)
        return Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

    def _inference_loop(self) -> None:
        revision = None
        first_frame = True
        while not self._stop_requested.is_set():
            if revision != self._revision:
                revision = self._revision
                active_mode = self.detector.current_mode
                config = self.detector.get_mode_config(active_mode)
                smoother = DetectionSmoother(config.get("smoothing_frames", 1))
            ok, frame = self.camera.read(mirror=self._mirror_enabled)
            if self._stop_requested.is_set():
                break
            if not ok or frame is None:
                continue

            if first_frame:
                # Show the first camera image while YOLO prepares its first prediction.
                self._frame_queue.put((revision, self._prepare_preview(frame), [], None))
                first_frame = False
            detections, fps = self.detector.predict(frame, conf_threshold=self._conf_value)
            if self._stop_requested.is_set():
                break
            if revision != self._revision:
                continue
            detections = smoother.update(detections)
            annotated = self.detector.draw_detections(frame, detections, fps, mode=active_mode)

            if self._frame_queue.full():
                try:
                    self._frame_queue.get_nowait()
                except queue.Empty:
                    pass
            self._frame_queue.put((revision, self._prepare_preview(annotated), detections, fps))

    def _poll_ui(self) -> None:
        if not self._worker_thread.is_alive():
            if self.camera.is_closing():
                self.status_label.configure(text="Waiting for camera driver…", text_color="#fcd34d")
                self._poll_id = self.after(100, self._poll_ui)
                return
            self._finish_camera()
            return

        self._poll_id = self.after(15, self._poll_ui)
        if self._stop_requested.is_set():
            return
        try:
            revision, image, detections, fps = self._frame_queue.get_nowait()
        except queue.Empty:
            return
        if self._switching or revision != self._revision:
            return

        # Keep one image attached to the widget and replace only its pixels.
        size = image.size
        if self._preview is None or size != (self._preview.width(), self._preview.height()):
            self._preview = ImageTk.PhotoImage(image)
            self.video_label.configure(image=self._preview, text="")
        else:
            self._preview.paste(image)

        if fps is None:
            self.status_label.configure(text="Camera ready. Starting detection…", text_color="#38bdf8")
            return
        if self._starting:
            self._starting = False
            self.mode_switch.configure(state="normal")
            self.status_label.configure(text="Camera live", text_color="#22c55e")

        sign = detections[0]["label"] if detections else "-"
        changed = sign != self.letter_label.cget("text")
        if changed:
            font = self._font_letter if len(sign) <= 2 else self._font_word
            self.letter_label.configure(text=sign, font=font)

        now = time.monotonic()
        accepted = self.capture.update(sign if detections else None, now)
        progress = self.capture.progress(now)
        if progress != self.progress.get():
            self.progress.set(progress)
        if accepted:
            previous = self.output_box.get("end-2c", "end-1c")
            self._append_text(format_sign(accepted, self.detector.current_mode, previous))
            if self._tts_enabled:
                self._speak(accepted)

        if changed or now >= self._next_stats:
            self._next_stats = now + 0.2
            confidence = f"{detections[0]['conf']:.0%}" if detections else "--"
            self.conf_label.configure(text=f"Confidence: {confidence}")
            self.fps_badge.configure(text=f"FPS: {fps:.1f}")

    def _append_text(self, text: str) -> None:
        self.output_box.insert("end", text)
        self.output_box.see("end")

    def clear_text(self) -> None:
        self._stop_speech()
        self.output_box.delete("1.0", "end")

    def on_close(self) -> None:
        self._stop_speech()
        self._stop_requested.set()
        self.camera.request_stop()
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self.destroy()
