"""Moteur cryptographique -- CONTRAT ALI (version de depart fonctionnelle).

Ali peut remplacer/ameliorer ce fichier a condition de GARDER les memes
signatures (voir docs/CONTRAT_INTEGRATION.md).

Format du blob chiffre : nonce (12 octets) || ciphertext || tag (16 octets)
Aucune primitive n'est reimplementee : on utilise la bibliotheque `cryptography`.
"""
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

NONE = "AUCUN"  # reference sans chiffrement (reserve au laboratoire)
ALGORITHMS_CHIFFRES = ["AES-128-GCM", "AES-256-GCM", "ChaCha20-Poly1305"]
ALGORITHMS = [NONE] + ALGORITHMS_CHIFFRES

NONCE_SIZE = 12  # 96 bits
TAG_SIZE = 16


class DecryptionError(Exception):
    """Tag d'authentification invalide, mauvaise cle ou blob corrompu."""


def keys_dir() -> Path:
    return Path(os.getenv("KEYS_DIR", "keys"))


def generate_key(algo: str) -> bytes:
    if algo == NONE:
        return b""
    if algo == "AES-128-GCM":
        return AESGCM.generate_key(bit_length=128)
    if algo == "AES-256-GCM":
        return AESGCM.generate_key(bit_length=256)
    if algo == "ChaCha20-Poly1305":
        return ChaCha20Poly1305.generate_key()
    raise ValueError(f"Algorithme inconnu : {algo}")


def _cipher(algo: str, key: bytes):
    if algo in ("AES-128-GCM", "AES-256-GCM"):
        return AESGCM(key)
    if algo == "ChaCha20-Poly1305":
        return ChaCha20Poly1305(key)
    raise ValueError(f"Algorithme inconnu : {algo}")


def encrypt(data: bytes, algo: str, key: bytes) -> bytes:
    if algo == NONE:
        return data
    nonce = os.urandom(NONCE_SIZE)  # nonce aleatoire de 96 bits, nouveau a chaque appel
    return nonce + _cipher(algo, key).encrypt(nonce, data, None)


def decrypt(blob: bytes, algo: str, key: bytes) -> bytes:
    if algo == NONE:
        return blob
    if len(blob) < NONCE_SIZE + TAG_SIZE:
        raise DecryptionError("Contenu chiffre trop court ou corrompu.")
    nonce, ct = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    try:
        return _cipher(algo, key).decrypt(nonce, ct, None)
    except InvalidTag as exc:  # jamais de texte clair renvoye en cas d'echec
        raise DecryptionError("Authentification echouee : mauvaise cle ou contenu altere.") from exc
    except ValueError as exc:  # cle de mauvaise longueur, etc.
        raise DecryptionError(f"Dechiffrement impossible : {exc}") from exc


# ---- gestion des cles (stockage local separe des objets, hors Git) ----
def save_key(key_ref: str, key: bytes) -> None:
    d = keys_dir()
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{key_ref}.key"
    p.write_bytes(key)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def load_key(key_ref: str) -> bytes:
    p = keys_dir() / f"{key_ref}.key"
    if not p.exists():
        raise FileNotFoundError(f"Cle introuvable : {key_ref}")
    return p.read_bytes()


def delete_key(key_ref: str) -> None:
    p = keys_dir() / f"{key_ref}.key"
    if p.exists():
        p.unlink()
