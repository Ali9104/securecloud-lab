
"""Integration tests for the SecureCloud application service."""

import hashlib
import os

from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.config import settings
from backend.encryption import Algorithm
from backend.key_manager import KeyManager
from backend.storage import (
    CloudStorage,
    StorageError,
    ObjectNotFoundError,
)
from backend.services import SecureCloudService

from src.metadata import (
    MetadataRepository,
    MetadataError,
)
from src.service import (
    ApplicationService,
    ServiceError,
    ENCRYPTED_ALGORITHMS,
    MIN_BYTES,
    MAX_BYTES,
    validate_size,
    security_tests,
)


@pytest.fixture(scope="module")
def storage():
    """Create an isolated bucket on the real MinIO server."""

    config = replace(
        settings,
        minio_bucket=f"securecloud-app-{uuid4().hex[:12]}",
    )

    instance = CloudStorage(config)

    try:
        yield instance

    finally:
        for obj in instance.list_files():
            instance.delete(obj["object_name"])

        instance.client.remove_bucket(instance.bucket)


@pytest.fixture
def application(storage, tmp_path):
    """Create isolated SQLite and key storage dependencies."""

    manager = KeyManager(tmp_path / "keys")

    repository = MetadataRepository(
        tmp_path / "metadata.db"
    )

    cloud = SecureCloudService(
        config=settings,
        storage=storage,
        key_manager=manager,
    )

    instance = ApplicationService(
        cloud=cloud,
        repository=repository,
    )

    try:
        yield instance

    finally:
        for obj in storage.list_files():
            storage.delete(obj["object_name"])


@pytest.fixture
def file_data():
    return os.urandom(MIN_BYTES)


@pytest.mark.parametrize("algo", ENCRYPTED_ALGORITHMS)
def test_complete_lifecycle(application, file_data, algo):
    meta = application.upload(
        "document.bin",
        file_data,
        algo,
    )

    assert meta["algorithme"] == algo
    assert meta["statut"] == "stocke"
    assert meta["taille_octets"] == len(file_data)
    assert meta["surcout_octets"] == 28

    assert application.repository.count() == 1

    raw = application.cloud.storage.download(
        meta["objet"]
    )

    assert raw != file_data
    assert len(raw) == len(file_data) + 28

    assert application.cloud.key_manager.key_exists(
        meta["id"]
    )

    filename, restored = application.download(
        meta["id"]
    )

    assert filename == "document.bin"
    assert restored == file_data

    application.remove(meta["id"])

    assert application.list_files() == []

    assert not application.cloud.key_manager.key_exists(
        meta["id"]
    )

    with pytest.raises(ObjectNotFoundError):
        application.cloud.storage.download(
            meta["objet"]
        )


@pytest.mark.parametrize("algo", ENCRYPTED_ALGORITHMS)
def test_tampering_rejected(application, file_data, algo):
    meta = application.upload(
        "secret.bin",
        file_data,
        algo,
    )

    blob = bytearray(
        application.cloud.storage.download(
            meta["objet"]
        )
    )

    blob[100] ^= 1

    application.cloud.storage.upload(
        meta["objet"],
        bytes(blob),
    )

    with pytest.raises(ServiceError):
        application.download(meta["id"])

    record = application.repository.get(meta["id"])

    assert record.status == "integrite_ko"


def test_integrity_status_recovery(application, file_data):
    meta = application.upload(
        "recovery.bin",
        file_data,
        "AES-256-GCM",
    )

    original = application.cloud.storage.download(
        meta["objet"]
    )

    altered = bytearray(original)
    altered[-1] ^= 1

    application.cloud.storage.upload(
        meta["objet"],
        bytes(altered),
    )

    with pytest.raises(ServiceError):
        application.download(meta["id"])

    assert application.repository.get(
        meta["id"]
    ).status == "integrite_ko"

    application.cloud.storage.upload(
        meta["objet"],
        original,
    )

    _, restored = application.download(meta["id"])

    assert restored == file_data

    assert application.repository.get(
        meta["id"]
    ).status == "stocke"


@pytest.mark.parametrize(
    "size",
    [0, -1, 10, MIN_BYTES - 1, MAX_BYTES + 1],
)
def test_invalid_size(size):
    with pytest.raises(ServiceError):
        validate_size(size)


@pytest.mark.parametrize(
    "size",
    [MIN_BYTES, 5 * 1024 * 1024, MAX_BYTES],
)
def test_valid_size(size):
    validate_size(size)


@pytest.mark.parametrize(
    "size",
    [None, "100", True, 1.5],
)
def test_invalid_size_type(size):
    with pytest.raises(ServiceError):
        validate_size(size)


@pytest.mark.parametrize(
    "algo",
    ["NONE", "AUCUN", "INVALID"],
)
def test_forbidden_algorithm(application, file_data, algo):
    with pytest.raises(ServiceError):
        application.upload(
            "document.bin",
            file_data,
            algo,
        )

    assert application.repository.count() == 0
    assert application.cloud.storage.list_files() == []


def test_small_file_rejected(application):
    with pytest.raises(ServiceError):
        application.upload(
            "small.txt",
            b"too small",
            "AES-256-GCM",
        )

    assert application.repository.count() == 0


def test_invalid_data_type(application):
    with pytest.raises(ServiceError):
        application.upload(
            "invalid.txt",
            "not bytes",
            "AES-256-GCM",
        )


