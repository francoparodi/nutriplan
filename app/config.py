import os
from zoneinfo import ZoneInfo

from . import __version__


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://nutriplan:nutriplan@localhost:55432/nutriplan")
# "Secure" cookie flag: set to true when the app is served over HTTPS (recommended in production).
COOKIE_SECURE = _bool("COOKIE_SECURE", False)
SESSION_DAYS = int(os.getenv("SESSION_DAYS", "180"))
APP_TZ = ZoneInfo(os.getenv("APP_TZ", "Europe/Rome"))
# Create the demo users and diets on the first start (empty database).
SEED_DEMO = _bool("SEED_DEMO", True)
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
MAX_BACKUP_MB = int(os.getenv("MAX_BACKUP_MB", "500"))
ONLINE_WINDOW_MIN = 5
METRICS_INTERVAL_S = int(os.getenv("METRICS_INTERVAL_S", "60"))
METRICS_RETENTION_DAYS = 14
LOG_RETENTION_DAYS = int(os.getenv("LOG_RETENTION_DAYS", "180"))
# Password of the "admin" user created on the first start (change it after the first login!).
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")

# Version shown in the web interface. release.sh stamps the git tag (or the commit) into the image
# as APP_VERSION; a source/dev run falls back to the version in app/__init__.py.
VERSION = os.getenv("APP_VERSION") or f"{__version__}-dev"
COMMIT = os.getenv("APP_COMMIT", "")
