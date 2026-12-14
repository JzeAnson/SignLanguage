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
        self.minsize(980, 600)

        self.camera = WebcamStream(src=0, width=640, height=480)
        self.detector = SignDetector(models_dir=models_dir, default_mode="alphabet")

        self._stop_requested = threading.Event()
        self._camera_error = None
        self._starting = False
        self._worker_thread = None
        self._frame_queue = queue.Queue(maxsize=1)
        self._preview = None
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

        self._font_letter = ctk.CTkFont(size=54, weight="bold")
        self._font_word = ctk.CTkFont(size=32, weight="bold")

        self._build_layout()
        self._refresh_mode_hint()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=3)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Live Video Panel
        video_card = ctk.CTkFrame(self, corner_radius=12)
        video_card.grid(row=0, column=0, sticky="nsew", padx=(16, 8), pady=16)
        video_card.grid_rowconfigure(1, weight=1)
        video_card.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(video_card, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header, text="Live Webcam Feed", font=ctk.CTkFont(size=18, weight="bold")
        ).grid(row=0, column=0, sticky="w")

        self.fps_badge = ctk.CTkLabel(
            header,
            text="FPS: 0.0",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#334155",
            corner_radius=6,
            padx=10,
            pady=4,
        )
        self.fps_badge.grid(row=0, column=1, sticky="e")

        self.video_label = tk.Label(
            video_card,
            text="Camera is off.\nClick 'Start Camera' to begin.",
            font=("Helvetica", 16),
            background="#0f172a",
            foreground="white",
        )
        self.video_label.grid(row=1, column=0, sticky="nsew", padx=16, pady=(6, 16))

        # Output & Controls Sidebar
        sidebar = ctk.CTkFrame(self, corner_radius=12, width=330)
        sidebar.grid(row=0, column=1, sticky="nsew", padx=(8, 16), pady=16)
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(5, weight=1)

        # Mode Switcher
        ctk.CTkLabel(
            sidebar, text="Recognition Mode", font=ctk.CTkFont(size=12, weight="bold"), text_color="#94a3b8"
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 4))

        self.mode_switch = ctk.CTkSegmentedButton(
            sidebar,
            values=list(self.MODE_MAP.keys()),
            command=self._on_mode_change,
            height=34,
        )
        self.mode_switch.set("Alphabet (A-Z)")
        self.mode_switch.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))

        # Sign Card
        letter_card = ctk.CTkFrame(sidebar, fg_color="#0f172a", corner_radius=10)
        letter_card.grid(row=2, column=0, sticky="ew", padx=16, pady=(2, 8))
        ctk.CTkLabel(
            letter_card, text="DETECTED SIGN", font=ctk.CTkFont(size=11, weight="bold"), text_color="#94a3b8"
        ).pack(pady=(10, 0))
        self.letter_label = ctk.CTkLabel(
            letter_card, text="-", font=self._font_letter, text_color="#38bdf8", height=64
        )
        self.letter_label.pack(pady=(2, 2))
        self.conf_label = ctk.CTkLabel(
            letter_card, text="Confidence: --", font=ctk.CTkFont(size=13), text_color="#cbd5e1"
        )
        self.conf_label.pack(pady=(0, 10))

        # Signs Hint + Status
        self.mode_hint_label = ctk.CTkLabel(
            sidebar, text="", font=ctk.CTkFont(size=11), text_color="#94a3b8", wraplength=295, justify="left"
        )
        self.mode_hint_label.grid(row=3, column=0, sticky="w", padx=16, pady=(0, 4))

        self.status_label = ctk.CTkLabel(
            sidebar, text="Ready (Alphabet model loaded)", font=ctk.CTkFont(size=12), text_color="#22c55e", wraplength=295
        )
        self.status_label.grid(row=4, column=0, sticky="w", padx=16, pady=(0, 6))

        output_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        output_frame.grid(row=5, column=0, sticky="nsew", padx=16, pady=(0, 10))
        output_frame.grid_rowconfigure(2, weight=1)
        output_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            output_frame, text="Transcript", font=ctk.CTkFont(size=13, weight="bold")
        ).grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.speak_btn = ctk.CTkButton(output_frame, text="Speak", width=66, command=self._read_text)
        self.speak_btn.grid(row=0, column=2, padx=(6, 0))
        ctk.CTkButton(output_frame, text="Space", width=64,
                      command=lambda: self._append_text(" ")).grid(row=0, column=1)
        ctk.CTkLabel(output_frame, text="Hold a sign for 0.6 s to add it. Edit below.",
                     text_color="#cbd5e1", height=22).grid(row=1, column=0, columnspan=3, sticky="w")
        self.output_box = ctk.CTkTextbox(output_frame, height=60, wrap="word", font=ctk.CTkFont(size=16), corner_radius=8)
        self.output_box.grid(row=2, column=0, columnspan=3, sticky="nsew")

        # Controls
        controls = ctk.CTkFrame(sidebar, fg_color="transparent")
        controls.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 16))
        controls.grid_columnconfigure(0, weight=1)

        self.slider_label = ctk.CTkLabel(
            controls, text=f"Confidence Threshold: {self._conf_value:.2f}", font=ctk.CTkFont(size=12)
        )
        self.slider_label.grid(row=0, column=0, sticky="w")

        ctk.CTkSlider(
            controls,
            from_=0.15,
            to=0.90,
            variable=self.conf_threshold,
            command=self._on_slider_change,
        ).grid(row=1, column=0, sticky="ew", pady=(2, 10))

        toggles = ctk.CTkFrame(controls, fg_color="transparent")
        toggles.grid(row=2, column=0, sticky="ew", pady=(0, 12))
        ctk.CTkSwitch(
            toggles, text="Mirror", variable=self.mirror_var, command=self._on_toggle_change
        ).pack(side="left")
        ctk.CTkSwitch(
            toggles, text="Auto-speak", variable=self.tts_var, command=self._on_toggle_change
        ).pack(side="right")

        self.toggle_btn = ctk.CTkButton(
            controls,
            text="Start Camera",
            height=40,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=self.toggle_camera,
        )
        self.toggle_btn.grid(row=3, column=0, sticky="ew", pady=(0, 8))

        ctk.CTkButton(
            controls,
            text="Clear Text",
            height=34,
            fg_color="#334155",
            hover_color="#475569",
            command=self.clear_text,
        ).grid(row=4, column=0, sticky="ew")

    def _on_mode_change(self, selected_label: str) -> None:
        mode_key = self.MODE_MAP[selected_label]
        if mode_key == self.detector.current_mode or self._switching:
            return
        self._switching = True
        self.mode_switch.configure(state="disabled")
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
        self.mode_switch.configure(state="normal")
        self.toggle_btn.configure(state="normal")
        if not ok:
            current = self.detector.current_mode
            self.mode_switch.set(next(k for k, v in self.MODE_MAP.items() if v == current))
            self.status_label.configure(text=msg, text_color="#fda4af")
            return
        self.status_label.configure(text="Ready", text_color="#86efac")
        cfg_conf = float(self.detector.get_mode_config().get("confidence_threshold", 0.50))
        self._conf_value = cfg_conf
        self.conf_threshold.set(cfg_conf)
        self.slider_label.configure(text=f"Confidence Threshold: {cfg_conf:.2f}")
        self.letter_label.configure(text="-", font=self._font_letter)
        self.conf_label.configure(text="Confidence: --")
        self._refresh_mode_hint()
        self.capture = SignCapture()
        self._revision += 1

    def _refresh_mode_hint(self) -> None:
        mode = self.detector.current_mode
        if mode == "alphabet":
            self.mode_hint_label.configure(text="Supported: A - Z (26 ASL letters)")
        else:
            words = ", ".join(self.detector.get_supported_labels("words"))
            self.mode_hint_label.configure(text=f"Supported words: {words}")

    def _on_slider_change(self, value: float) -> None:
        self._conf_value = float(value)
        self.slider_label.configure(text=f"Confidence Threshold: {self._conf_value:.2f}")

    def _on_toggle_change(self) -> None:
        if self._mirror_enabled != self.mirror_var.get():
            self._mirror_enabled = bool(self.mirror_var.get())
            self.capture = SignCapture()
            self._revision += 1
        if self._tts_enabled and not self.tts_var.get():
            self._stop_speech()
        self._tts_enabled = bool(self.tts_var.get())
        if self._tts_enabled and not self.speech.engine:
            self._speech_error()

    def _speech_error(self):
        self._stop_speech()
        self.tts_var.set(False)
        self._tts_enabled = False
        self.status_label.configure(text="Speech unavailable. Check system voices or install eSpeak.",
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
            self.status_label.configure(text="Type or sign something to speak.", text_color="#cbd5e1")

    def _speak(self, text):
        self.speech.pending.append(text)
        if self._speech_timer is None:
            self._poll_speech()

    def _poll_speech(self):
        self._speech_timer = None
        try:
            if self.speech.poll():
                self.speak_btn.configure(text="Stop")
                self._speech_timer = self.after(80, self._poll_speech)
            else:
                self.speak_btn.configure(text="Speak")
        except (OSError, ValueError):
            self._speech_error()


    def toggle_camera(self) -> None:
        if self._worker_thread is not None:
            if not self._starting and not self._stop_requested.is_set():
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
        self.toggle_btn.configure(text="Starting…", state="disabled")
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
        self.fps_badge.configure(text="FPS: 0.0", fg_color="#334155")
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
            self.video_label.configure(text="Camera stopped.")
            self.status_label.configure(text="Stopped", text_color="#94a3b8")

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
                self._frame_queue.put((revision, frame, [], None))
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
            self._frame_queue.put((revision, annotated, detections, fps))

    def _poll_ui(self) -> None:
        if not self._worker_thread.is_alive():
            self._finish_camera()
            return

        self._poll_id = self.after(15, self._poll_ui)
        if self._stop_requested.is_set():
            return
        try:
            revision, annotated, detections, fps = self._frame_queue.get_nowait()
        except queue.Empty:
            return
        if self._switching or revision != self._revision:
            return

        # Keep one image attached to the widget and replace only its pixels.
        image = Image.fromarray(cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB))
        if image.size != (640, 480):
            image = image.resize((640, 480))
        if self._preview is None:
            self._preview = ImageTk.PhotoImage(image)
            self.video_label.configure(image=self._preview, text="")
        else:
            self._preview.paste(image)

        if fps is None:
            self.status_label.configure(text="Camera ready. Starting detection…", text_color="#38bdf8")
            self.toggle_btn.configure(text="Starting detection…")
            return
        if self._starting:
            self._starting = False
            self.mode_switch.configure(state="normal")
            self.toggle_btn.configure(text="Stop Camera", state="normal", fg_color="#dc2626", hover_color="#b91c1c")
            self.status_label.configure(text="Camera started.", text_color="#22c55e")

        sign = detections[0]["label"] if detections else "-"
        changed = sign != self.letter_label.cget("text")
        if changed:
            font = self._font_letter if len(sign) <= 2 else self._font_word
            self.letter_label.configure(text=sign, font=font)

        now = time.monotonic()
        accepted = self.capture.update(sign if detections else None, now)
        if accepted:
            previous = self.output_box.get("end-2c", "end-1c")
            self._append_text(format_sign(accepted, self.detector.current_mode, previous))

            if self._tts_enabled:
                self._speak(accepted)

        if changed or now >= self._next_stats:
            self._next_stats = now + 0.2
            confidence = f"{detections[0]['conf']:.0%}" if detections else "--"
            self.conf_label.configure(text=f"Confidence: {confidence}")
            self.fps_badge.configure(
                text=f"FPS: {fps:.1f}",
                fg_color="#15803d" if fps >= 15 else "#b45309",
            )

    def _append_text(self, text: str) -> None:
        self.output_box.insert("end", text)
        self.output_box.see("end")

    def clear_text(self) -> None:
        self._stop_speech()
        self.output_box.delete("1.0", "end")

    def on_close(self) -> None:
        self._stop_speech()
        self._stop_requested.set()
        if self._poll_id is not None:
            self.after_cancel(self._poll_id)
        self.destroy()
