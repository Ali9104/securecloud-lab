
# SecureCloud Lab

## Présentation

SecureCloud Lab est une plateforme expérimentale de stockage sécurisé permettant d'étudier l'impact du chiffrement des données sur la sécurité et les performances des environnements Cloud Computing.

Ce projet est réalisé dans le cadre du module Méthodologie de Recherche Scientifique du Master Big Data, Intelligence Artificielle et Applications Avancées.

### Sujet de recherche

Analyse expérimentale de l'impact du chiffrement des données sur la sécurité et les performances des environnements Cloud Computing.

### Problématique

Dans quelle mesure le chiffrement des données améliore-t-il leur protection dans un environnement Cloud, et quel est son impact sur les performances du système ?

## Fonctionnalités

- Tableau de bord du stockage.
- Importation de fichiers de 1 à 100 Mio.
- Chiffrement authentifié avant stockage dans MinIO.
- Gestion individuelle des clés cryptographiques.
- Persistance des métadonnées dans SQLite.
- Vérification de l'intégrité par SHA-256.
- Déchiffrement et téléchargement des fichiers.
- Suppression des objets, métadonnées et clés associées.
- Laboratoire de vérification des mécanismes cryptographiques.
- Campagnes expérimentales paramétrables.
- Analyse statistique et visualisation des performances.
- Exportation des résultats au format CSV, JSON et HTML.

## Technologies

| Technologie | Utilisation |
|---|---|
| Python 3.11 | Langage principal |
| Cryptography | Chiffrement authentifié |
| MinIO | Stockage objet compatible S3 |
| Docker | Conteneurisation de l'infrastructure |
| Streamlit | Interface utilisateur |
| SQLite | Persistance des métadonnées |
| Pandas et NumPy | Traitement des données |
| SciPy | Analyse statistique |
| Plotly | Visualisations interactives |
| Psutil | Mesure des ressources système |
| Pytest | Tests automatisés |

## Architecture

L'application repose sur une architecture modulaire séparant l'interface utilisateur, les services applicatifs, les mécanismes cryptographiques, le stockage et l'analyse expérimentale.

```text
Utilisateur
    |
    v
Interface Streamlit
    |
    v
Services applicatifs
    |
    +-- Chiffrement et gestion des cles
    +-- MinIO : stockage des objets chiffres
    +-- SQLite : stockage des metadonnees

Laboratoire experimental
    |
    +-- Moteur de benchmark
    +-- Collecte des mesures
    +-- Analyse statistique
    +-- Visualisations Plotly
```

## Structure du projet

```text
securecloud-lab/
|-- app.py
|-- backend/
|   |-- config.py
|   |-- encryption.py
|   |-- key_manager.py
|   |-- services.py
|   `-- storage.py
|-- src/
|   |-- metadata.py
|   |-- service.py
|   |-- benchmark.py
|   `-- analysis.py
|-- infrastructure/
|   `-- docker-compose.yml
|-- docs/
|-- research/
|-- benchmarks/
|-- database/
|-- frontend/
|-- results/
|   |-- pilot/
|   `-- official/
|-- tests/
|-- .env.example
|-- .gitignore
|-- requirements.txt
|-- requirements-lock.txt
`-- README.md
```

Les répertoires locaux `data/` et `keys/` sont créés lors de l'utilisation de l'application et ne sont pas versionnés.

Le répertoire `results/official/` est destiné aux résultats de la campagne officielle.

## Prérequis

- Python 3.11
- Docker Desktop avec Docker Compose
- Git
- Navigateur Web

## Installation

```powershell
git clone https://github.com/Ali9104/securecloud-lab.git
cd securecloud-lab

py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements-lock.txt

