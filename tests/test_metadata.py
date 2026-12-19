
"""Automated tests for the SQLite metadata repository."""

import hashlib
import sqlite3

from dataclasses import replace
from datetime import datetime
from uuid import uuid4

import pytest

from backend.services import FileMetadata
from src.metadata import (
    MetadataRepository,
    MetadataError,
    MetadataNotFoundError,
    DuplicateMetadataError,
)


@pytest.fixture
def repository(tmp_path):
    return MetadataRepository(tmp_path / "metadata.db")


@pytest.fixture
def metadata():
    file_id = uuid4().hex
    data = b"SecureCloud test content"

    return FileMetadata(
        file_id=file_id,
        filename="document.pdf",
        object_name=f"files/{file_id}",
        algorithm="AES-256-GCM",
        original_size=len(data),
        stored_size=len(data) + 28,
        sha256=hashlib.sha256(data).hexdigest(),
        content_type="application/pdf",
    )


def test_database_creation(repository):
    assert repository.db_path.exists()
    assert repository.count() == 0


def test_add_metadata(repository, metadata):
    record = repository.add(metadata)

    assert record.metadata == metadata
    assert record.status == "stocke"
    assert repository.count() == 1


def test_get_metadata(repository, metadata):
    repository.add(metadata)

    record = repository.get(metadata.file_id)

    assert record.metadata == metadata


def test_metadata_persistence(repository, metadata):
    repository.add(metadata)

    reopened = MetadataRepository(repository.db_path)

    assert reopened.get(metadata.file_id).metadata == metadata


def test_duplicate_identifier(repository, metadata):
    repository.add(metadata)

    with pytest.raises(DuplicateMetadataError):
        repository.add(metadata)

    assert repository.count() == 1


def test_duplicate_object_name(repository, metadata):
    repository.add(metadata)

    duplicate = replace(
        metadata,
        file_id=uuid4().hex,
    )

    with pytest.raises(DuplicateMetadataError):
        repository.add(duplicate)


def test_missing_metadata(repository):
    with pytest.raises(MetadataNotFoundError):
        repository.get("unknown")


def test_empty_file_list(repository):
    assert repository.list_files() == []


def test_list_files(repository, metadata):
    repository.add(metadata)

    records = repository.list_files()

    assert len(records) == 1
    assert records[0].metadata == metadata


def test_multiple_files(repository, metadata):
    repository.add(metadata)

    second_id = uuid4().hex

    second = replace(
        metadata,
        file_id=second_id,
        object_name=f"files/{second_id}",
        filename="second.pdf",
    )

    repository.add(second)

    assert repository.count() == 2

    records = repository.list_files()

    assert records[0].metadata == second
    assert records[1].metadata == metadata


def test_update_status(repository, metadata):
    repository.add(metadata)

    repository.update_status(
        metadata.file_id,
        "integrite_ko",
    )

    record = repository.get(metadata.file_id)

    assert record.status == "integrite_ko"


def test_invalid_status(repository, metadata):
    repository.add(metadata)

    with pytest.raises(MetadataError):
        repository.update_status(
            metadata.file_id,
            "invalid",
        )

    assert repository.get(metadata.file_id).status == "stocke"


def test_update_missing_file(repository):
    with pytest.raises(MetadataNotFoundError):
        repository.update_status(
            "unknown",
            "integrite_ko",
        )


def test_delete_metadata(repository, metadata):
    repository.add(metadata)
    repository.delete(metadata.file_id)

    assert repository.count() == 0

    with pytest.raises(MetadataNotFoundError):
        repository.get(metadata.file_id)


def test_delete_missing_file(repository):
    with pytest.raises(MetadataNotFoundError):
        repository.delete("unknown")


def test_sql_injection_protection(repository, metadata):
    repository.add(metadata)

    with pytest.raises(MetadataNotFoundError):
        repository.get("' OR 1=1 --")

    assert repository.count() == 1


def test_special_characters(repository, metadata):
    modified = replace(
        metadata,
        filename="L'analyse des données.pdf",
    )

    repository.add(modified)

    assert repository.get(
        modified.file_id
    ).metadata.filename == modified.filename


def test_invalid_original_size(repository, metadata):
    invalid = replace(metadata, original_size=0)

    with pytest.raises(MetadataError):
        repository.add(invalid)

    assert repository.count() == 0


def test_invalid_stored_size(repository, metadata):
    invalid = replace(metadata, stored_size=1)

    with pytest.raises(MetadataError):
        repository.add(invalid)


def test_invalid_algorithm(repository, metadata):
    invalid = replace(metadata, algorithm="UNKNOWN")

    with pytest.raises(MetadataError):
        repository.add(invalid)


def test_invalid_sha256(repository, metadata):
    invalid = replace(metadata, sha256="invalid")

    with pytest.raises(MetadataError):
        repository.add(invalid)


def test_utc_timestamp(repository, metadata):
    record = repository.add(metadata)

    timestamp = datetime.fromisoformat(record.created_at)

    assert timestamp.utcoffset().total_seconds() == 0


def test_index_creation(repository):
    with sqlite3.connect(repository.db_path) as connection:
        indexes = connection.execute(
            "PRAGMA index_list('securecloud_files')"
        ).fetchall()

    assert any(
        index[1] == "idx_securecloud_created_at"
        for index in indexes
    )


def test_wal_mode(repository):
    with sqlite3.connect(repository.db_path) as connection:
        mode = connection.execute(
            "PRAGMA journal_mode"
        ).fetchone()[0]

    assert mode.lower() == "wal"
