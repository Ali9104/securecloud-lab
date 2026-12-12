# SecureCloud Lab

Analyse expérimentale de l'impact du chiffrement des données (AES-128-GCM, AES-256-GCM, ChaCha20-Poly1305)
sur la performance d'un stockage objet S3 local (MinIO). Projet de Méthodologie de recherche — Master BDIA 2026–2027.
Auteurs : Ali Nouar, Bilal Jellaoui.

> Prototype de recherche : n'importez aucun fichier confidentiel réel.

## Installation
```bash
python -m venv .venv
source .venv/bin/activate        # Windows : .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # puis changer les identifiants MinIO
```

## Stockage MinIO (Docker)
```bash
docker compose --env-file .env up -d      # console : http://localhost:9001
```
Si `MINIO_ENDPOINT` est vide dans `.env`, l'application utilise un dossier local `data/objects` (mode secours, **à ne pas utiliser pour la campagne officielle**).

## Lancer l'application
```bash
streamlit run app.py
```
Pages : **Mes fichiers**, **Importer**, **Laboratoire** (campagne, statistiques, graphiques, export CSV, tests de sécurité).

## Campagne de mesures en ligne de commande
```bash
python -m src.benchmark --sizes 1 10 100 --reps 30 --warmup 3 --seed 42
python -m src.analysis results/benchmark_XXXX.csv     # statistiques + graphiques HTML dans results/
```
Pilote rapide : `python -m src.benchmark --sizes 1 --reps 3 --warmup 1`

## Tests
```bash
pytest
```

## Organisation
| Fichier | Rôle | Responsable |
|---|---|---|
| `app.py` | Interface Streamlit | Bilal |
| `src/metadata.py` | Métadonnées SQLite | Bilal |
| `src/service.py` | Colle interface ↔ crypto/stockage, tests F08 | Bilal |
| `src/benchmark.py` | Campagne de mesures, CSV, environnement | Bilal |
| `src/analysis.py` | Statistiques et graphiques | Bilal |
| `src/crypto.py`, `src/storage.py` | Chiffrement AEAD, clés, MinIO (contrat) | Ali |
| `docs/` | Contrat d'intégration, fiches de lecture, brouillons rapport | Les deux |
