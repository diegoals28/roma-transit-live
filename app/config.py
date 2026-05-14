import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
INSTANCE_DIR = BASE_DIR / "instance"
INSTANCE_DIR.mkdir(exist_ok=True)


def _bool(name: str, default: bool = False) -> bool:
    return (os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on"))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-me")
    DEBUG = os.environ.get("FLASK_ENV", "production") == "development"
    PORT = int(os.environ.get("PORT", "8080"))

    _default_db = f"sqlite:///{(INSTANCE_DIR / 'roma.db').as_posix()}"
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL") or _default_db
    # Railway sometimes provides postgres:// — SQLAlchemy 2 requires postgresql://
    if SQLALCHEMY_DATABASE_URI.startswith("postgres://"):
        SQLALCHEMY_DATABASE_URI = SQLALCHEMY_DATABASE_URI.replace(
            "postgres://", "postgresql://", 1
        )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    GTFS_STATIC_URL = os.environ.get(
        "GTFS_STATIC_URL",
        "https://romamobilita.it/sites/default/files/rome_static_gtfs.zip",
    )
    GTFS_RT_TRIP_UPDATES_URL = os.environ.get(
        "GTFS_RT_TRIP_UPDATES_URL",
        "https://romamobilita.it/sites/default/files/rome_rtgtfs_trip_updates_feed.pb",
    )
    GTFS_RT_VEHICLE_POSITIONS_URL = os.environ.get(
        "GTFS_RT_VEHICLE_POSITIONS_URL",
        "https://romamobilita.it/sites/default/files/rome_rtgtfs_vehicle_positions_feed.pb",
    )

    RUN_SCHEDULER = _bool("RUN_SCHEDULER", default=False)
    RT_POLL_INTERVAL_SECONDS = int(os.environ.get("RT_POLL_INTERVAL_SECONDS", "30"))
    STATIC_REFRESH_HOURS = int(os.environ.get("STATIC_REFRESH_HOURS", "24"))
