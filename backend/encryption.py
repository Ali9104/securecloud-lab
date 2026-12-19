import os
from enum import Enum

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import (
    AESGCM,
    ChaCha20Poly1305,
)


class Algorithm(str, Enum):
    NONE = "NONE"
    AES_128_GCM = "AES-128-GCM"
    AES_256_GCM = "AES-256-GCM"
    CHACHA20_POLY1305 = "ChaCha20-Poly1305"


class EncryptionError(Exception):
    pass


class DecryptionError(Exception):
    pass


NONCE_SIZE = 12
TAG_SIZE = 16

KEY_SIZES = {
    Algorithm.NONE: 0,
    Algorithm.AES_128_GCM: 16,
    Algorithm.AES_256_GCM: 32,
    Algorithm.CHACHA20_POLY1305: 32,
}


def generate_key(algorithm: Algorithm | str) -> bytes:
    algorithm = Algorithm(algorithm)

    if algorithm == Algorithm.NONE:
        return b""

    return os.urandom(KEY_SIZES[algorithm])


def validate_key(
    key: bytes,
    algorithm: Algorithm,
) -> None:
    expected_size = KEY_SIZES[algorithm]

    if len(key) != expected_size:
        raise ValueError(
            f"{algorithm.value} requires "
            f"a {expected_size}-byte key"
        )


def get_cipher(algorithm: Algorithm, key: bytes):
    validate_key(key, algorithm)

    if algorithm in (
        Algorithm.AES_128_GCM,
        Algorithm.AES_256_GCM,
    ):
        return AESGCM(key)

    if algorithm == Algorithm.CHACHA20_POLY1305:
        return ChaCha20Poly1305(key)

    raise ValueError("Unsupported encryption algorithm")


def encrypt(
    data: bytes,
    key: bytes,
    algorithm: Algorithm | str,
    aad: bytes | None = None,
) -> bytes:

    algorithm = Algorithm(algorithm)
    validate_key(key, algorithm)

    if algorithm == Algorithm.NONE:
        return data

    try:
        nonce = os.urandom(NONCE_SIZE)
        cipher = get_cipher(algorithm, key)

        ciphertext = cipher.encrypt(
            nonce,
            data,
            aad,
        )

        return nonce + ciphertext

    except Exception as exc:
        raise EncryptionError(
            "Encryption failed"
        ) from exc


def decrypt(
    encrypted_data: bytes,
    key: bytes,
    algorithm: Algorithm | str,
    aad: bytes | None = None,
) -> bytes:

    algorithm = Algorithm(algorithm)
    validate_key(key, algorithm)

    if algorithm == Algorithm.NONE:
        return encrypted_data

    if len(encrypted_data) < NONCE_SIZE + TAG_SIZE:
        raise DecryptionError("Invalid encrypted data")

    nonce = encrypted_data[:NONCE_SIZE]
    ciphertext = encrypted_data[NONCE_SIZE:]

    try:
        cipher = get_cipher(algorithm, key)

        return cipher.decrypt(
            nonce,
            ciphertext,
            aad,
        )

    except InvalidTag as exc:
        raise DecryptionError(
            "Authentication failed: invalid key "
            "or modified data"
        ) from exc


if __name__ == "__main__":
    original = b"SecureCloud Lab - Encryption Test"

    for algorithm in Algorithm:
        key = generate_key(algorithm)

        encrypted = encrypt(
            original,
            key,
            algorithm,
        )

        decrypted = decrypt(
            encrypted,
            key,
            algorithm,
        )

        assert decrypted == original

        print(f"\nAlgorithm: {algorithm.value}")
        print(f"Original size: {len(original)} bytes")
        print(f"Stored size: {len(encrypted)} bytes")
        print(f"Overhead: {len(encrypted) - len(original)} bytes")
        print("Encryption/decryption test: OK")

    print("\nAll algorithms validated successfully.")