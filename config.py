import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _as_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    MYSQL_HOST = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", "3306"))
    MYSQL_USER = os.getenv("MYSQL_USER", "management_app")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE = os.getenv("MYSQL_DATABASE", "management_db")
    MYSQL_POOL_NAME = os.getenv("MYSQL_POOL_NAME", "management_pool")
    MYSQL_POOL_SIZE = int(os.getenv("MYSQL_POOL_SIZE", "5"))
    FRONTEND_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "FRONTEND_ORIGINS",
            "http://127.0.0.1:5500,http://localhost:5500,http://127.0.0.1:5501,http://localhost:5501",
        ).split(",")
        if origin.strip()
    ]
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool("SESSION_COOKIE_SECURE")
    PERMANENT_SESSION_LIFETIME = int(os.getenv("SESSION_LIFETIME_SECONDS", "28800"))
    FLASK_HOST = os.getenv("FLASK_HOST", "127.0.0.1")
    FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
    MAX_CONTENT_LENGTH = 1024 * 1024
    JSON_SORT_KEYS = False
    DEBUG = _as_bool("FLASK_DEBUG")


def validate_config(app):
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY must be configured in the environment or .env file.")
    if not app.config["DEBUG"]:
        if app.config["SECRET_KEY"] == "replace-with-a-long-random-secret-before-deployment":
            raise RuntimeError("Replace the development SECRET_KEY before starting outside debug mode.")
        if app.config["MYSQL_PASSWORD"] in {"", "change-me"}:
            raise RuntimeError("Set MYSQL_PASSWORD in .env before starting outside debug mode.")
        if not app.config["SESSION_COOKIE_SECURE"]:
            raise RuntimeError("Set SESSION_COOKIE_SECURE=true outside local development.")
