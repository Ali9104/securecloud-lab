import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    minio_endpoint: str = field(
        default_factory=lambda: os.getenv(
            "MINIO_ENDPOINT", "localhost:9000"
        )
    )

    minio_access_key: str = field(
        default_factory=lambda: os.getenv("MINIO_ROOT_USER", "")
    )

    minio_secret_key: str = field(
        default_factory=lambda: os.getenv("MINIO_ROOT_PASSWORD", ""),
        repr=False
    )

    minio_bucket: str = field(
        default_factory=lambda: os.getenv(
            "MINIO_BUCKET", "securecloud-files"
        )
    )

    minio_secure: bool = field(
        default_factory=lambda: os.getenv(
            "MINIO_SECURE", "false"
        ).lower() == "true"
    )

    keys_dir: Path = field(
        default_factory=lambda: BASE_DIR / os.getenv(
            "KEYS_DIR", "keys"
        )
    )

    max_file_size_mb: int = field(
        default_factory=lambda: int(
            os.getenv("MAX_FILE_SIZE_MB", "100")
        )
    )

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    def validate(self) -> None:
        if not self.minio_access_key:
            raise ValueError("MINIO_ROOT_USER is missing")

        if len(self.minio_secret_key) < 8:
            raise ValueError("Invalid MinIO password")

        if self.minio_secret_key == "CHANGE_ME":
            raise ValueError("Replace the default MinIO password")

        if self.max_file_size_mb <= 0:
            raise ValueError("Invalid maximum file size")


settings = Settings()


if __name__ == "__main__":
    settings.validate()

    print("Configuration: OK")
    print(f"MinIO endpoint: {settings.minio_endpoint}")
    print(f"MinIO bucket: {settings.minio_bucket}")
    print(f"Secure connection: {settings.minio_secure}")
    print(f"Keys directory: {settings.keys_dir}")
    print(f"Maximum file size: {settings.max_file_size_mb} MB")