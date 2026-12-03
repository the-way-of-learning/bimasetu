"""Test setup: force the offline mock provider and a throwaway database."""

import os
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="bimasetu_test_"))
os.environ["AI_PROVIDER"] = "mock"
os.environ["DB_PATH"] = str(_tmp / "test.sqlite3")
os.environ["RECORDINGS_DIR"] = str(_tmp / "recordings")


@pytest.fixture()
def client():
    # Imported here, not at the top: the environment above must be set
    # before the app (and its cached settings) is first imported.
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.main import app  # noqa: PLC0415

    with TestClient(app) as c:
        yield c
