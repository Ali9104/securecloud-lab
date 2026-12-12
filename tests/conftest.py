import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Chaque test travaille dans un dossier temporaire (pas de MinIO, pas de vraies cles)."""
    monkeypatch.setenv("DB_PATH", str(tmp_path / "meta.db"))
    monkeypatch.setenv("KEYS_DIR", str(tmp_path / "keys"))
    monkeypatch.setenv("OBJECTS_DIR", str(tmp_path / "objects"))
    monkeypatch.setenv("MINIO_ENDPOINT", "")
    yield
