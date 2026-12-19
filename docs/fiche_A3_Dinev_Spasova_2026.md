# Fiche de lecture A3

## Identification
- Auteurs : Diyan Dinev, Gergana Spasova (Faculté d'informatique et d'automatique, Université technique de Varna, Bulgarie)
- Titre : A Software Platform for Benchmarking, Multi-Criteria Evaluation, and Integrity Validation of Symmetric Encryption Algorithms
- Année / revue : 2026, Journal of Cybersecurity and Privacy, vol. 6, n° 4, article 106 (numéro spécial « Applied Cryptography »), 22 p.
- DOI : 10.3390/jcp6040106 — accès libre (CC BY) : https://www.mdpi.com/2624-800X/6/4/106
- Évalué par les pairs : oui (revue MDPI)
- Texte complet lu : oui (version HTML)

## Question et méthode
- Problème : le choix d'un algorithme symétrique ne dépend pas que de la sécurité théorique ; temps, ressources, surcoût et fiabilité comptent. Les auteurs proposent une plateforme logicielle qui exécute les tests, collecte les métriques, les visualise et produit un classement multicritère (modèle WSM à somme pondérée).
- Hypothèses : pas d'hypothèses statistiques formelles ; l'argument central est qu'aucun algorithme n'est optimal dans tous les contextes.
- Environnement : Intel Core i5-1135G7 (AES-NI disponible), 8 Go de RAM, Windows 10 Pro 64 bits. Calibration par mesures « à vide » (idle et empty-run) avant chaque lot.
- Algorithmes : AES-256-GCM, ChaCha20-Poly1305, AES-256-CTR+HMAC.
- Charges : texte, image, binaire ; 1, 5 et 10 Mo ; scénarios additionnels 1, 16, 64 Ko et 10 Mo en blocs de 64 Ko.
- Répétitions : 30 mesures par scénario après 5 essais de chauffe ; moyenne, écart-type, IC 95 % approximatif.

## Résultats
- Métriques : temps de chiffrement, de déchiffrement et total, débit, CPU, mémoire, surcoût en octets, entropie, tests d'intégrité.
- Ordre constant : AES-256-GCM le plus rapide, ChaCha20-Poly1305 intermédiaire, AES-256-CTR+HMAC le plus lent (surtout au déchiffrement).
- Valeurs moyennes rapportées (Tableau 5) : temps total ≈ 6,05 ms (GCM), 8,32 ms (ChaCha20), 20,09 ms (CTR+HMAC) ; débit ≈ 914, 597 et 242 Mbps.
- Surcoût de taille : 28 octets pour les deux AEAD, 44 octets pour CTR+HMAC.
- Entropie : quasi identique pour les trois, donc non discriminante.
- Les auteurs relient l'avantage d'AES-GCM à la présence d'AES-NI et préviennent que le classement peut changer sans accélération matérielle.

## Analyse critique
- Apport : très proche de notre protocole (30 répétitions, chauffe, métriques temps/débit/CPU/RAM, tests de mauvaise clé et d'altération, IC 95 %). Sert de **référence méthodologique** et de point de comparaison pour H3.
- Limite 1 : mesure uniquement les opérations cryptographiques ; **aucun stockage objet ni réseau** n'est inclus. Notre étude ajoute précisément cette dimension (dépôt/récupération S3).
- Limite 2 : une seule machine, un seul OS, avec AES-NI ; les auteurs le reconnaissent.
- Incohérence à vérifier (1) : les temps moyens (≈ 6 ms) et les débits (≈ 914 Mbps) du Tableau 5 ne semblent pas compatibles avec des fichiers de 1 à 10 Mo ; il est possible que la moyenne mélange les petites charges ou que les unités soient définies autrement. Ne pas reprendre les valeurs absolues sans clarifier.
- Incohérence à vérifier (2) : le texte explique que CTR+HMAC a accepté une mauvaise clé dans leur implémentation, alors que le Tableau 10 indique « Pass » partout. Signaler l'écart si on cite l'intégrité de CTR+HMAC.
- Le classement multicritère dépend de poids choisis par les auteurs et de la normalisation min-max sur seulement trois algorithmes ; les écarts de score sont faibles (de l'ordre de 0,01 à 0,02). Nous ne l'utiliserons pas ; nous nous limitons aux statistiques descriptives et au surcoût relatif.
- Les auteurs affirment un manque de plateformes intégrées ; c'est leur positionnement, pas une preuve de lacune dans notre sujet.
- Lien avec nos hypothèses : H3 (écart AES-GCM vs ChaCha20 dépendant du matériel/AES-NI) ; méthode (chauffe, 30 répétitions, IC 95 %, tests d'intégrité) ; discussion (valider/infirmer cette tendance dans notre environnement).
- Citation à retenir (≤ 15 mots, p. conclusions) : aucune ; paraphraser.
