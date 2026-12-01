from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parent
DATA_DIR = REPO_ROOT / "data"
RUNTIME_DIR = BASE_DIR / "data_runtime"
RUNTIME_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(REPO_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")


class Settings:
    APP_NAME: str = "TOMATOVERSE API"
    APP_VERSION: str = "1.0.0"
    API_PORT: int = int(os.getenv("TOMATOVERSE_API_PORT", "8000"))

    # Firebase vs Zero-Key Local Emulator
    USE_FIREBASE: bool = os.getenv("USE_FIREBASE", "false").lower() == "true"
    FIREBASE_CREDENTIALS_PATH: str = os.getenv("FIREBASE_CREDENTIALS_PATH", "")

    # Auth secret for local emulator JWTs
    JWT_SECRET: str = os.getenv("TOMATOVERSE_JWT_SECRET", "tomatoverse-local-dev-secret-change-in-prod")
    JWT_EXP_HOURS: int = int(os.getenv("TOMATOVERSE_JWT_EXP_HOURS", "72"))

    # Existing Agriverse360/RootPulse sensor bridge (untouched Node server on :5001)
    EXISTING_SENSOR_BRIDGE_URL: str = os.getenv("EXISTING_SENSOR_BRIDGE_URL", "http://localhost:5001")
    ENABLE_SENSOR_BRIDGE_POLL: bool = os.getenv("ENABLE_SENSOR_BRIDGE_POLL", "true").lower() == "true"

    # Optional LLM behind env flag (default off: deterministic grounded assistant)
    ENABLE_LLM_ASSISTANT: bool = os.getenv("ENABLE_LLM_ASSISTANT", "false").lower() == "true"
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")

    # Default runtime DB file for local emulator
    LOCAL_DB_PATH: Path = Path(os.getenv("TOMATOVERSE_LOCAL_DB_PATH", str(RUNTIME_DIR / "db.json")))

    # Simulator toggle default
    SIMULATOR_ENABLED_DEFAULT: bool = os.getenv("TOMATOVERSE_SIMULATOR_DEFAULT", "false").lower() == "true"


settings = Settings()
