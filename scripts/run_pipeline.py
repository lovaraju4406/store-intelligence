"""
run_pipeline.py — runs the full detection pipeline on CCTV video files.

Supports processing multiple camera feeds:
  - entry 1.mp4       → entry/exit counting
  - entry 2.mp4       → entry/exit counting (second camera)
  - billing_area.mp4  → queue detection at billing counter
  - zone.mp4          → zone engagement tracking

Usage:
  # Single video
  python scripts/run_pipeline.py data/videos/entry\ 1.mp4

  # All videos in a folder
  python scripts/run_pipeline.py --all data/videos/

  # Specific camera type
  python scripts/run_pipeline.py data/videos/billing_area.mp4 --camera billing
"""

import asyncio
import argparse
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.pipeline.video_processor import run_pipeline
from app.storage.redis_client import set_pipeline_status
from app.utils.logger import get_logger

logger = get_logger(__name__)

# Video files provided by Purplle
KNOWN_VIDEOS = {
    "entry 1.mp4":       "entry",
    "entry 2.mp4":       "entry",
    "billing_area.mp4":  "billing",
    "zone.mp4":          "zone",
}


async def process_single(video_path: str, camera_type: str = "entry"):
    """Process a single video file."""
    if not os.path.exists(video_path):
        print(f"[ERROR] Video not found: {video_path}")
        return

    print(f"\n{'='*55}")
    print(f"  Processing: {os.path.basename(video_path)}")
    print(f"  Camera type: {camera_type}")
    print(f"{'='*55}")

    await set_pipeline_status("running")
    result = await run_pipeline(video_path)

    print(f"\n  Done!")
    print(f"  Frames processed : {result.get('frames_processed', 0)}")
    print(f"  Events emitted   : {result.get('events_emitted', 0)}")
    print(f"  Status           : {result.get('status', 'unknown')}")


async def process_all(folder: str):
    """Process all known video files in a folder."""
    print(f"\nProcessing all videos in: {folder}")

    for filename, cam_type in KNOWN_VIDEOS.items():
        path = os.path.join(folder, filename)
        if os.path.exists(path):
            await process_single(path, cam_type)
        else:
            print(f"  [SKIP] Not found: {filename}")

    print(f"\nAll videos processed.")
    print(f"Check results at: http://localhost:8000/metrics")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run video pipeline on CCTV footage")
    parser.add_argument("video",  type=str, nargs="?", help="Path to video file")
    parser.add_argument("--all",  type=str, metavar="FOLDER", help="Process all videos in folder")
    parser.add_argument("--camera", type=str, default="entry",
                        choices=["entry", "billing", "zone"],
                        help="Camera type (affects processing logic)")
    args = parser.parse_args()

    if args.all:
        asyncio.run(process_all(args.all))
    elif args.video:
        asyncio.run(process_single(args.video, args.camera))
    else:
        # Default: process all videos in data/videos/
        asyncio.run(process_all("data/videos"))