
"""Application service connecting Streamlit, SecureCloud and SQLite."""

import os

from functools import lru_cache

from backend.config import settings
from backend.encryption import (
    Algorithm,
    EncryptionError,
    DecryptionError,
    generate_key,
    encrypt,
    decrypt,
)
from backend.services import (
    SecureCloudService,
    ServiceError as BackendServiceError,
    FileIntegrityError,
)
from src.metadata import (
    MetadataRepository,
    MetadataRecord,
    MetadataError,
    MetadataNotFoundError,
)


MIN_BYTES = 1024 * 1024
MAX_BYTES = settings.max_file_size_bytes

ENCRYPTED_ALGORITHMS = tuple(
    algorithm.value
    for algorithm in Algorithm
    if algorithm != Algorithm.NONE
)


class ServiceError(Exception):
    """Application error suitable for display in the interface."""


def validate_size(size: int) -> None:
    """Validate application-level file size constraints."""

    if not isinstance(size, int) or isinstance(size, bool):
        raise ServiceError("Taille de fichier invalide.")

    if not MIN_BYTES <= size <= MAX_BYTES:
        raise ServiceError(
            "Le fichier doit faire entre "
            f"1 et {MAX_BYTES // (1024 * 1024)} Mio."
        )


def _validate_algorithm(algo: str) -> Algorithm:
    """Restrict normal uploads to authenticated encryption."""

    try:
        algorithm = Algorithm(algo)
    except (ValueError, TypeError) as exc:
        raise ServiceError(
            "Algorithme de chiffrement non reconnu."
        ) from exc

    if algorithm == Algorithm.NONE:
        raise ServiceError(
            "Le stockage sans chiffrement est reserve "
            "au laboratoire experimental."
        )

    return algorithm


class ApplicationService:
    """Coordinate cloud operations and metadata persistence."""

    def __init__(
        self,
        cloud: SecureCloudService,
        repository: MetadataRepository,
    ) -> None:
        self.cloud = cloud
        self.repository = repository

    @staticmethod
    def _serialize(record: MetadataRecord) -> dict:
        """Preserve the existing Streamlit data contract."""

        meta = record.metadata

        return {
            "id": meta.file_id,
            "nom": meta.filename,
            "objet": meta.object_name,
            "algorithme": meta.algorithm,
            "taille_octets": meta.original_size,
            "taille_stockee": meta.stored_size,
            "surcout_octets": meta.encryption_overhead,
            "sha256": meta.sha256,
            "content_type": meta.content_type,
            "date_creation": record.created_at,
            "statut": record.status,
        }

    def _get_record(self, file_id: str) -> MetadataRecord:
        try:
            return self.repository.get(file_id)

        except MetadataNotFoundError as exc:
            raise ServiceError(
                "Fichier introuvable."
            ) from exc

        except MetadataError as exc:
            raise ServiceError(
                "Impossible de consulter les metadonnees."
            ) from exc

    def upload(
        self,
        nom: str,
        data: bytes,
        algo: str,
        content_type: str = "application/octet-stream",
    ) -> dict:
        """Encrypt, upload and persist a file."""

        algorithm = _validate_algorithm(algo)

        if not isinstance(data, bytes):
            raise ServiceError(
                "Le contenu du fichier doit etre de type bytes."
            )

        validate_size(len(data))

        if len(data) > self.cloud.config.max_file_size_bytes:
            raise ServiceError(
                "Le fichier depasse la limite du backend."
            )

        try:
            meta = self.cloud.upload_file(
                filename=nom,
                data=data,
                algorithm=algorithm,
                content_type=content_type,
            )

        except BackendServiceError as exc:
            raise ServiceError(
                "Echec du chiffrement ou du stockage."
            ) from exc

        try:
            record = self.repository.add(meta)

        except MetadataError as exc:
            # Compensate for a failed SQLite insertion.
            try:
                self.cloud.delete_file(meta)

            except BackendServiceError as cleanup_exc:
                raise ServiceError(
                    "Echec de l'enregistrement SQLite et "
                    "nettoyage incomplet. Identifiant : "
                    f"{meta.file_id}"
                ) from cleanup_exc

            raise ServiceError(
                "Echec de l'enregistrement des metadonnees. "
                "Le fichier distant a ete supprime."
            ) from exc

        return self._serialize(record)

    def list_files(self) -> list[dict]:
        """Return registered files for the interface."""

        try:
            records = self.repository.list_files()

        except MetadataError as exc:
            raise ServiceError(
                "Impossible de consulter la liste des fichiers."
            ) from exc

        return [
            self._serialize(record)
            for record in records
        ]

    def download(self, file_id: str) -> tuple[str, bytes]:
        """Retrieve authenticated and verified plaintext."""

        record = self._get_record(file_id)

        try:
            data = self.cloud.download_file(
                record.metadata
            )

        except BackendServiceError as exc:
            integrity_failure = (
                isinstance(exc, FileIntegrityError)
                or isinstance(exc.__cause__, DecryptionError)
            )

            if integrity_failure:
                try:
                    self.repository.update_status(
                        file_id,
                        "integrite_ko",
                    )

                except MetadataError as status_exc:
                    raise ServiceError(
                        "Fichier rejete : verification echouee. "
                        "Le statut SQLite n'a pas pu etre mis a jour."
                    ) from status_exc

                raise ServiceError(
                    "Fichier rejete : authentification "
                    "ou integrite compromise."
                ) from exc

            raise ServiceError(
                "Impossible de recuperer le fichier."
            ) from exc

        if record.status != "stocke":
            try:
                self.repository.update_status(
                    file_id,
                    "stocke",
                )

            except MetadataError as exc:
                raise ServiceError(
                    "Fichier verifie mais statut non actualise."
                ) from exc

        return record.metadata.filename, data

    def remove(self, file_id: str) -> None:
        """Delete the cloud object, key and SQLite metadata."""

        record = self._get_record(file_id)

        try:
            self.cloud.delete_file(record.metadata)

        except BackendServiceError as exc:
            raise ServiceError(
                "Echec de la suppression du fichier "
                "ou de sa cle."
            ) from exc

        try:
            self.repository.delete(file_id)

        except MetadataError as exc:
            raise ServiceError(
                "Le fichier distant a ete supprime, "
                "mais les metadonnees restent presentes. "
                f"Identifiant : {file_id}"
            ) from exc


