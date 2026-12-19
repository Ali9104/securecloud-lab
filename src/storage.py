"""Stockage objet -- CONTRAT ALI (version de depart fonctionnelle).

- Si MINIO_ENDPOINT est defini : MinIO via SDK S3 (bucket prive).
- Sinon : dossier local data/objects (mode secours pour developper sans Docker).
Fonctions du contrat : put / get / delete.
"""
import io
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # python-dotenv optionnel
    pass

_client = None


def _local_dir() -> Path:
    d = Path(os.getenv("OBJECTS_DIR", "data/objects"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _minio():
    """Retourne (client, bucket) ou None si MinIO n'est pas configure."""
    global _client
    endpoint = os.getenv("MINIO_ENDPOINT", "").strip()
    if not endpoint:
        return None
    bucket = os.getenv("MINIO_BUCKET", "securecloud")
    if _client is None:
        from minio import Minio

        _client = Minio(
            endpoint,
            access_key=os.environ["MINIO_ACCESS_KEY"],
            secret_key=os.environ["MINIO_SECRET_KEY"],
            secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
        )
        if not _client.bucket_exists(bucket):
            _client.make_bucket(bucket)
    return _client, bucket


def backend_name() -> str:
    return "MinIO" if os.getenv("MINIO_ENDPOINT", "").strip() else "Dossier local (secours)"


def put(object_name: str, data: bytes) -> None:
    m = _minio()
    if m:
        client, bucket = m
        client.put_object(bucket, object_name, io.BytesIO(data), length=len(data))
    else:
        (_local_dir() / object_name.replace("/", "__")).write_bytes(data)


def get(object_name: str) -> bytes:
    m = _minio()
    if m:
        client, bucket = m
        resp = client.get_object(bucket, object_name)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()
    p = _local_dir() / object_name.replace("/", "__")
    if not p.exists():
        raise FileNotFoundError(f"Objet introuvable : {object_name}")
    return p.read_bytes()


def delete(object_name: str) -> None:
    m = _minio()
    if m:
        client, bucket = m
        client.remove_object(bucket, object_name)
    else:
        p = _local_dir() / object_name.replace("/", "__")
        if p.exists():
            p.unlink()
