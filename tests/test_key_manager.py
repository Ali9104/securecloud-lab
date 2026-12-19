import pytest

from backend.encryption import Algorithm
from backend.key_manager import (
    KeyManager,
    KeyManagerError,
    KeyNotFoundError,
    KeyAlreadyExistsError,
)


ENCRYPTED_ALGORITHMS = [
    Algorithm.AES_128_GCM,
    Algorithm.AES_256_GCM,
    Algorithm.CHACHA20_POLY1305,
]


@pytest.fixture
def manager(tmp_path):
    return KeyManager(tmp_path / "keys")


def test_directory_creation(manager):
    assert manager.keys_dir.is_dir()


@pytest.mark.parametrize("algorithm", ENCRYPTED_ALGORITHMS)
def test_create_and_load_key(manager, algorithm):
    file_id = "test-file"

    key = manager.create_key(file_id, algorithm)

    assert manager.key_exists(file_id)
    assert manager.load_key(file_id, algorithm) == key


def test_key_persistence(tmp_path):
    keys_dir = tmp_path / "keys"

    first_manager = KeyManager(keys_dir)

    key = first_manager.create_key(
        "persistent-file",
        Algorithm.AES_256_GCM,
    )

    second_manager = KeyManager(keys_dir)

    assert second_manager.load_key(
        "persistent-file",
        Algorithm.AES_256_GCM,
    ) == key


def test_duplicate_key_rejected(manager):
    original = manager.create_key(
        "duplicate",
        Algorithm.AES_256_GCM,
    )

    with pytest.raises(KeyAlreadyExistsError):
        manager.create_key(
            "duplicate",
            Algorithm.AES_256_GCM,
        )

    assert manager.load_key(
        "duplicate",
        Algorithm.AES_256_GCM,
    ) == original


def test_missing_key(manager):
    with pytest.raises(KeyNotFoundError):
        manager.load_key(
            "missing",
            Algorithm.AES_256_GCM,
        )


def test_delete_key(manager):
    manager.create_key(
        "delete-me",
        Algorithm.AES_256_GCM,
    )

    manager.delete_key("delete-me")

    assert not manager.key_exists("delete-me")


def test_delete_missing_key(manager):
    manager.delete_key("missing")

    assert not manager.key_exists("missing")


def test_none_algorithm(manager):
    key = manager.create_key(
        "unencrypted",
        Algorithm.NONE,
    )

    assert key == b""
    assert not manager.key_exists("unencrypted")
    assert manager.load_key(
        "unencrypted",
        Algorithm.NONE,
    ) == b""


@pytest.mark.parametrize(
    "file_id",
    [
        "",
        "../secret",
        "../../secret",
        "..\\secret",
        "/absolute/path",
        "file/name",
        "file.name",
        "a" * 129,
    ],
)
def test_invalid_file_identifier(manager, file_id):
    with pytest.raises(ValueError):
        manager.create_key(
            file_id,
            Algorithm.AES_256_GCM,
        )


def test_corrupted_key(manager):
    manager.create_key(
        "corrupted",
        Algorithm.AES_256_GCM,
    )

    path = manager.keys_dir / "corrupted.key"
    path.write_bytes(b"invalid")

    with pytest.raises(KeyManagerError):
        manager.load_key(
            "corrupted",
            Algorithm.AES_256_GCM,
        )


def test_algorithm_key_size_mismatch(manager):
    manager.create_key(
        "mismatch",
        Algorithm.AES_128_GCM,
    )

    with pytest.raises(KeyManagerError):
        manager.load_key(
            "mismatch",
            Algorithm.AES_256_GCM,
        )


def test_independent_file_keys(manager):
    first = manager.create_key(
        "file-one",
        Algorithm.AES_256_GCM,
    )

    second = manager.create_key(
        "file-two",
        Algorithm.AES_256_GCM,
    )

    assert first != second