"""Metadonnees SQLite (Bilal) : id, nom, taille, algorithme, cle de reference, objet, date."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    taille_octets INTEGER NOT NULL,
    algorithme TEXT NOT NULL,
    cle_ref TEXT,
    objet TEXT NOT NULL,
    sha256 TEXT,
    date_creation TEXT NOT NULL,
    statut TEXT NOT NULL
)
"""


def db_path() -> Path:
    return Path(os.getenv("DB_PATH", "data/metadata.db"))


@contextmanager
def _conn():
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init_db() -> None:
    with _conn() as con:
        con.execute(SCHEMA)


def add_file(id, nom, taille_octets, algorithme, cle_ref, objet, sha256, statut="stocke") -> None:
    init_db()
    with _conn() as con:
        con.execute(
            "INSERT INTO files (id, nom, taille_octets, algorithme, cle_ref, objet, sha256, date_creation, statut) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (id, nom, taille_octets, algorithme, cle_ref, objet, sha256,
             datetime.now().isoformat(timespec="seconds"), statut),
        )


def list_files() -> list[dict]:
    init_db()
    with _conn() as con:
        rows = con.execute("SELECT * FROM files ORDER BY date_creation DESC").fetchall()
    return [dict(r) for r in rows]


def get_file(id: str) -> dict | None:
    init_db()
    with _conn() as con:
        r = con.execute("SELECT * FROM files WHERE id = ?", (id,)).fetchone()
    return dict(r) if r else None


def update_status(id: str, statut: str) -> None:
    init_db()
    with _conn() as con:
        con.execute("UPDATE files SET statut = ? WHERE id = ?", (statut, id))


def delete_file(id: str) -> None:
    init_db()
    with _conn() as con:
        con.execute("DELETE FROM files WHERE id = ?", (id,))
