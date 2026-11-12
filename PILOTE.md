# Chapitre pilote — Oracle, « Le coupon n'est pas le rendement »

Adresse : `#/s/oracle/coupon` (lien « Lire le chapitre complet » depuis l'analyse Oracle).
Statut : **pilote unique**. Rien n'est généralisé aux autres analyses avant sa validation en conditions réelles.

## Ce que le chapitre fait

Sept sections, chacune répond à une vraie question (réponse, chiffres ou raisonnement, implication) :

1. **Combien Oracle paie vraiment ?** Les 5 tranches du FWP du 2 novembre 2026 : coupon, prix d'émission, Treasury de référence, spread, rendement.
2. **Pourquoi le rendement n'est pas le coupon ?** La 2046 : prix 99,840, coupon 8,650 %, rendement 8,667 %, écart de 1,7 pb. Curseur de prix, formule et échéancier réel en option.
3. **De quoi le rendement est-il fait ?** Treasury + spread ; part du Treasury par tranche.
4. **Que paie le spread ?** Pas seulement le risque de défaut : liquidité, prime de risque, clauses (make-whole, par call lus dans le FWP), notations.
5. **Mécanisme.** Leviers ΔTreasury (avec forme de courbe : parallèle, le long bouge plus, le court bouge plus) et Δspread ; prix théoriques 2029/2046 recalculés ; effet Treasury contre effet spread ; écart dû à la convexité.
6. **Sensibilité.** Duration, convexité, DV01 par tranche.
7. **Limites**, exercice avec le professeur (facultatif), ouverture dans le workspace.

Observé (FWP) et simulé (prix théoriques) sont étiquetés séparément. Aucune prédiction.

## Calcul

- `server/bonds.py` et `web/src/desk3/bond.ts` : même algorithme (30/360, semestriel, échéancier contractuel, premier coupon court de la 2037, règlement le 2026-11-04 sans couru).
- Les rendements recalculés retrouvent ceux du FWP à moins de 0,01 pb (`tests/test_bonds.py`).
- Parité TypeScript / Python < 1e-8 (`tests/test_bond_parity.py`, via esbuild + node).
- Le professeur dispose de l'outil `oracle_tranche` (`server/calc.py`).
- Limite : rendement à l'échéance ; les options de remboursement sont ignorées dans le prix.

## Revue Design Better (builder-os)

Skill inspecté avant usage (MIT, un seul fichier, aucun script ni dépendance), copié dans `.claude/skills/design-better/`.

Appliqué :
- reflow : tableaux pleine largeur défilables horizontalement plutôt que tronqués ;
- `text-wrap: balance` sur les titres, `pretty` sur le texte ;
- bouton « Arrêter » pendant une réponse du professeur ;
- signe moins typographique « − » partout (saisie acceptée dans le workspace) ;
- espaces fines avant les unités.

Écarts assumés ou restant ouverts :
- actions du professeur au survol (voulu par le brief), compensées par la sélection, le raccourci « / » et le bouton visible ;
- actions de paragraphe non accessibles au clavier ;
- petites cibles sur certains liens de provenance.

## Critères de validation (à éprouver par Ali)

- Expliquer en 3 puces coupon, rendement et spread.
- Refaire seul un calcul (ex. : +50 pb de spread sur la 2046 → −4,55 % ; règle de la duration −4,71 %).
- Répondre à une question de transfert proposée par le professeur.