def test_content_type_preserved(application, file_data):
    meta = application.upload(
        "document.pdf",
        file_data,
        "AES-256-GCM",
        content_type="application/pdf",
    )

    assert meta["content_type"] == "application/pdf"

    record = application.repository.get(meta["id"])

    assert record.metadata.content_type == "application/pdf"


def test_sha256_preserved(application, file_data):
    meta = application.upload(
        "hash.bin",
        file_data,
        "AES-256-GCM",
    )

    assert meta["sha256"] == hashlib.sha256(
        file_data
    ).hexdigest()


def test_list_empty(application):
    assert application.list_files() == []


def test_multiple_files(application, file_data):
    first = application.upload(
        "first.bin",
        file_data,
        "AES-128-GCM",
    )

    second = application.upload(
        "second.bin",
        file_data,
        "ChaCha20-Poly1305",
    )

    assert first["id"] != second["id"]

    files = application.list_files()

    assert len(files) == 2
    assert files[0]["id"] == second["id"]
    assert files[1]["id"] == first["id"]


def test_download_missing_file(application):
    with pytest.raises(ServiceError):
        application.download("unknown")


def test_remove_missing_file(application):
    with pytest.raises(ServiceError):
        application.remove("unknown")


def test_missing_key_rejected(application, file_data):
    meta = application.upload(
        "secret.bin",
        file_data,
        "AES-256-GCM",
    )

    application.cloud.key_manager.delete_key(
        meta["id"]
    )

    with pytest.raises(ServiceError):
        application.download(meta["id"])


def test_missing_cloud_object(application, file_data):
    meta = application.upload(
        "missing.bin",
        file_data,
        "AES-256-GCM",
    )

    application.cloud.storage.delete(meta["objet"])

    with pytest.raises(ServiceError):
        application.download(meta["id"])


def test_metadata_failure_rolls_back_upload(
    application,
    file_data,
    monkeypatch,
):
    """A failed SQLite insert must not leave cloud data or keys."""

    failure = Mock(
        side_effect=MetadataError(
            "Injected database failure"
        )
    )

    monkeypatch.setattr(
        application.repository,
        "add",
        failure,
    )

    with pytest.raises(ServiceError):
        application.upload(
            "rollback.bin",
            file_data,
            "AES-256-GCM",
        )

    failure.assert_called_once()

    assert application.repository.count() == 0
    assert application.cloud.storage.list_files() == []

    assert not list(
        application.cloud.key_manager.keys_dir.glob("*.key")
    )


def test_cloud_upload_failure_preserves_database(
    application,
    file_data,
    monkeypatch,
):
    monkeypatch.setattr(
        application.cloud.storage,
        "upload",
        Mock(
            side_effect=StorageError(
                "Injected storage failure"
            )
        ),
    )

    with pytest.raises(ServiceError):
        application.upload(
            "failure.bin",
            file_data,
            "AES-256-GCM",
        )

    assert application.repository.count() == 0

    assert not list(
        application.cloud.key_manager.keys_dir.glob("*.key")
    )


def test_cloud_deletion_failure_preserves_metadata(
    application,
    file_data,
    monkeypatch,
):
    meta = application.upload(
        "preserve.bin",
        file_data,
        "AES-256-GCM",
    )

    with monkeypatch.context() as patch:
        patch.setattr(
            application.cloud.storage,
            "delete",
            Mock(
                side_effect=StorageError(
                    "Injected deletion failure"
                )
            ),
        )

        with pytest.raises(ServiceError):
            application.remove(meta["id"])

        assert application.repository.count() == 1

        assert application.cloud.key_manager.key_exists(
            meta["id"]
        )

    application.remove(meta["id"])

    assert application.repository.count() == 0


def test_metadata_deletion_failure_reported(
    application,
    file_data,
    monkeypatch,
):
    meta = application.upload(
        "cleanup.bin",
        file_data,
        "AES-256-GCM",
    )

    with monkeypatch.context() as patch:
        patch.setattr(
            application.repository,
            "delete",
            Mock(
                side_effect=MetadataError(
                    "Injected database failure"
                )
            ),
        )

        with pytest.raises(ServiceError):
            application.remove(meta["id"])

        assert application.repository.count() == 1

        assert not application.cloud.key_manager.key_exists(
            meta["id"]
        )

        with pytest.raises(ObjectNotFoundError):
            application.cloud.storage.download(
                meta["objet"]
            )

    application.repository.delete(meta["id"])

    assert application.repository.count() == 0


def test_persistence_after_service_restart(
    application,
    file_data,
):
    meta = application.upload(
        "persistent.bin",
        file_data,
        "AES-256-GCM",
    )

    reopened_repository = MetadataRepository(
        application.repository.db_path
    )

    restarted_application = ApplicationService(
        cloud=application.cloud,
        repository=reopened_repository,
    )

    filename, restored = restarted_application.download(
        meta["id"]
    )

    assert filename == "persistent.bin"
    assert restored == file_data


@pytest.mark.parametrize("algo", ENCRYPTED_ALGORITHMS)
def test_security_checks(algo):
    results = security_tests(algo)

    assert len(results) == 6
    assert all(result["reussi"] for result in results)


def test_security_checks_reject_none():
    with pytest.raises(ServiceError):
        security_tests(Algorithm.NONE.value)
