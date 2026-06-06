from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # ── Store info ──
    store_id: str = "ST1008"
    store_name: str = "Brigade_Bangalore"
    store_city: str = "Bangalore"

    # ── Database ──
    database_url: str = "sqlite:///./data/store.db"

    # ── Redis ──
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0

    # ── Pipeline ──
    simulation_mode: bool = True
    video_path: str = "data/videos/store.mp4"
    detection_confidence: float = 0.5
    frame_skip: int = 3

    # ── Entry zone ──
    entry_line_y: int = 400
    entry_line_x1: int = 0
    entry_line_x2: int = 1280

    # ── Business logic ──
    staff_count: int = 6
    avg_browse_time_minutes: int = 2
    avg_engaged_time_minutes: int = 5
    anomaly_spike_multiplier: float = 2.0

    # ── Logging ──
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    """Cached settings — loaded once, reused everywhere."""
    return Settings()