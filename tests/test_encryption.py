import pytest

from backend.encryption import (
    Algorithm,
    generate_key,
    encrypt,
    decrypt,
    DecryptionError,
)


ENCRYPTED_ALGORITHMS = [
    Algorithm.AES_128_GCM,
    Algorithm.AES_256_GCM,
    Algorithm.CHACHA20_POLY1305,
]


@pytest.mark.parametrize(
    "algorithm,expected_size",
    [
        (Algorithm.NONE, 0),
        (Algorithm.AES_128_GCM, 16),
        (Algorithm.AES_256_GCM, 32),
        (Algorithm.CHACHA20_POLY1305, 32),
    ],
)
def test_key_size(algorithm, expected_size):
    assert len(generate_key(algorithm)) == expected_size


@pytest.mark.parametrize("algorithm", list(Algorithm))
@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"SecureCloud Lab",
        bytes(range(256)),
        b"A" * 1024 * 1024,
    ],
)
def test_encryption_roundtrip(algorithm, data):
    key = generate_key(algorithm)

    encrypted = encrypt(data, key, algorithm)
    decrypted = decrypt(encrypted, key, algorithm)

    assert decrypted == data


@pytest.mark.parametrize("algorithm", list(Algorithm))
def test_encryption_overhead(algorithm):
    data = b"SecureCloud Lab"
    key = generate_key(algorithm)

    encrypted = encrypt(data, key, algorithm)

    expected = 0 if algorithm == Algorithm.NONE else 28

    assert len(encrypted) - len(data) == expected


@pytest.mark.parametrize("algorithm", ENCRYPTED_ALGORITHMS)
def test_unique_nonce(algorithm):
    data = b"Same plaintext"
    key = generate_key(algorithm)

    first = encrypt(data, key, algorithm)
    second = encrypt(data, key, algorithm)

    assert first[:12] != second[:12]
    assert first != second


@pytest.mark.parametrize("algorithm", ENCRYPTED_ALGORITHMS)
def test_unique_keys(algorithm):
    assert generate_key(algorithm) != generate_key(algorithm)


@pytest.mark.parametrize("algorithm", ENCRYPTED_ALGORITHMS)
def test_invalid_key_size(algorithm):
    with pytest.raises(ValueError):
        encrypt(b"data", b"invalid", algorithm)


@pytest.mark.parametrize("algorithm", ENCRYPTED_ALGORITHMS)
def test_truncated_ciphertext(algorithm):
    key = generate_key(algorithm)

    with pytest.raises(DecryptionError):
        decrypt(b"invalid", key, algorithm)


def test_none_preserves_original_data():
    data = b"Unencrypted baseline"

    assert encrypt(data, b"", Algorithm.NONE) == data
    assert decrypt(data, b"", Algorithm.NONE) == data


def test_unsupported_algorithm():
    with pytest.raises(ValueError):
        generate_key("INVALID")