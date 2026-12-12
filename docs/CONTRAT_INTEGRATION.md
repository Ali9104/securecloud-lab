# Contrat d'intégration Ali ↔ Bilal (à valider ensemble avant J3)

Ali expose (fichiers `src/crypto.py` et `src/storage.py`) :

| Fonction | Entrée | Sortie | Erreurs |
|---|---|---|---|
| `generate_key(algo)` | nom d'algorithme | `bytes` (clé) | `ValueError` si algo inconnu |
| `encrypt(data, algo, key)` | `bytes`, `str`, `bytes` | `bytes` = nonce(12) ‖ chiffré ‖ tag(16) | `ValueError` |
| `decrypt(blob, algo, key)` | `bytes`, `str`, `bytes` | `bytes` (clair) | `crypto.DecryptionError` si tag invalide / mauvaise clé |
| `save_key / load_key / delete_key(key_ref)` | référence de clé | — / `bytes` / — | `FileNotFoundError` |
| `put(object_name, data)` | `str`, `bytes` | `None` | exception du SDK S3 |
| `get(object_name)` | `str` | `bytes` | `FileNotFoundError` / SDK |
| `delete(object_name)` | `str` | `None` | — |

Constantes : `ALGORITHMS = ["AUCUN", "AES-128-GCM", "AES-256-GCM", "ChaCha20-Poly1305"]`, `ALGORITHMS_CHIFFRES` (sans AUCUN).

Règles : jamais de texte clair renvoyé si l'authentification échoue ; clés hors Git et séparées des objets ;
`AUCUN` = référence du laboratoire uniquement.

Les versions fournies dans le dépôt sont **fonctionnelles** (Bilal peut tester sans attendre) ; Ali peut les
améliorer tant que les signatures ci-dessus restent identiques.

Bilal appelle ces fonctions via `src/service.py` (interface) et `src/benchmark.py` (laboratoire).
Branches : `ali/...` et `bilal/...`, fusion par demande de fusion (revue croisée).
