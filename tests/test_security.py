import pytest

from backend.encryption import (
    Algorithm,
    DecryptionError,
    generate_key,
    encrypt,
    decrypt,
)


ENCRYPTED_ALGORITHMS = [
    Algorithm.AES_128_GCM,
    Algorithm.AES_256_GCM,
    Algorithm.CHACHA20_POLY1305,
]

PLAINTEXT = b"SecureCloud Lab - Confidential information"
AAD = b"securecloud:v1:security-test"


@pytest.fixture(params=ENCRYPTED_ALGORITHMS)
def algorithm(request):
    return request.param


def test_wrong_key_rejected(algorithm):
    key = generate_key(algorithm)
    wrong_key = generate_key(algorithm)

    ciphertext = encrypt(PLAINTEXT, key, algorithm)

    with pytest.raises(DecryptionError):
        decrypt(ciphertext, wrong_key, algorithm)


@pytest.mark.parametrize(
    "position",
    [0, 12, -1],
    ids=["nonce", "ciphertext", "authentication-tag"],
)
def test_tampering_detected(algorithm, position):
    key = generate_key(algorithm)

    ciphertext = bytearray(
        encrypt(PLAINTEXT, key, algorithm)
    )

    ciphertext[position] ^= 0x01

    with pytest.raises(DecryptionError):
        decrypt(bytes(ciphertext), key, algorithm)


def test_correct_aad_accepted(algorithm):
    key = generate_key(algorithm)

    ciphertext = encrypt(
        PLAINTEXT, key, algorithm, aad=AAD
    )

    assert decrypt(
        ciphertext, key, algorithm, aad=AAD
    ) == PLAINTEXT


def test_modified_aad_rejected(algorithm):
    key = generate_key(algorithm)

    ciphertext = encrypt(
        PLAINTEXT, key, algorithm, aad=AAD
    )

    with pytest.raises(DecryptionError):
        decrypt(
            ciphertext,
            key,
            algorithm,
            aad=b"modified-metadata",
        )


def test_missing_aad_rejected(algorithm):
    key = generate_key(algorithm)

    ciphertext = encrypt(
        PLAINTEXT, key, algorithm, aad=AAD
    )

    with pytest.raises(DecryptionError):
        decrypt(ciphertext, key, algorithm)


def test_plaintext_not_visible(algorithm):
    key = generate_key(algorithm)

    ciphertext = encrypt(PLAINTEXT, key, algorithm)

    assert PLAINTEXT not in ciphertext


def test_appended_data_rejected(algorithm):
    key = generate_key(algorithm)

    ciphertext = encrypt(PLAINTEXT, key, algorithm)

    with pytest.raises(DecryptionError):
        decrypt(ciphertext + b"extra", key, algorithm)


def test_unencrypted_baseline_exposes_plaintext():
    stored_data = encrypt(
        PLAINTEXT, b"", Algorithm.NONE
    )

    assert stored_data == PLAINTEXT


def test_unencrypted_baseline_has_no_authentication():
    stored_data = encrypt(
        PLAINTEXT, b"", Algorithm.NONE
    )

    modified = bytearray(stored_data)
    modified[0] ^= 0x01

    recovered = decrypt(
        bytes(modified), b"", Algorithm.NONE
    )

    assert recovered != PLAINTEXT