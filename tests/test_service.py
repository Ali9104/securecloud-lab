import os

import pytest

from src import crypto, service, storage


@pytest.mark.parametrize("algo", crypto.ALGORITHMS_CHIFFRES)
def test_cycle_complet(algo):
    data = os.urandom(200_000)
    meta = service.upload("test.bin", data, algo)
    assert meta["algorithme"] == algo and meta["statut"] == "stocke"
    # F08 : l'objet stocke est distinct du clair et la cle n'est pas dans le stockage
    assert storage.get(meta["objet"]) != data
    nom, back = service.download(meta["id"])
    assert nom == "test.bin" and back == data
    assert len(service.list_files()) == 1
    service.remove(meta["id"])
    assert service.list_files() == []


def test_altération_rejetée():
    data = os.urandom(50_000)
    meta = service.upload("a.bin", data, "AES-256-GCM")
    blob = bytearray(storage.get(meta["objet"]))
    blob[100] ^= 1
    storage.put(meta["objet"], bytes(blob))
    with pytest.raises(service.ServiceError):
        service.download(meta["id"])
    assert service.list_files()[0]["statut"] == "integrite_ko"


def test_taille_invalide():
    with pytest.raises(service.ServiceError):
        service.validate_size(10)
    with pytest.raises(service.ServiceError):
        service.validate_size(101 * 1024 * 1024)
    service.validate_size(5 * 1024 * 1024)


def test_aucun_interdit_a_l_import():
    with pytest.raises(service.ServiceError):
        service.upload("x", b"abc", "AUCUN")


@pytest.mark.parametrize("algo", crypto.ALGORITHMS_CHIFFRES)
def test_security_tests_tous_reussis(algo):
    assert all(r["reussi"] for r in service.security_tests(algo))
