# SecureCloud Lab

## Présentation

SecureCloud Lab est une plateforme expérimentale de stockage sécurisé permettant d'étudier l'impact du chiffrement sur la sécurité et les performances des environnements Cloud Computing.

Ce projet est réalisé dans le cadre du module Méthodologie de Recherche Scientifique du Master Big Data, Intelligence Artificielle et Applications Avancées.

## Problématique

Dans quelle mesure le chiffrement des données améliore-t-il leur protection dans un environnement Cloud, et quel est son impact sur les performances du système ?

## Technologies

- Python 3.11
- Cryptography
- MinIO
- Docker
- Streamlit
- SQLite
- Pandas
- NumPy
- SciPy
- Plotly
- Pytest

## Structure du projet

```text
securecloud-lab/
├── backend/
├── benchmarks/
├── database/
├── docs/
├── frontend/
├── infrastructure/
├── research/
├── results/
├── tests/
├── .env.example
├── .gitignore
├── requirements.txt
├── requirements-lock.txt
└── README.md
```

## Installation

```powershell
git clone https://github.com/Ali9104/securecloud-lab.git
cd securecloud-lab

py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install -r requirements-lock.txt

Copy-Item .env.example .env
```

Modifier le mot de passe MinIO dans le fichier `.env` avant de démarrer l'infrastructure.

## Démarrage de MinIO

```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```

Console MinIO : http://localhost:9001

API S3 : http://localhost:9000

## Tests

```powershell
python -m pytest tests/ -v
```

Le backend dispose actuellement de 132 tests automatisés validés.

## Algorithmes étudiés

- Sans chiffrement applicatif (NONE)
- AES-128-GCM
- AES-256-GCM
- ChaCha20-Poly1305

## Équipe

| Membre | Responsabilités |
|---|---|
| Ali Nouar | Backend, infrastructure Cloud, chiffrement, gestion des clés et validation de sécurité |
| Bilal Jellaoui | Frontend, SQLite, benchmarks et analyse des performances |

## Statut

Backend implémenté et validé.

Frontend, intégration et expérimentation scientifique en cours.

## Sécurité

Les identifiants de connexion et les clés cryptographiques sont exclus du dépôt Git.

Cette application constitue un laboratoire expérimental académique et non une solution destinée à la production.