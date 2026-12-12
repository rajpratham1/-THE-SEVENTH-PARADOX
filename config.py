import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:
    is_vercel = bool(os.environ.get("VERCEL"))
    SECRET_KEY = os.environ.get("SECRET_KEY") or (None if is_vercel else secrets.token_hex(32))
    if is_vercel and not SECRET_KEY:
        raise RuntimeError("SECRET_KEY must be configured when running on Vercel")
    DATABASE = os.environ.get("DATABASE_PATH") or (
        "/tmp/seventh_paradox.sqlite3" if is_vercel
        else str(BASE_DIR / "instance" / "seventh_paradox.sqlite3")
    )
    ORGANIZER_PASSWORD_HASH = os.environ.get("ORGANIZER_PASSWORD_HASH")
    FINAL_PUZZLE_PASSWORD = os.environ.get("FINAL_PUZZLE_PASSWORD")
    CHALLENGE_ENABLED = os.environ.get("CHALLENGE_ENABLED", "true").lower() == "true"
    HUMAN_CHECKPOINT_ENABLED = os.environ.get("HUMAN_CHECKPOINT_ENABLED", "false").lower() == "true"
    if HUMAN_CHECKPOINT_ENABLED and not ORGANIZER_PASSWORD_HASH:
        raise RuntimeError("ORGANIZER_PASSWORD_HASH must be configured when the human checkpoint is enabled")
    RATE_LIMIT_WINDOW = 60
    RATE_LIMIT_MAX = 12
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", str(is_vercel)).lower() == "true"
