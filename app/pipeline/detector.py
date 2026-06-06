"""
detector.py — YOLOv8 person detector.

Loads the YOLOv8n model once and runs inference on each frame.
Only returns detections for class 0 (person) above the confidence threshold.

Output per frame: list of dicts with keys:
    bbox       : [x1, y1, x2, y2]  (pixel coords)
    confidence : float
    class_id   : int (always 0 for person)
"""

from typing import Optional
import numpy as np
from app.config import get_settings
from app.utils.logger import get_logger

logger   = get_logger(__name__)
settings = get_settings()

# Lazy-loaded model (only imported when pipeline runs, not at API startup)
_model = None


def load_model():
    """
    Load YOLOv8n model.
    Downloads automatically on first run (~6MB).
    Cached globally so it loads only once.
    """
    global _model
    if _model is not None:
        return _model

    try:
        from ultralytics import YOLO
        _model = YOLO("yolov8n.pt")   # nano = fastest, good enough for counting
        logger.info("YOLOv8n model loaded successfully")
    except Exception as e:
        logger.error(f"Failed to load YOLOv8 model: {e}")
        raise

    return _model


def detect_persons(frame: np.ndarray) -> list[dict]:
    """
    Run YOLOv8 inference on a single frame.
    Returns only person detections above confidence threshold.

    Args:
        frame: BGR numpy array (OpenCV format)

    Returns:
        List of detections:
        [
            {
                "bbox":       [x1, y1, x2, y2],
                "confidence": 0.87,
                "class_id":   0
            },
            ...
        ]
    """
    model = load_model()

    results = model(
        frame,
        conf=settings.detection_confidence,
        classes=[0],          # class 0 = person only
        verbose=False,        # suppress per-frame console output
    )

    detections = []
    for result in results:
        boxes = result.boxes
        if boxes is None:
            continue
        for box in boxes:
            x1, y1, x2, y2 = box.xyxy[0].tolist()
            conf            = float(box.conf[0])
            cls             = int(box.cls[0])

            detections.append({
                "bbox":       [x1, y1, x2, y2],
                "confidence": round(conf, 4),
                "class_id":   cls,
            })

    return detections


def is_model_loaded() -> bool:
    """Check if the model has been loaded."""
    return _model is not None