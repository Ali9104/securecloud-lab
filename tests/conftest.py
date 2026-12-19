"""Shared test fixtures for SecureCloud Lab."""

import pytest


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Isolate legacy local-storage tests."""

    monkeypatch.setenv(
        "DB_PATH", str(tmp_path / "meta.db")
    )

    monkeypatch.setenv(
        "KEYS_DIR", str(tmp_path / "keys")
    )

    monkeypatch.setenv(
        "OBJECTS_DIR", str(tmp_path / "objects")
    )

    monkeypatch.setenv("MINIO_ENDPOINT", "")

    yield