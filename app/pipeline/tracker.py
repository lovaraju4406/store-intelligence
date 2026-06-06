"""
tracker.py — ByteTrack multi-object tracker (built into ultralytics).

Assigns a persistent track_id to each person across frames so the
same person is never counted twice even after brief occlusion.

How it works:
  - Each frame's detections go in
  - ByteTrack matches them to existing tracks using IoU + Kalman filter
  - Each person gets a stable integer ID for their entire visit
  - If someone leaves frame briefly (occlusion), same ID is restored

Output: list of tracked persons with stable IDs and positions.
"""

import numpy as np
from app.utils.logger import get_logger
from app.utils.helpers import bbox_bottom_center

logger = get_logger(__name__)

# ByteTracker instance (one per video stream)
_tracker = None


def get_tracker():
    """
    Lazy-load ByteTrack tracker.
    One global instance per pipeline run.
    """
    global _tracker
    if _tracker is None:
        try:
            from ultralytics.trackers.byte_tracker import BYTETracker

            class _Args:
                """ByteTracker config — tuned for store use case."""
                track_thresh    = 0.5    # min confidence to start a track
                track_buffer    = 30     # frames to keep lost track alive
                match_thresh    = 0.8    # IoU threshold to match detection to track
                mot20           = False

            _tracker = BYTETracker(_Args(), frame_rate=25)
            logger.info("ByteTracker initialized")
        except Exception as e:
            logger.warning(f"ByteTracker unavailable: {e}. Using SimpleTracker fallback.")
            _tracker = SimpleTracker()

    return _tracker


def update_tracks(detections: list[dict], frame_shape: tuple) -> list[dict]:
    """
    Update tracker with new frame detections.

    Args:
        detections  : output of detector.detect_persons()
        frame_shape : (height, width, channels)

    Returns:
        List of active tracked persons:
        [
            {
                "track_id"   : 7,           # stable across frames
                "bbox"       : [x1,y1,x2,y2],
                "confidence" : 0.87,
                "foot_center": (cx, y2),    # bottom-center for line crossing
            },
            ...
        ]
    """
    if not detections:
        return []

    tracker = get_tracker()

    # ── Build detection array for ByteTrack: [x1, y1, x2, y2, conf, cls] ──
    det_array = np.array([
        [d["bbox"][0], d["bbox"][1], d["bbox"][2], d["bbox"][3], d["confidence"], d["class_id"]]
        for d in detections
    ], dtype=np.float32)

    h, w = frame_shape[:2]

    try:
        # ByteTrack returns STrack objects
        tracks = tracker.update(det_array, (h, w), (h, w))

        tracked = []
        for t in tracks:
            bbox = t.tlbr.tolist()   # [x1, y1, x2, y2]
            tracked.append({
                "track_id":    int(t.track_id),
                "bbox":        bbox,
                "confidence":  float(t.score),
                "foot_center": bbox_bottom_center(bbox),
            })
        return tracked

    except Exception as e:
        logger.error(f"Tracker update failed: {e}")
        # fallback: return detections with fake sequential IDs
        return _fallback_tracks(detections)


def _fallback_tracks(detections: list[dict]) -> list[dict]:
    """Simple fallback when ByteTrack fails — no ID persistence."""
    return [
        {
            "track_id":    i + 1,
            "bbox":        d["bbox"],
            "confidence":  d["confidence"],
            "foot_center": bbox_bottom_center(d["bbox"]),
        }
        for i, d in enumerate(detections)
    ]


def reset_tracker():
    """Reset tracker state (call when switching to a new video)."""
    global _tracker
    _tracker = None
    logger.info("Tracker reset")


# ────────────────────────────────────────────────────────────────────────────
# SimpleTracker — fallback when ByteTrack is unavailable
# Uses IoU-based matching to maintain IDs across frames
# ────────────────────────────────────────────────────────────────────────────

class SimpleTracker:
    """
    Minimal IoU tracker — works without ByteTrack.
    Good enough for store entry counting.
    """

    def __init__(self):
        self.tracks:    dict[int, dict] = {}   # track_id → track info
        self.next_id:   int             = 1
        self.max_lost:  int             = 15   # frames before track removed

    def update(self, det_array, img_size, orig_size):
        """Mimic ByteTrack interface."""
        detections = [
            {"bbox": row[:4].tolist(), "confidence": float(row[4])}
            for row in det_array
        ]
        return self._update(detections)

    def _update(self, detections):
        """Update tracks with new detections using IoU matching."""
        # Increment lost counter for all tracks
        for t in self.tracks.values():
            t["lost"] += 1

        matched_ids = set()
        result      = []

        for det in detections:
            best_id  = None
            best_iou = 0.4   # minimum IoU to match

            for tid, track in self.tracks.items():
                if tid in matched_ids:
                    continue
                iou = _iou(det["bbox"], track["bbox"])
                if iou > best_iou:
                    best_iou = iou
                    best_id  = tid

            if best_id is not None:
                self.tracks[best_id]["bbox"] = det["bbox"]
                self.tracks[best_id]["lost"] = 0
                self.tracks[best_id]["score"] = det["confidence"]
                matched_ids.add(best_id)
                result.append(_make_strack(best_id, det["bbox"], det["confidence"]))
            else:
                # New person
                new_id = self.next_id
                self.next_id += 1
                self.tracks[new_id] = {
                    "bbox":  det["bbox"],
                    "lost":  0,
                    "score": det["confidence"],
                }
                result.append(_make_strack(new_id, det["bbox"], det["confidence"]))

        # Remove tracks lost for too long
        self.tracks = {
            tid: t for tid, t in self.tracks.items()
            if t["lost"] <= self.max_lost
        }

        return result


class _STrack:
    """Minimal track object matching ByteTrack's interface."""
    def __init__(self, track_id, bbox, score):
        self.track_id = track_id
        self.tlbr     = np.array(bbox)
        self.score    = score


def _make_strack(track_id, bbox, score):
    return _STrack(track_id, bbox, score)


def _iou(bbox1, bbox2) -> float:
    """Compute Intersection over Union of two bounding boxes."""
    x1 = max(bbox1[0], bbox2[0])
    y1 = max(bbox1[1], bbox2[1])
    x2 = min(bbox1[2], bbox2[2])
    y2 = min(bbox1[3], bbox2[3])

    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter == 0:
        return 0.0

    area1 = (bbox1[2] - bbox1[0]) * (bbox1[3] - bbox1[1])
    area2 = (bbox2[2] - bbox2[0]) * (bbox2[3] - bbox2[1])
    union = area1 + area2 - inter

    return inter / union if union > 0 else 0.0