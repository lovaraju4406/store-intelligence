"""
video_processor.py — main pipeline loop.

Orchestrates the full detection pipeline:
  1. Open video file with OpenCV
  2. For each frame: detect persons (YOLOv8) → track (ByteTrack) → check zones
  3. On zone crossing: emit structured event → save to DB + Redis
  4. Skip frames for performance (configurable via FRAME_SKIP)

Can also run in simulation mode (no video needed).
"""

import cv2
import asyncio
from datetime import datetime, timedelta
from typing import Optional

from app.pipeline.detector       import detect_persons, load_model
from app.pipeline.tracker        import update_tracks, reset_tracker
from app.pipeline.zone_manager   import ZoneManager
from app.pipeline.event_processor import EventProcessor
from app.storage.redis_client    import set_pipeline_status
from app.config                  import get_settings
from app.utils.logger            import get_logger

logger   = get_logger(__name__)
settings = get_settings()


class VideoProcessor:
    """
    Full pipeline: video file → detection → tracking → events.
    """

    def __init__(self):
        self.zone_manager    = ZoneManager()
        self.event_processor = EventProcessor()
        self.is_running      = False
        self.frames_processed = 0
        self.events_emitted   = 0

    async def run(self, video_path: str) -> dict:
        """
        Process a full video file.

        Args:
            video_path: path to .mp4 / .avi file

        Returns:
            Summary dict with total entries/exits detected.
        """
        logger.info(f"Starting video pipeline", extra={"video": video_path})
        await set_pipeline_status("running")

        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            logger.error(f"Cannot open video: {video_path}")
            await set_pipeline_status("stopped")
            return {"error": f"Cannot open video: {video_path}"}

        fps          = cap.get(cv2.CAP_PROP_FPS) or 25
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        frame_idx    = 0

        # Pre-load model before loop starts
        load_model()

        self.is_running = True
        logger.info(f"Video opened", extra={"fps": fps, "total_frames": total_frames})

        try:
            while self.is_running:
                ret, frame = cap.read()
                if not ret:
                    break   # end of video

                frame_idx += 1

                # ── Skip frames for speed ──
                if frame_idx % settings.frame_skip != 0:
                    continue

                # ── Calculate real timestamp from frame position ──
                seconds   = frame_idx / fps
                timestamp = datetime.now() - timedelta(seconds=(total_frames / fps)) + timedelta(seconds=seconds)

                # ── Detect → Track → Check zones ──
                detections = detect_persons(frame)
                tracks     = update_tracks(detections, frame.shape)
                crossings  = self.zone_manager.process_tracks(tracks, timestamp)

                # ── Emit events ──
                if crossings:
                    events = await self.event_processor.process_batch(crossings, source="video")
                    self.events_emitted += len(events)

                self.frames_processed += 1

                # Log progress every 100 processed frames
                if self.frames_processed % 100 == 0:
                    logger.info(
                        "Pipeline progress",
                        extra={
                            "frames": self.frames_processed,
                            "events": self.events_emitted,
                            "progress_pct": round(frame_idx / total_frames * 100, 1),
                        }
                    )

        except Exception as e:
            logger.error(f"Pipeline error: {e}")
        finally:
            cap.release()
            self.is_running = False
            await set_pipeline_status("stopped")

        summary = {
            "frames_processed": self.frames_processed,
            "events_emitted":   self.events_emitted,
            "video_path":       video_path,
            "status":           "completed",
        }
        logger.info("Pipeline completed", extra=summary)
        return summary

    def stop(self):
        """Gracefully stop the pipeline."""
        self.is_running = False
        reset_tracker()
        logger.info("Pipeline stop requested")


async def run_pipeline(video_path: str) -> dict:
    """
    Convenience function to run the full pipeline on a video file.
    Used by: scripts/run_pipeline.py
    """
    processor = VideoProcessor()
    return await processor.run(video_path)