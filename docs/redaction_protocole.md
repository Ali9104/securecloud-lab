# Brouillon — Section « Protocole expérimental » (Bilal)
> À relire avec Ali, à ajuster après les essais pilotes. Compléter les [crochets] avec les valeurs réelles.

## Approche
Étude quantitative comparative en environnement local contrôlé. Quatre configurations (AUCUN, AES-128-GCM,
AES-256-GCM, ChaCha20-Poly1305) sont mesurées pour trois tailles de fichiers (1, 10 et 100 Mo), avec 30 répétitions
par combinaison, soit 360 essais, chacun comprenant un dépôt (chiffrement puis envoi) et une récupération
(lecture puis déchiffrement), soit 720 lignes de mesure.

## Variables
- Indépendantes : algorithme, taille du fichier.
- Dépendantes : temps de chiffrement/déchiffrement, temps d'E/S (dépôt/récupération), temps total, débit (Mo/s), CPU et RAM du processus.
- Contrôlées : même machine, mêmes versions, mêmes fichiers (graine = [42]), même stockage MinIO, réseau local, aucune charge concurrente volontaire, essais séquentiels.

## Déroulement
1. Génération de fichiers synthétiques pseudo-aléatoires reproductibles (graine fixe), hors chronométrage.
2. [3] essais de chauffe par algorithme, exclus des résultats.
3. Ordre des essais mélangé (reproductible) pour limiter l'effet de dérive (cache, température, charge système).
4. Mesure avec `time.perf_counter` : temps cryptographique et temps d'E/S séparés, temps total de bout en bout.
5. CPU : temps CPU (user+système) du processus Python rapporté à la durée de l'opération ; RAM : taille résidente (RSS) en fin d'opération. Le conteneur MinIO n'est pas inclus dans ces deux mesures.
6. Intégrité : SHA-256 du fichier récupéré comparé à celui du fichier d'origine (hors chronométrage).
7. Nettoyage de l'objet après chaque essai (hors chronométrage).

## Analyse
Moyenne, médiane, écart-type, intervalle de confiance à 95 % (loi de Student), débit moyen et surcoût relatif
par rapport à la référence AUCUN de même taille et de même opération. Distributions visualisées par boîtes à moustaches ;
les valeurs atypiques sont conservées et signalées, jamais supprimées arbitrairement.

## Environnement (à remplir depuis `results/benchmark_*_env.json`)
CPU : [ ] — accélération AES-NI : [ ] — RAM : [ ] — OS : [ ] — Python : [ ] — cryptography : [ ] — MinIO (image) : [ ]

## Menaces à la validité
Résultats locaux non généralisables à un Cloud public ; cache du système et de MinIO ; réseau local (boucle locale) quasi sans latence ;
CPU/RAM mesurés au niveau du processus ; machine de 8 Go partagée avec le système.
