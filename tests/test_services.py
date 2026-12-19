import hashlib
from dataclasses import replace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from backend.config import settings
from backend.encryption import Algorithm
from backend.key_manager import KeyManager
from backend.storage import CloudStorage, StorageError
from backend.services import (
    SecureCloudService,
    ServiceError,
    FileValidationError,
    FileIntegrityError,
)


@pytest.fixture(scope="module")
def storage():
    config = replace(
        settings,
        minio_bucket=f"securecloud-svc-{uuid4().hex[:12]}",
    )

    instance = CloudStorage(config)

    yield instance

    for obj in instance.list_files():
        instance.delete(obj["object_name"])

    instance.client.remove_bucket(instance.bucket)


@pytest.fixture
def service(storage, tmp_path):
    manager = KeyManager(tmp_path / "keys")

    instance = SecureCloudService(
        config=settings,
        storage=storage,
        key_manager=manager,
    )

    yield instance

    for obj in storage.list_files():
        storage.delete(obj["object_name"])


@pytest.mark.parametrize("algorithm", list(Algorithm))
def test_complete_file_lifecycle(service, algorithm):
    data = b"SecureCloud end-to-end test"

    metadata = service.upload_file(
        "document.txt",
        data,
        algorithm,
        "text/plain",
    )

    assert metadata.filename == "document.txt"
    assert metadata.algorithm == algorithm.value
    assert metadata.original_size == len(data)
    assert metadata.content_type == "text/plain"

    assert metadata.sha256 == hashlib.sha256(
        data
    ).hexdigest()

    expected_overhead = (
        0 if algorithm == Algorithm.NONE else 28
    )

    assert metadata.encryption_overhead == expected_overhead

    assert service.download_file(metadata) == data

    assert service.key_manager.key_exists(
        metadata.file_id
    ) == (algorithm != Algorithm.NONE)

    service.delete_file(metadata)

    assert not service.key_manager.key_exists(
        metadata.file_id
    )

    with pytest.raises(ServiceError):
        service.download_file(metadata)


@pytest.mark.parametrize(
    "algorithm",
    [
        Algorithm.AES_128_GCM,
        Algorithm.AES_256_GCM,
        Algorithm.CHACHA20_POLY1305,
    ],
)
def test_cloud_contains_encrypted_data(service, algorithm):
    data = b"Highly confidential document"

    metadata = service.upload_file(
        "secret.txt", data, algorithm
    )

    raw = service.storage.download(
        metadata.object_name
    )

    assert raw != data
    assert data not in raw
    assert len(raw) == metadata.stored_size


def test_none_stores_plaintext(service):
    data = b"Unencrypted baseline"

    metadata = service.upload_file(
        "baseline.txt", data, Algorithm.NONE
    )

    assert service.storage.download(
        metadata.object_name
    ) == data


def test_default_algorithm(service):
    metadata = service.upload_file(
        "default.txt", b"data"
    )

    assert metadata.algorithm == Algorithm.AES_256_GCM.value


def test_unique_file_identifiers(service):
    first = service.upload_file(
        "same.txt", b"same content"
    )

    second = service.upload_file(
        "same.txt", b"same content"
    )

    assert first.file_id != second.file_id
    assert first.object_name != second.object_name


def test_normalize_filename(service):
    metadata = service.upload_file(
        r"C:\Users\ALI\document.txt",
        b"data",
    )

    assert metadata.filename == "document.txt"


@pytest.mark.parametrize(
    "filename",
    ["", "   ", ".", "..", "bad\x00name", "a" * 256],
)
def test_invalid_filename(service, filename):
    with pytest.raises(FileValidationError):
        service.upload_file(filename, b"data")


def test_empty_file_rejected(service):
    with pytest.raises(FileValidationError):
        service.upload_file("empty.txt", b"")


def test_invalid_data_type(service):
    with pytest.raises(FileValidationError):
        service.upload_file("file.txt", "not bytes")


def test_invalid_algorithm(service):
    with pytest.raises(FileValidationError):
        service.upload_file(
            "file.txt", b"data", "INVALID"
        )


def test_file_size_limit(service):
    config = replace(
        settings,
        max_file_size_mb=1,
    )

    limited_service = SecureCloudService(
        config=config,
        storage=service.storage,
        key_manager=service.key_manager,
    )

    data = b"A" * (1024 * 1024 + 1)

    with pytest.raises(FileValidationError):
        limited_service.upload_file("large.bin", data)


def test_exact_size_limit_accepted(service):
    config = replace(
        settings,
        max_file_size_mb=1,
    )

    limited_service = SecureCloudService(
        config=config,
        storage=service.storage,
        key_manager=service.key_manager,
    )

    data = b"A" * (1024 * 1024)

    metadata = limited_service.upload_file(
        "limit.bin", data
    )

    assert metadata.original_size == len(data)


def test_encrypted_file_tampering(service):
    metadata = service.upload_file(
        "secret.txt", b"confidential content"
    )

    raw = bytearray(
        service.storage.download(metadata.object_name)
    )

    raw[-1] ^= 0x01

    service.storage.upload(
        metadata.object_name, bytes(raw)
    )

    with pytest.raises(ServiceError):
        service.download_file(metadata)


def test_plaintext_integrity_verification(service):
    metadata = service.upload_file(
        "baseline.txt",
        b"original",
        Algorithm.NONE,
    )

    service.storage.upload(
        metadata.object_name, b"modified"
    )

    with pytest.raises(FileIntegrityError):
        service.download_file(metadata)


def test_modified_hash_rejected(service):
    metadata = service.upload_file(
        "file.txt", b"data"
    )

    invalid_metadata = replace(
        metadata,
        sha256="0" * 64,
    )

    with pytest.raises(FileIntegrityError):
        service.download_file(invalid_metadata)


def test_missing_key_rejected(service):
    metadata = service.upload_file(
        "secret.txt", b"data"
    )

    service.key_manager.delete_key(metadata.file_id)

    with pytest.raises(ServiceError):
        service.download_file(metadata)


def test_list_stored_objects(service):
    metadata = service.upload_file(
        "file.txt", b"data"
    )

    objects = service.list_stored_objects()

    assert any(
        obj["object_name"] == metadata.object_name
        for obj in objects
    )


def test_upload_failure_rolls_back_key(tmp_path):
    storage = Mock(spec=CloudStorage)

    storage.upload.side_effect = StorageError(
        "Simulated upload failure"
    )

    manager = KeyManager(tmp_path / "keys")

    service = SecureCloudService(
        storage=storage,
        key_manager=manager,
    )

    with pytest.raises(ServiceError):
        service.upload_file(
            "file.txt", b"data"
        )

    assert not list(manager.keys_dir.glob("*.key"))

    storage.delete.assert_called_once()


def test_failed_deletion_preserves_key(tmp_path):
    storage = Mock(spec=CloudStorage)

    manager = KeyManager(tmp_path / "keys")

    service = SecureCloudService(
        storage=storage,
        key_manager=manager,
    )

    metadata = service.upload_file(
        "file.txt", b"data"
    )

    storage.delete.side_effect = StorageError(
        "Simulated deletion failure"
    )

    with pytest.raises(ServiceError):
        service.delete_file(metadata)

    assert manager.key_exists(metadata.file_id)