Copy-Item .env.example .env
```

Configurer les identifiants MinIO dans le fichier `.env` avant de démarrer l'infrastructure.

Ne jamais publier le fichier `.env` ni les clés cryptographiques.

## Démarrage de MinIO

```powershell
docker compose --env-file .env -f infrastructure/docker-compose.yml up -d
```

Vérification du conteneur :

```powershell
docker ps
```

- Console MinIO : http://localhost:9001
- API S3 : http://localhost:9000

L'infrastructure utilise une image MinIO distribuée par Coollabs, avec une version fixe, un volume persistant et des ports accessibles uniquement depuis la machine locale.

## Lancement de l'application

```powershell
python -m streamlit run app.py --server.address 127.0.0.1 --server.maxUploadSize 100
```

Application : http://localhost:8501

L'interface comporte quatre sections :

- Tableau de bord
- Mes fichiers
- Importer
- Laboratoire

## Algorithmes étudiés

| Algorithme | Taille de clé | Surcoût de stockage |
|---|---:|---:|
| NONE | Aucune | 0 octet |
| AES-128-GCM | 128 bits | 28 octets |
| AES-256-GCM | 256 bits | 28 octets |
| ChaCha20-Poly1305 | 256 bits | 28 octets |

La configuration NONE constitue la référence expérimentale sans chiffrement applicatif. Elle est réservée au laboratoire et n'est pas proposée lors de l'importation normale des fichiers.

Pour les algorithmes authentifiés, le surcoût de 28 octets correspond à un nonce de 12 octets et un tag d'authentification de 16 octets.

## Protocole expérimental

La campagne officielle repose sur les paramètres suivants :

| Paramètre | Valeur |
|---|---|
| Algorithmes | 4 |
| Tailles des fichiers | 1, 10 et 100 Mio |
| Répétitions par configuration | 30 |
| Échauffements par configuration | 3 |
| Graine aléatoire | 42 |
| Configurations expérimentales | 12 |
| Essais mesurés | 360 |
| Essais d'échauffement | 36 |
| Mesures attendues | 720 |

Chaque essai comprend une opération de dépôt et une opération de récupération.

L'ordre des essais est mélangé à partir d'une graine reproductible. Les fichiers synthétiques sont générés avant les mesures et les essais d'échauffement sont exclus des résultats.

### Métriques collectées

- Temps de chiffrement et de déchiffrement.
- Temps de transfert vers et depuis MinIO.
- Temps total de traitement.
- Débit en Mio/s.
- Utilisation CPU du processus Python.
- Mémoire résidente RSS du processus Python.
- Surcoût temporel relatif.
- Surcoût de stockage.
- Statut des opérations et du nettoyage.

### Analyse statistique

- Moyenne et médiane.
- Écart-type.
- Minimum et maximum.
- 95e percentile.
- Coefficient de variation.
- Intervalle de confiance à 95 % de la moyenne.
- Comparaison avec la référence sans chiffrement.

## Exécution des benchmarks

Les campagnes peuvent être lancées depuis l'interface du laboratoire ou depuis le terminal.

### Campagne pilote

```powershell
python -m src.benchmark --sizes 1 10 100 --reps 2 --warmup 1 --seed 42 --out results/pilot
```

### Campagne officielle

```powershell
python -m src.benchmark --sizes 1 10 100 --reps 30 --warmup 3 --seed 42 --out results/official
```

Les résultats comprennent un fichier CSV de mesures et un fichier JSON décrivant les paramètres, l'environnement expérimental, les statuts des opérations et l'empreinte SHA-256 du CSV.

### Analyse des résultats

```powershell
python -m src.analysis chemin_du_fichier.csv
```

Le module d'analyse permet de produire des statistiques descriptives et huit visualisations scientifiques.

## Validation

### Tests automatisés

```powershell
python -m pytest tests/ -v
```

Dernière exécution validée le 19 décembre 2026 :

```text
298 passed in 23.45s
```

Les tests couvrent notamment le chiffrement, la gestion des clés, le stockage objet, les métadonnées, les services applicatifs, les benchmarks et l'analyse statistique.

### Validation fonctionnelle

Les scénarios suivants ont été vérifiés :

- Navigation entre les pages.
- Importation et chiffrement d'un fichier PDF.
- Présence du contenu chiffré dans MinIO.
- Persistance des métadonnées SQLite.
- Déchiffrement et téléchargement.
- Comparaison indépendante des empreintes SHA-256.
- Suppression des objets, métadonnées et clés.
- Vérifications cryptographiques depuis l'interface.
- Exécution de la campagne pilote.
- Affichage des huit graphiques scientifiques.

### Vérifications de sécurité

| Algorithme | Vérifications réussies |
|---|---:|
| AES-128-GCM | 6/6 |
| AES-256-GCM | 6/6 |
| ChaCha20-Poly1305 | 6/6 |
| Total | 18/18 |

Ces vérifications portent sur les comportements attendus dans les scénarios testés et ne constituent pas une preuve formelle de sécurité.

### Résultats de la campagne pilote

| Indicateur | Résultat |
|---|---:|
| Configurations | 12 |
| Essais mesurés | 24 |
| Mesures collectées | 48 |
| Mesures réussies | 48 |
| Incidents signalés | 0 |
| Nettoyage des objets temporaires | Complet |

La campagne pilote valide le fonctionnement du protocole expérimental. Ses résultats ne sont pas utilisés pour établir les conclusions scientifiques définitives.

## Limites de l'étude

- Infrastructure Cloud simulée sur une machine locale.
- Résultats dépendants du matériel et de l'environnement logiciel.
- État de l'accélération matérielle AES-NI non déterminé.
- Variabilité possible des transferts et du cache système.
- Mesure CPU limitée par la résolution du système.
- Mesure RAM instantanée, et non consommation maximale.
- Ressources du conteneur MinIO non incluses dans les mesures CPU et RAM du processus Python.
- Génération des clés et vérification SHA-256 exclues des mesures chronométrées.
- Absence de gestion centralisée des clés de type KMS.
- Absence d'authentification multi-utilisateur et de TLS dans l'environnement local.

## Sécurité

SecureCloud Lab est un prototype académique destiné exclusivement à une utilisation locale.

Les clés cryptographiques sont conservées localement et séparément des objets chiffrés. Les fichiers de configuration privés, les bases locales et les clés sont exclus du versionnement courant.

Un secret précédemment exposé dans l'historique Git doit être considéré comme compromis et remplacé avant toute utilisation réelle.

L'application ne doit pas être utilisée pour stocker des données confidentielles réelles ni être exposée directement sur Internet.

## Équipe

| Membre | Responsabilités |
|---|---|
| Ali Nouar | Backend, infrastructure Cloud, chiffrement, gestion des clés, intégration et validation de sécurité |
| Bilal Jellaoui | Frontend, SQLite, benchmarks, analyse des performances et recherche bibliographique |

La méthodologie expérimentale, l'interprétation des résultats et la rédaction scientifique sont réalisées conjointement.

## Statut du projet

- [x] Développement du backend
- [x] Développement et intégration de l'interface
- [x] Tests automatisés
- [x] Validation fonctionnelle
- [x] Vérifications cryptographiques
- [x] Campagne expérimentale pilote
- [ ] Campagne expérimentale officielle
- [ ] Analyse et discussion des résultats définitifs
- [ ] Rapport scientifique final
- [ ] Présentation finale

## Cadre académique

Master Big Data, Intelligence Artificielle et Applications Avancées

Module : Méthodologie de Recherche Scientifique

Année universitaire 2026-2027
