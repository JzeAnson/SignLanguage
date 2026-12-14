from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO


def select_device() -> str:
    # Use the first GPU backend PyTorch can access. Fall back to the CPU if none is available.
    if torch.cuda.is_available():
        return "cuda:0"
    if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
        return "mps"
    if hasattr(torch, "xpu") and torch.xpu.is_available():
        return "xpu:0"
    return "cpu"


class SignDetector:
    def __init__(self, models_dir: str = "models", default_mode: str = "alphabet"):
        self.models_dir = Path(models_dir)
        self.config = self._load_json(self.models_dir / "model_config.json")
        self.class_labels = self._load_json(self.models_dir / "class_labels.json")

        if default_mode not in self.config:
            available = ", ".join(self.config.keys())
            raise ValueError(f"Mode '{default_mode}' not found in model_config.json (available: {available})")

        # Pick the device once so both models reuse it for every frame.
        self.device = select_device()
        self._models: dict[str, YOLO] = {}
        self._model_lock = threading.Lock()

        self.current_mode = default_mode
        self.imgsz = int(self.config[default_mode].get("image_size", 416))
        self._frame_times = deque(maxlen=20)
        self._last_time = time.perf_counter()

        ok, msg = self.set_mode(default_mode)
        if not ok:
            raise FileNotFoundError(msg)

    @staticmethod
    def _load_json(path: Path) -> dict:
        if not path.exists():
            raise FileNotFoundError(
                f"Missing required file: {path}. Copy it from Member3_Integration into the models/ folder."
            )
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def get_mode_config(self, mode: str | None = None) -> dict:
        target = mode or self.current_mode
        return self.config[target]

    def get_supported_labels(self, mode: str | None = None) -> list[str]:
        target = mode or self.current_mode
        mapping = self.class_labels.get(target, {})
        ordered = sorted(mapping.items(), key=lambda kv: int(kv[0]))
        return [str(label).upper() for _, label in ordered]

    def set_mode(self, mode: str) -> tuple[bool, str]:
        if mode not in self.config:
            return False, f"Unknown mode: {mode}"

        cfg = self.config[mode]
        model_path = self.models_dir / cfg["model"]
        if not model_path.exists():
            return False, f"Model file not found: {model_path}"

        with self._model_lock:
            if mode not in self._models:
                self._models[mode] = YOLO(str(model_path))

            self.current_mode = mode
            self.imgsz = int(cfg.get("image_size", 416))
            self._frame_times.clear()
            self._last_time = time.perf_counter()

        return True, f"Loaded {mode.title()} model ({cfg['model']})"

    def predict(self, frame, conf_threshold: float = 0.5) -> tuple[list[dict], float]:
        with self._model_lock:
            mode = self.current_mode
            model = self._models[mode]
            imgsz = self.imgsz
            results = model(
                frame,
                conf=conf_threshold,
                imgsz=imgsz,
                device=self.device,
                verbose=False,
            )

        detections = []
        for r in results:
            if r.boxes is None:
                continue
            boxes = r.boxes.xyxy.cpu().numpy()
            confs = r.boxes.conf.cpu().numpy()
            cls_ids = r.boxes.cls.cpu().numpy()

            for box, conf, cls_id in zip(boxes, confs, cls_ids):
                x1, y1, x2, y2 = map(int, box)
                raw_label = str(model.names[int(cls_id)])
                detections.append({
                    "bbox": (x1, y1, x2, y2),
                    "label": raw_label.upper(),
                    "raw_label": raw_label,
                    "conf": float(conf),
                    "mode": mode,
                })

        detections.sort(key=lambda d: d["conf"], reverse=True)

        now = time.perf_counter()
        dt = now - self._last_time
        self._last_time = now
        if dt > 0:
            self._frame_times.append(1.0 / dt)
        fps = sum(self._frame_times) / len(self._frame_times) if self._frame_times else 0.0

        return detections, fps

    def draw_detections(self, frame, detections: list[dict], fps: float, mode: str = "alphabet"):
        annotated = frame.copy()
        for det in detections:
            x1, y1, x2, y2 = det["bbox"]
            label = f"{det['label']} {det['conf']:.0%}"

            cv2.rectangle(annotated, (x1, y1), (x2, y2), (34, 197, 94), 2)
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
            y_text = max(y1 - 10, th + 10)
            cv2.rectangle(annotated, (x1, y_text - th - 6), (x1 + tw + 8, y_text + 4), (34, 197, 94), -1)
            cv2.putText(annotated, label, (x1 + 4, y_text), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (15, 23, 42), 2)

        cv2.putText(
            annotated,
            f"FPS: {fps:.1f} | Mode: {mode.upper()} | {self.device.upper()}",
            (12, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.75,
            (34, 197, 94) if fps >= 15 else (0, 165, 255),
            2,
        )
        return annotated
