from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parent
DATA_DIR = REPO_ROOT / "data"
RUNTIME_DIR = BASE_DIR / "data_runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR = Path(os.getenv("TOMATOVERSE_UPLOAD_DIR", str(BASE_DIR / "uploads")))
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = REPO_ROOT / UPLOAD_DIR
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(REPO_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")


def _resolve_path(env_key: str, default_path: Path) -> Path:
    val = os.getenv(env_key)
    if not val:
        return default_path
    p = Path(val)
    return p if p.is_absolute() else (REPO_ROOT / p)


class Settings:
    APP_NAME: str = "HARVESTIQ API"
    DISPLAY_BRAND: str = "HARVESTIQ"
    APP_VERSION: str = "3.0.0"
    APP_ENV: str = os.getenv("APP_ENV", os.getenv("NODE_ENV", "development")).lower()
    API_PORT: int = int(os.getenv("TOMATOVERSE_API_PORT", "8000"))
    PUBLIC_APP_URL: str = os.getenv("TOMATOVERSE_PUBLIC_URL", "http://localhost:3000").rstrip("/")

    # Auth & Sessions
    USE_FIREBASE: bool = os.getenv("USE_FIREBASE", "false").lower() == "true"
    FIREBASE_CREDENTIALS_PATH: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")
    JWT_SECRET: str = os.getenv("TOMATOVERSE_JWT_SECRET", "harvestiq-local-dev-secret-change-in-prod")
    JWT_EXP_HOURS: int = int(os.getenv("SESSION_EXPIRY_HOURS", os.getenv("TOMATOVERSE_JWT_EXP_HOURS", "24")))
    SESSION_COOKIE_NAME: str = "harvestiq_session"
    COOKIE_SECURE: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"

    # Privacy flag: show seller contact only after offer accepted
    EXPOSE_SELLER_CONTACT_BEFORE_ACCEPT: bool = (
        os.getenv("EXPOSE_SELLER_CONTACT_BEFORE_ACCEPT", "false").lower() == "true"
    )

    # SMS Provider
    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "dev").lower()
    MSG91_AUTH_KEY: str = os.getenv("MSG91_AUTH_KEY", "")
    MSG91_TEMPLATE_ID: str = os.getenv("MSG91_TEMPLATE_ID", "")
    MSG91_SENDER_ID: str = os.getenv("MSG91_SENDER_ID", "HRVSTQ")
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_FROM_NUMBER: str = os.getenv("TWILIO_FROM_NUMBER", "")

    # Storage & Database (internal identifiers kept stable)
    DATABASE_PATH: Path = _resolve_path("TOMATOVERSE_DATABASE_PATH", RUNTIME_DIR / "tomatoverse.db")
    LEGACY_JSON_PATH: Path = _resolve_path("TOMATOVERSE_LEGACY_JSON_PATH", RUNTIME_DIR / "db.json")
    UPLOAD_DIR: Path = UPLOAD_DIR

    # Preserved ESP32 / Node Sensor Bridge (:5001)
    EXISTING_SENSOR_BRIDGE_URL: str = os.getenv("EXISTING_SENSOR_BRIDGE_URL", "http://localhost:5001")
    ENABLE_SENSOR_BRIDGE_POLL: bool = os.getenv("ENABLE_SENSOR_BRIDGE_POLL", "true").lower() == "true"

    # External Agmarknet adapter (explicitly disabled until verified credentials provided)
    AGMARKNET_API_KEY: str = os.getenv("AGMARKNET_API_KEY", "")
    AGMARKNET_API_URL: str = os.getenv("AGMARKNET_API_URL", "")

    # Optional Voice Assistant LLM (default off)
    ENABLE_LLM_ASSISTANT: bool = os.getenv("ENABLE_LLM_ASSISTANT", "false").lower() == "true"
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")


settings = Settings()


def load_shelf_life_rules() -> Dict[str, Any]:
    path = DATA_DIR / "shelf_life_rules.json"
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_shelf_life_rules(rules: Dict[str, Any]) -> None:
    path = DATA_DIR / "shelf_life_rules.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2, ensure_ascii=False)


def load_platform_rules() -> Dict[str, Any]:
    path = DATA_DIR / "platform_rules.json"
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_platform_rules(rules: Dict[str, Any]) -> None:
    path = DATA_DIR / "platform_rules.json"
    with path.open("w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2, ensure_ascii=False)
