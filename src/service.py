"""Couche service (Bilal) : relie l'interface aux fonctions d'Ali (crypto/storage)
et aux metadonnees SQLite. Toute erreur est transformee en ServiceError avec un
message en francais, affichable tel quel dans l'interface."""
import hashlib
import os
import uuid

from src import crypto, metadata, storage

MIN_BYTES = 1 * 1024 * 1024      # F01 : 1 Mo
MAX_BYTES = 100 * 1024 * 1024    # F01 : 100 Mo


class ServiceError(Exception):
    pass


def validate_size(size: int) -> None:
    if size < MIN_BYTES or size > MAX_BYTES:
        raise ServiceError("Taille invalide : le fichier doit faire entre 1 et 100 Mo.")


def upload(nom: str, data: bytes, algo: str) -> dict:
    """F01/F02 : genere un id, chiffre puis envoie au stockage objet."""
    if algo not in crypto.ALGORITHMS_CHIFFRES:
        raise ServiceError("Algorithme non autorise pour l'import (AUCUN est reserve au laboratoire).")
    file_id = uuid.uuid4().hex
    objet = f"files/{file_id}"
    sha = hashlib.sha256(data).hexdigest()
    key = crypto.generate_key(algo)
    try:
        crypto.save_key(file_id, key)
        blob = crypto.encrypt(data, algo, key)
        storage.put(objet, blob)
        metadata.add_file(file_id, nom, len(data), algo, file_id, objet, sha)
    except Exception as exc:
        _cleanup(objet, file_id)
        raise ServiceError(f"Echec de l'import : {exc}") from exc
    return metadata.get_file(file_id)


def list_files() -> list[dict]:
    """F03 : nom, taille, date, algorithme, statut."""
    return metadata.list_files()


def download(file_id: str) -> tuple[str, bytes]:
    """F04 : recupere, authentifie, dechiffre, verifie SHA-256. Jamais de clair si echec."""
    meta = metadata.get_file(file_id)
    if not meta:
        raise ServiceError("Fichier introuvable.")
    try:
        blob = storage.get(meta["objet"])
        key = crypto.load_key(meta["cle_ref"]) if meta["cle_ref"] else b""
        data = crypto.decrypt(blob, meta["algorithme"], key)
    except crypto.DecryptionError as exc:
        metadata.update_status(file_id, "integrite_ko")
        raise ServiceError(f"Rejet : {exc}") from exc
    except Exception as exc:
        raise ServiceError(f"Echec de la recuperation : {exc}") from exc
    if meta["sha256"] and hashlib.sha256(data).hexdigest() != meta["sha256"]:
        metadata.update_status(file_id, "integrite_ko")
        raise ServiceError("Rejet : l'empreinte SHA-256 ne correspond pas au fichier d'origine.")
    return meta["nom"], data


def remove(file_id: str) -> None:
    """F05 : supprime l'objet, la cle et les metadonnees."""
    meta = metadata.get_file(file_id)
    if not meta:
        raise ServiceError("Fichier introuvable.")
    try:
        storage.delete(meta["objet"])
        if meta["cle_ref"]:
            crypto.delete_key(meta["cle_ref"])
        metadata.delete_file(file_id)
    except Exception as exc:
        raise ServiceError(f"Echec de la suppression : {exc}") from exc


def _cleanup(objet: str, key_ref: str) -> None:
    try:
        storage.delete(objet)
    except Exception:
        pass
    try:
        crypto.delete_key(key_ref)
    except Exception:
        pass


def security_tests(algo: str) -> list[dict]:
    """F08 : mauvaise cle et alteration du contenu doivent etre rejetees."""
    resultats = []
    data = os.urandom(64 * 1024)
    key = crypto.generate_key(algo)
    blob = crypto.encrypt(data, algo, key)

    resultats.append({
        "test": "Objet chiffre different du fichier clair",
        "attendu": "differents",
        "obtenu": "differents" if blob != data else "identiques",
        "reussi": blob != data,
    })
    try:
        crypto.decrypt(blob, algo, crypto.generate_key(algo))
        obtenu = "accepte (anormal)"
    except crypto.DecryptionError:
        obtenu = "rejete"
    resultats.append({"test": "Mauvaise cle", "attendu": "rejete", "obtenu": obtenu, "reussi": obtenu == "rejete"})

    altere = bytearray(blob)
    altere[len(altere) // 2] ^= 0x01
    try:
        crypto.decrypt(bytes(altere), algo, key)
        obtenu = "accepte (anormal)"
    except crypto.DecryptionError:
        obtenu = "rejete"
    resultats.append({"test": "Alteration d'un octet du contenu", "attendu": "rejete", "obtenu": obtenu, "reussi": obtenu == "rejete"})

    ok = crypto.decrypt(blob, algo, key) == data
    resultats.append({"test": "Cle correcte : contenu identique", "attendu": "identique", "obtenu": "identique" if ok else "different", "reussi": ok})
    return resultats
