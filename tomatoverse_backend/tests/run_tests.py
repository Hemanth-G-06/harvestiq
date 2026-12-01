from __future__ import annotations

import importlib
import inspect
from pathlib import Path
import sys
import tempfile
import traceback

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.db.store import LocalEmulatorStore, get_store  # noqa: E402
from app.main import app  # noqa: E402
from tests.test_rescue_advisor_learning_assistant import SyncASGIClient  # noqa: E402


def run_all() -> int:
    test_modules = [
        "tests.test_sensor_validation",
        "tests.test_shelf_life_engine",
        "tests.test_market_and_split_sale",
        "tests.test_rescue_advisor_learning_assistant",
    ]
    passed = 0
    failed = 0

    for mod_name in test_modules:
        mod = importlib.import_module(mod_name)
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if not name.startswith("test_"):
                continue
            sig = inspect.signature(fn)
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    kwargs = {}
                    if "store" in sig.parameters:
                        s = LocalEmulatorStore(db_path=tmp_path / "test_db.json")
                        s.reset_for_tests()
                        kwargs["store"] = s
                    if "client" in sig.parameters:
                        settings.ENABLE_SENSOR_BRIDGE_POLL = False
                        s = get_store()
                        s.db_path = tmp_path / "api_test.json"
                        s.reset_for_tests()
                        kwargs["client"] = SyncASGIClient(app)
                    fn(**kwargs)
                print(f"PASS  {mod_name}.{name}", flush=True)
                passed += 1
            except Exception:
                print(f"FAIL  {mod_name}.{name}", flush=True)
                traceback.print_exc()
                failed += 1

    print(f"\nTest summary: {passed} passed, {failed} failed", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run_all())