@lru_cache(maxsize=1)
def get_service() -> ApplicationService:
    """Initialize and reuse application dependencies."""

    try:
        repository = MetadataRepository()
        cloud = SecureCloudService()

    except (MetadataError, BackendServiceError) as exc:
        raise ServiceError(
            "Impossible d'initialiser SecureCloud Lab."
        ) from exc

    return ApplicationService(
        cloud=cloud,
        repository=repository,
    )


# Public functions preserving Bilal's frontend contract.

def upload(
    nom: str,
    data: bytes,
    algo: str,
    content_type: str = "application/octet-stream",
) -> dict:
    return get_service().upload(
        nom,
        data,
        algo,
        content_type,
    )


def list_files() -> list[dict]:
    return get_service().list_files()


def download(file_id: str) -> tuple[str, bytes]:
    return get_service().download(file_id)


def remove(file_id: str) -> None:
    get_service().remove(file_id)


def security_tests(algo: str) -> list[dict]:
    """Execute functional authenticated-encryption checks."""

    algorithm = _validate_algorithm(algo)

    data = os.urandom(64 * 1024)
    aad = b"securecloud:security-test:v1"

    results = []

    def add_result(
        name: str,
        expected: str,
        success: bool,
        failure: str,
    ) -> None:
        results.append({
            "test": name,
            "attendu": expected,
            "obtenu": expected if success else failure,
            "reussi": success,
        })

    try:
        key = generate_key(algorithm)

        blob = encrypt(
            data,
            key,
            algorithm,
            aad=aad,
        )

        def rejected(
            ciphertext: bytes,
            candidate_key: bytes,
            candidate_aad: bytes,
        ) -> bool:
            try:
                decrypt(
                    ciphertext,
                    candidate_key,
                    algorithm,
                    aad=candidate_aad,
                )
            except DecryptionError:
                return True

            return False

        add_result(
            "Contenu chiffre different du clair",
            "differents",
            blob != data,
            "identiques",
        )

        wrong_key = bytes(
            [key[0] ^ 1]
        ) + key[1:]

        add_result(
            "Mauvaise cle",
            "rejete",
            rejected(blob, wrong_key, aad),
            "accepte",
        )

        altered = bytearray(blob)
        altered[len(altered) // 2] ^= 1

        add_result(
            "Alteration du contenu",
            "rejete",
            rejected(bytes(altered), key, aad),
            "accepte",
        )

        add_result(
            "Modification des donnees associees (AAD)",
            "rejete",
            rejected(blob, key, b"invalid-aad"),
            "accepte",
        )

        second_blob = encrypt(
            data,
            key,
            algorithm,
            aad=aad,
        )

        add_result(
            "Nonces distincts pour deux chiffrements",
            "differents",
            blob[:12] != second_blob[:12],
            "identiques",
        )

        restored = decrypt(
            blob,
            key,
            algorithm,
            aad=aad,
        )

        add_result(
            "Cle correcte : restauration du contenu",
            "identique",
            restored == data,
            "different",
        )

    except (EncryptionError, DecryptionError) as exc:
        raise ServiceError(
            "Echec de l'execution des tests de securite."
        ) from exc

    return results
