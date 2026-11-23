"""Each test gets a fresh database and media folder, in simulator mode."""

import os
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    os.environ["WHATSAPP_MODE"] = "simulator"
    import config

    monkeypatch.setattr(config, "WHATSAPP_MODE", "simulator")
    monkeypatch.setattr(config, "DATABASE_URL", f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    monkeypatch.setattr(config, "META_WA_VERIFY_TOKEN", "test-verify")
    monkeypatch.setattr(config, "META_APP_SECRET", "")

    from fastapi.testclient import TestClient

    import main

    with TestClient(main.app) as c:
        yield c
