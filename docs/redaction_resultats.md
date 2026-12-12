# Brouillon — Section « Résultats » (Bilal) : plan à remplir avec les vraies données

1. Déroulement de la campagne : nombre d'essais prévus / réalisés / en erreur (voir `error_report`), date, environnement.
2. Tableau récapitulatif (`results/statistiques.csv`) : moyenne, médiane, écart-type, IC 95 %, débit, surcoût.
3. Figure 1 — distributions du temps total (`fig_distribution.html`).
4. Figure 2 — débit moyen par algorithme et taille (`fig_debit.html`).
5. Figure 3 — surcoût relatif vs AUCUN (`fig_surcout.html`).
6. Figure 4 — part cryptographique vs E/S (`fig_decomposition.html`).
7. Lecture factuelle par hypothèse (sans interpréter ici) :
   - H1 : la latence de bout en bout avec chiffrement est-elle supérieure à AUCUN ? de combien ?
   - H2 : le surcoût absolu (ms) augmente-t-il avec la taille ?
   - H3 : les débits des algorithmes diffèrent-ils (AES-128 vs AES-256 vs ChaCha20) ? (mentionner AES-NI)
8. Tests de sécurité (F08) : mauvaise clé et altération rejetées pour chaque algorithme.
Rappel : l'interprétation, la comparaison avec les articles et les limites vont dans la **Discussion** (commune avec Ali).
