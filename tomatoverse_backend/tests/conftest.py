from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.db.database import Database, set_db_for_tests


@pytest.fixture
def db(tmp_path):
    orig_upload = settings.UPLOAD_DIR
    settings.UPLOAD_DIR = tmp_path / "uploads"
    settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    test_db = Database(db_path=tmp_path / "test_tomatoverse.db")
    test_db.reset_for_tests()
    set_db_for_tests(test_db)
    yield test_db
    settings.UPLOAD_DIR = orig_upload
