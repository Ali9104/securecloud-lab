import os
import re
from pathlib import Path

from backend.config import settings
from backend.encryption import (
    Algorithm,
    generate_key,
    validate_key,
)


class KeyManagerError(Exception):
    """Base exception for key management errors."""


class KeyNotFoundError(KeyManagerError):
    """Raised when a requested key does not exist."""


class KeyAlreadyExistsError(KeyManagerError):
    """Raised when a key already exists."""


class KeyManager:
    """Manage cryptographic keys independently of cloud storage."""

    _FILE_ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{1,128}")

    def __init__(self, keys_dir: Path | None = None) -> None:
        self.keys_dir = Path(
            keys_dir if keys_dir is not None
            else settings.keys_dir
        ).resolve()

        self.keys_dir.mkdir(
            mode=0o700,
            parents=True,
            exist_ok=True,
        )

    def _key_path(self, file_id: str) -> Path:
        """Validate the identifier and resolve its key path."""

        if not self._FILE_ID_PATTERN.fullmatch(file_id):
            raise ValueError("Invalid file identifier")

        return self.keys_dir / f"{file_id}.key"

    def create_key(
        self,
        file_id: str,
        algorithm: Algorithm | str,
    ) -> bytes:
        """Generate and persist a unique cryptographic key."""

        algorithm = Algorithm(algorithm)
        path = self._key_path(file_id)

        if algorithm == Algorithm.NONE:
            return b""

        key = generate_key(algorithm)

        try:
            fd = os.open(
                path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL
                | getattr(os, "O_BINARY", 0),
                0o600,
            )

        except FileExistsError as exc:
            raise KeyAlreadyExistsError(
                f"Key already exists for file {file_id}"
            ) from exc

        except OSError as exc:
            raise KeyManagerError(
                "Unable to create key file"
            ) from exc

        try:
            with os.fdopen(fd, "wb") as file:
                file.write(key)
                file.flush()
                os.fsync(file.fileno())

        except OSError as exc:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

            raise KeyManagerError(
                "Unable to persist cryptographic key"
            ) from exc

        return key

    def load_key(
        self,
        file_id: str,
        algorithm: Algorithm | str,
    ) -> bytes:
        """Retrieve and validate an existing key."""

        algorithm = Algorithm(algorithm)
        path = self._key_path(file_id)

        if algorithm == Algorithm.NONE:
            return b""

        try:
            key = path.read_bytes()

        except FileNotFoundError as exc:
            raise KeyNotFoundError(
                f"Key not found for file {file_id}"
            ) from exc

        except OSError as exc:
            raise KeyManagerError(
                "Unable to read cryptographic key"
            ) from exc

        try:
            validate_key(key, algorithm)

        except ValueError as exc:
            raise KeyManagerError(
                f"Invalid key for file {file_id}"
            ) from exc

        return key

    def delete_key(self, file_id: str) -> None:
        """Remove a stored cryptographic key."""

        path = self._key_path(file_id)

        try:
            path.unlink(missing_ok=True)

        except OSError as exc:
            raise KeyManagerError(
                f"Unable to delete key for file {file_id}"
            ) from exc

    def key_exists(self, file_id: str) -> bool:
        """Check whether a key exists."""

        return self._key_path(file_id).is_file()