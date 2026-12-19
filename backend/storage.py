from io import BytesIO

from minio import Minio
from minio.error import S3Error
from urllib3.exceptions import HTTPError

from backend.config import Settings, settings


class StorageError(Exception):
    """Base exception for cloud storage errors."""


class ObjectNotFoundError(StorageError):
    """Raised when a requested object does not exist."""


class CloudStorage:
    """Manage objects stored in an S3-compatible cloud."""

    def __init__(self, config: Settings = settings) -> None:
        config.validate()

        self.bucket = config.minio_bucket

        self.client = Minio(
            endpoint=config.minio_endpoint,
            access_key=config.minio_access_key,
            secret_key=config.minio_secret_key,
            secure=config.minio_secure,
        )

        self.ensure_bucket()

    def ensure_bucket(self) -> None:
        """Create the storage bucket if necessary."""

        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)

        except S3Error as exc:
            if exc.code != "BucketAlreadyOwnedByYou":
                raise StorageError(
                    "Unable to initialize storage bucket"
                ) from exc

        except (HTTPError, OSError) as exc:
            raise StorageError(
                "Unable to connect to MinIO"
            ) from exc

    @staticmethod
    def _validate_object_name(object_name: str) -> None:
        if not isinstance(object_name, str):
            raise ValueError("Object name must be a string")

        if not object_name.strip():
            raise ValueError("Object name cannot be empty")

        if len(object_name.encode("utf-8")) > 1024:
            raise ValueError("Object name is too long")

    @staticmethod
    def _translate_error(exc: Exception) -> StorageError:
        if isinstance(exc, S3Error):
            if exc.code in ("NoSuchKey", "NoSuchObject"):
                return ObjectNotFoundError(
                    "Requested object does not exist"
                )

            return StorageError(
                f"Cloud storage operation failed: {exc.code}"
            )

        return StorageError("Cloud storage connection failed")

    def upload(
        self,
        object_name: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Upload an object to cloud storage."""

        self._validate_object_name(object_name)

        try:
            with BytesIO(data) as stream:
                result = self.client.put_object(
                    bucket_name=self.bucket,
                    object_name=object_name,
                    data=stream,
                    length=len(data),
                    content_type=content_type,
                    num_parallel_uploads=1,
                )

            return {
                "object_name": result.object_name,
                "etag": result.etag,
                "size": len(data),
            }

        except (S3Error, HTTPError, OSError) as exc:
            raise self._translate_error(exc) from exc

    def download(self, object_name: str) -> bytes:
        """Retrieve an object's binary content."""

        self._validate_object_name(object_name)

        try:
            response = self.client.get_object(
                self.bucket,
                object_name,
            )

            try:
                return response.read()

            finally:
                try:
                    response.close()
                finally:
                    response.release_conn()

        except (S3Error, HTTPError, OSError) as exc:
            raise self._translate_error(exc) from exc

    def delete(self, object_name: str) -> None:
        """Remove an object from cloud storage."""

        self._validate_object_name(object_name)

        try:
            self.client.remove_object(
                self.bucket,
                object_name,
            )

        except (S3Error, HTTPError, OSError) as exc:
            raise self._translate_error(exc) from exc

    def list_files(self) -> list[dict]:
        """Return metadata for all stored objects."""

        try:
            return [
                {
                    "object_name": obj.object_name,
                    "size": obj.size,
                    "last_modified": obj.last_modified,
                    "etag": obj.etag,
                }
                for obj in self.client.list_objects(
                    self.bucket,
                    recursive=True,
                )
            ]

        except (S3Error, HTTPError, OSError) as exc:
            raise self._translate_error(exc) from exc

    def get_file_info(self, object_name: str) -> dict:
        """Retrieve object metadata without downloading it."""

        self._validate_object_name(object_name)

        try:
            obj = self.client.stat_object(
                self.bucket,
                object_name,
            )

            return {
                "object_name": obj.object_name,
                "size": obj.size,
                "content_type": obj.content_type,
                "last_modified": obj.last_modified,
                "etag": obj.etag,
            }

        except (S3Error, HTTPError, OSError) as exc:
            raise self._translate_error(exc) from exc