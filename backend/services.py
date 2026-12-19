import hashlib
from dataclasses import dataclass
from pathlib import PurePosixPath
from uuid import uuid4

from backend.config import Settings, settings
from backend.encryption import (
    Algorithm,
    EncryptionError,
    DecryptionError,
    encrypt,
    decrypt,
)
from backend.key_manager import KeyManager, KeyManagerError
from backend.storage import CloudStorage, StorageError


class ServiceError(Exception):
    """Base exception for SecureCloud business operations."""


class FileValidationError(ServiceError):
    """Raised when an uploaded file is invalid."""


class FileIntegrityError(ServiceError):
    """Raised when file integrity verification fails."""


@dataclass(frozen=True, slots=True)
class FileMetadata:
    file_id: str
    filename: str
    object_name: str
    algorithm: str
    original_size: int
    stored_size: int
    sha256: str
    content_type: str

    @property
    def encryption_overhead(self) -> int:
        return self.stored_size - self.original_size


class SecureCloudService:
    """Orchestrate secure file storage and retrieval."""

    def __init__(
        self,
        config: Settings = settings,
        storage: CloudStorage | None = None,
        key_manager: KeyManager | None = None,
    ) -> None:
        self.config = config

        self.storage = (
            storage if storage is not None
            else CloudStorage(config)
        )

        self.key_manager = (
            key_manager if key_manager is not None
            else KeyManager(config.keys_dir)
        )

    def _validate_file(
        self,
        filename: str,
        data: bytes,
    ) -> str:
        """Validate file content and normalize its name."""

        if not isinstance(filename, str):
            raise FileValidationError("Invalid filename")

        filename = PurePosixPath(
            filename.replace("\\", "/")
        ).name.strip()

        if not filename or filename in (".", ".."):
            raise FileValidationError("Invalid filename")

        if any(ord(char) < 32 for char in filename):
            raise FileValidationError(
                "Filename contains invalid characters"
            )

        if len(filename.encode("utf-8")) > 255:
            raise FileValidationError("Filename is too long")

        if not isinstance(data, bytes):
            raise FileValidationError(
                "File content must be bytes"
            )

        if not data:
            raise FileValidationError("File is empty")

        if len(data) > self.config.max_file_size_bytes:
            raise FileValidationError(
                "File exceeds the maximum allowed size"
            )

        return filename

    @staticmethod
    def _calculate_hash(data: bytes) -> str:
        """Calculate the SHA-256 fingerprint."""

        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def _build_aad(
        file_id: str,
        algorithm: Algorithm,
    ) -> bytes:
        """Bind encrypted content to its identifier."""

        return (
            f"securecloud:v1:{file_id}:{algorithm.value}"
        ).encode("utf-8")

    def upload_file(
        self,
        filename: str,
        data: bytes,
        algorithm: Algorithm | str = Algorithm.AES_256_GCM,
        content_type: str = "application/octet-stream",
    ) -> FileMetadata:
        """Encrypt and upload a file to cloud storage."""

        filename = self._validate_file(filename, data)

        try:
            algorithm = Algorithm(algorithm)
        except ValueError as exc:
            raise FileValidationError(
                "Unsupported encryption algorithm"
            ) from exc

        file_id = uuid4().hex
        object_name = f"files/{file_id}"

        fingerprint = self._calculate_hash(data)
        aad = self._build_aad(file_id, algorithm)

        key_created = False
        upload_attempted = False

        try:
            key = self.key_manager.create_key(
                file_id,
                algorithm,
            )

            key_created = algorithm != Algorithm.NONE

            encrypted_data = encrypt(
                data,
                key,
                algorithm,
                aad=aad,
            )

            upload_attempted = True

            self.storage.upload(
                object_name,
                encrypted_data,
                content_type="application/octet-stream",
            )

        except (
            EncryptionError,
            KeyManagerError,
            StorageError,
        ) as exc:
            try:
                if upload_attempted:
                    self.storage.delete(object_name)

                if key_created:
                    self.key_manager.delete_key(file_id)

            except (StorageError, KeyManagerError) as cleanup_exc:
                raise ServiceError(
                    f"Upload failed and cleanup is incomplete "
                    f"for file {file_id}"
                ) from cleanup_exc

            raise ServiceError(
                "Unable to upload file"
            ) from exc

        return FileMetadata(
            file_id=file_id,
            filename=filename,
            object_name=object_name,
            algorithm=algorithm.value,
            original_size=len(data),
            stored_size=len(encrypted_data),
            sha256=fingerprint,
            content_type=content_type,
        )

    def download_file(
        self,
        metadata: FileMetadata,
    ) -> bytes:
        """Download, decrypt and verify a stored file."""

        algorithm = Algorithm(metadata.algorithm)

        aad = self._build_aad(
            metadata.file_id,
            algorithm,
        )

        try:
            key = self.key_manager.load_key(
                metadata.file_id,
                algorithm,
            )

            encrypted_data = self.storage.download(
                metadata.object_name
            )

            data = decrypt(
                encrypted_data,
                key,
                algorithm,
                aad=aad,
            )

        except (
            StorageError,
            KeyManagerError,
            DecryptionError,
        ) as exc:
            raise ServiceError(
                "Unable to retrieve file"
            ) from exc

        if len(data) != metadata.original_size:
            raise FileIntegrityError(
                "File size verification failed"
            )

        if self._calculate_hash(data) != metadata.sha256:
            raise FileIntegrityError(
                "SHA-256 integrity verification failed"
            )

        return data

    def delete_file(
        self,
        metadata: FileMetadata,
    ) -> None:
        """Delete a cloud object and its associated key."""

        try:
            self.storage.delete(metadata.object_name)

        except StorageError as exc:
            raise ServiceError(
                "Unable to delete cloud object"
            ) from exc

        try:
            self.key_manager.delete_key(metadata.file_id)

        except KeyManagerError as exc:
            raise ServiceError(
                "Cloud object deleted but key cleanup failed"
            ) from exc

    def list_stored_objects(self) -> list[dict]:
        """List objects available in cloud storage."""

        try:
            return self.storage.list_files()

        except StorageError as exc:
            raise ServiceError(
                "Unable to list stored objects"
            ) from exc