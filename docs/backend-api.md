# SecureCloud Lab — Backend Integration Contract

**Responsable backend :** Ali Nouar  
**Responsable frontend, base de données et benchmarks :** Bilal Jellaoui  
**Version :** 1.0  
**Date :** 19 décembre 2026

## 1. Architecture

Le backend fournit une interface Python permettant de manipuler des fichiers stockés dans un environnement Cloud compatible S3.

Composants :

- `backend/config.py` : configuration centralisée.
- `backend/encryption.py` : chiffrement et déchiffrement.
- `backend/key_manager.py` : gestion des clés cryptographiques.
- `backend/storage.py` : communication avec MinIO.
- `backend/services.py` : orchestration des opérations métier.

Le frontend Streamlit doit principalement communiquer avec `SecureCloudService`.

## 2. Initialisation

```python
from backend.services import SecureCloudService
from backend.encryption import Algorithm

service = SecureCloudService()
```

Dans Streamlit, il est recommandé de réutiliser cette instance avec `st.cache_resource`.

## 3. Algorithmes disponibles

| Identifiant | Description |
|---|---|
| NONE | Stockage sans chiffrement applicatif |
| AES-128-GCM | Chiffrement authentifié AES 128 bits |
| AES-256-GCM | Chiffrement authentifié AES 256 bits |
| ChaCha20-Poly1305 | Chiffrement authentifié ChaCha20 |

AES-256-GCM est utilisé par défaut.

## 4. Interface métier

### Importer un fichier

```python
metadata = service.upload_file(
    filename="document.pdf",
    data=file_bytes,
    algorithm=Algorithm.AES_256_GCM,
    content_type="application/pdf",
)
```

La méthode retourne une instance de `FileMetadata`.

### Télécharger un fichier

```python
data = service.download_file(metadata)
```

La méthode retourne le contenu original sous forme de bytes après déchiffrement et vérification de l'intégrité.

### Supprimer un fichier

```python
service.delete_file(metadata)
```

Cette opération supprime l'objet Cloud et sa clé cryptographique associée.

### Lister les objets Cloud

```python
objects = service.list_stored_objects()
```

Cette méthode retourne les métadonnées techniques des objets MinIO. La bibliothèque utilisateur doit cependant être construite à partir de SQLite.

## 5. Métadonnées à conserver dans SQLite

| Champ | Type Python | Description |
|---|---|---|
| file_id | str | Identifiant unique |
| filename | str | Nom original |
| object_name | str | Identifiant de stockage MinIO |
| algorithm | str | Algorithme utilisé |
| original_size | int | Taille originale en octets |
| stored_size | int | Taille stockée en octets |
| sha256 | str | Empreinte du fichier original |
| content_type | str | Type MIME |

Le champ `file_id` doit être la clé primaire.

Pour convertir les métadonnées en dictionnaire :

```python
from dataclasses import asdict

record = asdict(metadata)
```

Pour reconstruire les métadonnées :

```python
from backend.services import FileMetadata

metadata = FileMetadata(**record)
```

Le dictionnaire doit contenir uniquement les champs de FileMetadata.

Les dates d'importation et autres informations complémentaires peuvent être conservées séparément dans SQLite.

## 6. Gestion des exceptions

```python
from backend.services import (
    ServiceError,
    FileValidationError,
    FileIntegrityError,
)
```

Le frontend doit intercepter les exceptions spécifiques avant l'exception générale ServiceError et afficher un message compréhensible.

Les clés cryptographiques ne doivent jamais être affichées dans l'interface ou enregistrées dans SQLite.

## 7. Cohérence des données

Lors d'une importation :

1. Appeler upload_file.
2. Enregistrer les métadonnées dans SQLite.
3. Si l'enregistrement échoue, tenter de supprimer le fichier importé et signaler toute erreur de nettoyage.

Lors d'une suppression :

1. Supprimer le fichier avec delete_file.
2. Supprimer son enregistrement SQLite uniquement après confirmation du succès.

Il n'existe pas de transaction distribuée entre SQLite, MinIO et le stockage local des clés.

## 8. Benchmarks scientifiques

Comparer les quatre modes avec des fichiers de :

- 1 Mio.
- 10 Mio.
- 100 Mio.

Effectuer 30 répétitions par configuration, soit 360 essais mesurés.

Indicateurs :

- Temps de chiffrement.
- Temps de déchiffrement.
- Temps de transfert Cloud.
- Temps total.
- Débit en Mio/s.
- Consommation CPU.
- Consommation mémoire.
- Surcoût de stockage.

Les benchmarks cryptographiques doivent utiliser directement les fonctions generate_key, encrypt et decrypt du module backend.encryption.

Les mesures de bout en bout doivent utiliser SecureCloudService.

La génération des données, la génération des clés et les écritures disque doivent être distinguées du temps de chiffrement pur.

Les résultats doivent être exportés au format CSV.

## 9. Validation du backend

Résultats obtenus le 19 décembre 2026 :

| Catégorie | Tests réussis |
|---|---:|
| Chiffrement | 38 |
| Gestion des clés | 21 |
| Sécurité cryptographique | 29 |
| Services métier | 29 |
| Stockage Cloud | 15 |
| Total | 132 |

Tous les tests ont réussi.

Rapports disponibles dans :

- `results/backend-tests.txt`
- `results/backend-tests.xml`

## 10. Contraintes et limites

- Python 3.11.
- Taille maximale des fichiers : 100 Mio.
- Infrastructure MinIO locale avec Docker.
- Clés conservées localement, indépendamment de MinIO.
- Aucun secret dans GitHub.
- Communication HTTP locale.
- Prototype académique, non destiné à un déploiement en production.

Les tests fonctionnels ne remplacent pas un audit de sécurité ni une étude expérimentale des performances.