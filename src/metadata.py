
"""Persistent SQLite repository for SecureCloud file metadata."""

import os
import sqlite3

from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from backend.services import FileMetadata


BASE_DIR = Path(__file__).resolve().parent.parent

VALID_STATUSES = frozenset({
    "stocke",
    "integrite_ko",
})

SCHEMA = """
CREATE TABLE IF NOT EXISTS securecloud_files (
    file_id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    object_name TEXT NOT NULL UNIQUE,

    algorithm TEXT NOT NULL CHECK (
        algorithm IN (
            'NONE',
            'AES-128-GCM',
            'AES-256-GCM',
            'ChaCha20-Poly1305'
        )
    ),

    original_size INTEGER NOT NULL CHECK (original_size > 0),
    stored_size INTEGER NOT NULL CHECK (stored_size >= original_size),
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    content_type TEXT NOT NULL,
    created_at TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'stocke' CHECK (
        status IN ('stocke', 'integrite_ko')
    )
)
"""

INDEX_SCHEMA = """
CREATE INDEX IF NOT EXISTS idx_securecloud_created_at
ON securecloud_files(created_at DESC)
"""


class MetadataError(Exception):
    """Base exception for metadata persistence errors."""


class DuplicateMetadataError(MetadataError):
    """Raised when a file identifier or object already exists."""


class MetadataNotFoundError(MetadataError):
    """Raised when the requested metadata does not exist."""


@dataclass(frozen=True, slots=True)
class MetadataRecord:
    """File metadata enriched with persistence information."""

    metadata: FileMetadata
    created_at: str
    status: str


class MetadataRepository:
    """Manage persistent file metadata using SQLite."""

    def __init__(
        self,
        db_path: str | Path | None = None,
    ) -> None:

        configured_path = (
            db_path if db_path is not None
            else os.getenv("DB_PATH", "data/metadata.db")
        )

        path = Path(configured_path)

        self.db_path = (
            path if path.is_absolute()
            else BASE_DIR / path
        )

        try:
            self.db_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
        except OSError as exc:
            raise MetadataError(
                "Unable to create database directory"
            ) from exc

        self.initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        """Open a connection and manage its transaction."""

        connection = None

        try:
            connection = sqlite3.connect(
                self.db_path,
                timeout=10.0,
            )

            connection.row_factory = sqlite3.Row

            with connection:
                yield connection

        except sqlite3.IntegrityError:
            raise

        except sqlite3.Error as exc:
            raise MetadataError(
                "SQLite operation failed"
            ) from exc

        finally:
            if connection is not None:
                connection.close()

    def initialize(self) -> None:
        """Initialize the database schema and indexes."""

        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(SCHEMA)
            connection.execute(INDEX_SCHEMA)

    @staticmethod
    def _to_record(row: sqlite3.Row) -> MetadataRecord:
        """Convert a database row into a typed record."""

        metadata = FileMetadata(
            file_id=row["file_id"],
            filename=row["filename"],
            object_name=row["object_name"],
            algorithm=row["algorithm"],
            original_size=row["original_size"],
            stored_size=row["stored_size"],
            sha256=row["sha256"],
            content_type=row["content_type"],
        )

        return MetadataRecord(
            metadata=metadata,
            created_at=row["created_at"],
            status=row["status"],
        )

    def add(
        self,
        metadata: FileMetadata,
    ) -> MetadataRecord:
        """Persist metadata after a successful cloud upload."""

        if not isinstance(metadata, FileMetadata):
            raise MetadataError("Invalid metadata object")

        created_at = datetime.now(timezone.utc).isoformat(
            timespec="microseconds"
        )

        values = asdict(metadata)
        values["created_at"] = created_at
        values["status"] = "stocke"

        try:
            with self._connection() as connection:
                connection.execute(
                    """
                    INSERT INTO securecloud_files (
                        file_id,
                        filename,
                        object_name,
                        algorithm,
                        original_size,
                        stored_size,
                        sha256,
                        content_type,
                        created_at,
                        status
                    )
                    VALUES (
                        :file_id,
                        :filename,
                        :object_name,
                        :algorithm,
                        :original_size,
                        :stored_size,
                        :sha256,
                        :content_type,
                        :created_at,
                        :status
                    )
                    """,
                    values,
                )

        except sqlite3.IntegrityError as exc:
            if exc.sqlite_errorcode in (
                sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY,
                sqlite3.SQLITE_CONSTRAINT_UNIQUE,
            ):
                raise DuplicateMetadataError(
                    f"Metadata already exists: {metadata.file_id}"
                ) from exc

            raise MetadataError(
                "Metadata violates database constraints"
            ) from exc

        return MetadataRecord(
            metadata=metadata,
            created_at=created_at,
            status="stocke",
        )

    def get(self, file_id: str) -> MetadataRecord:
        """Retrieve metadata by its unique identifier."""

        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM securecloud_files
                WHERE file_id = ?
                """,
                (file_id,),
            ).fetchone()

        if row is None:
            raise MetadataNotFoundError(
                f"File not found: {file_id}"
            )

        return self._to_record(row)

    def list_files(self) -> list[MetadataRecord]:
        """Retrieve all files, newest first."""

        with self._connection() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM securecloud_files
                ORDER BY created_at DESC, file_id DESC
                """
            ).fetchall()

        return [self._to_record(row) for row in rows]

    def update_status(
        self,
        file_id: str,
        status: str,
    ) -> None:
        """Update the integrity status of a stored file."""

        if status not in VALID_STATUSES:
            raise MetadataError(
                f"Unsupported file status: {status}"
            )

        with self._connection() as connection:
            cursor = connection.execute(
                """
                UPDATE securecloud_files
                SET status = ?
                WHERE file_id = ?
                """,
                (status, file_id),
            )

            if cursor.rowcount == 0:
                raise MetadataNotFoundError(
                    f"File not found: {file_id}"
                )

    def delete(self, file_id: str) -> None:
        """Delete metadata after successful cloud deletion."""

        with self._connection() as connection:
            cursor = connection.execute(
                """
                DELETE FROM securecloud_files
                WHERE file_id = ?
                """,
                (file_id,),
            )

            if cursor.rowcount == 0:
                raise MetadataNotFoundError(
                    f"File not found: {file_id}"
                )

    def count(self) -> int:
        """Return the number of registered files."""

        with self._connection() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM securecloud_files"
            ).fetchone()

        return int(row[0])
